"""Offline multi-tenant MCP server quota and capacity planner."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-mcp-quota-planner"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_token_bucket",
        "description": "Replay weighted MCP tool-call arrivals through a token bucket and report throttling metrics.",
        "inputSchema": {
            "type": "object",
            "required": ["capacity", "refill_per_sec", "events"],
            "properties": {
                "capacity": {"type": "number"},
                "refill_per_sec": {"type": "number"},
                "events": {"type": "array", "items": {"type": "object"}},
                "initial_tokens": {"type": "number"},
            },
        },
    },
    {
        "name": "plan_tenant_quotas",
        "description": "Allocate shared MCP concurrency, RPS, and cost budgets across tenants by tier weight.",
        "inputSchema": {
            "type": "object",
            "required": ["total_rps", "total_concurrency", "tenants"],
            "properties": {
                "total_rps": {"type": "number"},
                "total_concurrency": {"type": "integer"},
                "tenants": {"type": "array", "items": {"type": "object"}},
                "reserve_pct": {"type": "number", "default": 15.0},
                "cost_per_call_usd": {"type": "number", "default": 0.002},
                "monthly_budget_usd": {"type": "number"},
            },
        },
    },
    {
        "name": "detect_noisy_neighbors",
        "description": "Identify noisy-neighbor tenants exceeding fair-share capacity, burst, or latency budgets.",
        "inputSchema": {
            "type": "object",
            "required": ["usage"],
            "properties": {
                "usage": {"type": "array", "items": {"type": "object"}},
                "fair_share_multiplier": {"type": "number", "default": 1.8},
                "dominance_pct_threshold": {"type": "number", "default": 45.0},
                "error_rate_threshold": {"type": "number", "default": 0.05},
            },
        },
    },
    {
        "name": "check_sla_headroom",
        "description": "Evaluate Little's Law concurrency requirements, utilization, and SLA headroom status.",
        "inputSchema": {
            "type": "object",
            "required": ["arrival_rps", "avg_latency_ms", "max_concurrency"],
            "properties": {
                "arrival_rps": {"type": "number"},
                "avg_latency_ms": {"type": "number"},
                "max_concurrency": {"type": "integer"},
                "target_utilization": {"type": "number", "default": 0.75},
                "burst_factor": {"type": "number", "default": 1.5},
            },
        },
    },
]


def _tool_simulate_token_bucket(args: dict[str, Any]) -> dict[str, Any]:
    capacity = float(args["capacity"])
    refill = float(args["refill_per_sec"])
    events = args.get("events")
    if capacity <= 0 or refill < 0:
        raise ValueError("'capacity' must be > 0 and 'refill_per_sec' must be >= 0.")
    if not isinstance(events, list) or not events:
        raise ValueError("'events' must be a non-empty array.")

    tokens = float(args.get("initial_tokens", capacity))
    tokens = max(0.0, min(capacity, tokens))
    last_time = 0.0
    allowed = 0
    throttled = 0
    cost_allowed = 0.0
    cost_throttled = 0.0
    min_tokens = tokens
    trace: list[dict[str, Any]] = []

    ordered = sorted(events, key=lambda e: float(e.get("time_s", 0.0)))
    for idx, evt in enumerate(ordered):
        if not isinstance(evt, dict):
            raise ValueError(f"Event at index {idx} must be an object.")
        ts = float(evt.get("time_s", 0.0))
        if ts < last_time:
            raise ValueError("Event timestamps must be non-negative.")
        cost = float(evt.get("cost", 1.0))
        if cost <= 0:
            raise ValueError(f"Event at index {idx} must have positive cost.")
        elapsed = ts - last_time
        tokens = min(capacity, tokens + elapsed * refill)
        last_time = ts

        if tokens + 1e-9 >= cost:
            tokens = max(0.0, tokens - cost)
            accepted = True
            allowed += 1
            cost_allowed += cost
            retry_after_s = 0.0
        else:
            accepted = False
            throttled += 1
            cost_throttled += cost
            deficit = cost - tokens
            retry_after_s = round(deficit / refill, 4) if refill > 0 else -1.0
        min_tokens = min(min_tokens, tokens)
        trace.append(
            {
                "time_s": ts,
                "tool": str(evt.get("tool", "default")),
                "cost": cost,
                "accepted": accepted,
                "remaining_tokens": round(tokens, 3),
                "retry_after_s": retry_after_s,
            }
        )

    total = allowed + throttled
    return {
        "total_events": total,
        "allowed_count": allowed,
        "throttled_count": throttled,
        "throttle_rate": round(throttled / total, 4),
        "cost_allowed": round(cost_allowed, 3),
        "cost_throttled": round(cost_throttled, 3),
        "min_tokens_seen": round(min_tokens, 3),
        "trace": trace,
    }


def _tool_plan_tenant_quotas(args: dict[str, Any]) -> dict[str, Any]:
    total_rps = float(args["total_rps"])
    total_conc = int(args["total_concurrency"])
    reserve_pct = float(args.get("reserve_pct", 15.0))
    cost_per_call = max(0.0, float(args.get("cost_per_call_usd", 0.002)))
    tenants = args.get("tenants")
    if total_rps <= 0 or total_conc < 1:
        raise ValueError("'total_rps' must be > 0 and 'total_concurrency' must be >= 1.")
    if not 0.0 <= reserve_pct < 80.0:
        raise ValueError("'reserve_pct' must be within [0, 80).")
    if not isinstance(tenants, list) or not tenants:
        raise ValueError("'tenants' must be a non-empty array.")

    usable_rps = total_rps * (1.0 - reserve_pct / 100.0)
    usable_conc = max(1, int(math.floor(total_conc * (1.0 - reserve_pct / 100.0))))
    weights: list[tuple[str, float, float | None]] = []
    for idx, t in enumerate(tenants):
        if not isinstance(t, dict) or not str(t.get("id", "")).strip():
            raise ValueError(f"Tenant at index {idx} requires non-empty 'id'.")
        w = float(t.get("weight", 1.0))
        if w <= 0:
            raise ValueError(f"Tenant '{t['id']}' weight must be positive.")
        est_calls = float(t["monthly_calls"]) if t.get("monthly_calls") is not None else None
        weights.append((str(t["id"]).strip(), w, est_calls))

    weight_sum = sum(w for _, w, _ in weights)
    allocations: list[dict[str, Any]] = []
    monthly_total_cost = 0.0
    for tid, w, est_calls in weights:
        share = w / weight_sum
        rps_cap = round(usable_rps * share, 2)
        conc_cap = max(1, int(round(usable_conc * share)))
        burst_cap = max(2, int(math.ceil(rps_cap * 2.0)))
        est_cost = round((est_calls if est_calls is not None else rps_cap * 3600.0 * 0.25 * 30.0) * cost_per_call, 2)
        monthly_total_cost += est_cost
        allocations.append(
            {
                "tenant_id": tid,
                "weight_share_pct": round(share * 100.0, 2),
                "rps_limit": rps_cap,
                "burst_capacity": burst_cap,
                "concurrency_limit": conc_cap,
                "estimated_monthly_cost_usd": est_cost,
            }
        )

    budget = args.get("monthly_budget_usd")
    within_budget = True if budget is None else monthly_total_cost <= float(budget)
    return {
        "usable_rps": round(usable_rps, 2),
        "usable_concurrency": usable_conc,
        "reserved_rps": round(total_rps - usable_rps, 2),
        "reserved_concurrency": max(0, total_conc - usable_conc),
        "estimated_total_monthly_cost_usd": round(monthly_total_cost, 2),
        "within_monthly_budget": within_budget,
        "allocations": allocations,
    }


def _tool_detect_noisy_neighbors(args: dict[str, Any]) -> dict[str, Any]:
    usage = args.get("usage")
    if not isinstance(usage, list) or not usage:
        raise ValueError("'usage' must be a non-empty array of tenant metrics.")
    mult = float(args.get("fair_share_multiplier", 1.8))
    dom_pct = float(args.get("dominance_pct_threshold", 45.0))
    err_thresh = float(args.get("error_rate_threshold", 0.05))

    total_calls = sum(max(0.0, float(u.get("calls", 0.0))) for u in usage)
    fair_share_calls = (total_calls / len(usage)) if usage else 0.0
    flagged: list[dict[str, Any]] = []
    healthy: list[str] = []

    for u in usage:
        if not isinstance(u, dict) or not str(u.get("tenant_id", "")).strip():
            raise ValueError("Each usage entry requires a non-empty 'tenant_id'.")
        tid = str(u["tenant_id"]).strip()
        calls = max(0.0, float(u.get("calls", 0.0)))
        share_pct = (calls / total_calls * 100.0) if total_calls > 0 else 0.0
        err_rate = max(0.0, float(u.get("error_rate", 0.0)))
        burst_ratio = max(0.0, float(u.get("peak_to_avg_ratio", 1.0)))
        reasons: list[str] = []
        if total_calls > 0 and share_pct >= dom_pct and len(usage) >= 2:
            reasons.append(f"dominant_share:{round(share_pct, 1)}%")
        if fair_share_calls > 0 and calls >= fair_share_calls * mult and len(usage) >= 3:
            reasons.append("exceeds_fair_share_multiplier")
        if err_rate >= err_thresh:
            reasons.append(f"high_error_rate:{round(err_rate, 3)}")
        if burst_ratio >= 4.0:
            reasons.append(f"extreme_burst:{round(burst_ratio, 2)}x")

        if reasons:
            action = "isolate_dedicated_pool" if len(reasons) >= 2 or share_pct >= 60.0 else "apply_strict_token_bucket"
            flagged.append(
                {
                    "tenant_id": tid,
                    "calls": calls,
                    "share_pct": round(share_pct, 2),
                    "reasons": reasons,
                    "recommended_action": action,
                }
            )
        else:
            healthy.append(tid)

    return {
        "tenant_count": len(usage),
        "total_calls": round(total_calls, 2),
        "fair_share_calls": round(fair_share_calls, 2),
        "noisy_count": len(flagged),
        "noisy_neighbors": sorted(flagged, key=lambda x: -x["share_pct"]),
        "healthy_tenants": sorted(healthy),
        "isolation_required": len(flagged) > 0,
    }


def _tool_check_sla_headroom(args: dict[str, Any]) -> dict[str, Any]:
    rps = float(args["arrival_rps"])
    avg_lat_ms = float(args["avg_latency_ms"])
    max_conc = int(args["max_concurrency"])
    target_util = float(args.get("target_utilization", 0.75))
    burst_factor = float(args.get("burst_factor", 1.5))

    if rps < 0 or avg_lat_ms <= 0 or max_conc < 1:
        raise ValueError("'arrival_rps' >= 0, 'avg_latency_ms' > 0, and 'max_concurrency' >= 1 required.")
    if not (0.1 <= target_util <= 0.99):
        raise ValueError("'target_utilization' must be within [0.1, 0.99].")
    if burst_factor < 1.0:
        raise ValueError("'burst_factor' must be >= 1.0.")

    steady_conc = rps * (avg_lat_ms / 1000.0)
    burst_conc = steady_conc * burst_factor
    util = steady_conc / max_conc
    burst_util = burst_conc / max_conc
    recommended = max(1, int(math.ceil(burst_conc / target_util)))
    headroom_pct = round((1.0 - util) * 100.0, 2)

    if burst_util > 1.0:
        status = "at_risk"
    elif util > target_util:
        status = "tight"
    else:
        status = "healthy"

    return {
        "status": status,
        "steady_concurrency_needed": round(steady_conc, 3),
        "burst_concurrency_needed": round(burst_conc, 3),
        "utilization": round(util, 4),
        "burst_utilization": round(burst_util, 4),
        "headroom_pct": headroom_pct,
        "max_concurrency": max_conc,
        "recommended_concurrency": recommended,
        "scale_up_delta": max(0, recommended - max_conc),
    }


_DISPATCH = {
    "simulate_token_bucket": _tool_simulate_token_bucket,
    "plan_tenant_quotas": _tool_plan_tenant_quotas,
    "detect_noisy_neighbors": _tool_detect_noisy_neighbors,
    "check_sla_headroom": _tool_check_sla_headroom,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description="MCP Quota & Capacity Planner CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
