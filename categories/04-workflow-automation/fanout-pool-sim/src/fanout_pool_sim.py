"""Pure-stdlib bounded worker-pool and backpressure queue simulator."""

from __future__ import annotations

import argparse
import heapq
import json
import math
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-fanout-pool-sim"

_VALID_POLICIES = ("block", "drop_oldest", "drop_newest", "shed_load")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_pool",
        "description": "Simulate a bounded worker pool with block/drop_oldest/drop_newest/shed_load backpressure.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "workers": {"type": "integer", "minimum": 1},
                "queue_capacity": {"type": "integer", "minimum": 1},
                "policy": {"type": "string", "enum": list(_VALID_POLICIES)},
                "shed_threshold_pct": {"type": "number", "minimum": 10, "maximum": 100},
            },
            "required": ["tasks", "workers", "queue_capacity"],
        },
    },
    {
        "name": "compare_policies",
        "description": "Compare all four backpressure policies on an identical task workload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "workers": {"type": "integer", "minimum": 1},
                "queue_capacity": {"type": "integer", "minimum": 1},
                "shed_threshold_pct": {"type": "number", "minimum": 10, "maximum": 100},
            },
            "required": ["tasks", "workers", "queue_capacity"],
        },
    },
    {
        "name": "compute_backpressure_stats",
        "description": "Compute queue buildup rate and time-to-saturation under burst arrivals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "arrival_rps": {"type": "number", "minimum": 0.1},
                "workers": {"type": "integer", "minimum": 1},
                "avg_duration_ms": {"type": "number", "minimum": 0.1},
                "queue_capacity": {"type": "integer", "minimum": 1},
            },
            "required": ["arrival_rps", "workers", "avg_duration_ms", "queue_capacity"],
        },
    },
    {
        "name": "size_queue_buffer",
        "description": "Recommend bounded queue_capacity given drain rate and target queue wait SLA.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workers": {"type": "integer", "minimum": 1},
                "avg_duration_ms": {"type": "number", "minimum": 0.1},
                "max_queue_wait_ms": {"type": "number", "minimum": 1},
            },
            "required": ["workers", "avg_duration_ms", "max_queue_wait_ms"],
        },
    },
    {
        "name": "audit_pool_config",
        "description": "Audit a worker-pool configuration for unbounded queues and missing guardrails.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "config": {"type": "object"},
            },
            "required": ["config"],
        },
    },
]


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = (len(sorted_vals) - 1) * (pct / 100.0)
    lo, hi = math.floor(pos), math.ceil(pos)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def _normalize_tasks(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list of objects")
    norm: list[dict[str, Any]] = []
    for idx, t in enumerate(tasks):
        if not isinstance(t, dict):
            raise ValueError(f"task[{idx}] must be an object")
        t_ms = float(t.get("t_ms", idx * 10.0))
        dur_ms = float(t.get("duration_ms", 50.0))
        if dur_ms < 0:
            raise ValueError(f"task[{idx}]: duration_ms must be >= 0")
        norm.append({
            "id": str(t.get("id") or f"task_{idx + 1}"),
            "t_ms": t_ms,
            "duration_ms": dur_ms,
            "priority": str(t.get("priority", "normal")).lower(),
        })
    norm.sort(key=lambda x: (x["t_ms"], x["id"]))
    return norm


def simulate_pool(
    tasks: list[dict[str, Any]],
    workers: int,
    queue_capacity: int,
    policy: str = "drop_newest",
    shed_threshold_pct: float = 80.0,
) -> dict[str, Any]:
    """Simulate a bounded worker pool under the selected backpressure policy."""
    if workers < 1 or queue_capacity < 1:
        raise ValueError("workers and queue_capacity must be >= 1")
    if policy not in _VALID_POLICIES:
        raise ValueError(f"policy must be one of {_VALID_POLICIES}")
    norm = _normalize_tasks(tasks)

    # Min-heap of worker finish times.
    worker_busy: list[float] = []
    queue: deque[dict[str, Any]] = deque()
    latencies: list[float] = []
    dropped_ids: list[str] = []
    blocked_count = 0
    high_water = 0
    last_finish = norm[0]["t_ms"]
    shed_cap = max(1, math.floor(queue_capacity * (shed_threshold_pct / 100.0)))

    def drain_until(now_t: float) -> None:
        nonlocal last_finish
        while worker_busy and worker_busy[0] <= now_t:
            fin_t = heapq.heappop(worker_busy)
            last_finish = max(last_finish, fin_t)
            if queue:
                nxt = queue.popleft()
                start_t = fin_t
                end_t = start_t + nxt["duration_ms"]
                latencies.append(end_t - nxt["t_ms"])
                heapq.heappush(worker_busy, end_t)
                last_finish = max(last_finish, end_t)

    for task in norm:
        t_now = task["t_ms"]
        drain_until(t_now)

        if len(worker_busy) < workers:
            end_t = t_now + task["duration_ms"]
            latencies.append(end_t - t_now)
            heapq.heappush(worker_busy, end_t)
            last_finish = max(last_finish, end_t)
            continue

        if policy == "shed_load" and task["priority"] != "high" and len(queue) >= shed_cap:
            dropped_ids.append(task["id"])
            continue

        if len(queue) >= queue_capacity:
            if policy == "drop_newest":
                dropped_ids.append(task["id"])
                continue
            if policy == "drop_oldest":
                old = queue.popleft()
                dropped_ids.append(old["id"])
            elif policy == "shed_load":
                dropped_ids.append(task["id"])
                continue
            elif policy == "block":
                # Producer waits until earliest worker frees one slot.
                blocked_count += 1
                earliest = heapq.heappop(worker_busy)
                nxt = queue.popleft()
                start_t = earliest
                end_t = start_t + nxt["duration_ms"]
                latencies.append(end_t - nxt["t_ms"])
                heapq.heappush(worker_busy, end_t)
                last_finish = max(last_finish, end_t)
                task = {**task, "enqueue_blocked_at": earliest}

        queue.append(task)
        high_water = max(high_water, len(queue))

    # Finish remaining queued and in-flight work.
    while worker_busy:
        fin_t = heapq.heappop(worker_busy)
        last_finish = max(last_finish, fin_t)
        if queue:
            nxt = queue.popleft()
            end_t = fin_t + nxt["duration_ms"]
            latencies.append(end_t - nxt["t_ms"])
            heapq.heappush(worker_busy, end_t)
            last_finish = max(last_finish, end_t)

    latencies.sort()
    span_sec = max(0.001, (last_finish - norm[0]["t_ms"]) / 1000.0)
    completed = len(latencies)
    dropped = len(dropped_ids)
    total = len(norm)

    return {
        "policy": policy,
        "workers": workers,
        "queue_capacity": queue_capacity,
        "total_tasks": total,
        "completed_count": completed,
        "dropped_count": dropped,
        "blocked_producer_events": blocked_count,
        "drop_rate": round(dropped / total, 4),
        "throughput_tps": round(completed / span_sec, 3),
        "high_water_queue": high_water,
        "latency_p50_ms": round(_percentile(latencies, 50), 2),
        "latency_p95_ms": round(_percentile(latencies, 95), 2),
        "latency_p99_ms": round(_percentile(latencies, 99), 2),
        "dropped_ids": dropped_ids,
    }


def compare_policies(
    tasks: list[dict[str, Any]],
    workers: int,
    queue_capacity: int,
    shed_threshold_pct: float = 80.0,
) -> dict[str, Any]:
    """Compare all four backpressure policies on an identical workload."""
    rows: list[dict[str, Any]] = []
    for pol in _VALID_POLICIES:
        res = simulate_pool(tasks, workers, queue_capacity, policy=pol, shed_threshold_pct=shed_threshold_pct)
        rows.append({
            "policy": pol,
            "completed_count": res["completed_count"],
            "dropped_count": res["dropped_count"],
            "drop_rate": res["drop_rate"],
            "throughput_tps": res["throughput_tps"],
            "latency_p95_ms": res["latency_p95_ms"],
            "latency_p99_ms": res["latency_p99_ms"],
            "blocked_producer_events": res["blocked_producer_events"],
        })
    lowest_lat = min(rows, key=lambda r: r["latency_p95_ms"])["policy"]
    lowest_drop = min(rows, key=lambda r: r["drop_rate"])["policy"]
    return {
        "workers": workers,
        "queue_capacity": queue_capacity,
        "lowest_p95_policy": lowest_lat,
        "lowest_drop_policy": lowest_drop,
        "results": rows,
    }


def compute_backpressure_stats(
    arrival_rps: float,
    workers: int,
    avg_duration_ms: float,
    queue_capacity: int,
) -> dict[str, Any]:
    """Compute queue growth rate and time-to-saturation under burst load."""
    if arrival_rps <= 0 or workers < 1 or avg_duration_ms <= 0 or queue_capacity < 1:
        raise ValueError("invalid arrival_rps, workers, avg_duration_ms, or queue_capacity")
    drain_rps = workers / (avg_duration_ms / 1000.0)
    net_buildup_rps = arrival_rps - drain_rps
    saturating = net_buildup_rps > 0
    tts = (queue_capacity / net_buildup_rps) if saturating else None
    return {
        "arrival_rps": round(arrival_rps, 3),
        "drain_rps": round(drain_rps, 3),
        "net_buildup_rps": round(net_buildup_rps, 3),
        "will_saturate": saturating,
        "time_to_full_sec": round(tts, 3) if tts is not None else None,
    }


def size_queue_buffer(workers: int, avg_duration_ms: float, max_queue_wait_ms: float) -> dict[str, Any]:
    """Recommend bounded queue_capacity for target max queue wait time."""
    if workers < 1 or avg_duration_ms <= 0 or max_queue_wait_ms <= 0:
        raise ValueError("workers, avg_duration_ms, and max_queue_wait_ms must be positive")
    drain_per_ms = workers / avg_duration_ms
    cap = max(1, math.floor(drain_per_ms * max_queue_wait_ms))
    return {
        "workers": workers,
        "avg_duration_ms": avg_duration_ms,
        "max_queue_wait_ms": max_queue_wait_ms,
        "recommended_queue_capacity": cap,
        "worst_case_wait_ms": round(cap / drain_per_ms, 2),
    }


def audit_pool_config(config: dict[str, Any]) -> dict[str, Any]:
    """Audit worker-pool configuration for OOM and backpressure risks."""
    if not isinstance(config, dict):
        raise ValueError("config must be an object")
    findings: list[dict[str, str]] = []
    score = 100

    def add(severity: str, code: str, message: str) -> None:
        nonlocal score
        score = max(0, score - (25 if severity == "high" else 12 if severity == "medium" else 5))
        findings.append({"severity": severity, "code": code, "message": message})

    q_cap = config.get("queue_capacity")
    if q_cap is None or int(q_cap) <= 0:
        add("high", "unbounded_queue", "Set a bounded queue_capacity to prevent memory exhaustion.")
    elif int(q_cap) > 10000:
        add("medium", "oversized_queue", "Very large queue_capacity hides overload and inflates tail latency.")
    if str(config.get("policy", "")) not in _VALID_POLICIES:
        add("high", "invalid_policy", f"policy must be one of {_VALID_POLICIES}.")
    if int(config.get("workers", 0)) < 1:
        add("high", "invalid_workers", "workers must be >= 1.")
    if config.get("task_timeout_ms") is None:
        add("medium", "missing_task_timeout", "Configure task_timeout_ms to prevent stuck workers.")

    verdict = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")
    return {"score": score, "verdict": verdict, "finding_count": len(findings), "findings": findings}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "simulate_pool":
            result = simulate_pool(
                args["tasks"],
                int(args["workers"]),
                int(args["queue_capacity"]),
                str(args.get("policy", "drop_newest")),
                float(args.get("shed_threshold_pct", 80.0)),
            )
        elif tool_name == "compare_policies":
            result = compare_policies(
                args["tasks"],
                int(args["workers"]),
                int(args["queue_capacity"]),
                float(args.get("shed_threshold_pct", 80.0)),
            )
        elif tool_name == "compute_backpressure_stats":
            result = compute_backpressure_stats(
                float(args["arrival_rps"]),
                int(args["workers"]),
                float(args["avg_duration_ms"]),
                int(args["queue_capacity"]),
            )
        elif tool_name == "size_queue_buffer":
            result = size_queue_buffer(int(args["workers"]), float(args["avg_duration_ms"]), float(args["max_queue_wait_ms"]))
        elif tool_name == "audit_pool_config":
            result = audit_pool_config(args["config"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Bounded fanout pool and backpressure simulator")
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
