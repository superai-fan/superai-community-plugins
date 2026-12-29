"""Monthly vs Annual Prepay Cashflow Modeler (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-saas-annual-disc"


def _require_non_negative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return num


def _require_pct(value: Any, field: str, high: float = 100.0) -> float:
    num = _require_non_negative(value, field)
    if num > high:
        raise ValueError(f"{field} must be between 0 and {high}")
    return num


def _require_positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{field} must be a positive integer")
    return value


def compare_monthly_vs_annual(
    monthly_price_usd: float,
    monthly_churn_pct: float = 5.0,
    annual_discount_pct: float = 16.7,
    annual_renewal_pct: float = 78.0,
    gross_margin_pct: float = 75.0,
    cac_usd: float = 350.0,
    cost_of_capital_pct: float = 10.0,
    horizon_years: int = 3,
) -> dict[str, Any]:
    """Compare churn-adjusted LTV, NPV, day-1 cash, and CAC payback for monthly vs annual."""
    m_price = _require_non_negative(monthly_price_usd, "monthly_price_usd")
    m_churn = _require_pct(monthly_churn_pct, "monthly_churn_pct", 99.9) / 100.0
    disc = _require_pct(annual_discount_pct, "annual_discount_pct", 90.0) / 100.0
    a_renew = _require_pct(annual_renewal_pct, "annual_renewal_pct", 100.0) / 100.0
    gm = _require_pct(gross_margin_pct, "gross_margin_pct", 100.0) / 100.0
    cac = _require_non_negative(cac_usd, "cac_usd")
    coc = _require_pct(cost_of_capital_pct, "cost_of_capital_pct", 50.0) / 100.0
    years = _require_positive_int(horizon_years, "horizon_years")

    m_ret = 1.0 - m_churn
    monthly_coc = (1.0 + coc) ** (1.0 / 12.0) - 1.0
    annual_price = m_price * 12.0 * (1.0 - disc)

    m_ltv_rev = 0.0
    m_npv_gp = 0.0
    for m in range(years * 12):
        surv = m_ret ** m
        rev = m_price * surv
        m_ltv_rev += rev
        m_npv_gp += (rev * gm) / ((1.0 + monthly_coc) ** m)

    a_ltv_rev = 0.0
    a_npv_gp = 0.0
    for y in range(years):
        surv = a_renew ** y
        rev = annual_price * surv
        a_ltv_rev += rev
        a_npv_gp += (rev * gm) / ((1.0 + coc) ** y)

    m_monthly_gp = m_price * gm
    m_payback = round(cac / m_monthly_gp, 1) if m_monthly_gp > 0.0 else None
    a_day1_gp = annual_price * gm
    a_payback = 0.0 if a_day1_gp >= cac else (round(cac / (a_day1_gp / 12.0), 1) if a_day1_gp > 0.0 else None)

    m_implied_12m_ret = round((m_ret ** 12) * 100.0, 2)
    m_ltv_gp = m_ltv_rev * gm
    a_ltv_gp = a_ltv_rev * gm
    winner = "annual" if a_npv_gp >= m_npv_gp else "monthly"

    return {
        "plugin_id": PLUGIN_ID,
        "horizon_years": years,
        "recommended_billing": winner,
        "annual_price_usd": round(annual_price, 2),
        "equivalent_monthly_rate_usd": round(annual_price / 12.0, 2),
        "day1_cash_advantage_usd": round(annual_price - m_price, 2),
        "npv_delta_usd": round(a_npv_gp - m_npv_gp, 2),
        "monthly_plan": {
            "implied_12m_retention_pct": m_implied_12m_ret,
            "horizon_revenue_usd": round(m_ltv_rev, 2),
            "horizon_gross_profit_ltv_usd": round(m_ltv_gp, 2),
            "npv_gross_profit_usd": round(m_npv_gp, 2),
            "ltv_to_cac": round(m_ltv_gp / cac, 2) if cac > 0.0 else None,
            "cac_payback_months": m_payback,
        },
        "annual_plan": {
            "renewal_pct": round(a_renew * 100.0, 2),
            "horizon_revenue_usd": round(a_ltv_rev, 2),
            "horizon_gross_profit_ltv_usd": round(a_ltv_gp, 2),
            "npv_gross_profit_usd": round(a_npv_gp, 2),
            "ltv_to_cac": round(a_ltv_gp / cac, 2) if cac > 0.0 else None,
            "cac_payback_months": a_payback,
        },
    }


def sweep_annual_discounts(
    monthly_price_usd: float,
    discount_pcts: list[float] | None = None,
    monthly_churn_pct: float = 5.0,
    annual_renewal_pct: float = 78.0,
    gross_margin_pct: float = 75.0,
    base_annual_uptake_pct: float = 20.0,
    uptake_gain_per_5pct_discount: float = 8.0,
    cost_of_capital_pct: float = 10.0,
) -> dict[str, Any]:
    """Sweep discount levels incorporating annual-plan conversion elasticity."""
    if discount_pcts is None:
        discs = [0.0, 10.0, 15.0, 20.0, 25.0, 30.0]
    else:
        if not isinstance(discs := discount_pcts, list) or not discs:
            raise ValueError("discount_pcts must be a non-empty list")
        discs = [_require_pct(v, "discount_pcts[]", 90.0) for v in discs]

    base_up = _require_pct(base_annual_uptake_pct, "base_annual_uptake_pct", 100.0)
    elasticity = _require_non_negative(uptake_gain_per_5pct_discount, "uptake_gain_per_5pct_discount")

    rows: list[dict[str, Any]] = []
    for d in discs:
        cmp_res = compare_monthly_vs_annual(
            monthly_price_usd=monthly_price_usd,
            monthly_churn_pct=monthly_churn_pct,
            annual_discount_pct=d,
            annual_renewal_pct=annual_renewal_pct,
            gross_margin_pct=gross_margin_pct,
            cost_of_capital_pct=cost_of_capital_pct,
        )
        uptake_pct = min(95.0, base_up + (d / 5.0) * elasticity)
        u_frac = uptake_pct / 100.0
        blended_npv = u_frac * cmp_res["annual_plan"]["npv_gross_profit_usd"] + (1.0 - u_frac) * cmp_res["monthly_plan"]["npv_gross_profit_usd"]
        blended_day1 = u_frac * cmp_res["annual_price_usd"] + (1.0 - u_frac) * monthly_price_usd
        rows.append(
            {
                "annual_discount_pct": d,
                "estimated_annual_uptake_pct": round(uptake_pct, 2),
                "annual_price_usd": cmp_res["annual_price_usd"],
                "blended_day1_cash_usd": round(blended_day1, 2),
                "blended_npv_gp_usd": round(blended_npv, 2),
                "annual_beats_monthly": cmp_res["recommended_billing"] == "annual",
            }
        )
    best = max(rows, key=lambda r: (r["blended_npv_gp_usd"], r["blended_day1_cash_usd"]))
    return {
        "plugin_id": PLUGIN_ID,
        "recommended_discount_pct": best["annual_discount_pct"],
        "best_scenario": best,
        "scenarios": rows,
    }


def project_cohort_cashflow(
    cohort_customers: int,
    monthly_price_usd: float,
    annual_share_pct: float = 40.0,
    annual_discount_pct: float = 16.7,
    monthly_churn_pct: float = 5.0,
    months: int = 12,
) -> dict[str, Any]:
    """Project monthly and cumulative cash collected for a mixed monthly/annual cohort."""
    count = _require_positive_int(cohort_customers, "cohort_customers")
    m_price = _require_non_negative(monthly_price_usd, "monthly_price_usd")
    a_share = _require_pct(annual_share_pct, "annual_share_pct", 100.0) / 100.0
    disc = _require_pct(annual_discount_pct, "annual_discount_pct", 90.0) / 100.0
    m_churn = _require_pct(monthly_churn_pct, "monthly_churn_pct", 99.9) / 100.0
    n_months = _require_positive_int(months, "months")

    annual_custs = round(count * a_share)
    monthly_custs = count - annual_custs
    annual_price = m_price * 12.0 * (1.0 - disc)

    schedule: list[dict[str, Any]] = []
    cum_cash = 0.0
    for month in range(1, n_months + 1):
        a_cash = annual_custs * annual_price if (month - 1) % 12 == 0 else 0.0
        active_monthly = monthly_custs * ((1.0 - m_churn) ** (month - 1))
        m_cash = active_monthly * m_price
        total_m = a_cash + m_cash
        cum_cash += total_m
        schedule.append(
            {
                "month": month,
                "annual_prepay_cash_usd": round(a_cash, 2),
                "monthly_cash_usd": round(m_cash, 2),
                "total_cash_usd": round(total_m, 2),
                "cumulative_cash_usd": round(cum_cash, 2),
            }
        )
    return {
        "plugin_id": PLUGIN_ID,
        "cohort_customers": count,
        "annual_customers": annual_custs,
        "monthly_customers": monthly_custs,
        "total_collected_usd": round(cum_cash, 2),
        "schedule": schedule,
    }


def analyze_segment_discounts(
    segments: list[dict[str, Any]],
    cost_of_capital_pct: float = 10.0,
) -> dict[str, Any]:
    """Recommend segment-specific annual discounts across SMB, Mid-Market, and Enterprise."""
    if not isinstance(segments, list) or not segments:
        raise ValueError("segments must be a non-empty list")
    rows: list[dict[str, Any]] = []
    total_day1 = 0.0
    total_npv = 0.0
    for idx, seg in enumerate(segments):
        if not isinstance(seg, dict):
            raise ValueError(f"segments[{idx}] must be an object")
        name = str(seg.get("segment", f"seg-{idx}")).strip() or f"seg-{idx}"
        customers = _require_positive_int(seg.get("customers", 1), f"segments[{idx}].customers")
        sweep = sweep_annual_discounts(
            monthly_price_usd=seg.get("monthly_price_usd", 0.0),
            monthly_churn_pct=seg.get("monthly_churn_pct", 5.0),
            annual_renewal_pct=seg.get("annual_renewal_pct", 80.0),
            gross_margin_pct=seg.get("gross_margin_pct", 75.0),
            cost_of_capital_pct=cost_of_capital_pct,
        )
        best = sweep["best_scenario"]
        seg_day1 = best["blended_day1_cash_usd"] * customers
        seg_npv = best["blended_npv_gp_usd"] * customers
        total_day1 += seg_day1
        total_npv += seg_npv
        rows.append(
            {
                "segment": name,
                "customers": customers,
                "recommended_discount_pct": best["annual_discount_pct"],
                "estimated_annual_uptake_pct": best["estimated_annual_uptake_pct"],
                "segment_day1_cash_usd": round(seg_day1, 2),
                "segment_npv_gp_usd": round(seg_npv, 2),
            }
        )
    return {
        "plugin_id": PLUGIN_ID,
        "segment_count": len(rows),
        "total_day1_cash_usd": round(total_day1, 2),
        "total_npv_gp_usd": round(total_npv, 2),
        "segments": rows,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compare_monthly_vs_annual",
        "description": "Compare churn-adjusted LTV, NPV, day-1 cash, and CAC payback for monthly vs annual plans.",
        "inputSchema": {
            "type": "object",
            "required": ["monthly_price_usd"],
            "properties": {
                "monthly_price_usd": {"type": "number", "minimum": 0},
                "monthly_churn_pct": {"type": "number", "default": 5.0},
                "annual_discount_pct": {"type": "number", "default": 16.7},
                "annual_renewal_pct": {"type": "number", "default": 78.0},
                "gross_margin_pct": {"type": "number", "default": 75.0},
                "cac_usd": {"type": "number", "default": 350.0},
            },
        },
    },
    {
        "name": "sweep_annual_discounts",
        "description": "Sweep candidate annual discount rates factoring in conversion elasticity.",
        "inputSchema": {
            "type": "object",
            "required": ["monthly_price_usd"],
            "properties": {
                "monthly_price_usd": {"type": "number", "minimum": 0},
                "discount_pcts": {"type": "array", "items": {"type": "number"}},
                "monthly_churn_pct": {"type": "number", "default": 5.0},
                "annual_renewal_pct": {"type": "number", "default": 78.0},
            },
        },
    },
    {
        "name": "project_cohort_cashflow",
        "description": "Project monthly and cumulative cash collected for a mixed monthly/annual cohort.",
        "inputSchema": {
            "type": "object",
            "required": ["cohort_customers", "monthly_price_usd"],
            "properties": {
                "cohort_customers": {"type": "integer", "minimum": 1},
                "monthly_price_usd": {"type": "number", "minimum": 0},
                "annual_share_pct": {"type": "number", "default": 40.0},
                "annual_discount_pct": {"type": "number", "default": 16.7},
                "months": {"type": "integer", "default": 12},
            },
        },
    },
    {
        "name": "analyze_segment_discounts",
        "description": "Recommend optimal annual discount percentages across customer segments.",
        "inputSchema": {
            "type": "object",
            "required": ["segments"],
            "properties": {
                "segments": {"type": "array", "minItems": 1},
                "cost_of_capital_pct": {"type": "number", "default": 10.0},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the annual discount cashflow modeler."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "compare_monthly_vs_annual":
        return compare_monthly_vs_annual(**args)
    if name == "sweep_annual_discounts":
        return sweep_annual_discounts(**args)
    if name == "project_cohort_cashflow":
        return project_cohort_cashflow(**args)
    if name == "analyze_segment_discounts":
        return analyze_segment_discounts(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Monthly vs Annual Prepay Cashflow Modeler")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
