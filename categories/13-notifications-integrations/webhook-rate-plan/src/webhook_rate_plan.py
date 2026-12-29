"""Outbound Webhook Concurrency & Queue Planner (superai-webhook-rate-plan).

Pure Python 3.12 standard-library module for Little's Law worker-pool sizing,
multi-tenant concurrency allocation, discrete-tick outbound queue simulation,
and burst backoff policy recommendations.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-rate-plan"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "size_worker_pool",
        "description": "Compute recommended outbound webhook worker count, queue buffer size, and memory budget using Little's Law.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "peak_eps": {"type": "number", "exclusiveMinimum": 0},
                "avg_latency_ms": {"type": "number", "exclusiveMinimum": 0, "default": 250.0},
                "failure_rate_pct": {"type": "number", "minimum": 0, "maximum": 95, "default": 5.0},
                "max_retries": {"type": "integer", "minimum": 0, "default": 4},
                "target_utilization": {"type": "number", "exclusiveMinimum": 0, "maximum": 0.98, "default": 0.7},
                "payload_kb": {"type": "number", "exclusiveMinimum": 0, "default": 8.0},
                "buffer_seconds": {"type": "number", "exclusiveMinimum": 0, "default": 60.0},
            },
            "required": ["peak_eps"],
        },
    },
    {
        "name": "allocate_tenant_concurrency",
        "description": "Allocate shared worker-pool concurrency across tenants using guaranteed floors, weights, and burst caps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_slots": {"type": "integer", "minimum": 1},
                "tenants": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["total_slots", "tenants"],
        },
    },
    {
        "name": "simulate_outbound_queue",
        "description": "Simulate discrete-second outbound webhook queue backlog under arrival spikes, worker caps, and retries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "arrivals_per_second": {"type": "array", "items": {"type": "number"}},
                "worker_capacity_eps": {"type": "number", "exclusiveMinimum": 0},
                "max_queue_depth": {"type": "integer", "minimum": 1, "default": 500},
                "failure_rate_pct": {"type": "number", "minimum": 0, "maximum": 90, "default": 5.0},
            },
            "required": ["arrivals_per_second", "worker_capacity_eps"],
        },
    },
    {
        "name": "plan_burst_backoff",
        "description": "Generate throttle, per-tenant concurrency, and retry-budget recommendations from queue simulation inputs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "peak_eps": {"type": "number", "exclusiveMinimum": 0},
                "avg_latency_ms": {"type": "number", "exclusiveMinimum": 0, "default": 250.0},
                "failure_rate_pct": {"type": "number", "minimum": 0, "maximum": 95, "default": 5.0},
                "tenant_count": {"type": "integer", "minimum": 1, "default": 10},
                "target_p95_wait_sec": {"type": "number", "exclusiveMinimum": 0, "default": 5.0},
            },
            "required": ["peak_eps"],
        },
    },
]


def size_worker_pool(
    peak_eps: float,
    avg_latency_ms: float = 250.0,
    failure_rate_pct: float = 5.0,
    max_retries: int = 4,
    target_utilization: float = 0.7,
    payload_kb: float = 8.0,
    buffer_seconds: float = 60.0,
) -> dict[str, Any]:
    """Calculate outbound webhook worker pool concurrency and queue sizing."""
    eps = float(peak_eps)
    lat_ms = float(avg_latency_ms)
    fail_pct = float(failure_rate_pct)
    retries = int(max_retries)
    util = float(target_utilization)
    pkb = float(payload_kb)
    buf_sec = float(buffer_seconds)

    if eps <= 0 or lat_ms <= 0 or pkb <= 0 or buf_sec <= 0:
        raise ValueError("peak_eps, avg_latency_ms, payload_kb, and buffer_seconds must be positive")
    if fail_pct < 0 or fail_pct > 95:
        raise ValueError("failure_rate_pct must be between 0 and 95")
    if retries < 0:
        raise ValueError("max_retries cannot be negative")
    if util <= 0 or util > 0.98:
        raise ValueError("target_utilization must be in (0, 0.98]")

    p_fail = fail_pct / 100.0
    amp = sum(p_fail ** k for k in range(retries + 1))
    effective_eps = eps * amp
    in_flight_mean = effective_eps * (lat_ms / 1000.0)
    recommended_workers = max(1, math.ceil(in_flight_mean / util))
    queue_buffer_events = max(10, math.ceil(effective_eps * buf_sec))
    queue_memory_mb = round((queue_buffer_events * pkb) / 1024.0, 2)

    return {
        "peak_eps": eps,
        "retry_amplification": round(amp, 3),
        "effective_eps": round(effective_eps, 2),
        "avg_in_flight": round(in_flight_mean, 2),
        "target_utilization": util,
        "recommended_workers": recommended_workers,
        "single_worker_eps": round(1000.0 / lat_ms, 2),
        "recommended_max_queue_events": queue_buffer_events,
        "estimated_queue_memory_mb": queue_memory_mb,
    }


def allocate_tenant_concurrency(
    total_slots: int,
    tenants: list[dict[str, Any]],
) -> dict[str, Any]:
    """Allocate shared worker-pool slots across tenants with floors and burst caps."""
    slots = int(total_slots)
    if slots < 1:
        raise ValueError("total_slots must be >= 1")
    if not isinstance(tenants, list) or not tenants:
        raise ValueError("tenants must be a non-empty list")

    cleaned: list[dict[str, Any]] = []
    floor_sum = 0
    for idx, raw in enumerate(tenants):
        if not isinstance(raw, dict):
            raise ValueError(f"tenants[{idx}] must be an object")
        tid = str(raw.get("tenant_id", "")).strip()
        if not tid:
            raise ValueError(f"tenants[{idx}].tenant_id must be non-empty")
        weight = max(0.01, float(raw.get("weight", 1.0)))
        floor = max(0, int(raw.get("min_floor", 1)))
        max_cap = raw.get("max_cap")
        cap_val = int(max_cap) if max_cap is not None else slots
        floor_sum += floor
        cleaned.append({"tenant_id": tid, "weight": weight, "floor": floor, "max_cap": max(floor, cap_val)})

    if floor_sum > slots:
        raise ValueError(f"Sum of tenant min_floor ({floor_sum}) exceeds total_slots ({slots})")

    allocated: dict[str, int] = {t["tenant_id"]: t["floor"] for t in cleaned}
    remaining = slots - floor_sum

    if remaining > 0:
        for _ in range(remaining):
            eligible = [t for t in cleaned if allocated[t["tenant_id"]] < t["max_cap"]]
            if not eligible:
                break
            total_w = sum(t["weight"] for t in eligible)
            best = max(eligible, key=lambda t: (t["weight"] / total_w) - ((allocated[t["tenant_id"]] - t["floor"]) / max(1, remaining)))
            allocated[best["tenant_id"]] += 1

    alloc_rows = [
        {
            "tenant_id": t["tenant_id"],
            "weight": t["weight"],
            "min_floor": t["floor"],
            "allocated_slots": allocated[t["tenant_id"]],
            "burst_cap": t["max_cap"],
            "share_pct": round(allocated[t["tenant_id"]] / slots * 100.0, 2),
        }
        for t in cleaned
    ]
    used = sum(allocated.values())
    return {
        "total_slots": slots,
        "allocated_slots": used,
        "unallocated_headroom": slots - used,
        "starvation_safe": all(r["allocated_slots"] >= r["min_floor"] for r in alloc_rows),
        "tenants": alloc_rows,
    }


def simulate_outbound_queue(
    arrivals_per_second: list[float],
    worker_capacity_eps: float,
    max_queue_depth: int = 500,
    failure_rate_pct: float = 5.0,
) -> dict[str, Any]:
    """Simulate second-by-second outbound webhook queue backlog and drops."""
    if not isinstance(arrivals_per_second, list) or not arrivals_per_second:
        raise ValueError("arrivals_per_second must be a non-empty list")
    cap_eps = float(worker_capacity_eps)
    q_cap = int(max_queue_depth)
    fail_ratio = float(failure_rate_pct) / 100.0
    if cap_eps <= 0 or q_cap < 1:
        raise ValueError("worker_capacity_eps and max_queue_depth must be positive")
    if fail_ratio < 0.0 or fail_ratio > 0.9:
        raise ValueError("failure_rate_pct must be between 0 and 90")

    queue = 0.0
    peak_queue = 0.0
    total_arrived = 0.0
    total_delivered = 0.0
    total_dropped = 0.0
    total_retried = 0.0
    trace: list[dict[str, float]] = []

    for sec, incoming_raw in enumerate(arrivals_per_second, start=1):
        incoming = max(0.0, float(incoming_raw))
        total_arrived += incoming
        queue += incoming

        dropped = 0.0
        if queue > q_cap:
            dropped = queue - q_cap
            queue = float(q_cap)
            total_dropped += dropped

        processed = min(queue, cap_eps)
        retried = processed * fail_ratio
        delivered = processed - retried
        queue = max(0.0, queue - processed + retried)
        if queue > peak_queue:
            peak_queue = queue

        total_delivered += delivered
        total_retried += retried
        wait_est = round(queue / cap_eps, 2)
        trace.append(
            {
                "second": float(sec),
                "arrived": round(incoming, 2),
                "delivered": round(delivered, 2),
                "retried": round(retried, 2),
                "dropped": round(dropped, 2),
                "backlog": round(queue, 2),
                "est_wait_sec": wait_est,
            }
        )

    return {
        "ticks": len(arrivals_per_second),
        "total_arrived": round(total_arrived, 2),
        "total_delivered": round(total_delivered, 2),
        "total_retried": round(total_retried, 2),
        "total_dropped": round(total_dropped, 2),
        "peak_queue_depth": round(peak_queue, 2),
        "final_backlog": round(queue, 2),
        "drop_rate_pct": round((total_dropped / total_arrived * 100.0) if total_arrived else 0.0, 2),
        "peak_est_wait_sec": round(peak_queue / cap_eps, 2),
        "trace": trace,
    }


def plan_burst_backoff(
    peak_eps: float,
    avg_latency_ms: float = 250.0,
    failure_rate_pct: float = 5.0,
    tenant_count: int = 10,
    target_p95_wait_sec: float = 5.0,
) -> dict[str, Any]:
    """Recommend burst throttle, concurrency-cap, and retry-budget policies."""
    sizing = size_worker_pool(peak_eps=peak_eps, avg_latency_ms=avg_latency_ms, failure_rate_pct=failure_rate_pct)
    t_count = max(1, int(tenant_count))
    per_tenant_cap = max(1, math.ceil(sizing["recommended_workers"] * 0.4))
    fair_share = max(1, math.ceil(sizing["recommended_workers"] / t_count))
    retry_budget_pct = min(20.0, max(5.0, round(float(failure_rate_pct) * 1.5, 1)))

    actions: list[str] = [
        f"set global worker pool to {sizing['recommended_workers']} slots (target 70% utilization)",
        f"enforce per-tenant max concurrency of {per_tenant_cap} slots (fair share baseline: {fair_share})",
        f"cap outbound retry budget at {retry_budget_pct}% of primary traffic to prevent retry storms",
    ]
    if float(failure_rate_pct) >= 15.0:
        actions.append("enable circuit breaker with 30s open window on failing endpoints")
    if float(target_p95_wait_sec) <= 2.0:
        actions.append("split critical webhooks onto a dedicated high-priority lane")

    return {
        "recommended_workers": sizing["recommended_workers"],
        "per_tenant_max_concurrency": per_tenant_cap,
        "fair_share_baseline_slots": fair_share,
        "retry_budget_pct": retry_budget_pct,
        "max_queue_events": sizing["recommended_max_queue_events"],
        "estimated_queue_memory_mb": sizing["estimated_queue_memory_mb"],
        "recommendations": actions,
    }


TOOL_HANDLERS = {
    "size_worker_pool": size_worker_pool,
    "allocate_tenant_concurrency": allocate_tenant_concurrency,
    "simulate_outbound_queue": simulate_outbound_queue,
    "plan_burst_backoff": plan_burst_backoff,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Outbound Webhook Concurrency & Queue Planner CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
