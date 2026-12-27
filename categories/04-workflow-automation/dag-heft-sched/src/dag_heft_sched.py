"""Pure-stdlib HEFT (Heterogeneous Earliest Finish Time) DAG scheduler."""

from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-dag-heft-sched"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_upward_ranks",
        "description": "Calculate HEFT upward-rank priorities using mean compute and transfer costs.",
        "input_schema": {
            "type": "object",
            "required": ["workers", "tasks"],
            "properties": {
                "workers": {"type": "array"},
                "tasks": {"type": "array"},
            },
        },
    },
    {
        "name": "schedule_heft",
        "description": "Schedule a DAG across heterogeneous workers minimizing Earliest Finish Time.",
        "input_schema": {
            "type": "object",
            "required": ["workers", "tasks"],
            "properties": {
                "workers": {"type": "array"},
                "tasks": {"type": "array"},
            },
        },
    },
    {
        "name": "compare_heft_vs_rr",
        "description": "Compare HEFT makespan against a naive round-robin worker assignment.",
        "input_schema": {
            "type": "object",
            "required": ["workers", "tasks"],
            "properties": {
                "workers": {"type": "array"},
                "tasks": {"type": "array"},
            },
        },
    },
    {
        "name": "analyze_worker_load",
        "description": "Report per-worker busy time, utilization, and inter-worker transfer totals.",
        "input_schema": {
            "type": "object",
            "required": ["workers", "tasks"],
            "properties": {
                "workers": {"type": "array"},
                "tasks": {"type": "array"},
            },
        },
    },
    {
        "name": "audit_heft_plan",
        "description": "Audit heterogeneous DAG plan for cycles, cost skew, and transfer bottlenecks.",
        "input_schema": {
            "type": "object",
            "required": ["workers", "tasks"],
            "properties": {
                "workers": {"type": "array"},
                "tasks": {"type": "array"},
            },
        },
    },
]


def _parse_inputs(
    raw_workers: Any,
    raw_tasks: Any,
) -> tuple[list[str], dict[str, dict[str, Any]], dict[str, list[tuple[str, float]]]]:
    if not isinstance(raw_workers, list) or not raw_workers:
        raise ValueError("workers must be a non-empty list")
    if not isinstance(raw_tasks, list) or not raw_tasks:
        raise ValueError("tasks must be a non-empty list")
    workers = [str(w) for w in raw_workers]
    by_id: dict[str, dict[str, Any]] = {}
    children: dict[str, list[tuple[str, float]]] = {}
    indeg: dict[str, int] = {}

    for raw in raw_tasks:
        if not isinstance(raw, dict) or not raw.get("id"):
            raise ValueError("each task requires a non-empty id")
        tid = str(raw["id"])
        if tid in by_id:
            raise ValueError(f"duplicate task id: {tid}")
        raw_costs = raw.get("costs") or {}
        if not isinstance(raw_costs, dict):
            raise ValueError(f"task '{tid}' costs must be a mapping")
        costs = {w: float(raw_costs[w]) for w in workers if w in raw_costs}
        if not costs:
            raise ValueError(f"task '{tid}' must specify cost for at least one worker")
        if any(v <= 0.0 for v in costs.values()):
            raise ValueError(f"task '{tid}' worker costs must be > 0")
        deps: list[tuple[str, float]] = []
        for dep in raw.get("deps") or []:
            if isinstance(dep, str):
                deps.append((dep, 0.0))
            elif isinstance(dep, dict) and dep.get("id"):
                deps.append((str(dep["id"]), max(0.0, float(dep.get("comm", 0.0)))))
            else:
                raise ValueError(f"invalid dependency entry in task '{tid}'")
        by_id[tid] = {"id": tid, "costs": costs, "deps": deps}
        children[tid] = []
        indeg[tid] = 0

    for tid, node in by_id.items():
        for dep_id, comm in node["deps"]:
            if dep_id not in by_id:
                raise ValueError(f"task '{tid}' references unknown dep '{dep_id}'")
            children[dep_id].append((tid, comm))
            indeg[tid] += 1

    tmp_in = dict(indeg)
    q = deque(tid for tid, d in tmp_in.items() if d == 0)
    visited = 0
    while q:
        cur = q.popleft()
        visited += 1
        for ch, _ in children[cur]:
            tmp_in[ch] -= 1
            if tmp_in[ch] == 0:
                q.append(ch)
    if visited != len(by_id):
        raise ValueError("DAG contains a dependency cycle")
    return workers, by_id, children


def _upward_ranks(
    by_id: dict[str, dict[str, Any]],
    children: dict[str, list[tuple[str, float]]],
) -> dict[str, float]:
    memo: dict[str, float] = {}

    def _rank(tid: str) -> float:
        if tid in memo:
            return memo[tid]
        costs = by_id[tid]["costs"]
        avg_cost = sum(costs.values()) / len(costs)
        best_succ = max((comm + _rank(ch) for ch, comm in children[tid]), default=0.0)
        memo[tid] = avg_cost + best_succ
        return memo[tid]

    for tid in by_id:
        _rank(tid)
    return memo


def compute_upward_ranks(args: dict[str, Any]) -> dict[str, Any]:
    """Compute upward ranks and descending priority order."""
    _, by_id, children = _parse_inputs(args.get("workers"), args.get("tasks"))
    ranks = _upward_ranks(by_id, children)
    ordered = sorted(ranks.items(), key=lambda kv: (-kv[1], kv[0]))
    return {
        "ranks": {k: round(v, 3) for k, v in ordered},
        "priority_order": [k for k, _ in ordered],
    }


def _run_heft(
    workers: list[str],
    by_id: dict[str, dict[str, Any]],
    children: dict[str, list[tuple[str, float]]],
    force_rr: bool = False,
) -> dict[str, Any]:
    ranks = _upward_ranks(by_id, children)
    order = [tid for tid, _ in sorted(ranks.items(), key=lambda kv: (-kv[1], kv[0]))]
    worker_free: dict[str, float] = {w: 0.0 for w in workers}
    worker_busy: dict[str, float] = {w: 0.0 for w in workers}
    task_worker: dict[str, str] = {}
    task_end: dict[str, float] = {}
    schedule: list[dict[str, Any]] = []
    total_comm = 0.0

    for idx, tid in enumerate(order):
        node = by_id[tid]
        if force_rr:
            candidates = [w for w in workers if w in node["costs"]]
            pick_w = candidates[idx % len(candidates)]
            candidate_list = [pick_w]
        else:
            candidate_list = [w for w in workers if w in node["costs"]]

        best_w = candidate_list[0]
        best_start = 0.0
        best_end = float("inf")
        best_comm = 0.0

        for w in candidate_list:
            ready_t = 0.0
            comm_sum = 0.0
            for dep_id, comm in node["deps"]:
                xfer = 0.0 if task_worker[dep_id] == w else comm
                comm_sum += xfer
                ready_t = max(ready_t, task_end[dep_id] + xfer)
            start = max(worker_free[w], ready_t)
            end = start + node["costs"][w]
            if end < best_end:
                best_end = end
                best_start = start
                best_w = w
                best_comm = comm_sum

        worker_free[best_w] = best_end
        worker_busy[best_w] += node["costs"][best_w]
        task_worker[tid] = best_w
        task_end[tid] = best_end
        total_comm += best_comm
        schedule.append(
            {
                "id": tid,
                "worker": best_w,
                "rank": round(ranks[tid], 3),
                "start": round(best_start, 3),
                "end": round(best_end, 3),
                "transfer_cost": round(best_comm, 3),
            }
        )

    makespan = max(task_end.values(), default=0.0)
    single_worker_totals = [sum(n["costs"].get(w, float("inf")) for n in by_id.values()) for w in workers]
    best_single = min(single_worker_totals)
    speedup = round(best_single / makespan, 3) if makespan > 0 and best_single < float("inf") else 1.0
    return {
        "makespan": round(makespan, 3),
        "speedup_vs_single": speedup,
        "total_transfer_cost": round(total_comm, 3),
        "worker_busy": {w: round(worker_busy[w], 3) for w in workers},
        "schedule": schedule,
    }


def schedule_heft(args: dict[str, Any]) -> dict[str, Any]:
    """Run HEFT scheduling across heterogeneous workers."""
    workers, by_id, children = _parse_inputs(args.get("workers"), args.get("tasks"))
    return _run_heft(workers, by_id, children, force_rr=False)


def compare_heft_vs_rr(args: dict[str, Any]) -> dict[str, Any]:
    """Compare HEFT makespan against round-robin scheduling."""
    workers, by_id, children = _parse_inputs(args.get("workers"), args.get("tasks"))
    heft = _run_heft(workers, by_id, children, force_rr=False)
    rr = _run_heft(workers, by_id, children, force_rr=True)
    saved = rr["makespan"] - heft["makespan"]
    return {
        "heft_makespan": heft["makespan"],
        "round_robin_makespan": rr["makespan"],
        "time_saved": round(saved, 3),
        "improvement_pct": round((saved / rr["makespan"]) * 100.0, 2) if rr["makespan"] > 0 else 0.0,
    }


def analyze_worker_load(args: dict[str, Any]) -> dict[str, Any]:
    """Report per-worker busy time and utilization ratio."""
    res = schedule_heft(args)
    makespan = max(1e-9, res["makespan"])
    stats = {
        w: {"busy": b, "utilization": round(b / makespan, 4)}
        for w, b in res["worker_busy"].items()
    }
    busiest = max(stats.items(), key=lambda kv: kv[1]["busy"])[0]
    return {"makespan": res["makespan"], "busiest_worker": busiest, "total_transfer_cost": res["total_transfer_cost"], "workers": stats}


def audit_heft_plan(args: dict[str, Any]) -> dict[str, Any]:
    """Audit heterogeneous DAG schedule balance and transfer overhead."""
    load = analyze_worker_load(args)
    utils = [v["utilization"] for v in load["workers"].values()]
    spread = max(utils) - min(utils) if utils else 0.0
    findings: list[dict[str, str]] = []
    score = 100
    if spread > 0.6:
        findings.append({"severity": "medium", "issue": "worker_imbalance", "detail": f"utilization spread={spread:.2f}"})
        score -= 18
    if load["makespan"] > 0 and load["total_transfer_cost"] > load["makespan"]:
        findings.append({"severity": "high", "issue": "comm_dominated_dag", "detail": "total transfer cost exceeds makespan"})
        score -= 25
    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {"score": score, "grade": grade, "utilization_spread": round(spread, 3), "finding_count": len(findings), "findings": findings}


_DISPATCH = {
    "compute_upward_ranks": compute_upward_ranks,
    "schedule_heft": schedule_heft,
    "compare_heft_vs_rr": compare_heft_vs_rr,
    "analyze_worker_load": analyze_worker_load,
    "audit_heft_plan": audit_heft_plan,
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
