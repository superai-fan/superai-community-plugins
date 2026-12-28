"""Token-Bucket & Leaky-Bucket Burst Modeler (superai-rate-burst-model).

Pure Python 3.12 stdlib MCP plugin simulating discrete-time token-bucket,
leaky-bucket, and sliding-window rate limiters with drop rates, p95 wait
delays, and safe burst headroom recommendations.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-rate-burst-model"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_token_bucket",
        "description": (
            "Simulate a discrete-time token bucket limiter reporting accepted, "
            "dropped, drop rate, and bucket utilization."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "arrivals": {"type": "array", "items": {"type": "number"}},
                "refill_rate": {"type": "number", "exclusiveMinimum": 0},
                "capacity": {"type": "number", "exclusiveMinimum": 0},
                "initial_tokens": {"type": "number", "minimum": 0},
            },
            "required": ["arrivals", "refill_rate", "capacity"],
        },
    },
    {
        "name": "simulate_leaky_bucket",
        "description": (
            "Simulate a discrete-time leaky bucket queue with fixed drain rate "
            "and bounded buffer, reporting drop rate and p50/p95 wait ticks."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "arrivals": {"type": "array", "items": {"type": "number"}},
                "drain_rate": {"type": "number", "exclusiveMinimum": 0},
                "queue_capacity": {"type": "number", "minimum": 0},
            },
            "required": ["arrivals", "drain_rate", "queue_capacity"],
        },
    },
    {
        "name": "simulate_sliding_window",
        "description": (
            "Simulate a discrete-time sliding-window limiter over a rolling "
            "number of ticks and report accepted/dropped counts and occupancy."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "arrivals": {"type": "array", "items": {"type": "number"}},
                "window_ticks": {"type": "integer", "minimum": 1},
                "window_limit": {"type": "number", "exclusiveMinimum": 0},
            },
            "required": ["arrivals", "window_ticks", "window_limit"],
        },
    },
    {
        "name": "compare_limiters_and_size_burst",
        "description": (
            "Compare token-bucket, leaky-bucket, and sliding-window limiters on "
            "a traffic trace and solve the minimum burst capacity for a target drop rate."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "arrivals": {"type": "array", "items": {"type": "number"}},
                "sustained_rate": {"type": "number", "exclusiveMinimum": 0},
                "burst_capacity": {"type": "number", "exclusiveMinimum": 0},
                "window_ticks": {"type": "integer", "minimum": 1, "default": 5},
                "target_drop_rate": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.01},
            },
            "required": ["arrivals", "sustained_rate", "burst_capacity"],
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None, strictly_positive: bool = False) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    if strictly_positive and out <= 0.0:
        raise ValueError(f"Field '{name}' must be > 0.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    return out


def _percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = (len(ordered) - 1) * q
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return ordered[lo]
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (idx - lo)


def simulate_token_bucket(
    arrivals: list[float],
    refill_rate: float,
    capacity: float,
    initial_tokens: float | None = None,
) -> dict[str, Any]:
    """Simulate a discrete-time token bucket rate limiter."""
    if not isinstance(arrivals, list) or not arrivals:
        raise ValueError("'arrivals' must be a non-empty list.")
    refill = _num(refill_rate, "refill_rate", strictly_positive=True)
    cap = _num(capacity, "capacity", strictly_positive=True)
    tokens = cap if initial_tokens is None else min(cap, _num(initial_tokens, "initial_tokens", minimum=0.0))

    total_arrived = 0.0
    total_accepted = 0.0
    total_dropped = 0.0
    throttled_ticks = 0
    min_tokens = tokens
    token_sum = 0.0

    for tick, raw in enumerate(arrivals):
        demand = _num(raw, f"arrivals[{tick}]", minimum=0.0)
        if tick > 0:
            tokens = min(cap, tokens + refill)
        total_arrived += demand
        accepted = min(demand, tokens)
        dropped = demand - accepted
        tokens -= accepted
        total_accepted += accepted
        total_dropped += dropped
        if dropped > 1e-9:
            throttled_ticks += 1
        if tokens < min_tokens:
            min_tokens = tokens
        token_sum += tokens

    drop_rate = (total_dropped / total_arrived) if total_arrived > 0 else 0.0
    avg_fill_pct = ((token_sum / len(arrivals)) / cap) * 100.0
    return {
        "plugin_id": PLUGIN_ID,
        "limiter": "token_bucket",
        "ticks": len(arrivals),
        "refill_rate": refill,
        "capacity": cap,
        "total_arrived": round(total_arrived, 2),
        "total_accepted": round(total_accepted, 2),
        "total_dropped": round(total_dropped, 2),
        "drop_rate": round(drop_rate, 4),
        "throttled_ticks": throttled_ticks,
        "min_bucket_tokens": round(min_tokens, 2),
        "avg_bucket_fill_pct": round(avg_fill_pct, 2),
        "ending_tokens": round(tokens, 2),
    }


def simulate_leaky_bucket(
    arrivals: list[float],
    drain_rate: float,
    queue_capacity: float,
) -> dict[str, Any]:
    """Simulate a discrete-time leaky bucket queue with p50/p95 wait latency."""
    if not isinstance(arrivals, list) or not arrivals:
        raise ValueError("'arrivals' must be a non-empty list.")
    drain = _num(drain_rate, "drain_rate", strictly_positive=True)
    q_cap = _num(queue_capacity, "queue_capacity", minimum=0.0)

    # FIFO queue entries as [arrival_tick, remaining_count]
    queue: list[list[float]] = []
    wait_samples: list[float] = []
    total_arrived = 0.0
    total_served = 0.0
    total_dropped = 0.0
    peak_queue = 0.0
    overflow_ticks = 0

    for tick, raw in enumerate(arrivals):
        incoming = _num(raw, f"arrivals[{tick}]", minimum=0.0)
        total_arrived += incoming
        current_depth = sum(item[1] for item in queue)
        free_space = max(0.0, q_cap - current_depth)

        # In each tick, up to drain_rate can depart including newly arrived items.
        admitted = min(incoming, free_space + drain)
        dropped = incoming - admitted
        total_dropped += dropped
        if dropped > 1e-9:
            overflow_ticks += 1
        if admitted > 0:
            queue.append([float(tick), admitted])

        served_now = 0.0
        while queue and served_now < drain - 1e-9:
            arr_tick, cnt = queue[0]
            take = min(cnt, drain - served_now)
            served_now += take
            sample_copies = max(1, min(20, int(round(take))))
            wait_samples.extend([float(tick - arr_tick)] * sample_copies)
            if take >= cnt - 1e-9:
                queue.pop(0)
            else:
                queue[0][1] = cnt - take
        total_served += served_now

        depth_after = sum(item[1] for item in queue)
        if depth_after > peak_queue:
            peak_queue = depth_after

    backlog = sum(item[1] for item in queue)
    drop_rate = (total_dropped / total_arrived) if total_arrived > 0 else 0.0
    return {
        "plugin_id": PLUGIN_ID,
        "limiter": "leaky_bucket",
        "ticks": len(arrivals),
        "drain_rate": drain,
        "queue_capacity": q_cap,
        "total_arrived": round(total_arrived, 2),
        "total_served": round(total_served, 2),
        "total_dropped": round(total_dropped, 2),
        "backlog_remaining": round(backlog, 2),
        "drop_rate": round(drop_rate, 4),
        "overflow_ticks": overflow_ticks,
        "peak_queue_depth": round(peak_queue, 2),
        "p50_wait_ticks": round(_percentile(wait_samples, 0.50), 2),
        "p95_wait_ticks": round(_percentile(wait_samples, 0.95), 2),
    }


def simulate_sliding_window(
    arrivals: list[float],
    window_ticks: int,
    window_limit: float,
) -> dict[str, Any]:
    """Simulate a rolling sliding-window rate limiter."""
    if not isinstance(arrivals, list) or not arrivals:
        raise ValueError("'arrivals' must be a non-empty list.")
    win = int(_num(window_ticks, "window_ticks", minimum=1))
    limit = _num(window_limit, "window_limit", strictly_positive=True)

    accepted_history: list[float] = []
    total_arrived = 0.0
    total_accepted = 0.0
    total_dropped = 0.0
    throttled_ticks = 0
    peak_occupancy = 0.0

    for tick, raw in enumerate(arrivals):
        demand = _num(raw, f"arrivals[{tick}]", minimum=0.0)
        total_arrived += demand
        recent = accepted_history[max(0, tick - win + 1) : tick]
        used_in_window = sum(recent)
        available = max(0.0, limit - used_in_window)
        accepted = min(demand, available)
        dropped = demand - accepted

        accepted_history.append(accepted)
        total_accepted += accepted
        total_dropped += dropped
        if dropped > 1e-9:
            throttled_ticks += 1
        occupancy = used_in_window + accepted
        if occupancy > peak_occupancy:
            peak_occupancy = occupancy

    drop_rate = (total_dropped / total_arrived) if total_arrived > 0 else 0.0
    return {
        "plugin_id": PLUGIN_ID,
        "limiter": "sliding_window",
        "ticks": len(arrivals),
        "window_ticks": win,
        "window_limit": limit,
        "total_arrived": round(total_arrived, 2),
        "total_accepted": round(total_accepted, 2),
        "total_dropped": round(total_dropped, 2),
        "drop_rate": round(drop_rate, 4),
        "throttled_ticks": throttled_ticks,
        "peak_window_occupancy": round(peak_occupancy, 2),
        "peak_occupancy_pct": round((peak_occupancy / limit) * 100.0, 2),
    }


def compare_limiters_and_size_burst(
    arrivals: list[float],
    sustained_rate: float,
    burst_capacity: float,
    window_ticks: int = 5,
    target_drop_rate: float = 0.01,
) -> dict[str, Any]:
    """Compare all three limiters and size safe token-bucket burst capacity."""
    if not isinstance(arrivals, list) or not arrivals:
        raise ValueError("'arrivals' must be a non-empty list.")
    rate = _num(sustained_rate, "sustained_rate", strictly_positive=True)
    burst = _num(burst_capacity, "burst_capacity", strictly_positive=True)
    target = _num(target_drop_rate, "target_drop_rate", minimum=0.0)
    if target > 1.0:
        raise ValueError("'target_drop_rate' must be <= 1.0.")

    tb = simulate_token_bucket(arrivals, refill_rate=rate, capacity=burst)
    lb = simulate_leaky_bucket(arrivals, drain_rate=rate, queue_capacity=burst)
    sw = simulate_sliding_window(arrivals, window_ticks=window_ticks, window_limit=rate * window_ticks)

    # Binary search minimum token-bucket burst capacity meeting target_drop_rate.
    low = rate
    high = max(burst, sum(float(v) for v in arrivals) + rate)
    recommended_burst = high
    best_drop = tb["drop_rate"]
    for _ in range(28):
        mid = (low + high) / 2.0
        trial = simulate_token_bucket(arrivals, refill_rate=rate, capacity=mid)
        if trial["drop_rate"] <= target:
            recommended_burst = mid
            best_drop = trial["drop_rate"]
            high = mid
        else:
            low = mid

    recommended_rounded = round(math.ceil(recommended_burst * 10.0) / 10.0, 2)
    headroom_ratio = round(recommended_rounded / burst, 2) if burst > 0 else 1.0
    return {
        "plugin_id": PLUGIN_ID,
        "target_drop_rate": target,
        "comparison": {
            "token_bucket": tb,
            "leaky_bucket": lb,
            "sliding_window": sw,
        },
        "recommended_token_bucket_capacity": recommended_rounded,
        "achieved_drop_rate_at_recommended": round(best_drop, 4),
        "capacity_multiplier_vs_current": headroom_ratio,
        "peak_arrival_ratio_to_rate": round(max(float(v) for v in arrivals) / rate, 2),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "simulate_token_bucket":
        return simulate_token_bucket(
            arrivals=args.get("arrivals", []),
            refill_rate=args.get("refill_rate", 0),
            capacity=args.get("capacity", 0),
            initial_tokens=args.get("initial_tokens"),
        )
    if name == "simulate_leaky_bucket":
        return simulate_leaky_bucket(
            arrivals=args.get("arrivals", []),
            drain_rate=args.get("drain_rate", 0),
            queue_capacity=args.get("queue_capacity", 0),
        )
    if name == "simulate_sliding_window":
        return simulate_sliding_window(
            arrivals=args.get("arrivals", []),
            window_ticks=int(args.get("window_ticks", 1)),
            window_limit=args.get("window_limit", 0),
        )
    if name == "compare_limiters_and_size_burst":
        return compare_limiters_and_size_burst(
            arrivals=args.get("arrivals", []),
            sustained_rate=args.get("sustained_rate", 0),
            burst_capacity=args.get("burst_capacity", 0),
            window_ticks=int(args.get("window_ticks", 5)),
            target_drop_rate=float(args.get("target_drop_rate", 0.01)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Token-Bucket & Leaky-Bucket Burst Modeler CLI")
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
