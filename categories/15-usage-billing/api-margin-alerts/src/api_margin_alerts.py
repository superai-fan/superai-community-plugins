"""Per-Customer Gross Margin & Whale Monitor (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from typing import Any

PLUGIN_ID = "superai-api-margin-alerts"

VALID_SEVERITIES = ("critical", "warning", "watch", "healthy")


@dataclass(frozen=True)
class TenantRecord:
    """Validated billing and direct cost metrics for a single tenant."""

    tenant_id: str
    plan_tier: str
    revenue_usd: float
    ai_cogs_usd: float
    compute_cogs_usd: float
    support_cogs_usd: float
    api_calls: int


def _require_non_empty_list(value: Any, field_name: str) -> list[Any]:
    if not isinstance(value, list) or not value:
        raise ValueError(f"{field_name} must be a non-empty list")
    return value


def _require_non_negative(value: Any, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field_name} must be a number")
    number = float(value)
    if not math.isfinite(number) or number < 0.0:
        raise ValueError(f"{field_name} must be a finite non-negative number")
    return number


def _require_margin_pct(value: Any, field_name: str, low: float = -1000.0, high: float = 99.9) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field_name} must be a number")
    number = float(value)
    if not math.isfinite(number) or number < low or number > high:
        raise ValueError(f"{field_name} must be between {low} and {high}")
    return number


def _parse_tenants(raw_tenants: Any) -> list[TenantRecord]:
    items = _require_non_empty_list(raw_tenants, "tenants")
    parsed: list[TenantRecord] = []
    seen_ids: set[str] = set()
    for idx, entry in enumerate(items):
        if not isinstance(entry, dict):
            raise ValueError(f"tenants[{idx}] must be an object")
        tenant_id = str(entry.get("tenant_id", "")).strip()
        if not tenant_id:
            raise ValueError(f"tenants[{idx}].tenant_id is required")
        if tenant_id in seen_ids:
            raise ValueError(f"Duplicate tenant_id: {tenant_id}")
        seen_ids.add(tenant_id)
        plan_tier = str(entry.get("plan_tier", "standard")).strip() or "standard"
        revenue = _require_non_negative(entry.get("revenue_usd", 0.0), f"tenants[{idx}].revenue_usd")
        ai_cogs = _require_non_negative(entry.get("ai_cogs_usd", 0.0), f"tenants[{idx}].ai_cogs_usd")
        compute_cogs = _require_non_negative(
            entry.get("compute_cogs_usd", 0.0), f"tenants[{idx}].compute_cogs_usd"
        )
        support_cogs = _require_non_negative(
            entry.get("support_cogs_usd", 0.0), f"tenants[{idx}].support_cogs_usd"
        )
        raw_calls = entry.get("api_calls", 0)
        if isinstance(raw_calls, bool) or not isinstance(raw_calls, int) or raw_calls < 0:
            raise ValueError(f"tenants[{idx}].api_calls must be a non-negative integer")
        parsed.append(
            TenantRecord(
                tenant_id=tenant_id,
                plan_tier=plan_tier,
                revenue_usd=revenue,
                ai_cogs_usd=ai_cogs,
                compute_cogs_usd=compute_cogs,
                support_cogs_usd=support_cogs,
                api_calls=raw_calls,
            )
        )
    return parsed


def _classify_margin(margin_pct: float | None, target_pct: float, warn_pct: float) -> str:
    if margin_pct is None or margin_pct < 0.0:
        return "critical"
    if margin_pct < warn_pct:
        return "warning"
    if margin_pct < target_pct:
        return "watch"
    return "healthy"


def _compute_gini(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(v for v in values if v >= 0.0)
    total = sum(ordered)
    if total <= 0.0 or len(ordered) == 1:
        return 0.0
    n = len(ordered)
    weighted_sum = sum((idx + 1) * val for idx, val in enumerate(ordered))
    raw_gini = (2.0 * weighted_sum) / (n * total) - (n + 1.0) / n
    return round(max(0.0, min(1.0, raw_gini)), 4)


def _compute_share_top_k(values_by_tenant: list[tuple[str, float]], top_k: int) -> tuple[float, list[str]]:
    total = sum(val for _, val in values_by_tenant)
    ordered = sorted(values_by_tenant, key=lambda item: (-item[1], item[0]))
    selected = ordered[:top_k]
    if total <= 0.0:
        return 0.0, [tenant_id for tenant_id, _ in selected]
    share = sum(val for _, val in selected) / total * 100.0
    return round(share, 2), [tenant_id for tenant_id, _ in selected]


def evaluate_tenant_margins(
    tenants: list[dict[str, Any]],
    target_margin_pct: float = 65.0,
    warning_margin_pct: float = 40.0,
) -> dict[str, Any]:
    """Compute per-tenant gross profit, margin percentages, and severity flags."""
    records = _parse_tenants(tenants)
    target = _require_margin_pct(target_margin_pct, "target_margin_pct", 0.0, 99.0)
    warn = _require_margin_pct(warning_margin_pct, "warning_margin_pct", 0.0, 99.0)
    if warn > target:
        raise ValueError("warning_margin_pct must be <= target_margin_pct")

    rows: list[dict[str, Any]] = []
    severity_counts = {level: 0 for level in VALID_SEVERITIES}
    total_revenue = 0.0
    total_cogs = 0.0
    total_loss_usd = 0.0

    for rec in records:
        cogs = rec.ai_cogs_usd + rec.compute_cogs_usd + rec.support_cogs_usd
        profit = rec.revenue_usd - cogs
        total_revenue += rec.revenue_usd
        total_cogs += cogs
        if profit < 0.0:
            total_loss_usd += abs(profit)
        if rec.revenue_usd > 0.0:
            margin_pct: float | None = round((profit / rec.revenue_usd) * 100.0, 2)
            cogs_ratio: float | None = round((cogs / rec.revenue_usd) * 100.0, 2)
        else:
            margin_pct = None if cogs > 0.0 else 0.0
            cogs_ratio = None
        severity = _classify_margin(margin_pct, target, warn)
        severity_counts[severity] += 1
        cost_per_1k_calls = round((cogs / rec.api_calls) * 1000.0, 4) if rec.api_calls > 0 else 0.0
        rev_per_1k_calls = round((rec.revenue_usd / rec.api_calls) * 1000.0, 4) if rec.api_calls > 0 else 0.0
        ai_share = round((rec.ai_cogs_usd / cogs) * 100.0, 2) if cogs > 0.0 else 0.0
        rows.append(
            {
                "tenant_id": rec.tenant_id,
                "plan_tier": rec.plan_tier,
                "revenue_usd": round(rec.revenue_usd, 2),
                "total_cogs_usd": round(cogs, 2),
                "ai_cogs_usd": round(rec.ai_cogs_usd, 2),
                "compute_cogs_usd": round(rec.compute_cogs_usd, 2),
                "support_cogs_usd": round(rec.support_cogs_usd, 2),
                "gross_profit_usd": round(profit, 2),
                "gross_margin_pct": margin_pct,
                "cogs_to_revenue_pct": cogs_ratio,
                "ai_cogs_share_pct": ai_share,
                "api_calls": rec.api_calls,
                "cost_per_1k_calls_usd": cost_per_1k_calls,
                "revenue_per_1k_calls_usd": rev_per_1k_calls,
                "severity": severity,
            }
        )

    rows.sort(
        key=lambda item: (
            item["gross_margin_pct"] if item["gross_margin_pct"] is not None else -9999.0,
            item["gross_profit_usd"],
            item["tenant_id"],
        )
    )
    blended_profit = total_revenue - total_cogs
    blended_margin = round((blended_profit / total_revenue) * 100.0, 2) if total_revenue > 0.0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "thresholds": {
            "target_margin_pct": target,
            "warning_margin_pct": warn,
        },
        "portfolio": {
            "tenant_count": len(records),
            "total_revenue_usd": round(total_revenue, 2),
            "total_cogs_usd": round(total_cogs, 2),
            "blended_gross_profit_usd": round(blended_profit, 2),
            "blended_gross_margin_pct": blended_margin,
            "negative_margin_loss_usd": round(total_loss_usd, 2),
            "severity_counts": severity_counts,
        },
        "tenants": rows,
    }


def detect_whale_concentration(
    tenants: list[dict[str, Any]],
    top_percent: float = 10.0,
    high_risk_share_pct: float = 50.0,
) -> dict[str, Any]:
    """Measure Pareto top-N% consumption, COGS, and revenue concentration."""
    records = _parse_tenants(tenants)
    if isinstance(top_percent, bool) or not isinstance(top_percent, (int, float)):
        raise ValueError("top_percent must be a number")
    pct = float(top_percent)
    if not math.isfinite(pct) or pct <= 0.0 or pct > 100.0:
        raise ValueError("top_percent must be in (0, 100]")
    risk_threshold = _require_non_negative(high_risk_share_pct, "high_risk_share_pct")
    if risk_threshold > 100.0:
        raise ValueError("high_risk_share_pct must be <= 100")

    top_k = max(1, math.ceil(len(records) * (pct / 100.0)))
    cogs_pairs = [(r.tenant_id, r.ai_cogs_usd + r.compute_cogs_usd + r.support_cogs_usd) for r in records]
    rev_pairs = [(r.tenant_id, r.revenue_usd) for r in records]
    call_pairs = [(r.tenant_id, float(r.api_calls)) for r in records]

    cogs_top_share, cogs_whales = _compute_share_top_k(cogs_pairs, top_k)
    rev_top_share, rev_whales = _compute_share_top_k(rev_pairs, top_k)
    call_top_share, call_whales = _compute_share_top_k(call_pairs, top_k)

    cogs_gini = _compute_gini([val for _, val in cogs_pairs])
    rev_gini = _compute_gini([val for _, val in rev_pairs])

    whale_set = set(cogs_whales)
    cogs_map = dict(cogs_pairs)
    rev_map = dict(rev_pairs)
    whale_profiles: list[dict[str, Any]] = []
    for tid in cogs_whales:
        c_val = cogs_map[tid]
        r_val = rev_map[tid]
        margin = round(((r_val - c_val) / r_val) * 100.0, 2) if r_val > 0.0 else None
        subsidy_risk = bool((c_val > 0.0 and margin is None) or (margin is not None and margin < 20.0))
        whale_profiles.append(
            {
                "tenant_id": tid,
                "cogs_usd": round(c_val, 2),
                "revenue_usd": round(r_val, 2),
                "gross_margin_pct": margin,
                "subsidy_risk": subsidy_risk,
                "also_top_revenue": tid in set(rev_whales),
            }
        )

    risk_flags: list[str] = []
    if cogs_top_share >= risk_threshold:
        risk_flags.append("high_cogs_concentration")
    if rev_top_share >= risk_threshold:
        risk_flags.append("high_revenue_concentration")
    if any(p["subsidy_risk"] for p in whale_profiles):
        risk_flags.append("low_margin_whale_present")
    if cogs_top_share - rev_top_share >= 15.0:
        risk_flags.append("cost_skewed_whales")

    if len(risk_flags) >= 2:
        concentration_risk = "high"
    elif risk_flags:
        concentration_risk = "moderate"
    else:
        concentration_risk = "low"

    return {
        "plugin_id": PLUGIN_ID,
        "tenant_count": len(records),
        "top_percent": pct,
        "top_k_count": top_k,
        "cogs_top_share_pct": cogs_top_share,
        "revenue_top_share_pct": rev_top_share,
        "calls_top_share_pct": call_top_share,
        "cogs_gini": cogs_gini,
        "revenue_gini": rev_gini,
        "concentration_risk": concentration_risk,
        "risk_flags": risk_flags,
        "top_cogs_tenants": cogs_whales,
        "top_revenue_tenants": rev_whales,
        "top_call_tenants": call_whales,
        "whale_profiles": whale_profiles,
        "non_whale_count": len([r for r in records if r.tenant_id not in whale_set]),
    }


def recommend_pricing_fixes(
    tenants: list[dict[str, Any]],
    target_margin_pct: float = 65.0,
    min_actionable_gap_usd: float = 5.0,
) -> dict[str, Any]:
    """Generate pricing uplift, overage rate, and COGS-cut recommendations."""
    records = _parse_tenants(tenants)
    target = _require_margin_pct(target_margin_pct, "target_margin_pct", 1.0, 95.0)
    min_gap = _require_non_negative(min_actionable_gap_usd, "min_actionable_gap_usd")
    cogs_fraction = 1.0 - (target / 100.0)

    recommendations: list[dict[str, Any]] = []
    total_uplift_usd = 0.0
    for rec in records:
        cogs = rec.ai_cogs_usd + rec.compute_cogs_usd + rec.support_cogs_usd
        required_revenue = cogs / cogs_fraction if cogs > 0.0 else 0.0
        revenue_gap = required_revenue - rec.revenue_usd
        if revenue_gap < min_gap:
            continue
        total_uplift_usd += revenue_gap
        max_allowed_cogs = rec.revenue_usd * cogs_fraction
        required_cogs_cut = max(0.0, cogs - max_allowed_cogs)
        uplift_pct = round((revenue_gap / rec.revenue_usd) * 100.0, 2) if rec.revenue_usd > 0.0 else None
        overage_per_1k = (
            round((revenue_gap / rec.api_calls) * 1000.0, 4) if rec.api_calls > 0 else 0.0
        )
        current_margin = (
            round(((rec.revenue_usd - cogs) / rec.revenue_usd) * 100.0, 2)
            if rec.revenue_usd > 0.0
            else None
        )
        if current_margin is None or current_margin < 0.0:
            action = "reprice_immediately_and_add_cap"
        elif rec.ai_cogs_usd >= cogs * 0.65:
            action = "model_tier_downgrade_plus_overage"
        elif uplift_pct is not None and uplift_pct <= 25.0:
            action = "modest_tier_uplift"
        else:
            action = "enterprise_custom_quote"
        recommendations.append(
            {
                "tenant_id": rec.tenant_id,
                "plan_tier": rec.plan_tier,
                "current_revenue_usd": round(rec.revenue_usd, 2),
                "current_cogs_usd": round(cogs, 2),
                "current_margin_pct": current_margin,
                "required_revenue_usd": round(required_revenue, 2),
                "monthly_uplift_needed_usd": round(revenue_gap, 2),
                "uplift_pct": uplift_pct,
                "overage_fee_per_1k_calls_usd": overage_per_1k,
                "equivalent_cogs_cut_usd": round(required_cogs_cut, 2),
                "recommended_action": action,
            }
        )

    recommendations.sort(key=lambda item: (-item["monthly_uplift_needed_usd"], item["tenant_id"]))
    return {
        "plugin_id": PLUGIN_ID,
        "target_margin_pct": target,
        "flagged_count": len(recommendations),
        "total_monthly_uplift_needed_usd": round(total_uplift_usd, 2),
        "recommendations": recommendations,
    }


def simulate_portfolio_repricing(
    tenants: list[dict[str, Any]],
    price_uplift_pct: float = 10.0,
    cogs_reduction_pct: float = 0.0,
    churn_rate_pct: float = 5.0,
    only_below_margin_pct: float | None = None,
) -> dict[str, Any]:
    """Simulate portfolio gross profit before and after repricing and COGS cuts."""
    records = _parse_tenants(tenants)
    if isinstance(price_uplift_pct, bool) or not isinstance(price_uplift_pct, (int, float)):
        raise ValueError("price_uplift_pct must be a number")
    uplift = float(price_uplift_pct)
    if not math.isfinite(uplift) or uplift < -50.0 or uplift > 500.0:
        raise ValueError("price_uplift_pct must be between -50 and 500")
    cogs_cut = _require_non_negative(cogs_reduction_pct, "cogs_reduction_pct")
    if cogs_cut > 95.0:
        raise ValueError("cogs_reduction_pct must be <= 95")
    churn = _require_non_negative(churn_rate_pct, "churn_rate_pct")
    if churn > 100.0:
        raise ValueError("churn_rate_pct must be <= 100")
    filter_margin = (
        _require_margin_pct(only_below_margin_pct, "only_below_margin_pct", -500.0, 99.0)
        if only_below_margin_pct is not None
        else None
    )

    base_rev = 0.0
    base_cogs = 0.0
    proj_rev = 0.0
    proj_cogs = 0.0
    affected = 0
    retention = 1.0 - (churn / 100.0)
    cogs_mult = 1.0 - (cogs_cut / 100.0)

    for rec in records:
        cogs = rec.ai_cogs_usd + rec.compute_cogs_usd + rec.support_cogs_usd
        base_rev += rec.revenue_usd
        base_cogs += cogs
        margin_pct = ((rec.revenue_usd - cogs) / rec.revenue_usd) * 100.0 if rec.revenue_usd > 0.0 else -999.0
        applies = filter_margin is None or margin_pct < filter_margin
        if applies:
            affected += 1
            proj_rev += rec.revenue_usd * (1.0 + uplift / 100.0) * retention
            proj_cogs += cogs * cogs_mult * retention
        else:
            proj_rev += rec.revenue_usd
            proj_cogs += cogs * cogs_mult

    base_profit = base_rev - base_cogs
    proj_profit = proj_rev - proj_cogs
    base_margin = round((base_profit / base_rev) * 100.0, 2) if base_rev > 0.0 else 0.0
    proj_margin = round((proj_profit / proj_rev) * 100.0, 2) if proj_rev > 0.0 else 0.0
    return {
        "plugin_id": PLUGIN_ID,
        "assumptions": {
            "price_uplift_pct": uplift,
            "cogs_reduction_pct": cogs_cut,
            "churn_rate_pct": churn,
            "only_below_margin_pct": filter_margin,
        },
        "affected_tenants": affected,
        "baseline": {
            "revenue_usd": round(base_rev, 2),
            "cogs_usd": round(base_cogs, 2),
            "gross_profit_usd": round(base_profit, 2),
            "gross_margin_pct": base_margin,
        },
        "projected": {
            "revenue_usd": round(proj_rev, 2),
            "cogs_usd": round(proj_cogs, 2),
            "gross_profit_usd": round(proj_profit, 2),
            "gross_margin_pct": proj_margin,
        },
        "delta": {
            "revenue_usd": round(proj_rev - base_rev, 2),
            "gross_profit_usd": round(proj_profit - base_profit, 2),
            "gross_margin_pp": round(proj_margin - base_margin, 2),
        },
    }


_TENANTS_SCHEMA = {
    "type": "array",
    "minItems": 1,
    "items": {
        "type": "object",
        "required": ["tenant_id", "revenue_usd"],
        "properties": {
            "tenant_id": {"type": "string"},
            "plan_tier": {"type": "string"},
            "revenue_usd": {"type": "number", "minimum": 0},
            "ai_cogs_usd": {"type": "number", "minimum": 0},
            "compute_cogs_usd": {"type": "number", "minimum": 0},
            "support_cogs_usd": {"type": "number", "minimum": 0},
            "api_calls": {"type": "integer", "minimum": 0},
        },
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_tenant_margins",
        "description": "Compute per-tenant gross margin, COGS ratios, and alert severities.",
        "inputSchema": {
            "type": "object",
            "required": ["tenants"],
            "properties": {
                "tenants": _TENANTS_SCHEMA,
                "target_margin_pct": {"type": "number", "default": 65.0},
                "warning_margin_pct": {"type": "number", "default": 40.0},
            },
        },
    },
    {
        "name": "detect_whale_concentration",
        "description": "Measure Pareto top-N% consumption, COGS, and revenue concentration.",
        "inputSchema": {
            "type": "object",
            "required": ["tenants"],
            "properties": {
                "tenants": _TENANTS_SCHEMA,
                "top_percent": {"type": "number", "default": 10.0},
                "high_risk_share_pct": {"type": "number", "default": 50.0},
            },
        },
    },
    {
        "name": "recommend_pricing_fixes",
        "description": "Calculate repricing uplifts, overage fees, and COGS reductions for low-margin tenants.",
        "inputSchema": {
            "type": "object",
            "required": ["tenants"],
            "properties": {
                "tenants": _TENANTS_SCHEMA,
                "target_margin_pct": {"type": "number", "default": 65.0},
                "min_actionable_gap_usd": {"type": "number", "default": 5.0},
            },
        },
    },
    {
        "name": "simulate_portfolio_repricing",
        "description": "Simulate portfolio gross profit before and after price uplift, COGS cut, and churn.",
        "inputSchema": {
            "type": "object",
            "required": ["tenants"],
            "properties": {
                "tenants": _TENANTS_SCHEMA,
                "price_uplift_pct": {"type": "number", "default": 10.0},
                "cogs_reduction_pct": {"type": "number", "default": 0.0},
                "churn_rate_pct": {"type": "number", "default": 5.0},
                "only_below_margin_pct": {"type": "number"},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding margin analysis function."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "evaluate_tenant_margins":
        return evaluate_tenant_margins(**args)
    if name == "detect_whale_concentration":
        return detect_whale_concentration(**args)
    if name == "recommend_pricing_fixes":
        return recommend_pricing_fixes(**args)
    if name == "simulate_portfolio_repricing":
        return simulate_portfolio_repricing(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Per-Customer Gross Margin & Whale Monitor")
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
