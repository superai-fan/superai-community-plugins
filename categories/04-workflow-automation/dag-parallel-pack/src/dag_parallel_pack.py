"""Pure-stdlib width-bounded DAG scheduler with critical-ratio priority and ASCII Gantt output."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-dag-parallel-pack"

_VALID_PRIORITIES = ("critical_ratio", "shortest_first", "fifo")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "schedule_bounded_dag",
        "description": "Schedule DAG tasks across K workers minimizing makespan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "worker_count": {"type": "integer", "minimum": 1},
                "priority": {"type": "string", "enum": list(_VALID_PRIORITIES)},
            },
            "required": ["tasks", "worker_count"],
        },
    },
    {
        "name": "detect_bottleneck_widths",
        "description": "Compute unconstrained topological level sets and peak bottleneck widths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "sweep_worker_counts",
        "description": "Evaluate makespan, speedup, and efficiency from 1 to max_workers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "max_workers": {"type": "integer", "minimum": 1, "maximum": 64},
            },
            "required": ["tasks", "max_workers"],
        },
    },
    {
        "name": "compare_priorities",
        "description": "Compare critical_ratio, shortest_first, and fifo schedules on K workers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "worker_count": {"type": "integer", "minimum": 1},
            },
            "required": ["tasks", "worker_count"],
        },
    },
    {
        "name": "render_gantt_text",
        "description": "Render an ASCII Gantt wave chart across K workers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "worker_count": {"type": "integer", "minimum": 1},
                "width": {"type": "integer", "minimum": 20, "maximum": 120},
            },
            "required": ["tasks", "worker_count"],
        },
    },
]


def _normalize_tasks(tasks: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], list[str]]:
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list of objects")
    nodes: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for idx, raw in enumerate(tasks):
        tid = str(raw.get("id", "")).strip()
        if not tid:
            raise ValueError(f"task[{idx}]: 'id' is required")
        if tid in nodes:
            raise ValueError(f"duplicate task id: '{tid}'")
        dur = float(raw.get("duration", 1.0))
        if dur < 0:
            raise ValueError(f"task '{tid}': duration must be >= 0")
        deps = list(set(str(d).strip() for d in raw.get("depends_on", raw.get("needs", []))))
        nodes[tid] = {"id": tid, "duration": dur, "depends_on": deps, "order": idx}
        order.append(tid)
    for tid, nd in nodes.items():
        for dep in nd["depends_on"]:
            if dep not in nodes:
                raise ValueError(f"task '{tid}' depends on unknown task '{dep}'")
    return (nodes, order)


def _topo_and_levels(nodes: dict[str, dict[str, Any]]) -> tuple[list[str], list[list[str]], dict[str, list[str]]]:
    indeg = {tid: len(n["depends_on"]) for tid, n in nodes.items()}
    children: dict[str, list[str]] = {tid: [] for tid in nodes}
    for tid, n in nodes.items():
        for d in n["depends_on"]:
            children[d].append(tid)
    ready = sorted(tid for tid, deg in indeg.items() if deg == 0)
    levels: list[list[str]] = []
    topo: list[str] = []
    while ready:
        levels.append(ready)
        nxt: list[str] = []
        for tid in ready:
            topo.append(tid)
            for ch in children[tid]:
                indeg[ch] -= 1
                if indeg[ch] == 0:
                    nxt.append(ch)
        ready = sorted(nxt)
    if len(topo) != len(nodes):
        cycled = sorted(tid for tid, deg in indeg.items() if deg > 0)
        raise ValueError(f"dependency cycle detected involving: {cycled}")
    return (topo, levels, children)


def _remaining_path(nodes: dict[str, dict[str, Any]], topo: list[str], children: dict[str, list[str]]) -> dict[str, float]:
    rem: dict[str, float] = {}
    for tid in reversed(topo):
        best_child = max((rem[ch] for ch in children[tid]), default=0.0)
        rem[tid] = nodes[tid]["duration"] + best_child
    return rem


def schedule_bounded_dag(
    tasks: list[dict[str, Any]],
    worker_count: int,
    priority: str = "critical_ratio",
) -> dict[str, Any]:
    """Schedule DAG tasks across worker_count workers using list scheduling."""
    if not isinstance(worker_count, int) or isinstance(worker_count, bool) or worker_count < 1:
        raise ValueError("worker_count must be an integer >= 1")
    if priority not in _VALID_PRIORITIES:
        raise ValueError(f"priority must be one of {_VALID_PRIORITIES}")

    nodes, _ = _normalize_tasks(tasks)
    topo, _, children = _topo_and_levels(nodes)
    rem_len = _remaining_path(nodes, topo, children)

    worker_free = [0.0 for _ in range(worker_count)]
    unscheduled = set(nodes.keys())
    finish_time: dict[str, float] = {}
    assignments: list[dict[str, Any]] = []

    def prio_key(tid: str) -> tuple[float, int, str]:
        if priority == "critical_ratio":
            return (-rem_len[tid], nodes[tid]["order"], tid)
        if priority == "shortest_first":
            return (nodes[tid]["duration"], nodes[tid]["order"], tid)
        return (float(nodes[tid]["order"]), 0, tid)

    while unscheduled:
        ready = [tid for tid in unscheduled if all(d in finish_time for d in nodes[tid]["depends_on"])]
        ready.sort(key=prio_key)
        # Pick task minimizing earliest feasible start time, breaking ties by priority.
        best_choice = None
        for tid in ready:
            dep_done = max((finish_time[d] for d in nodes[tid]["depends_on"]), default=0.0)
            w_idx = min(range(worker_count), key=lambda i: (max(worker_free[i], dep_done), i))
            start_t = max(worker_free[w_idx], dep_done)
            key = (start_t, prio_key(tid))
            if best_choice is None or key < best_choice[0]:
                best_choice = (key, tid, w_idx, start_t)
        assert best_choice is not None
        _, chosen_id, w_idx, start_t = best_choice
        dur = nodes[chosen_id]["duration"]
        end_t = start_t + dur
        worker_free[w_idx] = end_t
        finish_time[chosen_id] = end_t
        unscheduled.remove(chosen_id)
        assignments.append({
            "id": chosen_id,
            "worker": w_idx,
            "start": round(start_t, 3),
            "end": round(end_t, 3),
            "duration": round(dur, 3),
        })

    makespan = max(worker_free) if worker_free else 0.0
    total_work = sum(n["duration"] for n in nodes.values())
    util = (total_work / (makespan * worker_count)) if makespan > 0 else 1.0
    assignments.sort(key=lambda a: (a["start"], a["worker"], a["id"]))
    return {
        "worker_count": worker_count,
        "priority": priority,
        "task_count": len(nodes),
        "total_work": round(total_work, 3),
        "makespan": round(makespan, 3),
        "critical_path_bound": round(max(rem_len.values()), 3),
        "utilization": round(util, 4),
        "assignments": assignments,
    }


def detect_bottleneck_widths(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute unconstrained topological level sets and peak concurrency widths."""
    nodes, _ = _normalize_tasks(tasks)
    _, levels, _ = _topo_and_levels(nodes)
    widths = [len(lv) for lv in levels]
    peak = max(widths) if widths else 0
    peak_levels = [i for i, w in enumerate(widths) if w == peak]
    return {
        "level_count": len(levels),
        "max_width": peak,
        "avg_width": round(sum(widths) / len(widths), 2) if widths else 0.0,
        "bottleneck_levels": peak_levels,
        "levels": [{"level": i, "width": len(lv), "tasks": lv} for i, lv in enumerate(levels)],
    }


def sweep_worker_counts(tasks: list[dict[str, Any]], max_workers: int = 8) -> dict[str, Any]:
    """Sweep worker counts from 1 to max_workers and report speedup and efficiency."""
    if max_workers < 1 or max_workers > 64:
        raise ValueError("max_workers must be between 1 and 64")
    seq_dur = schedule_bounded_dag(tasks, worker_count=1)["makespan"]
    points: list[dict[str, Any]] = []
    for k in range(1, max_workers + 1):
        res = schedule_bounded_dag(tasks, worker_count=k)
        sp = (seq_dur / res["makespan"]) if res["makespan"] > 0 else 1.0
        eff = sp / k
        points.append({
            "workers": k,
            "makespan": res["makespan"],
            "speedup": round(sp, 3),
            "efficiency": round(eff, 4),
        })
    best_k = min(points, key=lambda p: (p["makespan"], p["workers"]))["workers"]
    return {"min_makespan_workers": best_k, "points": points}


def compare_priorities(tasks: list[dict[str, Any]], worker_count: int) -> dict[str, Any]:
    """Compare critical_ratio, shortest_first, and fifo schedules."""
    rows = []
    for p in _VALID_PRIORITIES:
        r = schedule_bounded_dag(tasks, worker_count=worker_count, priority=p)
        rows.append({"priority": p, "makespan": r["makespan"], "utilization": r["utilization"]})
    best = min(rows, key=lambda r: r["makespan"])["priority"]
    return {"worker_count": worker_count, "best_priority": best, "results": rows}


def render_gantt_text(tasks: list[dict[str, Any]], worker_count: int, width: int = 40) -> dict[str, Any]:
    """Render a compact ASCII Gantt execution chart across K workers."""
    sched = schedule_bounded_dag(tasks, worker_count=worker_count)
    span = sched["makespan"] or 1.0
    lines = [f"Gantt ({worker_count} workers, makespan={sched['makespan']}):"]
    for w in range(worker_count):
        bar = ["."] * width
        for a in sched["assignments"]:
            if a["worker"] != w:
                continue
            c0 = min(width - 1, int(a["start"] / span * width))
            c1 = max(c0 + 1, min(width, int(a["end"] / span * width)))
            ch = a["id"][0].upper()
            for pos in range(c0, c1):
                bar[pos] = ch
        lines.append(f"W{w}: |{''.join(bar)}|")
    return {"makespan": sched["makespan"], "chart": "\n".join(lines)}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "schedule_bounded_dag":
            result = schedule_bounded_dag(args["tasks"], int(args["worker_count"]), str(args.get("priority", "critical_ratio")))
        elif tool_name == "detect_bottleneck_widths":
            result = detect_bottleneck_widths(args["tasks"])
        elif tool_name == "sweep_worker_counts":
            result = sweep_worker_counts(args["tasks"], int(args["max_workers"]))
        elif tool_name == "compare_priorities":
            result = compare_priorities(args["tasks"], int(args["worker_count"]))
        elif tool_name == "render_gantt_text":
            result = render_gantt_text(args["tasks"], int(args["worker_count"]), int(args.get("width", 40)))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Width-bounded DAG parallel scheduler")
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
