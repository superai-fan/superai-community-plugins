"""Prompt Optimization Savings & Payback Lab (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-llm-prompt-roi"


def _require_non_negative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return num


def _require_positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{field} must be a positive integer")
    return value


def _require_pct(value: Any, field: str, low: float = 0.0, high: float = 100.0) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < low or num > high:
        raise ValueError(f"{field} must be between {low} and {high}")
    return num


def _monthly_spend(
    requests: float,
    avg_in: float,
    avg_out: float,
    in_price: float,
    out_price: float,
    cache_hit_pct: float = 0.0,
    cache_discount_pct: float = 50.0,
) -> float:
    effective_in_mult = 1.0 - (cache_hit_pct / 100.0) * (cache_discount_pct / 100.0)
    in_cost = (requests * avg_in / 1_000_000.0) * in_price * effective_in_mult
    out_cost = (requests * avg_out / 1_000_000.0) * out_price
    return in_cost + out_cost


def calculate_prompt_roi(
    monthly_requests: float,
    avg_input_tokens: float,
    avg_output_tokens: float,
    input_price_per_1m: float,
    output_price_per_1m: float,
    input_reduction_pct: float = 30.0,
    output_reduction_pct: float = 0.0,
    cache_hit_pct: float = 0.0,
    cache_discount_pct: float = 50.0,
    quality_regression_pct: float = 2.0,
    engineering_hours: float = 16.0,
    hourly_rate_usd: float = 120.0,
    monthly_maintenance_usd: float = 0.0,
    horizon_months: int = 12,
    monthly_growth_pct: float = 0.0,
    annual_discount_rate_pct: float = 8.0,
) -> dict[str, Any]:
    """Compute net token savings, payback days, ROI, and NPV for prompt optimization."""
    reqs = _require_non_negative(monthly_requests, "monthly_requests")
    avg_in = _require_non_negative(avg_input_tokens, "avg_input_tokens")
    avg_out = _require_non_negative(avg_output_tokens, "avg_output_tokens")
    in_price = _require_non_negative(input_price_per_1m, "input_price_per_1m")
    out_price = _require_non_negative(output_price_per_1m, "output_price_per_1m")
    in_red = _require_pct(input_reduction_pct, "input_reduction_pct", 0.0, 99.0)
    out_red = _require_pct(output_reduction_pct, "output_reduction_pct", 0.0, 99.0)
    cache_hit = _require_pct(cache_hit_pct, "cache_hit_pct", 0.0, 100.0)
    cache_disc = _require_pct(cache_discount_pct, "cache_discount_pct", 0.0, 100.0)
    reg_pct = _require_pct(quality_regression_pct, "quality_regression_pct", 0.0, 50.0)
    eng_hours = _require_non_negative(engineering_hours, "engineering_hours")
    hourly = _require_non_negative(hourly_rate_usd, "hourly_rate_usd")
    maint = _require_non_negative(monthly_maintenance_usd, "monthly_maintenance_usd")
    horizon = _require_positive_int(horizon_months, "horizon_months")
    growth = _require_pct(monthly_growth_pct, "monthly_growth_pct", -50.0, 200.0)
    disc_rate = _require_pct(annual_discount_rate_pct, "annual_discount_rate_pct", 0.0, 50.0)

    baseline_m1 = _monthly_spend(reqs, avg_in, avg_out, in_price, out_price)
    opt_in = avg_in * (1.0 - in_red / 100.0)
    opt_out = avg_out * (1.0 - out_red / 100.0)
    optimized_m1_raw = _monthly_spend(
        reqs, opt_in, opt_out, in_price, out_price, cache_hit, cache_disc
    )
    regression_buffer_m1 = baseline_m1 * (reg_pct / 100.0)
    gross_savings_m1 = baseline_m1 - optimized_m1_raw
    net_savings_m1 = gross_savings_m1 - regression_buffer_m1 - maint
    effort_cost = eng_hours * hourly

    monthly_disc = (1.0 + disc_rate / 100.0) ** (1.0 / 12.0) - 1.0
    total_gross = 0.0
    total_net = -effort_cost
    npv = -effort_cost
    cumulative = -effort_cost
    payback_days: float | None = None

    for month in range(1, horizon + 1):
        scale = (1.0 + growth / 100.0) ** (month - 1)
        m_gross = gross_savings_m1 * scale
        m_reg = regression_buffer_m1 * scale
        m_net = m_gross - m_reg - maint
        total_gross += m_gross
        total_net += m_net
        npv += m_net / ((1.0 + monthly_disc) ** month)
        prev_cum = cumulative
        cumulative += m_net
        if payback_days is None and cumulative >= 0.0 and m_net > 0.0:
            frac = abs(prev_cum) / m_net
            payback_days = round(((month - 1) + frac) * 30.0, 1)

    if effort_cost == 0.0 and net_savings_m1 >= 0.0:
        payback_days = 0.0
    roi_pct = round((total_net / effort_cost) * 100.0, 2) if effort_cost > 0.0 else None

    if total_net <= 0.0:
        verdict = "do_not_prioritize"
    elif payback_days is not None and payback_days <= 30.0:
        verdict = "ship_immediately"
    elif payback_days is not None and payback_days <= 90.0:
        verdict = "strong_candidate"
    else:
        verdict = "evaluate_lower_effort"

    return {
        "plugin_id": PLUGIN_ID,
        "verdict": verdict,
        "engineering_cost_usd": round(effort_cost, 2),
        "month_1": {
            "baseline_spend_usd": round(baseline_m1, 2),
            "optimized_spend_usd": round(optimized_m1_raw, 2),
            "gross_savings_usd": round(gross_savings_m1, 2),
            "regression_buffer_usd": round(regression_buffer_m1, 2),
            "maintenance_usd": round(maint, 2),
            "net_savings_usd": round(net_savings_m1, 2),
            "effective_reduction_pct": round((gross_savings_m1 / baseline_m1) * 100.0, 2) if baseline_m1 > 0.0 else 0.0,
        },
        "horizon_months": horizon,
        "horizon_gross_savings_usd": round(total_gross, 2),
        "horizon_net_profit_usd": round(total_net, 2),
        "npv_usd": round(npv, 2),
        "roi_pct": roi_pct,
        "payback_days": payback_days,
    }


def project_monthly_cashflow(
    monthly_requests: float,
    avg_input_tokens: float,
    avg_output_tokens: float,
    input_price_per_1m: float,
    output_price_per_1m: float,
    input_reduction_pct: float = 30.0,
    output_reduction_pct: float = 0.0,
    quality_regression_pct: float = 2.0,
    engineering_hours: float = 16.0,
    hourly_rate_usd: float = 120.0,
    monthly_maintenance_usd: float = 0.0,
    horizon_months: int = 12,
    monthly_growth_pct: float = 5.0,
) -> dict[str, Any]:
    """Generate a month-by-month savings and cumulative payback schedule."""
    summary = calculate_prompt_roi(
        monthly_requests=monthly_requests,
        avg_input_tokens=avg_input_tokens,
        avg_output_tokens=avg_output_tokens,
        input_price_per_1m=input_price_per_1m,
        output_price_per_1m=output_price_per_1m,
        input_reduction_pct=input_reduction_pct,
        output_reduction_pct=output_reduction_pct,
        quality_regression_pct=quality_regression_pct,
        engineering_hours=engineering_hours,
        hourly_rate_usd=hourly_rate_usd,
        monthly_maintenance_usd=monthly_maintenance_usd,
        horizon_months=horizon_months,
        monthly_growth_pct=monthly_growth_pct,
    )
    m1 = summary["month_1"]
    cumulative = -summary["engineering_cost_usd"]
    schedule: list[dict[str, Any]] = []
    breakeven_month: int | None = None

    for month in range(1, horizon_months + 1):
        scale = (1.0 + monthly_growth_pct / 100.0) ** (month - 1)
        baseline = m1["baseline_spend_usd"] * scale
        optimized = m1["optimized_spend_usd"] * scale
        reg_buf = m1["regression_buffer_usd"] * scale
        net_m = (baseline - optimized) - reg_buf - monthly_maintenance_usd
        cumulative += net_m
        if breakeven_month is None and cumulative >= 0.0:
            breakeven_month = month
        schedule.append(
            {
                "month": month,
                "projected_requests": round(monthly_requests * scale),
                "baseline_spend_usd": round(baseline, 2),
                "optimized_spend_usd": round(optimized, 2),
                "net_savings_usd": round(net_m, 2),
                "cumulative_net_usd": round(cumulative, 2),
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "engineering_cost_usd": summary["engineering_cost_usd"],
        "breakeven_month": breakeven_month,
        "payback_days": summary["payback_days"],
        "schedule": schedule,
    }


def sensitivity_matrix(
    monthly_requests: float,
    avg_input_tokens: float,
    avg_output_tokens: float,
    input_price_per_1m: float,
    output_price_per_1m: float,
    engineering_hours: float = 16.0,
    hourly_rate_usd: float = 120.0,
    reduction_pcts: list[float] | None = None,
    growth_pcts: list[float] | None = None,
    quality_regression_pct: float = 2.0,
    horizon_months: int = 12,
) -> dict[str, Any]:
    """Sweep input token reduction vs monthly growth rate combinations."""
    if reduction_pcts is None:
        reds = [15.0, 30.0, 45.0]
    else:
        if not isinstance(reduction_pcts, list) or not reduction_pcts:
            raise ValueError("reduction_pcts must be a non-empty list")
        reds = [_require_pct(v, "reduction_pcts[]", 0.0, 99.0) for v in reduction_pcts]

    if growth_pcts is None:
        growths = [0.0, 5.0, 10.0]
    else:
        if not isinstance(growth_pcts, list) or not growth_pcts:
            raise ValueError("growth_pcts must be a non-empty list")
        growths = [_require_pct(v, "growth_pcts[]", -50.0, 200.0) for v in growth_pcts]

    cells: list[dict[str, Any]] = []
    for red in reds:
        for gr in growths:
            res = calculate_prompt_roi(
                monthly_requests=monthly_requests,
                avg_input_tokens=avg_input_tokens,
                avg_output_tokens=avg_output_tokens,
                input_price_per_1m=input_price_per_1m,
                output_price_per_1m=output_price_per_1m,
                input_reduction_pct=red,
                quality_regression_pct=quality_regression_pct,
                engineering_hours=engineering_hours,
                hourly_rate_usd=hourly_rate_usd,
                horizon_months=horizon_months,
                monthly_growth_pct=gr,
            )
            cells.append(
                {
                    "input_reduction_pct": red,
                    "monthly_growth_pct": gr,
                    "horizon_net_profit_usd": res["horizon_net_profit_usd"],
                    "roi_pct": res["roi_pct"],
                    "payback_days": res["payback_days"],
                    "verdict": res["verdict"],
                }
            )
    best = max(cells, key=lambda c: c["horizon_net_profit_usd"])
    worst = min(cells, key=lambda c: c["horizon_net_profit_usd"])
    return {
        "plugin_id": PLUGIN_ID,
        "scenario_count": len(cells),
        "best_case": best,
        "worst_case": worst,
        "matrix": cells,
    }


def rank_optimization_backlog(
    initiatives: list[dict[str, Any]],
    hourly_rate_usd: float = 120.0,
    horizon_months: int = 12,
) -> dict[str, Any]:
    """Rank multiple prompt optimization initiatives by ROI and payback speed."""
    if not isinstance(initiatives, list) or not initiatives:
        raise ValueError("initiatives must be a non-empty list")
    rate = _require_non_negative(hourly_rate_usd, "hourly_rate_usd")
    horizon = _require_positive_int(horizon_months, "horizon_months")

    ranked: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, item in enumerate(initiatives):
        if not isinstance(item, dict):
            raise ValueError(f"initiatives[{idx}] must be an object")
        name = str(item.get("name", "")).strip()
        if not name:
            raise ValueError(f"initiatives[{idx}].name is required")
        if name in seen:
            raise ValueError(f"Duplicate initiative name: {name}")
        seen.add(name)
        res = calculate_prompt_roi(
            monthly_requests=item.get("monthly_requests", 0.0),
            avg_input_tokens=item.get("avg_input_tokens", 0.0),
            avg_output_tokens=item.get("avg_output_tokens", 0.0),
            input_price_per_1m=item.get("input_price_per_1m", 0.0),
            output_price_per_1m=item.get("output_price_per_1m", 0.0),
            input_reduction_pct=item.get("input_reduction_pct", 30.0),
            output_reduction_pct=item.get("output_reduction_pct", 0.0),
            quality_regression_pct=item.get("quality_regression_pct", 2.0),
            engineering_hours=item.get("engineering_hours", 16.0),
            hourly_rate_usd=item.get("hourly_rate_usd", rate),
            monthly_maintenance_usd=item.get("monthly_maintenance_usd", 0.0),
            horizon_months=horizon,
            monthly_growth_pct=item.get("monthly_growth_pct", 0.0),
        )
        ranked.append(
            {
                "name": name,
                "engineering_cost_usd": res["engineering_cost_usd"],
                "month_1_net_savings_usd": res["month_1"]["net_savings_usd"],
                "horizon_net_profit_usd": res["horizon_net_profit_usd"],
                "roi_pct": res["roi_pct"],
                "payback_days": res["payback_days"],
                "verdict": res["verdict"],
            }
        )

    ranked.sort(
        key=lambda r: (
            r["payback_days"] if r["payback_days"] is not None else 999999.0,
            -r["horizon_net_profit_usd"],
            r["name"],
        )
    )
    for pos, row in enumerate(ranked, start=1):
        row["priority_rank"] = pos
    total_net = sum(r["horizon_net_profit_usd"] for r in ranked if r["horizon_net_profit_usd"] > 0.0)
    return {
        "plugin_id": PLUGIN_ID,
        "initiative_count": len(ranked),
        "positive_net_opportunity_usd": round(total_net, 2),
        "ranked": ranked,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calculate_prompt_roi",
        "description": "Compute net savings, payback days, ROI, and NPV for a prompt optimization project.",
        "inputSchema": {
            "type": "object",
            "required": [
                "monthly_requests",
                "avg_input_tokens",
                "avg_output_tokens",
                "input_price_per_1m",
                "output_price_per_1m",
            ],
            "properties": {
                "monthly_requests": {"type": "number", "minimum": 0},
                "avg_input_tokens": {"type": "number", "minimum": 0},
                "avg_output_tokens": {"type": "number", "minimum": 0},
                "input_price_per_1m": {"type": "number", "minimum": 0},
                "output_price_per_1m": {"type": "number", "minimum": 0},
                "input_reduction_pct": {"type": "number", "default": 30.0},
                "output_reduction_pct": {"type": "number", "default": 0.0},
                "cache_hit_pct": {"type": "number", "default": 0.0},
                "cache_discount_pct": {"type": "number", "default": 50.0},
                "quality_regression_pct": {"type": "number", "default": 2.0},
                "engineering_hours": {"type": "number", "default": 16.0},
                "hourly_rate_usd": {"type": "number", "default": 120.0},
                "monthly_maintenance_usd": {"type": "number", "default": 0.0},
                "horizon_months": {"type": "integer", "default": 12},
                "monthly_growth_pct": {"type": "number", "default": 0.0},
                "annual_discount_rate_pct": {"type": "number", "default": 8.0},
            },
        },
    },
    {
        "name": "project_monthly_cashflow",
        "description": "Generate month-by-month spend, net savings, and cumulative payback curve.",
        "inputSchema": {
            "type": "object",
            "required": [
                "monthly_requests",
                "avg_input_tokens",
                "avg_output_tokens",
                "input_price_per_1m",
                "output_price_per_1m",
            ],
            "properties": {
                "monthly_requests": {"type": "number", "minimum": 0},
                "avg_input_tokens": {"type": "number", "minimum": 0},
                "avg_output_tokens": {"type": "number", "minimum": 0},
                "input_price_per_1m": {"type": "number", "minimum": 0},
                "output_price_per_1m": {"type": "number", "minimum": 0},
                "input_reduction_pct": {"type": "number", "default": 30.0},
                "output_reduction_pct": {"type": "number", "default": 0.0},
                "quality_regression_pct": {"type": "number", "default": 2.0},
                "engineering_hours": {"type": "number", "default": 16.0},
                "hourly_rate_usd": {"type": "number", "default": 120.0},
                "monthly_maintenance_usd": {"type": "number", "default": 0.0},
                "horizon_months": {"type": "integer", "default": 12},
                "monthly_growth_pct": {"type": "number", "default": 5.0},
            },
        },
    },
    {
        "name": "sensitivity_matrix",
        "description": "Evaluate token reduction vs monthly growth rate sensitivity matrix.",
        "inputSchema": {
            "type": "object",
            "required": [
                "monthly_requests",
                "avg_input_tokens",
                "avg_output_tokens",
                "input_price_per_1m",
                "output_price_per_1m",
            ],
            "properties": {
                "monthly_requests": {"type": "number", "minimum": 0},
                "avg_input_tokens": {"type": "number", "minimum": 0},
                "avg_output_tokens": {"type": "number", "minimum": 0},
                "input_price_per_1m": {"type": "number", "minimum": 0},
                "output_price_per_1m": {"type": "number", "minimum": 0},
                "engineering_hours": {"type": "number", "default": 16.0},
                "hourly_rate_usd": {"type": "number", "default": 120.0},
                "reduction_pcts": {"type": "array", "items": {"type": "number"}},
                "growth_pcts": {"type": "array", "items": {"type": "number"}},
                "quality_regression_pct": {"type": "number", "default": 2.0},
                "horizon_months": {"type": "integer", "default": 12},
            },
        },
    },
    {
        "name": "rank_optimization_backlog",
        "description": "Rank prompt optimization initiatives by payback speed and net profit.",
        "inputSchema": {
            "type": "object",
            "required": ["initiatives"],
            "properties": {
                "initiatives": {"type": "array", "minItems": 1},
                "hourly_rate_usd": {"type": "number", "default": 120.0},
                "horizon_months": {"type": "integer", "default": 12},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the prompt ROI lab functions."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "calculate_prompt_roi":
        return calculate_prompt_roi(**args)
    if name == "project_monthly_cashflow":
        return project_monthly_cashflow(**args)
    if name == "sensitivity_matrix":
        return sensitivity_matrix(**args)
    if name == "rank_optimization_backlog":
        return rank_optimization_backlog(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Prompt Optimization Savings & Payback Lab")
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
