"""Reserved vs On-Demand Cloud Commit Advisor (superai-cloud-commit-opt).

Pure Python 3.12 stdlib MCP plugin optimizing 1-year and 3-year cloud
commitment coverage from hourly utilization curves, balancing reserved
discounts against idle waste and upfront payback.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-cloud-commit-opt"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "optimize_commitment_coverage",
        "description": (
            "Find the cost-minimizing reserved commitment level for an hourly "
            "usage series, reporting utilization, idle waste, and savings vs on-demand."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "hourly_units": {"type": "array", "items": {"type": "number"}},
                "on_demand_hourly_usd": {"type": "number", "exclusiveMinimum": 0},
                "discount_pct": {"type": "number", "minimum": 0, "maximum": 90, "default": 38.0},
                "step_units": {"type": "number", "exclusiveMinimum": 0, "default": 1.0},
                "max_waste_pct": {"type": "number", "minimum": 0, "maximum": 100, "default": 100.0},
            },
            "required": ["hourly_units", "on_demand_hourly_usd"],
        },
    },
    {
        "name": "compare_term_options",
        "description": (
            "Compare optimal coverage under on-demand, 1-year, and 3-year "
            "commitment discount terms against the same hourly usage series."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "hourly_units": {"type": "array", "items": {"type": "number"}},
                "on_demand_hourly_usd": {"type": "number", "exclusiveMinimum": 0},
                "one_year_discount_pct": {"type": "number", "minimum": 0, "maximum": 90, "default": 35.0},
                "three_year_discount_pct": {"type": "number", "minimum": 0, "maximum": 90, "default": 55.0},
                "step_units": {"type": "number", "exclusiveMinimum": 0, "default": 1.0},
            },
            "required": ["hourly_units", "on_demand_hourly_usd"],
        },
    },
    {
        "name": "calculate_commit_breakeven",
        "description": (
            "Compute minimum utilization required for a reserved commitment to "
            "beat on-demand pricing plus optional upfront payback months."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "on_demand_hourly_usd": {"type": "number", "exclusiveMinimum": 0},
                "reserved_hourly_usd": {"type": "number", "minimum": 0},
                "upfront_usd": {"type": "number", "minimum": 0, "default": 0.0},
                "term_months": {"type": "integer", "minimum": 1, "default": 12},
            },
            "required": ["on_demand_hourly_usd", "reserved_hourly_usd"],
        },
    },
    {
        "name": "analyze_utilization_profile",
        "description": (
            "Summarize an hourly utilization trace with baseload ratio, peak-to-average "
            "ratio, percentiles, and commitment readiness grade."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "hourly_units": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["hourly_units"],
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None, maximum: float | None = None, strict_pos: bool = False) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    if strict_pos and out <= 0.0:
        raise ValueError(f"Field '{name}' must be > 0.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    if maximum is not None and out > maximum:
        raise ValueError(f"Field '{name}' must be <= {maximum}.")
    return out


def _percentile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = (len(sorted_vals) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def optimize_commitment_coverage(
    hourly_units: list[float],
    on_demand_hourly_usd: float,
    discount_pct: float = 38.0,
    step_units: float = 1.0,
    max_waste_pct: float = 100.0,
) -> dict[str, Any]:
    """Sweep candidate commitment levels to minimize total spend."""
    if not isinstance(hourly_units, list) or not hourly_units:
        raise ValueError("'hourly_units' must be a non-empty list.")
    od_rate = _num(on_demand_hourly_usd, "on_demand_hourly_usd", strict_pos=True)
    disc = _num(discount_pct, "discount_pct", minimum=0.0, maximum=90.0) / 100.0
    step = _num(step_units, "step_units", strict_pos=True)
    max_waste = _num(max_waste_pct, "max_waste_pct", minimum=0.0, maximum=100.0)

    series = [_num(v, f"hourly_units[{i}]", minimum=0.0) for i, v in enumerate(hourly_units)]
    hours = len(series)
    reserved_rate = od_rate * (1.0 - disc)
    total_demand_unit_hours = sum(series)
    on_demand_total = total_demand_unit_hours * od_rate
    peak = max(series)

    best: dict[str, Any] | None = None
    candidates_checked = 0
    level = 0.0
    limit = peak + step * 0.5

    while level <= limit and candidates_checked <= 1000:
        candidates_checked += 1
        committed_unit_hours = level * hours
        covered_unit_hours = sum(min(u, level) for u in series)
        spillover_unit_hours = total_demand_unit_hours - covered_unit_hours
        idle_unit_hours = max(0.0, committed_unit_hours - covered_unit_hours)
        waste_pct = (idle_unit_hours / committed_unit_hours * 100.0) if committed_unit_hours > 0 else 0.0
        util_pct = (covered_unit_hours / committed_unit_hours * 100.0) if committed_unit_hours > 0 else 100.0
        total_cost = committed_unit_hours * reserved_rate + spillover_unit_hours * od_rate
        coverage_pct = (covered_unit_hours / total_demand_unit_hours * 100.0) if total_demand_unit_hours > 0 else 0.0

        if waste_pct <= max_waste + 1e-9:
            candidate = {
                "commit_units": round(level, 3),
                "total_cost_usd": round(total_cost, 4),
                "coverage_pct": round(coverage_pct, 2),
                "commitment_utilization_pct": round(util_pct, 2),
                "idle_waste_pct": round(waste_pct, 2),
                "savings_vs_on_demand_usd": round(on_demand_total - total_cost, 4),
                "savings_pct": round(((on_demand_total - total_cost) / on_demand_total * 100.0), 2) if on_demand_total > 0 else 0.0,
            }
            if best is None or candidate["total_cost_usd"] < best["total_cost_usd"]:
                best = candidate
        level += step

    if best is None:
        best = {
            "commit_units": 0.0,
            "total_cost_usd": round(on_demand_total, 4),
            "coverage_pct": 0.0,
            "commitment_utilization_pct": 100.0,
            "idle_waste_pct": 0.0,
            "savings_vs_on_demand_usd": 0.0,
            "savings_pct": 0.0,
        }

    return {
        "plugin_id": PLUGIN_ID,
        "hours_analyzed": hours,
        "discount_pct": round(disc * 100.0, 2),
        "on_demand_baseline_usd": round(on_demand_total, 4),
        "optimal": best,
    }


def compare_term_options(
    hourly_units: list[float],
    on_demand_hourly_usd: float,
    one_year_discount_pct: float = 35.0,
    three_year_discount_pct: float = 55.0,
    step_units: float = 1.0,
) -> dict[str, Any]:
    """Compare on-demand, 1-year, and 3-year optimal commitment costs."""
    one_yr = optimize_commitment_coverage(hourly_units, on_demand_hourly_usd, one_year_discount_pct, step_units)
    three_yr = optimize_commitment_coverage(hourly_units, on_demand_hourly_usd, three_year_discount_pct, step_units)
    scale_to_month = 730.0 / max(1, len(hourly_units))
    baseline_m = one_yr["on_demand_baseline_usd"] * scale_to_month

    options = [
        {
            "term": "on_demand",
            "commit_units": 0.0,
            "projected_monthly_usd": round(baseline_m, 2),
            "savings_pct": 0.0,
            "idle_waste_pct": 0.0,
        },
        {
            "term": "1_year_commit",
            "commit_units": one_yr["optimal"]["commit_units"],
            "projected_monthly_usd": round(one_yr["optimal"]["total_cost_usd"] * scale_to_month, 2),
            "savings_pct": one_yr["optimal"]["savings_pct"],
            "idle_waste_pct": one_yr["optimal"]["idle_waste_pct"],
        },
        {
            "term": "3_year_commit",
            "commit_units": three_yr["optimal"]["commit_units"],
            "projected_monthly_usd": round(three_yr["optimal"]["total_cost_usd"] * scale_to_month, 2),
            "savings_pct": three_yr["optimal"]["savings_pct"],
            "idle_waste_pct": three_yr["optimal"]["idle_waste_pct"],
        },
    ]
    return {
        "plugin_id": PLUGIN_ID,
        "hours_sampled": len(hourly_units),
        "options": options,
    }


def calculate_commit_breakeven(
    on_demand_hourly_usd: float,
    reserved_hourly_usd: float,
    upfront_usd: float = 0.0,
    term_months: int = 12,
) -> dict[str, Any]:
    """Compute break-even utilization and upfront payback period."""
    od_rate = _num(on_demand_hourly_usd, "on_demand_hourly_usd", strict_pos=True)
    res_rate = _num(reserved_hourly_usd, "reserved_hourly_usd", minimum=0.0)
    upfront = _num(upfront_usd, "upfront_usd", minimum=0.0)
    months = int(_num(term_months, "term_months", minimum=1))

    total_hours = months * 730.0
    amortized_hourly = res_rate + (upfront / total_hours)
    breakeven_util = amortized_hourly / od_rate
    hourly_savings_full = od_rate - res_rate
    payback_hours = (upfront / hourly_savings_full) if (upfront > 0 and hourly_savings_full > 0) else (0.0 if upfront == 0 else None)
    payback_months = (payback_hours / 730.0) if payback_hours is not None else None

    return {
        "plugin_id": PLUGIN_ID,
        "term_months": months,
        "effective_reserved_hourly_usd": round(amortized_hourly, 4),
        "breakeven_utilization_pct": round(breakeven_util * 100.0, 2),
        "viable": breakeven_util < 1.0,
        "effective_discount_pct": round((1.0 - breakeven_util) * 100.0, 2),
        "upfront_payback_months": round(payback_months, 2) if payback_months is not None else None,
    }


def analyze_utilization_profile(hourly_units: list[float]) -> dict[str, Any]:
    """Summarize hourly utilization distribution and commitment readiness."""
    if not isinstance(hourly_units, list) or not hourly_units:
        raise ValueError("'hourly_units' must be a non-empty list.")
    ordered = sorted(_num(v, f"hourly_units[{i}]", minimum=0.0) for i, v in enumerate(hourly_units))
    avg = statistics.fmean(ordered)
    min_v = ordered[0]
    p10 = _percentile(ordered, 0.10)
    p50 = _percentile(ordered, 0.50)
    p90 = _percentile(ordered, 0.90)
    max_v = ordered[-1]

    baseload_ratio = (p10 / avg) if avg > 0 else 0.0
    peak_to_avg = (max_v / avg) if avg > 0 else 0.0
    if baseload_ratio >= 0.65:
        readiness = "high_commit_ready"
    elif baseload_ratio >= 0.35:
        readiness = "hybrid_commit_recommended"
    else:
        readiness = "bursty_prefer_on_demand"

    return {
        "plugin_id": PLUGIN_ID,
        "hours": len(ordered),
        "min_units": round(min_v, 2),
        "p10_units": round(p10, 2),
        "median_units": round(p50, 2),
        "avg_units": round(avg, 2),
        "p90_units": round(p90, 2),
        "max_units": round(max_v, 2),
        "baseload_ratio": round(baseload_ratio, 3),
        "peak_to_average_ratio": round(peak_to_avg, 2),
        "commit_readiness": readiness,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "optimize_commitment_coverage":
        return optimize_commitment_coverage(
            hourly_units=args.get("hourly_units", []),
            on_demand_hourly_usd=args.get("on_demand_hourly_usd", 0),
            discount_pct=float(args.get("discount_pct", 38.0)),
            step_units=float(args.get("step_units", 1.0)),
            max_waste_pct=float(args.get("max_waste_pct", 100.0)),
        )
    if name == "compare_term_options":
        return compare_term_options(
            hourly_units=args.get("hourly_units", []),
            on_demand_hourly_usd=args.get("on_demand_hourly_usd", 0),
            one_year_discount_pct=float(args.get("one_year_discount_pct", 35.0)),
            three_year_discount_pct=float(args.get("three_year_discount_pct", 55.0)),
            step_units=float(args.get("step_units", 1.0)),
        )
    if name == "calculate_commit_breakeven":
        return calculate_commit_breakeven(
            on_demand_hourly_usd=args.get("on_demand_hourly_usd", 0),
            reserved_hourly_usd=args.get("reserved_hourly_usd", 0),
            upfront_usd=float(args.get("upfront_usd", 0.0)),
            term_months=int(args.get("term_months", 12)),
        )
    if name == "analyze_utilization_profile":
        return analyze_utilization_profile(hourly_units=args.get("hourly_units", []))
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Reserved vs On-Demand Cloud Commit Advisor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
