"""Pure-stdlib multi-tenant API rate-tier, fair-share, credit-pool, and headroom planner."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-rate-plan-packer"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_tenant_usage",
        "description": "Evaluate a tenant's sustained QPS, burst, and monthly quota against a tier spec.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "usage": {"type": "object"},
                "tier": {"type": "object"},
            },
            "required": ["usage", "tier"],
        },
    },
    {
        "name": "simulate_fair_share",
        "description": "Allocate cluster_qps across tenants using max-min fair share with noisy-neighbor caps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cluster_qps": {"type": "number", "minimum": 0.1},
                "demands": {"type": "object"},
                "weights": {"type": "object"},
                "max_share_pct": {"type": "number", "minimum": 1, "maximum": 100},
            },
            "required": ["cluster_qps", "demands"],
        },
    },
    {
        "name": "simulate_credit_pool",
        "description": "Simulate weighted endpoint credit consumption and detect exhaustion/overage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "initial_credits": {"type": "number", "minimum": 0},
                "calls": {"type": "array", "items": {"type": "object"}},
                "endpoint_weights": {"type": "object"},
            },
            "required": ["initial_credits", "calls"],
        },
    },
    {
        "name": "compute_fleet_headroom",
        "description": "Compute cluster oversubscription ratio, headroom, and status across tenants.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cluster_qps": {"type": "number", "minimum": 0.1},
                "tenants": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["cluster_qps", "tenants"],
        },
    },
    {
        "name": "recommend_tier_upgrades",
        "description": "Recommend minimum-cost tier upgrades for throttled or near-limit tenants.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tenants": {"type": "array", "items": {"type": "object"}},
                "tiers": {"type": "array", "items": {"type": "object"}},
                "warn_pct": {"type": "number", "minimum": 1, "maximum": 100},
            },
            "required": ["tenants", "tiers"],
        },
    },
]


def evaluate_tenant_usage(usage: dict[str, Any], tier: dict[str, Any]) -> dict[str, Any]:
    """Evaluate sustained QPS, burst, and monthly quota utilization for one tenant."""
    if not isinstance(usage, dict) or not isinstance(tier, dict):
        raise ValueError("usage and tier must be objects")
    qps_used = float(usage.get("sustained_qps", 0.0))
    burst_used = float(usage.get("peak_burst", 0.0))
    calls_used = float(usage.get("monthly_calls", 0.0))

    qps_lim = float(tier.get("sustained_qps", 1.0))
    burst_lim = float(tier.get("burst", qps_lim))
    quota_lim = float(tier.get("monthly_quota", 1.0))
    if qps_lim <= 0 or burst_lim <= 0 or quota_lim <= 0:
        raise ValueError("tier limits must be > 0")

    qps_pct = qps_used / qps_lim * 100.0
    burst_pct = burst_used / burst_lim * 100.0
    quota_pct = calls_used / quota_lim * 100.0
    peak_pct = max(qps_pct, burst_pct, quota_pct)

    throttled_dims: list[str] = []
    if qps_used > qps_lim:
        throttled_dims.append("sustained_qps")
    if burst_used > burst_lim:
        throttled_dims.append("burst")
    if calls_used > quota_lim:
        throttled_dims.append("monthly_quota")

    status = "throttled" if throttled_dims else ("near_limit" if peak_pct >= 80.0 else "healthy")
    return {
        "tenant": str(usage.get("tenant", "default")),
        "tier": str(tier.get("name", "custom")),
        "status": status,
        "throttled_dimensions": throttled_dims,
        "utilization_pct": {
            "sustained_qps": round(qps_pct, 2),
            "burst": round(burst_pct, 2),
            "monthly_quota": round(quota_pct, 2),
        },
        "peak_utilization_pct": round(peak_pct, 2),
    }


def simulate_fair_share(
    cluster_qps: float,
    demands: dict[str, float],
    weights: dict[str, float] | None = None,
    max_share_pct: float = 100.0,
) -> dict[str, Any]:
    """Allocate cluster_qps across tenants using weighted max-min fair-share water-filling."""
    if cluster_qps <= 0:
        raise ValueError("cluster_qps must be > 0")
    if not isinstance(demands, dict) or not demands:
        raise ValueError("demands must be a non-empty object")
    if not (1.0 <= max_share_pct <= 100.0):
        raise ValueError("max_share_pct must be in [1, 100]")

    w_map = weights or {}
    tenant_cap = cluster_qps * (max_share_pct / 100.0)
    capped_demands = {str(k): min(max(0.0, float(v)), tenant_cap) for k, v in demands.items()}
    allocations = {k: 0.0 for k in capped_demands}
    remaining = float(cluster_qps)
    active = {k for k, d in capped_demands.items() if d > 0}

    for _ in range(len(capped_demands) + 2):
        if not active or remaining <= 1e-9:
            break
        total_w = sum(max(0.01, float(w_map.get(k, 1.0))) for k in active)
        saturated: list[str] = []
        for k in active:
            w = max(0.01, float(w_map.get(k, 1.0)))
            grant = remaining * (w / total_w)
            need = capped_demands[k] - allocations[k]
            if grant >= need - 1e-9:
                saturated.append(k)
        if not saturated:
            for k in active:
                w = max(0.01, float(w_map.get(k, 1.0)))
                allocations[k] += remaining * (w / total_w)
            remaining = 0.0
            break
        for k in saturated:
            need = capped_demands[k] - allocations[k]
            allocations[k] += need
            remaining -= need
            active.remove(k)

    throttled = {
        k: round(max(0.0, float(demands[k]) - allocations[k]), 3)
        for k in demands
        if float(demands[k]) - allocations[k] > 1e-6
    }
    return {
        "cluster_qps": round(cluster_qps, 3),
        "total_demand_qps": round(sum(float(v) for v in demands.values()), 3),
        "total_allocated_qps": round(sum(allocations.values()), 3),
        "unallocated_qps": round(max(0.0, remaining), 3),
        "per_tenant_cap_qps": round(tenant_cap, 3),
        "allocations": {k: round(v, 3) for k, v in sorted(allocations.items())},
        "throttled_qps": throttled,
    }


def simulate_credit_pool(
    initial_credits: float,
    calls: list[dict[str, Any]],
    endpoint_weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Simulate weighted endpoint credit consumption and detect exhaustion."""
    if initial_credits < 0:
        raise ValueError("initial_credits must be >= 0")
    if not isinstance(calls, list):
        raise ValueError("calls must be a list of objects")
    weights = endpoint_weights or {}
    balance = float(initial_credits)
    accepted = 0
    rejected = 0
    exhausted_at: int | None = None
    trace: list[dict[str, Any]] = []

    for idx, call in enumerate(calls):
        ep = str(call.get("endpoint", "default"))
        qty = max(1, int(call.get("count", 1)))
        cost = float(weights.get(ep, call.get("cost", 1.0))) * qty
        if balance >= cost:
            balance -= cost
            accepted += qty
            trace.append({"index": idx, "endpoint": ep, "cost": round(cost, 3), "allowed": True, "balance": round(balance, 3)})
        else:
            rejected += qty
            if exhausted_at is None:
                exhausted_at = idx
            trace.append({"index": idx, "endpoint": ep, "cost": round(cost, 3), "allowed": False, "balance": round(balance, 3)})

    return {
        "initial_credits": round(initial_credits, 3),
        "remaining_credits": round(balance, 3),
        "credits_spent": round(initial_credits - balance, 3),
        "accepted_calls": accepted,
        "rejected_calls": rejected,
        "exhausted_at_index": exhausted_at,
        "trace": trace,
    }


def compute_fleet_headroom(cluster_qps: float, tenants: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute cluster oversubscription ratio and headroom status across tenants."""
    if cluster_qps <= 0 or not isinstance(tenants, list):
        raise ValueError("cluster_qps must be > 0 and tenants must be a list")
    total_reserved = sum(float(t.get("tier_qps", 0.0)) for t in tenants)
    total_peak = sum(float(t.get("peak_qps", 0.0)) for t in tenants)
    oversub = total_reserved / cluster_qps
    headroom_qps = cluster_qps - total_peak
    headroom_pct = (headroom_qps / cluster_qps) * 100.0
    status = "oversubscribed" if total_peak > cluster_qps else ("tight" if headroom_pct < 20.0 else "healthy")
    return {
        "cluster_qps": round(cluster_qps, 3),
        "tenant_count": len(tenants),
        "total_reserved_qps": round(total_reserved, 3),
        "total_peak_qps": round(total_peak, 3),
        "oversubscription_ratio": round(oversub, 3),
        "headroom_qps": round(headroom_qps, 3),
        "headroom_pct": round(headroom_pct, 2),
        "status": status,
    }


def recommend_tier_upgrades(
    tenants: list[dict[str, Any]],
    tiers: list[dict[str, Any]],
    warn_pct: float = 80.0,
) -> dict[str, Any]:
    """Recommend lowest-cost tier upgrades for constrained tenants."""
    if not isinstance(tenants, list) or not isinstance(tiers, list) or not tiers:
        raise ValueError("tenants must be a list and tiers must be a non-empty list")
    ordered_tiers = sorted(tiers, key=lambda t: float(t.get("monthly_price", 0.0)))
    by_name = {str(t["name"]): t for t in ordered_tiers}
    recommendations: list[dict[str, Any]] = []
    revenue_delta = 0.0

    for tn in tenants:
        tid = str(tn.get("tenant", "unknown"))
        cur_name = str(tn.get("current_tier", ordered_tiers[0]["name"]))
        if cur_name not in by_name:
            raise ValueError(f"tenant '{tid}': unknown current_tier '{cur_name}'")
        cur_tier = by_name[cur_name]
        ev = evaluate_tenant_usage(tn, cur_tier)
        if ev["peak_utilization_pct"] < warn_pct:
            continue
        chosen = None
        for cand in ordered_tiers:
            c_ev = evaluate_tenant_usage(tn, cand)
            if c_ev["peak_utilization_pct"] < warn_pct:
                chosen = cand
                break
        if chosen and chosen["name"] != cur_name:
            delta = float(chosen.get("monthly_price", 0.0)) - float(cur_tier.get("monthly_price", 0.0))
            revenue_delta += delta
            recommendations.append({
                "tenant": tid,
                "current_tier": cur_name,
                "recommended_tier": str(chosen["name"]),
                "peak_utilization_pct": ev["peak_utilization_pct"],
                "price_delta": round(delta, 2),
            })

    return {
        "evaluated_tenants": len(tenants),
        "upgrade_count": len(recommendations),
        "monthly_revenue_delta": round(revenue_delta, 2),
        "recommendations": recommendations,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "evaluate_tenant_usage":
            result = evaluate_tenant_usage(args["usage"], args["tier"])
        elif tool_name == "simulate_fair_share":
            result = simulate_fair_share(
                float(args["cluster_qps"]),
                args["demands"],
                args.get("weights"),
                float(args.get("max_share_pct", 100.0)),
            )
        elif tool_name == "simulate_credit_pool":
            result = simulate_credit_pool(float(args["initial_credits"]), args["calls"], args.get("endpoint_weights"))
        elif tool_name == "compute_fleet_headroom":
            result = compute_fleet_headroom(float(args["cluster_qps"]), args["tenants"])
        elif tool_name == "recommend_tier_upgrades":
            result = recommend_tier_upgrades(args["tenants"], args["tiers"], float(args.get("warn_pct", 80.0)))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-tenant rate plan and quota packer")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
