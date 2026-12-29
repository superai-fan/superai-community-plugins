"""Multi-Tenant Token Quota Allocator (superai-token-quota-split).

Pure Python 3.12 stdlib MCP plugin allocating shared RPM, TPM, and dollar quota
pools across tenants via weighted fair-share, guaranteed floors, elastic burst
borrowing, and starvation audits.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-token-quota-split"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "allocate_weighted_quotas",
        "description": (
            "Allocate a shared RPM/TPM/USD pool across tenants using guaranteed "
            "floors plus weighted fair-share distribution of the remainder."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_pool": {"type": "number", "exclusiveMinimum": 0},
                "tenants": {"type": "array", "items": {"type": "object"}},
                "unit": {"type": "string", "default": "tpm"},
            },
            "required": ["total_pool", "tenants"],
        },
    },
    {
        "name": "simulate_burst_borrowing",
        "description": (
            "Simulate elastic borrowing of idle slack from under-utilizing tenants "
            "to bursting tenants under optional borrow-cap ratios."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_pool": {"type": "number", "exclusiveMinimum": 0},
                "tenants": {"type": "array", "items": {"type": "object"}},
                "max_borrow_multiplier": {"type": "number", "minimum": 1.0, "default": 2.0},
            },
            "required": ["total_pool", "tenants"],
        },
    },
    {
        "name": "audit_quota_starvation",
        "description": (
            "Compute fulfillment ratios, Jain's fairness index, and starvation or "
            "dominance flags across tenant demand vs allocation snapshots."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tenants": {"type": "array", "items": {"type": "object"}},
                "starvation_threshold": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.7},
            },
            "required": ["tenants"],
        },
    },
    {
        "name": "rebalance_pool_plan",
        "description": (
            "Recommend updated tenant weights and floors based on observed demand "
            "while preserving total pool capacity."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_pool": {"type": "number", "exclusiveMinimum": 0},
                "tenants": {"type": "array", "items": {"type": "object"}},
                "min_floor_share_pct": {"type": "number", "minimum": 0, "maximum": 50, "default": 5.0},
            },
            "required": ["total_pool", "tenants"],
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


def allocate_weighted_quotas(
    total_pool: float,
    tenants: list[dict[str, Any]],
    unit: str = "tpm",
) -> dict[str, Any]:
    """Split total_pool into guaranteed floors plus weighted fair-share remainder."""
    pool = _num(total_pool, "total_pool", strict_pos=True)
    if not isinstance(tenants, list) or not tenants:
        raise ValueError("'tenants' must be a non-empty list.")

    parsed: list[dict[str, Any]] = []
    floor_sum = 0.0
    weight_sum = 0.0
    for idx, t in enumerate(tenants):
        if not isinstance(t, dict) or "id" not in t:
            raise ValueError(f"tenants[{idx}] must include 'id'.")
        floor = _num(t.get("floor", 0.0), f"tenants[{idx}].floor", minimum=0.0)
        weight = _num(t.get("weight", 1.0), f"tenants[{idx}].weight", minimum=0.0)
        floor_sum += floor
        weight_sum += weight
        parsed.append({"id": str(t["id"]), "floor": floor, "weight": weight, "cap": t.get("cap")})

    if weight_sum <= 0:
        raise ValueError("Combined tenant weights must be > 0.")

    over_committed = floor_sum > pool + 1e-9
    scale = (pool / floor_sum) if over_committed and floor_sum > 0 else 1.0
    remainder = max(0.0, pool - floor_sum * scale)

    allocations: list[dict[str, Any]] = []
    allocated_total = 0.0
    for item in parsed:
        eff_floor = item["floor"] * scale
        bonus = remainder * (item["weight"] / weight_sum)
        raw_alloc = eff_floor + bonus
        cap_val = _num(item["cap"], f"{item['id']}.cap", minimum=0.0) if item["cap"] is not None else None
        final_alloc = min(raw_alloc, cap_val) if cap_val is not None else raw_alloc
        allocated_total += final_alloc
        allocations.append(
            {
                "id": item["id"],
                "guaranteed_floor": round(eff_floor, 2),
                "weighted_bonus": round(bonus, 2),
                "allocated_quota": round(final_alloc, 2),
                "share_pct": round((final_alloc / pool) * 100.0, 2),
                "capped": cap_val is not None and raw_alloc > cap_val,
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "unit": str(unit),
        "total_pool": round(pool, 2),
        "floor_sum": round(floor_sum, 2),
        "over_committed_floors": over_committed,
        "allocated_total": round(allocated_total, 2),
        "unallocated_slack": round(max(0.0, pool - allocated_total), 2),
        "allocations": allocations,
    }


def simulate_burst_borrowing(
    total_pool: float,
    tenants: list[dict[str, Any]],
    max_borrow_multiplier: float = 2.0,
) -> dict[str, Any]:
    """Redistribute idle quota from under-utilizing tenants to bursting tenants."""
    borrow_mult = _num(max_borrow_multiplier, "max_borrow_multiplier", minimum=1.0)
    base = allocate_weighted_quotas(total_pool, tenants)
    base_map = {a["id"]: a["allocated_quota"] for a in base["allocations"]}
    weight_map = {str(t["id"]): _num(t.get("weight", 1.0), "weight", minimum=0.0) for t in tenants}
    demand_map = {str(t["id"]): _num(t.get("demand", 0.0), "demand", minimum=0.0) for t in tenants}

    granted: dict[str, float] = {}
    slack_pool = 0.0
    unmet_tenants: dict[str, float] = {}

    for tid, quota in base_map.items():
        demand = demand_map[tid]
        if demand <= quota:
            granted[tid] = demand
            slack_pool += quota - demand
        else:
            granted[tid] = quota
            max_allowed = quota * borrow_mult
            unmet_tenants[tid] = min(demand, max_allowed) - quota

    # Weighted redistribution of idle slack to bursting tenants.
    borrowed: dict[str, float] = {tid: 0.0 for tid in base_map}
    available = slack_pool
    while available > 1e-6 and unmet_tenants:
        w_sum = sum(weight_map[tid] for tid in unmet_tenants)
        if w_sum <= 0:
            break
        distributed_this_round = 0.0
        for tid in list(unmet_tenants.keys()):
            need = unmet_tenants[tid]
            share = available * (weight_map[tid] / w_sum)
            give = min(need, share)
            granted[tid] += give
            borrowed[tid] += give
            distributed_this_round += give
            remaining_need = need - give
            if remaining_need <= 1e-6:
                del unmet_tenants[tid]
            else:
                unmet_tenants[tid] = remaining_need
        available -= distributed_this_round
        if distributed_this_round <= 1e-6:
            break

    rows: list[dict[str, Any]] = []
    total_demand = 0.0
    total_served = 0.0
    for tid in sorted(base_map.keys()):
        demand = demand_map[tid]
        served = granted[tid]
        total_demand += demand
        total_served += served
        fulfillment = (served / demand) if demand > 0 else 1.0
        rows.append(
            {
                "id": tid,
                "base_quota": round(base_map[tid], 2),
                "demand": round(demand, 2),
                "borrowed": round(borrowed[tid], 2),
                "served": round(served, 2),
                "throttled": round(max(0.0, demand - served), 2),
                "fulfillment_pct": round(fulfillment * 100.0, 2),
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "total_pool": round(float(total_pool), 2),
        "total_demand": round(total_demand, 2),
        "total_served": round(total_served, 2),
        "total_borrowed": round(sum(borrowed.values()), 2),
        "unused_pool_remaining": round(max(0.0, float(total_pool) - total_served), 2),
        "pool_fulfillment_pct": round((total_served / total_demand * 100.0), 2) if total_demand > 0 else 100.0,
        "tenants": rows,
    }


def audit_quota_starvation(
    tenants: list[dict[str, Any]],
    starvation_threshold: float = 0.7,
) -> dict[str, Any]:
    """Compute Jain's fairness index and detect starved or dominant tenants."""
    if not isinstance(tenants, list) or not tenants:
        raise ValueError("'tenants' must be a non-empty list.")
    thresh = _num(starvation_threshold, "starvation_threshold", minimum=0.0)
    if thresh > 1.0:
        raise ValueError("'starvation_threshold' must be <= 1.0.")

    ratios: list[float] = []
    starved: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []

    for idx, t in enumerate(tenants):
        tid = str(t.get("id", f"tenant_{idx}"))
        demand = _num(t.get("demand", 0.0), f"tenants[{idx}].demand", minimum=0.0)
        served = _num(t.get("served", 0.0), f"tenants[{idx}].served", minimum=0.0)
        ratio = (min(served, demand) / demand) if demand > 0 else 1.0
        ratios.append(ratio)
        is_starved = demand > 0 and ratio < thresh
        if is_starved:
            starved.append({"id": tid, "demand": round(demand, 2), "served": round(served, 2), "fulfillment_ratio": round(ratio, 4)})
        rows.append({"id": tid, "demand": round(demand, 2), "served": round(served, 2), "fulfillment_ratio": round(ratio, 4), "starved": is_starved})

    # Jain's fairness index on fulfillment ratios: (sum x)^2 / (n * sum x^2)
    n = len(ratios)
    sum_x = sum(ratios)
    sum_x2 = sum(x * x for x in ratios)
    jain_index = ((sum_x * sum_x) / (n * sum_x2)) if sum_x2 > 0 else 1.0

    return {
        "plugin_id": PLUGIN_ID,
        "tenants_audited": n,
        "jain_fairness_index": round(jain_index, 4),
        "avg_fulfillment_pct": round((sum_x / n) * 100.0, 2),
        "starved_count": len(starved),
        "starved_tenants": starved,
        "tenants": rows,
    }


def rebalance_pool_plan(
    total_pool: float,
    tenants: list[dict[str, Any]],
    min_floor_share_pct: float = 5.0,
) -> dict[str, Any]:
    """Recommend rebalanced quota weights/floors from observed demand."""
    pool = _num(total_pool, "total_pool", strict_pos=True)
    if not isinstance(tenants, list) or not tenants:
        raise ValueError("'tenants' must be a non-empty list.")
    min_pct = _num(min_floor_share_pct, "min_floor_share_pct", minimum=0.0)
    if min_pct > 50.0:
        raise ValueError("'min_floor_share_pct' must be <= 50.")

    min_floor = pool * (min_pct / 100.0)
    demands = [(str(t["id"]), max(1.0, _num(t.get("observed_demand", t.get("demand", 0.0)), "demand", minimum=0.0))) for t in tenants]
    if min_floor * len(demands) > pool:
        min_floor = pool / len(demands)

    demand_sum = sum(d for _, d in demands)
    remainder = max(0.0, pool - min_floor * len(demands))
    recommendations: list[dict[str, Any]] = []
    for tid, dem in demands:
        share = dem / demand_sum
        rec_quota = min_floor + remainder * share
        recommendations.append(
            {
                "id": tid,
                "recommended_weight": round(share * 10.0, 2),
                "recommended_floor": round(min_floor, 2),
                "recommended_quota": round(rec_quota, 2),
                "share_pct": round((rec_quota / pool) * 100.0, 2),
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "total_pool": round(pool, 2),
        "recommendations": recommendations,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "allocate_weighted_quotas":
        return allocate_weighted_quotas(
            total_pool=args.get("total_pool", 0),
            tenants=args.get("tenants", []),
            unit=str(args.get("unit", "tpm")),
        )
    if name == "simulate_burst_borrowing":
        return simulate_burst_borrowing(
            total_pool=args.get("total_pool", 0),
            tenants=args.get("tenants", []),
            max_borrow_multiplier=float(args.get("max_borrow_multiplier", 2.0)),
        )
    if name == "audit_quota_starvation":
        return audit_quota_starvation(
            tenants=args.get("tenants", []),
            starvation_threshold=float(args.get("starvation_threshold", 0.7)),
        )
    if name == "rebalance_pool_plan":
        return rebalance_pool_plan(
            total_pool=args.get("total_pool", 0),
            tenants=args.get("tenants", []),
            min_floor_share_pct=float(args.get("min_floor_share_pct", 5.0)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Multi-Tenant Token Quota Allocator CLI")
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
