"""Pure-stdlib workflow DAG Pareto-frontier optimizer for cost vs makespan."""

from __future__ import annotations

import argparse
import heapq
import json
import math
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-dag-cost-frontier"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_dag_config",
        "description": "Schedule a DAG across a given worker count and compute makespan and cost.",
        "input_schema": {
            "type": "object",
            "required": ["tasks", "workers"],
            "properties": {
                "tasks": {"type": "array"},
                "workers": {"type": "integer"},
                "worker_cost_per_sec": {"type": "number"},
                "speedup_factor": {"type": "number"},
                "billing_mode": {"type": "string"},
                "startup_overhead_sec": {"type": "number"},
            },
        },
    },
    {
        "name": "compute_pareto_frontier",
        "description": "Sweep worker counts and extract the non-dominated cost/makespan frontier.",
        "input_schema": {
            "type": "object",
            "required": ["tasks", "worker_counts"],
            "properties": {
                "tasks": {"type": "array"},
                "worker_counts": {"type": "array"},
                "worker_cost_per_sec": {"type": "number"},
                "billing_mode": {"type": "string"},
                "startup_overhead_sec": {"type": "number"},
            },
        },
    },
    {
        "name": "find_knee_point",
        "description": "Find the knee point offering strongest diminishing-returns trade-off.",
        "input_schema": {
            "type": "object",
            "required": ["tasks", "worker_counts"],
            "properties": {
                "tasks": {"type": "array"},
                "worker_counts": {"type": "array"},
                "worker_cost_per_sec": {"type": "number"},
                "billing_mode": {"type": "string"},
                "startup_overhead_sec": {"type": "number"},
            },
        },
    },
    {
        "name": "select_within_constraints",
        "description": "Select the optimal feasible DAG config under cost and/or makespan ceilings.",
        "input_schema": {
            "type": "object",
            "required": ["tasks", "worker_counts"],
            "properties": {
                "tasks": {"type": "array"},
                "worker_counts": {"type": "array"},
                "max_makespan_sec": {"type": "number"},
                "max_cost": {"type": "number"},
                "objective": {"type": "string"},
                "worker_cost_per_sec": {"type": "number"},
                "billing_mode": {"type": "string"},
            },
        },
    },
    {
        "name": "compare_tier_profiles",
        "description": "Compare named compute tier profiles (workers, price, speedup) on one DAG.",
        "input_schema": {
            "type": "object",
            "required": ["tasks", "profiles"],
            "properties": {
                "tasks": {"type": "array"},
                "profiles": {"type": "array"},
            },
        },
    },
]


def _validate_dag(tasks: Any) -> tuple[dict[str, dict[str, Any]], dict[str, list[str]], dict[str, int]]:
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list")
    by_id: dict[str, dict[str, Any]] = {}
    adj: dict[str, list[str]] = {}
    indeg: dict[str, int] = {}
    for raw in tasks:
        if not isinstance(raw, dict) or not raw.get("id"):
            raise ValueError("each task must have a non-empty id")
        tid = str(raw["id"])
        if tid in by_id:
            raise ValueError(f"duplicate task id: {tid}")
        dur = float(raw.get("duration_sec", 0.0))
        if dur < 0.0:
            raise ValueError(f"task {tid} duration_sec must be >= 0")
        by_id[tid] = {"id": tid, "duration_sec": dur, "deps": [str(d) for d in raw.get("deps", [])]}
        adj[tid] = []
        indeg[tid] = 0

    for tid, node in by_id.items():
        for dep in node["deps"]:
            if dep not in by_id:
                raise ValueError(f"task {tid} references unknown dep {dep}")
            adj[dep].append(tid)
            indeg[tid] += 1

    # Detect cycles via topological count.
    q = deque(tid for tid, deg in indeg.items() if deg == 0)
    visited = 0
    tmp_deg = dict(indeg)
    while q:
        cur = q.popleft()
        visited += 1
        for nxt in adj[cur]:
            tmp_deg[nxt] -= 1
            if tmp_deg[nxt] == 0:
                q.append(nxt)
    if visited != len(by_id):
        raise ValueError("DAG contains a dependency cycle")
    return by_id, adj, indeg


def _schedule(
    tasks: list[dict[str, Any]],
    workers: int,
    worker_cost_per_sec: float,
    speedup_factor: float,
    billing_mode: str,
    startup_overhead_sec: float,
) -> dict[str, Any]:
    if workers < 1:
        raise ValueError("workers must be >= 1")
    if worker_cost_per_sec < 0.0:
        raise ValueError("worker_cost_per_sec must be >= 0")
    if speedup_factor <= 0.0:
        raise ValueError("speedup_factor must be > 0")
    if billing_mode not in {"pool_wall", "busy_time"}:
        raise ValueError("billing_mode must be pool_wall or busy_time")

    by_id, adj, indeg = _validate_dag(tasks)
    # Critical-path remaining duration heuristic for priority list scheduling.
    memo_cp: dict[str, float] = {}

    def _cp(tid: str) -> float:
        if tid in memo_cp:
            return memo_cp[tid]
        base = by_id[tid]["duration_sec"] / speedup_factor
        best_child = max((_cp(ch) for ch in adj[tid]), default=0.0)
        memo_cp[tid] = base + best_child
        return memo_cp[tid]

    for tid in by_id:
        _cp(tid)

    free_workers: list[float] = [0.0] * workers
    heapq.heapify(free_workers)
    ready_times: dict[str, float] = {tid: 0.0 for tid in by_id}
    pending_deps = dict(indeg)
    ready: list[tuple[float, str]] = [(-memo_cp[tid], tid) for tid, deg in indeg.items() if deg == 0]
    heapq.heapify(ready)

    busy_time = 0.0
    makespan = 0.0
    scheduled = 0
    while scheduled < len(by_id):
        # Pick ready task with highest remaining critical path that can start earliest.
        best_idx = 0
        best_start = float("inf")
        best_cp = -1.0
        for idx, (neg_cp, tid) in enumerate(ready):
            earliest = max(free_workers[0], ready_times[tid])
            if earliest < best_start or (earliest == best_start and -neg_cp > best_cp):
                best_start = earliest
                best_cp = -neg_cp
                best_idx = idx
        _, tid = ready.pop(best_idx)
        heapq.heapify(ready)
        w_free = heapq.heappop(free_workers)
        start = max(w_free, ready_times[tid])
        dur = by_id[tid]["duration_sec"] / speedup_factor
        end = start + dur
        heapq.heappush(free_workers, end)
        busy_time += dur
        makespan = max(makespan, end)
        scheduled += 1
        for nxt in adj[tid]:
            ready_times[nxt] = max(ready_times[nxt], end)
            pending_deps[nxt] -= 1
            if pending_deps[nxt] == 0:
                heapq.heappush(ready, (-memo_cp[nxt], nxt))

    effective_makespan = makespan + max(0.0, startup_overhead_sec)
    pool_time = effective_makespan * workers
    billed_sec = pool_time if billing_mode == "pool_wall" else (busy_time + max(0.0, startup_overhead_sec) * workers)
    total_cost = billed_sec * worker_cost_per_sec
    idle_ratio = max(0.0, 1.0 - (busy_time / (makespan * workers))) if makespan > 0 else 0.0
    return {
        "workers": workers,
        "speedup_factor": round(speedup_factor, 3),
        "billing_mode": billing_mode,
        "makespan_sec": round(effective_makespan, 3),
        "busy_worker_sec": round(busy_time, 3),
        "idle_ratio": round(idle_ratio, 4),
        "total_cost": round(total_cost, 4),
    }


def simulate_dag_config(args: dict[str, Any]) -> dict[str, Any]:
    """Run schedule simulation for a single worker configuration."""
    return _schedule(
        args.get("tasks") or [],
        int(args.get("workers", 1)),
        float(args.get("worker_cost_per_sec", 0.01)),
        float(args.get("speedup_factor", 1.0)),
        str(args.get("billing_mode", "pool_wall")),
        float(args.get("startup_overhead_sec", 0.0)),
    )


def _pareto_filter(points: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = sorted(points, key=lambda p: (p["makespan_sec"], p["total_cost"]))
    frontier: list[dict[str, Any]] = []
    best_cost = float("inf")
    for pt in ordered:
        if pt["total_cost"] < best_cost:
            frontier.append(pt)
            best_cost = pt["total_cost"]
    return frontier


def compute_pareto_frontier(args: dict[str, Any]) -> dict[str, Any]:
    """Sweep candidate worker counts and return all points plus Pareto frontier."""
    tasks = args.get("tasks") or []
    worker_counts = args.get("worker_counts")
    if not isinstance(worker_counts, list) or not worker_counts:
        raise ValueError("worker_counts must be a non-empty list")
    cost_rate = float(args.get("worker_cost_per_sec", 0.01))
    billing = str(args.get("billing_mode", "pool_wall"))
    overhead = float(args.get("startup_overhead_sec", 0.0))

    points = [
        _schedule(tasks, int(w), cost_rate, 1.0, billing, overhead)
        for w in sorted({int(x) for x in worker_counts})
    ]
    frontier = _pareto_filter(points)
    return {
        "evaluated_count": len(points),
        "frontier_count": len(frontier),
        "all_configs": points,
        "pareto_frontier": frontier,
    }


def find_knee_point(args: dict[str, Any]) -> dict[str, Any]:
    """Find the knee point on the normalized makespan/cost Pareto frontier."""
    sweep = compute_pareto_frontier(args)
    frontier = sweep["pareto_frontier"]
    if len(frontier) <= 2:
        knee = frontier[0]
        return {"knee": knee, "distance": 0.0, "pareto_frontier": frontier}

    min_m = min(p["makespan_sec"] for p in frontier)
    max_m = max(p["makespan_sec"] for p in frontier)
    min_c = min(p["total_cost"] for p in frontier)
    max_c = max(p["total_cost"] for p in frontier)
    span_m = max(max_m - min_m, 1e-9)
    span_c = max(max_c - min_c, 1e-9)

    # Endpoints in normalized [0, 1] space.
    x1, y1 = (frontier[0]["makespan_sec"] - min_m) / span_m, (frontier[0]["total_cost"] - min_c) / span_c
    x2, y2 = (frontier[-1]["makespan_sec"] - min_m) / span_m, (frontier[-1]["total_cost"] - min_c) / span_c
    line_len = math.hypot(x2 - x1, y2 - y1) or 1e-9

    best_pt = frontier[0]
    best_dist = -1.0
    for pt in frontier:
        px = (pt["makespan_sec"] - min_m) / span_m
        py = (pt["total_cost"] - min_c) / span_c
        dist = abs((y2 - y1) * px - (x2 - x1) * py + x2 * y1 - y2 * x1) / line_len
        if dist > best_dist:
            best_dist = dist
            best_pt = pt
    return {"knee": best_pt, "distance": round(best_dist, 4), "pareto_frontier": frontier}


def select_within_constraints(args: dict[str, Any]) -> dict[str, Any]:
    """Select cheapest or fastest configuration honoring makespan/cost limits."""
    sweep = compute_pareto_frontier(args)
    max_m = args.get("max_makespan_sec")
    max_c = args.get("max_cost")
    objective = str(args.get("objective", "min_cost")).lower()
    if objective not in {"min_cost", "min_makespan"}:
        raise ValueError("objective must be min_cost or min_makespan")

    feasible = [
        p
        for p in sweep["all_configs"]
        if (max_m is None or p["makespan_sec"] <= float(max_m))
        and (max_c is None or p["total_cost"] <= float(max_c))
    ]
    if not feasible:
        return {"feasible": False, "selected": None, "evaluated_count": sweep["evaluated_count"]}
    key_fn = (
        (lambda p: (p["total_cost"], p["makespan_sec"]))
        if objective == "min_cost"
        else (lambda p: (p["makespan_sec"], p["total_cost"]))
    )
    selected = min(feasible, key=key_fn)
    return {"feasible": True, "objective": objective, "feasible_count": len(feasible), "selected": selected}


def compare_tier_profiles(args: dict[str, Any]) -> dict[str, Any]:
    """Evaluate named compute tier profiles on a single DAG and extract frontier."""
    tasks = args.get("tasks") or []
    profiles = args.get("profiles")
    if not isinstance(profiles, list) or not profiles:
        raise ValueError("profiles must be a non-empty list")
    evaluated: list[dict[str, Any]] = []
    for raw in profiles:
        if not isinstance(raw, dict) or not raw.get("name"):
            raise ValueError("each profile must be an object with a non-empty name")
        res = _schedule(
            tasks,
            int(raw.get("workers", 1)),
            float(raw.get("worker_cost_per_sec", 0.01)),
            float(raw.get("speedup_factor", 1.0)),
            str(raw.get("billing_mode", "pool_wall")),
            float(raw.get("startup_overhead_sec", 0.0)),
        )
        res["name"] = str(raw["name"])
        evaluated.append(res)
    frontier = _pareto_filter(evaluated)
    return {"evaluated": evaluated, "pareto_frontier": frontier}


_DISPATCH = {
    "simulate_dag_config": simulate_dag_config,
    "compute_pareto_frontier": compute_pareto_frontier,
    "find_knee_point": find_knee_point,
    "select_within_constraints": select_within_constraints,
    "compare_tier_profiles": compare_tier_profiles,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with uniform response envelope."""
    handler = _DISPATCH.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments or {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description=PLUGIN_ID)
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
