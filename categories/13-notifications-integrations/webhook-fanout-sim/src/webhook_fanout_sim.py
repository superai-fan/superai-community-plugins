"""Event Fan-Out & Backpressure Simulator (superai-webhook-fanout-sim).

Pure Python 3.12 standard-library module modeling 1-to-N subscriber fan-out
queues, slow-consumer isolation, priority circuit shedding, and tail-latency
amplification across topic partitions.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-fanout-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_fanout_queues",
        "description": "Simulate 1-to-N event fan-out across subscribers comparing shared vs isolated queue topologies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "incoming_eps": {"type": "number", "exclusiveMinimum": 0},
                "duration_seconds": {"type": "integer", "minimum": 1, "maximum": 3600, "default": 30},
                "subscribers": {"type": "array", "items": {"type": "object"}},
                "topology": {"type": "string", "enum": ["isolated", "shared"], "default": "isolated"},
                "queue_limit": {"type": "integer", "minimum": 1, "default": 500},
            },
            "required": ["incoming_eps", "subscribers"],
        },
    },
    {
        "name": "detect_slow_consumers",
        "description": "Rank subscribers by utilization, saturation risk, and head-of-line blocking potential.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "incoming_eps": {"type": "number", "exclusiveMinimum": 0},
                "subscribers": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["incoming_eps", "subscribers"],
        },
    },
    {
        "name": "model_circuit_shedding",
        "description": "Simulate priority-aware load shedding for a subscriber queue when backlog exceeds high-water marks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "capacity_per_tick": {"type": "integer", "minimum": 1, "default": 5},
                "shed_threshold": {"type": "integer", "minimum": 1, "default": 10},
                "min_kept_priority": {"type": "string", "enum": ["critical", "high", "normal", "low"], "default": "high"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "estimate_tail_amplification",
        "description": "Estimate p50/p95/p99 fan-out completion latency across parallel subscribers using seeded Monte Carlo.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscriber_count": {"type": "integer", "minimum": 1, "maximum": 200, "default": 10},
                "single_p50_ms": {"type": "number", "exclusiveMinimum": 0, "default": 40.0},
                "single_p95_ms": {"type": "number", "exclusiveMinimum": 0, "default": 150.0},
                "single_p99_ms": {"type": "number", "exclusiveMinimum": 0, "default": 350.0},
                "iterations": {"type": "integer", "minimum": 50, "maximum": 5000, "default": 400},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
]

PRIORITY_RANK = {"critical": 4, "high": 3, "normal": 2, "low": 1}


def _clean_subscribers(subscribers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(subscribers, list) or not subscribers:
        raise ValueError("subscribers must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for idx, raw in enumerate(subscribers):
        if not isinstance(raw, dict):
            raise ValueError(f"subscribers[{idx}] must be an object")
        name = str(raw.get("name", f"sub-{idx + 1}")).strip()
        cap = float(raw.get("capacity_eps", 0.0))
        if cap <= 0:
            raise ValueError(f"subscribers[{idx}].capacity_eps must be positive")
        rows.append({"name": name, "capacity_eps": cap, "critical": bool(raw.get("critical", False))})
    return rows


def simulate_fanout_queues(
    incoming_eps: float,
    subscribers: list[dict[str, Any]],
    duration_seconds: int = 30,
    topology: str = "isolated",
    queue_limit: int = 500,
) -> dict[str, Any]:
    """Simulate 1-to-N fan-out queues under isolated vs shared topology."""
    eps = float(incoming_eps)
    dur = int(duration_seconds)
    q_cap = int(queue_limit)
    topo = str(topology).strip().lower()
    if eps <= 0 or dur < 1 or q_cap < 1:
        raise ValueError("incoming_eps, duration_seconds, and queue_limit must be positive")
    if topo not in {"isolated", "shared"}:
        raise ValueError(f"Unsupported topology: {topology!r}")
    subs = _clean_subscribers(subscribers)

    results: list[dict[str, Any]] = []
    if topo == "shared":
        bottleneck_cap = min(s["capacity_eps"] for s in subs)
        eff_rate = min(eps, bottleneck_cap)
        backlog = 0.0
        dropped = 0.0
        for _ in range(dur):
            backlog += eps
            if backlog > q_cap:
                dropped += backlog - q_cap
                backlog = float(q_cap)
            delivered = min(backlog, eff_rate)
            backlog -= delivered
        for s in subs:
            results.append(
                {
                    "name": s["name"],
                    "capacity_eps": s["capacity_eps"],
                    "effective_eps": round(eff_rate, 2),
                    "final_backlog": round(backlog, 2),
                    "dropped_events": round(dropped, 2),
                    "impacted_by_slowest": s["capacity_eps"] > bottleneck_cap,
                }
            )
    else:
        for s in subs:
            backlog = 0.0
            dropped = 0.0
            for _ in range(dur):
                backlog += eps
                if backlog > q_cap:
                    dropped += backlog - q_cap
                    backlog = float(q_cap)
                delivered = min(backlog, s["capacity_eps"])
                backlog -= delivered
            results.append(
                {
                    "name": s["name"],
                    "capacity_eps": s["capacity_eps"],
                    "effective_eps": round(min(eps, s["capacity_eps"]), 2),
                    "final_backlog": round(backlog, 2),
                    "dropped_events": round(dropped, 2),
                    "impacted_by_slowest": False,
                }
            )

    total_dropped = round(sum(r["dropped_events"] for r in results), 2)
    hol_impacted = sum(1 for r in results if r["impacted_by_slowest"])
    return {
        "topology": topo,
        "incoming_eps": eps,
        "duration_seconds": dur,
        "subscriber_count": len(subs),
        "total_dropped_events": total_dropped,
        "head_of_line_impacted_subscribers": hol_impacted,
        "subscribers": results,
    }


def detect_slow_consumers(
    incoming_eps: float,
    subscribers: list[dict[str, Any]],
) -> dict[str, Any]:
    """Rank subscribers by utilization ratio and saturation risk."""
    eps = float(incoming_eps)
    if eps <= 0:
        raise ValueError("incoming_eps must be positive")
    subs = _clean_subscribers(subscribers)

    ranked: list[dict[str, Any]] = []
    for s in subs:
        util = round(eps / s["capacity_eps"], 3)
        if util > 1.0:
            risk = "saturated"
            action = "isolate lane and enable circuit shedding or scale consumer"
        elif util >= 0.8:
            risk = "near_capacity"
            action = "add partition replicas before traffic spikes"
        else:
            risk = "healthy"
            action = "within headroom"
        ranked.append(
            {
                "name": s["name"],
                "capacity_eps": s["capacity_eps"],
                "utilization_ratio": util,
                "deficit_eps": round(max(0.0, eps - s["capacity_eps"]), 2),
                "risk": risk,
                "recommendation": action,
            }
        )
    ranked.sort(key=lambda r: (-r["utilization_ratio"], r["name"]))
    return {
        "incoming_eps": eps,
        "saturated_count": sum(1 for r in ranked if r["risk"] == "saturated"),
        "subscribers": ranked,
    }


def model_circuit_shedding(
    events: list[dict[str, Any]],
    capacity_per_tick: int = 5,
    shed_threshold: int = 10,
    min_kept_priority: str = "high",
) -> dict[str, Any]:
    """Simulate priority-aware load shedding when backlog exceeds threshold."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    cap = int(capacity_per_tick)
    thresh = int(shed_threshold)
    min_prio = str(min_kept_priority).strip().lower()
    if cap < 1 or thresh < 1:
        raise ValueError("capacity_per_tick and shed_threshold must be >= 1")
    if min_prio not in PRIORITY_RANK:
        raise ValueError(f"Unsupported min_kept_priority: {min_kept_priority!r}")
    min_rank = PRIORITY_RANK[min_prio]

    queue: list[dict[str, Any]] = []
    delivered = 0
    shed = 0
    for idx, raw in enumerate(events):
        prio = str(raw.get("priority", "normal")).strip().lower()
        if prio not in PRIORITY_RANK:
            prio = "normal"
        eid = str(raw.get("id", f"ev-{idx + 1}")).strip()
        if len(queue) >= thresh and PRIORITY_RANK[prio] < min_rank:
            shed += 1
        else:
            queue.append({"id": eid, "priority": prio})
        if (idx + 1) % cap == 0:
            drain = min(len(queue), cap)
            queue = queue[drain:]
            delivered += drain

    delivered += min(len(queue), cap)
    remaining = max(0, len(queue) - cap)
    return {
        "total_events": len(events),
        "delivered_count": delivered,
        "shed_count": shed,
        "remaining_backlog": remaining,
        "shed_rate_pct": round((shed / len(events) * 100.0) if events else 0.0, 2),
    }


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = (len(sorted_vals) - 1) * pct
    low = int(pos)
    high = min(low + 1, len(sorted_vals) - 1)
    frac = pos - low
    return round(sorted_vals[low] + (sorted_vals[high] - sorted_vals[low]) * frac, 2)


def estimate_tail_amplification(
    subscriber_count: int = 10,
    single_p50_ms: float = 40.0,
    single_p95_ms: float = 150.0,
    single_p99_ms: float = 350.0,
    iterations: int = 400,
    seed: int = 42,
) -> dict[str, Any]:
    """Estimate parallel fan-out tail latency across N subscribers."""
    n = int(subscriber_count)
    iters = int(iterations)
    p50, p95, p99 = float(single_p50_ms), float(single_p95_ms), float(single_p99_ms)
    if n < 1 or n > 200 or iters < 50 or iters > 5000:
        raise ValueError("subscriber_count in 1..200 and iterations in 50..5000 required")
    if p50 <= 0 or p95 < p50 or p99 < p95:
        raise ValueError("latencies must satisfy 0 < p50 <= p95 <= p99")

    mu = math.log(p50)
    sigma = max(0.05, (math.log(p95) - mu) / 1.64485)
    rng = random.Random(int(seed))
    max_samples: list[float] = []
    for _ in range(iters):
        worst = 0.0
        for _s in range(n):
            val = rng.lognormvariate(mu, sigma)
            if val > p99 * 2.5:
                val = p99 * 2.5
            if val > worst:
                worst = val
        max_samples.append(worst)
    max_samples.sort()

    fanout_p50 = _percentile(max_samples, 0.50)
    fanout_p95 = _percentile(max_samples, 0.95)
    fanout_p99 = _percentile(max_samples, 0.99)
    return {
        "subscriber_count": n,
        "single_p95_ms": p95,
        "fanout_p50_ms": fanout_p50,
        "fanout_p95_ms": fanout_p95,
        "fanout_p99_ms": fanout_p99,
        "p95_amplification_factor": round(fanout_p95 / p95, 2),
        "p99_amplification_factor": round(fanout_p99 / p99, 2),
    }


TOOL_HANDLERS = {
    "simulate_fanout_queues": simulate_fanout_queues,
    "detect_slow_consumers": detect_slow_consumers,
    "model_circuit_shedding": model_circuit_shedding,
    "estimate_tail_amplification": estimate_tail_amplification,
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
    parser = argparse.ArgumentParser(description="Event Fan-Out & Backpressure Simulator CLI")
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
