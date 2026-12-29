"""Hot/Warm/Cold Data Lifecycle Cost Simulator (superai-storage-tier-sim).

Pure Python 3.12 stdlib MCP plugin simulating object age transitions across
hot, warm, and cold tiers with retrieval fees, minimum durations, and
early-deletion penalties.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-storage-tier-sim"

DEFAULT_TIER_RATES: dict[str, dict[str, float]] = {
    "hot": {"gb_month": 0.023, "retrieval_per_gb": 0.0, "transition_per_1k": 0.0, "min_days": 0.0},
    "warm": {"gb_month": 0.0125, "retrieval_per_gb": 0.01, "transition_per_1k": 0.01, "min_days": 30.0},
    "cold": {"gb_month": 0.004, "retrieval_per_gb": 0.02, "transition_per_1k": 0.03, "min_days": 90.0},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_object_lifecycle",
        "description": (
            "Simulate lifetime storage, transition, retrieval, and early-deletion "
            "costs for an object cohort transitioning hot -> warm -> cold."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "cohort_gb": {"type": "number", "exclusiveMinimum": 0},
                "retention_days": {"type": "integer", "minimum": 1},
                "hot_to_warm_day": {"type": "integer", "minimum": 0, "default": 30},
                "warm_to_cold_day": {"type": "integer", "minimum": 0, "default": 90},
                "avg_object_mb": {"type": "number", "exclusiveMinimum": 0, "default": 4.0},
                "warm_reads_per_month_ratio": {"type": "number", "minimum": 0, "default": 0.1},
                "cold_reads_per_month_ratio": {"type": "number", "minimum": 0, "default": 0.02},
            },
            "required": ["cohort_gb", "retention_days"],
        },
    },
    {
        "name": "find_optimal_transition_days",
        "description": (
            "Grid-search hot->warm and warm->cold transition days to minimize "
            "total lifecycle cost vs keeping all data in hot storage."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "cohort_gb": {"type": "number", "exclusiveMinimum": 0},
                "retention_days": {"type": "integer", "minimum": 1},
                "avg_object_mb": {"type": "number", "exclusiveMinimum": 0, "default": 4.0},
                "warm_reads_per_month_ratio": {"type": "number", "minimum": 0, "default": 0.1},
                "cold_reads_per_month_ratio": {"type": "number", "minimum": 0, "default": 0.02},
            },
            "required": ["cohort_gb", "retention_days"],
        },
    },
    {
        "name": "calculate_early_deletion_penalty",
        "description": (
            "Compute pro-rata early-deletion penalty when objects in warm or cold "
            "storage are deleted prior to minimum retention duration."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tier": {"type": "string", "enum": ["hot", "warm", "cold"]},
                "deleted_gb": {"type": "number", "minimum": 0},
                "days_stored": {"type": "number", "minimum": 0},
                "min_duration_days": {"type": "number", "minimum": 0},
                "gb_month_usd": {"type": "number", "minimum": 0},
            },
            "required": ["tier", "deleted_gb", "days_stored"],
        },
    },
    {
        "name": "compare_retention_policies",
        "description": (
            "Compare multiple named lifecycle transition policies side-by-side "
            "for the same data cohort and access rates."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "cohort_gb": {"type": "number", "exclusiveMinimum": 0},
                "retention_days": {"type": "integer", "minimum": 1},
                "policies": {"type": "array", "items": {"type": "object"}},
                "avg_object_mb": {"type": "number", "exclusiveMinimum": 0, "default": 4.0},
                "warm_reads_per_month_ratio": {"type": "number", "minimum": 0, "default": 0.1},
                "cold_reads_per_month_ratio": {"type": "number", "minimum": 0, "default": 0.02},
            },
            "required": ["cohort_gb", "retention_days", "policies"],
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None, strict_pos: bool = False) -> float:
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
    return out


def calculate_early_deletion_penalty(
    tier: str,
    deleted_gb: float,
    days_stored: float,
    min_duration_days: float | None = None,
    gb_month_usd: float | None = None,
) -> dict[str, Any]:
    """Calculate pro-rata early-deletion fee for a storage tier."""
    t_name = tier.lower().strip()
    if t_name not in DEFAULT_TIER_RATES:
        raise ValueError(f"Unsupported storage tier: {tier!r}.")
    gb = _num(deleted_gb, "deleted_gb", minimum=0.0)
    stored = _num(days_stored, "days_stored", minimum=0.0)
    min_d = _num(min_duration_days, "min_duration_days", minimum=0.0) if min_duration_days is not None else DEFAULT_TIER_RATES[t_name]["min_days"]
    rate = _num(gb_month_usd, "gb_month_usd", minimum=0.0) if gb_month_usd is not None else DEFAULT_TIER_RATES[t_name]["gb_month"]

    shortfall_days = max(0.0, min_d - stored)
    penalty = gb * rate * (shortfall_days / 30.0)
    return {
        "plugin_id": PLUGIN_ID,
        "tier": t_name,
        "deleted_gb": round(gb, 2),
        "days_stored": round(stored, 2),
        "min_duration_days": round(min_d, 2),
        "shortfall_days": round(shortfall_days, 2),
        "penalty_applied": shortfall_days > 0.0 and gb > 0.0,
        "penalty_usd": round(penalty, 4),
    }


def simulate_object_lifecycle(
    cohort_gb: float,
    retention_days: int,
    hot_to_warm_day: int = 30,
    warm_to_cold_day: int = 90,
    avg_object_mb: float = 4.0,
    warm_reads_per_month_ratio: float = 0.1,
    cold_reads_per_month_ratio: float = 0.02,
) -> dict[str, Any]:
    """Simulate total lifecycle cost for a cohort across hot, warm, and cold tiers."""
    gb = _num(cohort_gb, "cohort_gb", strict_pos=True)
    ret_days = int(_num(retention_days, "retention_days", minimum=1))
    h2w = int(_num(hot_to_warm_day, "hot_to_warm_day", minimum=0))
    w2c = int(_num(warm_to_cold_day, "warm_to_cold_day", minimum=0))
    obj_mb = _num(avg_object_mb, "avg_object_mb", strict_pos=True)
    w_reads = _num(warm_reads_per_month_ratio, "warm_reads_per_month_ratio", minimum=0.0)
    c_reads = _num(cold_reads_per_month_ratio, "cold_reads_per_month_ratio", minimum=0.0)
    if w2c < h2w:
        raise ValueError("'warm_to_cold_day' must be >= 'hot_to_warm_day'.")

    hot_days = min(ret_days, h2w)
    warm_days = max(0, min(ret_days, w2c) - h2w)
    cold_days = max(0, ret_days - w2c)

    object_count = (gb * 1024.0) / obj_mb
    storage_cost = (
        gb * DEFAULT_TIER_RATES["hot"]["gb_month"] * (hot_days / 30.0)
        + gb * DEFAULT_TIER_RATES["warm"]["gb_month"] * (warm_days / 30.0)
        + gb * DEFAULT_TIER_RATES["cold"]["gb_month"] * (cold_days / 30.0)
    )
    transition_cost = (
        ((object_count / 1000.0) * DEFAULT_TIER_RATES["warm"]["transition_per_1k"] if warm_days > 0 else 0.0)
        + ((object_count / 1000.0) * DEFAULT_TIER_RATES["cold"]["transition_per_1k"] if cold_days > 0 else 0.0)
    )
    retrieval_cost = (
        gb * w_reads * (warm_days / 30.0) * DEFAULT_TIER_RATES["warm"]["retrieval_per_gb"]
        + gb * c_reads * (cold_days / 30.0) * DEFAULT_TIER_RATES["cold"]["retrieval_per_gb"]
    )
    warm_pen = calculate_early_deletion_penalty("warm", gb, warm_days)["penalty_usd"] if warm_days > 0 else 0.0
    cold_pen = calculate_early_deletion_penalty("cold", gb, cold_days)["penalty_usd"] if cold_days > 0 else 0.0
    penalty_cost = warm_pen + cold_pen

    total_cost = storage_cost + transition_cost + retrieval_cost + penalty_cost
    hot_only = gb * DEFAULT_TIER_RATES["hot"]["gb_month"] * (ret_days / 30.0)
    savings = hot_only - total_cost
    pct = (savings / hot_only * 100.0) if hot_only > 0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "cohort_gb": round(gb, 2),
        "retention_days": ret_days,
        "tier_days": {"hot": hot_days, "warm": warm_days, "cold": cold_days},
        "storage_cost_usd": round(storage_cost, 4),
        "transition_cost_usd": round(transition_cost, 4),
        "retrieval_cost_usd": round(retrieval_cost, 4),
        "early_deletion_penalty_usd": round(penalty_cost, 4),
        "total_cost_usd": round(total_cost, 4),
        "hot_only_baseline_usd": round(hot_only, 4),
        "savings_vs_hot_usd": round(savings, 4),
        "savings_pct": round(pct, 2),
    }


def find_optimal_transition_days(
    cohort_gb: float,
    retention_days: int,
    avg_object_mb: float = 4.0,
    warm_reads_per_month_ratio: float = 0.1,
    cold_reads_per_month_ratio: float = 0.02,
) -> dict[str, Any]:
    """Search candidate hot->warm and warm->cold days for minimum lifetime cost."""
    ret_days = int(_num(retention_days, "retention_days", minimum=1))
    candidates = sorted({0, 7, 14, 30, 60, 90, 120, 180, ret_days})
    candidates = [d for d in candidates if d <= ret_days]

    best: dict[str, Any] | None = None
    checked = 0
    for h2w in candidates:
        for w2c in candidates:
            if w2c < h2w:
                continue
            checked += 1
            sim = simulate_object_lifecycle(
                cohort_gb=cohort_gb,
                retention_days=ret_days,
                hot_to_warm_day=h2w,
                warm_to_cold_day=w2c,
                avg_object_mb=avg_object_mb,
                warm_reads_per_month_ratio=warm_reads_per_month_ratio,
                cold_reads_per_month_ratio=cold_reads_per_month_ratio,
            )
            if best is None or sim["total_cost_usd"] < best["total_cost_usd"]:
                best = {
                    "hot_to_warm_day": h2w,
                    "warm_to_cold_day": w2c,
                    "total_cost_usd": sim["total_cost_usd"],
                    "savings_vs_hot_usd": sim["savings_vs_hot_usd"],
                    "savings_pct": sim["savings_pct"],
                    "hot_only_baseline_usd": sim["hot_only_baseline_usd"],
                }

    return {
        "plugin_id": PLUGIN_ID,
        "combinations_evaluated": checked,
        "optimal_policy": best,
    }


def compare_retention_policies(
    cohort_gb: float,
    retention_days: int,
    policies: list[dict[str, Any]],
    avg_object_mb: float = 4.0,
    warm_reads_per_month_ratio: float = 0.1,
    cold_reads_per_month_ratio: float = 0.02,
) -> dict[str, Any]:
    """Compare named lifecycle policies on the same cohort."""
    if not isinstance(policies, list) or not policies:
        raise ValueError("'policies' must be a non-empty list.")

    results: list[dict[str, Any]] = []
    for idx, pol in enumerate(policies):
        name = str(pol.get("name", f"policy_{idx}"))
        sim = simulate_object_lifecycle(
            cohort_gb=cohort_gb,
            retention_days=retention_days,
            hot_to_warm_day=int(pol.get("hot_to_warm_day", 30)),
            warm_to_cold_day=int(pol.get("warm_to_cold_day", 90)),
            avg_object_mb=avg_object_mb,
            warm_reads_per_month_ratio=warm_reads_per_month_ratio,
            cold_reads_per_month_ratio=cold_reads_per_month_ratio,
        )
        results.append(
            {
                "policy": name,
                "total_cost_usd": sim["total_cost_usd"],
                "savings_vs_hot_usd": sim["savings_vs_hot_usd"],
                "savings_pct": sim["savings_pct"],
                "early_deletion_penalty_usd": sim["early_deletion_penalty_usd"],
            }
        )

    results.sort(key=lambda item: item["total_cost_usd"])
    return {
        "plugin_id": PLUGIN_ID,
        "recommended_policy": results[0]["policy"],
        "policies": results,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "simulate_object_lifecycle":
        return simulate_object_lifecycle(
            cohort_gb=args.get("cohort_gb", 0),
            retention_days=int(args.get("retention_days", 0)),
            hot_to_warm_day=int(args.get("hot_to_warm_day", 30)),
            warm_to_cold_day=int(args.get("warm_to_cold_day", 90)),
            avg_object_mb=float(args.get("avg_object_mb", 4.0)),
            warm_reads_per_month_ratio=float(args.get("warm_reads_per_month_ratio", 0.1)),
            cold_reads_per_month_ratio=float(args.get("cold_reads_per_month_ratio", 0.02)),
        )
    if name == "find_optimal_transition_days":
        return find_optimal_transition_days(
            cohort_gb=args.get("cohort_gb", 0),
            retention_days=int(args.get("retention_days", 0)),
            avg_object_mb=float(args.get("avg_object_mb", 4.0)),
            warm_reads_per_month_ratio=float(args.get("warm_reads_per_month_ratio", 0.1)),
            cold_reads_per_month_ratio=float(args.get("cold_reads_per_month_ratio", 0.02)),
        )
    if name == "calculate_early_deletion_penalty":
        return calculate_early_deletion_penalty(
            tier=str(args.get("tier", "warm")),
            deleted_gb=args.get("deleted_gb", 0),
            days_stored=args.get("days_stored", 0),
            min_duration_days=args.get("min_duration_days"),
            gb_month_usd=args.get("gb_month_usd"),
        )
    if name == "compare_retention_policies":
        return compare_retention_policies(
            cohort_gb=args.get("cohort_gb", 0),
            retention_days=int(args.get("retention_days", 0)),
            policies=args.get("policies", []),
            avg_object_mb=float(args.get("avg_object_mb", 4.0)),
            warm_reads_per_month_ratio=float(args.get("warm_reads_per_month_ratio", 0.1)),
            cold_reads_per_month_ratio=float(args.get("cold_reads_per_month_ratio", 0.02)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Hot/Warm/Cold Data Lifecycle Cost Simulator CLI")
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
