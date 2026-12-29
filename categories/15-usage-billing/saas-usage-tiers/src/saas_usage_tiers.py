"""Usage-Based vs Seat-Based Pricing Modeler (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from dataclasses import dataclass
from typing import Any

PLUGIN_ID = "superai-saas-usage-tiers"

MODEL_TYPES = ("seat", "usage", "hybrid")


@dataclass(frozen=True)
class CustomerUsage:
    """Validated seat and consumption profile for one customer."""

    customer_id: str
    seats: int
    usage_units: float


def _require_non_negative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return num


def _require_non_negative_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field} must be a non-negative integer")
    return value


def _parse_customers(raw: Any) -> list[CustomerUsage]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("customers must be a non-empty list")
    parsed: list[CustomerUsage] = []
    seen: set[str] = set()
    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ValueError(f"customers[{idx}] must be an object")
        cid = str(entry.get("customer_id", "")).strip()
        if not cid:
            raise ValueError(f"customers[{idx}].customer_id is required")
        if cid in seen:
            raise ValueError(f"Duplicate customer_id: {cid}")
        seen.add(cid)
        seats = _require_non_negative_int(entry.get("seats", 0), f"customers[{idx}].seats")
        units = _require_non_negative(entry.get("usage_units", 0.0), f"customers[{idx}].usage_units")
        parsed.append(CustomerUsage(customer_id=cid, seats=seats, usage_units=units))
    return parsed


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    rank = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    if lo == hi:
        return sorted_vals[lo]
    weight = rank - lo
    return sorted_vals[lo] * (1.0 - weight) + sorted_vals[hi] * weight


def _bill_for_model(
    cust: CustomerUsage,
    model_type: str,
    seat_price_usd: float,
    unit_price_usd: float,
    hybrid_base_usd: float,
    hybrid_included_units: float,
    hybrid_overage_unit_price_usd: float,
    hybrid_seat_addon_usd: float = 0.0,
) -> tuple[float, float]:
    """Return (total_bill, committed_fixed_portion)."""
    if model_type == "seat":
        fixed = cust.seats * seat_price_usd
        return fixed, fixed
    if model_type == "usage":
        return cust.usage_units * unit_price_usd, 0.0
    fixed = hybrid_base_usd + cust.seats * hybrid_seat_addon_usd
    overage_units = max(0.0, cust.usage_units - hybrid_included_units)
    return fixed + overage_units * hybrid_overage_unit_price_usd, fixed


def _summarize_model(
    records: list[CustomerUsage],
    model_type: str,
    unit_cogs_usd: float,
    seat_price_usd: float,
    unit_price_usd: float,
    hybrid_base_usd: float,
    hybrid_included_units: float,
    hybrid_overage_unit_price_usd: float,
    hybrid_seat_addon_usd: float,
) -> dict[str, Any]:
    bills: list[float] = []
    committed_sum = 0.0
    total_cogs = 0.0
    unprofitable = 0
    for cust in records:
        bill, committed = _bill_for_model(
            cust,
            model_type,
            seat_price_usd,
            unit_price_usd,
            hybrid_base_usd,
            hybrid_included_units,
            hybrid_overage_unit_price_usd,
            hybrid_seat_addon_usd,
        )
        cogs = cust.usage_units * unit_cogs_usd
        if bill < cogs:
            unprofitable += 1
        bills.append(bill)
        committed_sum += committed
        total_cogs += cogs

    total_rev = sum(bills)
    ordered = sorted(bills)
    mean_bill = total_rev / len(bills)
    stdev_bill = statistics.pstdev(bills) if len(bills) > 1 else 0.0
    cv = (stdev_bill / mean_bill) if mean_bill > 0.0 else 0.0
    margin_pct = round(((total_rev - total_cogs) / total_rev) * 100.0, 2) if total_rev > 0.0 else 0.0
    committed_ratio = round((committed_sum / total_rev) * 100.0, 2) if total_rev > 0.0 else 0.0

    return {
        "model_type": model_type,
        "total_mrr_usd": round(total_rev, 2),
        "total_cogs_usd": round(total_cogs, 2),
        "gross_profit_usd": round(total_rev - total_cogs, 2),
        "gross_margin_pct": margin_pct,
        "committed_revenue_pct": committed_ratio,
        "revenue_cv": round(cv, 3),
        "unprofitable_customers": unprofitable,
        "p25_bill_usd": round(_percentile(ordered, 25.0), 2),
        "p50_bill_usd": round(_percentile(ordered, 50.0), 2),
        "p90_bill_usd": round(_percentile(ordered, 90.0), 2),
        "avg_bill_usd": round(mean_bill, 2),
    }


def compare_pricing_models(
    customers: list[dict[str, Any]],
    seat_price_usd: float = 49.0,
    unit_price_usd: float = 0.08,
    hybrid_base_usd: float = 99.0,
    hybrid_included_units: float = 1000.0,
    hybrid_overage_unit_price_usd: float = 0.06,
    hybrid_seat_addon_usd: float = 0.0,
    unit_cogs_usd: float = 0.02,
) -> dict[str, Any]:
    """Compare pure seat, pure usage, and hybrid pricing on the same cohort."""
    records = _parse_customers(customers)
    s_price = _require_non_negative(seat_price_usd, "seat_price_usd")
    u_price = _require_non_negative(unit_price_usd, "unit_price_usd")
    h_base = _require_non_negative(hybrid_base_usd, "hybrid_base_usd")
    h_inc = _require_non_negative(hybrid_included_units, "hybrid_included_units")
    h_over = _require_non_negative(hybrid_overage_unit_price_usd, "hybrid_overage_unit_price_usd")
    h_seat = _require_non_negative(hybrid_seat_addon_usd, "hybrid_seat_addon_usd")
    u_cogs = _require_non_negative(unit_cogs_usd, "unit_cogs_usd")

    models = [
        _summarize_model(records, m, u_cogs, s_price, u_price, h_base, h_inc, h_over, h_seat)
        for m in MODEL_TYPES
    ]
    top_revenue = max(models, key=lambda m: m["total_mrr_usd"])["model_type"]
    safest_margin = max(models, key=lambda m: (m["gross_margin_pct"], -m["unprofitable_customers"]))["model_type"]
    most_predictable = max(models, key=lambda m: (m["committed_revenue_pct"], -m["revenue_cv"]))["model_type"]
    return {
        "plugin_id": PLUGIN_ID,
        "customer_count": len(records),
        "winners": {
            "highest_mrr": top_revenue,
            "highest_margin": safest_margin,
            "most_predictable": most_predictable,
        },
        "models": models,
    }


def analyze_customer_migration(
    customers: list[dict[str, Any]],
    from_model: str = "seat",
    to_model: str = "hybrid",
    seat_price_usd: float = 49.0,
    unit_price_usd: float = 0.08,
    hybrid_base_usd: float = 99.0,
    hybrid_included_units: float = 1000.0,
    hybrid_overage_unit_price_usd: float = 0.06,
    hybrid_seat_addon_usd: float = 0.0,
    shock_threshold_pct: float = 25.0,
) -> dict[str, Any]:
    """Measure per-customer bill deltas when migrating between pricing models."""
    if from_model not in MODEL_TYPES or to_model not in MODEL_TYPES:
        raise ValueError(f"from_model and to_model must be in {MODEL_TYPES}")
    records = _parse_customers(customers)
    shock_pct = _require_non_negative(shock_threshold_pct, "shock_threshold_pct")
    s_price = _require_non_negative(seat_price_usd, "seat_price_usd")
    u_price = _require_non_negative(unit_price_usd, "unit_price_usd")
    h_base = _require_non_negative(hybrid_base_usd, "hybrid_base_usd")
    h_inc = _require_non_negative(hybrid_included_units, "hybrid_included_units")
    h_over = _require_non_negative(hybrid_overage_unit_price_usd, "hybrid_overage_unit_price_usd")
    h_seat = _require_non_negative(hybrid_seat_addon_usd, "hybrid_seat_addon_usd")

    deltas: list[dict[str, Any]] = []
    increased = 0
    decreased = 0
    unchanged = 0
    shock_ids: list[str] = []
    old_total = 0.0
    new_total = 0.0

    for cust in records:
        old_b, _ = _bill_for_model(cust, from_model, s_price, u_price, h_base, h_inc, h_over, h_seat)
        new_b, _ = _bill_for_model(cust, to_model, s_price, u_price, h_base, h_inc, h_over, h_seat)
        diff = new_b - old_b
        pct_change = round((diff / old_b) * 100.0, 2) if old_b > 0.0 else (100.0 if new_b > 0.0 else 0.0)
        old_total += old_b
        new_total += new_b
        if diff > 0.01:
            increased += 1
        elif diff < -0.01:
            decreased += 1
        else:
            unchanged += 1
        is_shock = pct_change > shock_pct and diff > 0.0
        if is_shock:
            shock_ids.append(cust.customer_id)
        deltas.append(
            {
                "customer_id": cust.customer_id,
                "old_bill_usd": round(old_b, 2),
                "new_bill_usd": round(new_b, 2),
                "delta_usd": round(diff, 2),
                "delta_pct": pct_change,
                "shock_risk": is_shock,
            }
        )

    deltas.sort(key=lambda d: (-d["delta_usd"], d["customer_id"]))
    return {
        "plugin_id": PLUGIN_ID,
        "from_model": from_model,
        "to_model": to_model,
        "old_total_mrr_usd": round(old_total, 2),
        "new_total_mrr_usd": round(new_total, 2),
        "net_mrr_delta_usd": round(new_total - old_total, 2),
        "net_mrr_delta_pct": round(((new_total - old_total) / old_total) * 100.0, 2) if old_total > 0.0 else 0.0,
        "counts": {
            "increased": increased,
            "decreased": decreased,
            "unchanged": unchanged,
            "shock_accounts": len(shock_ids),
        },
        "shock_customer_ids": shock_ids,
        "customers": deltas,
    }


def optimize_hybrid_tier(
    customers: list[dict[str, Any]],
    candidate_plans: list[dict[str, Any]] | None = None,
    baseline_seat_price_usd: float = 49.0,
    unit_cogs_usd: float = 0.02,
    max_shock_share_pct: float = 25.0,
    shock_threshold_pct: float = 25.0,
) -> dict[str, Any]:
    """Select the highest-MRR hybrid plan whose migration shock stays within cap."""
    records = _parse_customers(customers)
    s_price = _require_non_negative(baseline_seat_price_usd, "baseline_seat_price_usd")
    u_cogs = _require_non_negative(unit_cogs_usd, "unit_cogs_usd")
    max_shock = _require_non_negative(max_shock_share_pct, "max_shock_share_pct")
    if max_shock > 100.0:
        raise ValueError("max_shock_share_pct must be <= 100")

    if candidate_plans is None:
        plans = [
            {"name": "starter-hybrid", "base_usd": 49.0, "included_units": 500.0, "overage_unit_price_usd": 0.06},
            {"name": "balanced-hybrid", "base_usd": 99.0, "included_units": 1200.0, "overage_unit_price_usd": 0.05},
            {"name": "pro-hybrid", "base_usd": 199.0, "included_units": 3000.0, "overage_unit_price_usd": 0.04},
        ]
    else:
        if not isinstance(candidate_plans, list) or not candidate_plans:
            raise ValueError("candidate_plans must be a non-empty list")
        plans = candidate_plans

    evaluated: list[dict[str, Any]] = []
    for idx, plan in enumerate(plans):
        if not isinstance(plan, dict):
            raise ValueError(f"candidate_plans[{idx}] must be an object")
        name = str(plan.get("name", f"plan-{idx}")).strip() or f"plan-{idx}"
        base = _require_non_negative(plan.get("base_usd", 0.0), f"candidate_plans[{idx}].base_usd")
        inc = _require_non_negative(plan.get("included_units", 0.0), f"candidate_plans[{idx}].included_units")
        over = _require_non_negative(
            plan.get("overage_unit_price_usd", 0.0), f"candidate_plans[{idx}].overage_unit_price_usd"
        )
        seat_add = _require_non_negative(plan.get("seat_addon_usd", 0.0), f"candidate_plans[{idx}].seat_addon_usd")
        summary = _summarize_model(records, "hybrid", u_cogs, s_price, 0.0, base, inc, over, seat_add)
        mig = analyze_customer_migration(
            customers,
            from_model="seat",
            to_model="hybrid",
            seat_price_usd=s_price,
            hybrid_base_usd=base,
            hybrid_included_units=inc,
            hybrid_overage_unit_price_usd=over,
            hybrid_seat_addon_usd=seat_add,
            shock_threshold_pct=shock_threshold_pct,
        )
        shock_share = round((mig["counts"]["shock_accounts"] / len(records)) * 100.0, 2)
        feasible = shock_share <= max_shock
        evaluated.append(
            {
                "name": name,
                "total_mrr_usd": summary["total_mrr_usd"],
                "gross_margin_pct": summary["gross_margin_pct"],
                "committed_revenue_pct": summary["committed_revenue_pct"],
                "unprofitable_customers": summary["unprofitable_customers"],
                "shock_share_pct": shock_share,
                "feasible": feasible,
            }
        )

    feasible_rows = [r for r in evaluated if r["feasible"]]
    feasible_rows.sort(key=lambda r: (-r["total_mrr_usd"], -r["gross_margin_pct"]))
    return {
        "plugin_id": PLUGIN_ID,
        "max_shock_share_pct": max_shock,
        "recommended": feasible_rows[0] if feasible_rows else None,
        "plans": evaluated,
    }


def usage_distribution_summary(customers: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize usage quantiles and units-per-seat skew to guide model selection."""
    records = _parse_customers(customers)
    units = sorted(c.usage_units for c in records)
    seats = sorted(float(c.seats) for c in records)
    per_seat = sorted(c.usage_units / c.seats for c in records if c.seats > 0)

    mean_u = sum(units) / len(units)
    stdev_u = statistics.pstdev(units) if len(units) > 1 else 0.0
    cv_u = (stdev_u / mean_u) if mean_u > 0.0 else 0.0
    skew_ratio = (
        round(_percentile(per_seat, 90.0) / _percentile(per_seat, 50.0), 2)
        if per_seat and _percentile(per_seat, 50.0) > 0.0
        else 1.0
    )

    if cv_u >= 1.0 or skew_ratio >= 3.0:
        suggested = "hybrid" if _percentile(units, 25.0) > 0.0 else "usage"
    elif cv_u <= 0.4:
        suggested = "seat"
    else:
        suggested = "hybrid"

    return {
        "plugin_id": PLUGIN_ID,
        "customer_count": len(records),
        "usage_quantiles": {
            "p25": round(_percentile(units, 25.0), 2),
            "p50": round(_percentile(units, 50.0), 2),
            "p75": round(_percentile(units, 75.0), 2),
            "p90": round(_percentile(units, 90.0), 2),
            "p99": round(_percentile(units, 99.0), 2),
            "mean": round(mean_u, 2),
            "cv": round(cv_u, 3),
        },
        "seat_quantiles": {
            "p25": round(_percentile(seats, 25.0), 2),
            "p50": round(_percentile(seats, 50.0), 2),
            "p90": round(_percentile(seats, 90.0), 2),
        },
        "units_per_seat_p90_to_p50_ratio": skew_ratio,
        "suggested_model": suggested,
    }


_CUSTOMERS_SCHEMA = {
    "type": "array",
    "minItems": 1,
    "items": {
        "type": "object",
        "required": ["customer_id"],
        "properties": {
            "customer_id": {"type": "string"},
            "seats": {"type": "integer", "minimum": 0},
            "usage_units": {"type": "number", "minimum": 0},
        },
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compare_pricing_models",
        "description": "Compare pure seat, pure usage, and hybrid pricing models on a customer cohort.",
        "inputSchema": {
            "type": "object",
            "required": ["customers"],
            "properties": {
                "customers": _CUSTOMERS_SCHEMA,
                "seat_price_usd": {"type": "number", "default": 49.0},
                "unit_price_usd": {"type": "number", "default": 0.08},
                "hybrid_base_usd": {"type": "number", "default": 99.0},
                "hybrid_included_units": {"type": "number", "default": 1000.0},
                "hybrid_overage_unit_price_usd": {"type": "number", "default": 0.06},
                "hybrid_seat_addon_usd": {"type": "number", "default": 0.0},
                "unit_cogs_usd": {"type": "number", "default": 0.02},
            },
        },
    },
    {
        "name": "analyze_customer_migration",
        "description": "Measure per-customer bill changes and shock accounts when switching models.",
        "inputSchema": {
            "type": "object",
            "required": ["customers"],
            "properties": {
                "customers": _CUSTOMERS_SCHEMA,
                "from_model": {"type": "string", "enum": list(MODEL_TYPES), "default": "seat"},
                "to_model": {"type": "string", "enum": list(MODEL_TYPES), "default": "hybrid"},
                "seat_price_usd": {"type": "number", "default": 49.0},
                "unit_price_usd": {"type": "number", "default": 0.08},
                "hybrid_base_usd": {"type": "number", "default": 99.0},
                "hybrid_included_units": {"type": "number", "default": 1000.0},
                "hybrid_overage_unit_price_usd": {"type": "number", "default": 0.06},
                "hybrid_seat_addon_usd": {"type": "number", "default": 0.0},
                "shock_threshold_pct": {"type": "number", "default": 25.0},
            },
        },
    },
    {
        "name": "optimize_hybrid_tier",
        "description": "Choose the highest-MRR hybrid plan keeping shock accounts within a cap.",
        "inputSchema": {
            "type": "object",
            "required": ["customers"],
            "properties": {
                "customers": _CUSTOMERS_SCHEMA,
                "candidate_plans": {"type": "array"},
                "baseline_seat_price_usd": {"type": "number", "default": 49.0},
                "unit_cogs_usd": {"type": "number", "default": 0.02},
                "max_shock_share_pct": {"type": "number", "default": 25.0},
                "shock_threshold_pct": {"type": "number", "default": 25.0},
            },
        },
    },
    {
        "name": "usage_distribution_summary",
        "description": "Summarize customer usage/seat quantiles and skew ratio to guide model choice.",
        "inputSchema": {
            "type": "object",
            "required": ["customers"],
            "properties": {"customers": _CUSTOMERS_SCHEMA},
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the SaaS pricing modeler functions."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "compare_pricing_models":
        return compare_pricing_models(**args)
    if name == "analyze_customer_migration":
        return analyze_customer_migration(**args)
    if name == "optimize_hybrid_tier":
        return optimize_hybrid_tier(**args)
    if name == "usage_distribution_summary":
        return usage_distribution_summary(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Usage-Based vs Seat-Based Pricing Modeler")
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
