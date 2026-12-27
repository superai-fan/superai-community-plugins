"""Pure-stdlib workflow DAG PERT/CPM critical-path, slack, and crashing analyzer."""

from __future__ import annotations

import argparse
import copy
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-dag-critical-path"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_dag",
        "description": "Validate workflow DAG tasks, dependencies, PERT parameters, and detect cycles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "compute_cpm",
        "description": "Compute ES, EF, LS, LF, total/free slack, and critical path nodes for a DAG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "compute_pert",
        "description": "Compute PERT expected durations, critical-path variance, and deadline probability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "deadline": {"type": "number", "minimum": 0},
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "suggest_crashing",
        "description": "Recommend cost-optimal crashing steps on critical-path tasks to hit target_duration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "target_duration": {"type": "number", "minimum": 0},
            },
            "required": ["tasks", "target_duration"],
        },
    },
    {
        "name": "export_schedule_report",
        "description": "Emit CPM schedule summary, bottlenecks, and near-critical tasks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "near_critical_slack": {"type": "number", "minimum": 0},
            },
            "required": ["tasks"],
        },
    },
]


def _round(val: float, digits: int = 4) -> float:
    return round(float(val), digits)


def _normal_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _normalize_tasks(tasks: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list of objects")
    errors: list[str] = []
    norm: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(tasks):
        if not isinstance(raw, dict):
            errors.append(f"task[{idx}] must be an object")
            continue
        tid = str(raw.get("id", "")).strip()
        if not tid:
            errors.append(f"task[{idx}]: 'id' is required")
            continue
        if tid in seen:
            errors.append(f"duplicate task id: '{tid}'")
            continue
        seen.add(tid)

        deps = raw.get("depends_on", [])
        if not isinstance(deps, list):
            errors.append(f"task '{tid}': depends_on must be a list")
            deps = []

        has_pert = all(k in raw for k in ("optimistic", "most_likely", "pessimistic"))
        if has_pert:
            o = float(raw["optimistic"])
            m = float(raw["most_likely"])
            p = float(raw["pessimistic"])
            if not (0 <= o <= m <= p):
                errors.append(f"task '{tid}': PERT requires 0 <= optimistic <= most_likely <= pessimistic")
            dur = (o + 4.0 * m + p) / 6.0
            var = ((p - o) / 6.0) ** 2
        else:
            dur = float(raw.get("duration", 0.0))
            if dur < 0:
                errors.append(f"task '{tid}': duration must be >= 0")
            var = 0.0

        crash_dur = raw.get("crash_duration")
        crash_cost = raw.get("crash_cost")
        if crash_dur is not None:
            crash_dur = float(crash_dur)
            if crash_dur < 0 or crash_dur > dur:
                errors.append(f"task '{tid}': crash_duration must satisfy 0 <= crash_duration <= duration")
        if crash_cost is not None and float(crash_cost) < 0:
            errors.append(f"task '{tid}': crash_cost must be >= 0")

        norm.append({
            "id": tid,
            "duration": dur,
            "variance": var,
            "depends_on": [str(d).strip() for d in deps],
            "crash_duration": crash_dur,
            "crash_cost": float(crash_cost) if crash_cost is not None else None,
        })

    ids = {t["id"] for t in norm}
    for t in norm:
        for d in t["depends_on"]:
            if d not in ids:
                errors.append(f"task '{t['id']}' depends on unknown task '{d}'")
            if d == t["id"]:
                errors.append(f"task '{t['id']}' cannot depend on itself")
    return (norm, errors)


def _topo_sort(norm: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    indeg = {t["id"]: len(set(t["depends_on"])) for t in norm}
    children: dict[str, list[str]] = {t["id"]: [] for t in norm}
    for t in norm:
        for d in set(t["depends_on"]):
            if d in children:
                children[d].append(t["id"])
    ready = sorted(tid for tid, deg in indeg.items() if deg == 0)
    order: list[str] = []
    while ready:
        tid = ready.pop(0)
        order.append(tid)
        for ch in children[tid]:
            indeg[ch] -= 1
            if indeg[ch] == 0:
                ready.append(ch)
        ready.sort()
    cycled = sorted(tid for tid, deg in indeg.items() if deg > 0)
    return (order, cycled)


def validate_dag(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate workflow DAG tasks, dependencies, PERT bounds, and acyclicity."""
    try:
        norm, errors = _normalize_tasks(tasks)
    except (TypeError, ValueError) as exc:
        return {"valid": False, "task_count": 0, "cycle_nodes": [], "errors": [str(exc)]}
    order, cycled = _topo_sort(norm) if not errors else ([], [])
    if cycled:
        errors.append(f"dependency cycle detected involving: {cycled}")
    return {
        "valid": len(errors) == 0,
        "task_count": len(norm),
        "topological_order": order,
        "cycle_nodes": cycled,
        "errors": errors,
    }


def compute_cpm(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute Critical Path Method schedule (ES/EF/LS/LF/slack)."""
    norm, errors = _normalize_tasks(tasks)
    if errors:
        raise ValueError("Invalid DAG: " + "; ".join(errors))
    order, cycled = _topo_sort(norm)
    if cycled:
        raise ValueError(f"dependency cycle detected involving: {cycled}")

    by_id = {t["id"]: t for t in norm}
    children: dict[str, list[str]] = {t["id"]: [] for t in norm}
    for t in norm:
        for d in set(t["depends_on"]):
            children[d].append(t["id"])

    es: dict[str, float] = {}
    ef: dict[str, float] = {}
    for tid in order:
        deps = by_id[tid]["depends_on"]
        start = max((ef[d] for d in deps), default=0.0)
        es[tid] = start
        ef[tid] = start + by_id[tid]["duration"]

    project_dur = max(ef.values()) if ef else 0.0
    ls: dict[str, float] = {}
    lf: dict[str, float] = {}
    for tid in reversed(order):
        ch = children[tid]
        finish = min((ls[c] for c in ch), default=project_dur)
        lf[tid] = finish
        ls[tid] = finish - by_id[tid]["duration"]

    eps = 1e-9
    schedule: list[dict[str, Any]] = []
    critical_nodes: list[str] = []
    for tid in order:
        total_slack = ls[tid] - es[tid]
        if children[tid]:
            free_slack = min(es[c] for c in children[tid]) - ef[tid]
        else:
            free_slack = project_dur - ef[tid]
        is_crit = abs(total_slack) <= eps
        if is_crit:
            critical_nodes.append(tid)
        schedule.append({
            "id": tid,
            "duration": _round(by_id[tid]["duration"]),
            "es": _round(es[tid]),
            "ef": _round(ef[tid]),
            "ls": _round(ls[tid]),
            "lf": _round(lf[tid]),
            "total_slack": _round(max(0.0, total_slack)),
            "free_slack": _round(max(0.0, free_slack)),
            "is_critical": is_crit,
        })

    return {
        "task_count": len(norm),
        "project_duration": _round(project_dur),
        "critical_path": critical_nodes,
        "critical_count": len(critical_nodes),
        "schedule": schedule,
    }


def compute_pert(tasks: list[dict[str, Any]], deadline: float | None = None) -> dict[str, Any]:
    """Compute PERT expected duration, critical-path variance, and deadline probability."""
    norm, errors = _normalize_tasks(tasks)
    if errors:
        raise ValueError("Invalid DAG: " + "; ".join(errors))
    cpm = compute_cpm(tasks)
    by_id = {t["id"]: t for t in norm}
    cp_var = sum(by_id[tid]["variance"] for tid in cpm["critical_path"])
    cp_std = math.sqrt(cp_var)
    expected = cpm["project_duration"]

    prob = None
    z_score = None
    if deadline is not None:
        if deadline < 0:
            raise ValueError("deadline must be >= 0")
        if cp_std == 0.0:
            prob = 1.0 if deadline >= expected else 0.0
            z_score = None
        else:
            z_score = (deadline - expected) / cp_std
            prob = _normal_cdf(z_score)

    return {
        "expected_duration": _round(expected),
        "critical_path": cpm["critical_path"],
        "critical_path_variance": _round(cp_var, 6),
        "critical_path_std_dev": _round(cp_std, 4),
        "deadline": _round(deadline) if deadline is not None else None,
        "z_score": _round(z_score, 4) if z_score is not None else None,
        "completion_probability": _round(prob, 4) if prob is not None else None,
        "schedule": cpm["schedule"],
    }


def suggest_crashing(tasks: list[dict[str, Any]], target_duration: float) -> dict[str, Any]:
    """Iteratively crash cheapest critical-path tasks toward target_duration."""
    if target_duration < 0:
        raise ValueError("target_duration must be >= 0")
    working = copy.deepcopy(tasks)
    norm, errors = _normalize_tasks(working)
    if errors:
        raise ValueError("Invalid DAG: " + "; ".join(errors))

    by_id = {t["id"]: t for t in working}
    initial_cpm = compute_cpm(working)
    initial_dur = initial_cpm["project_duration"]
    actions: list[dict[str, Any]] = []
    total_cost = 0.0

    for _ in range(len(working) * 3 + 5):
        cur_cpm = compute_cpm(working)
        cur_dur = cur_cpm["project_duration"]
        if cur_dur <= target_duration + 1e-9:
            break
        candidates: list[tuple[float, str, float, float]] = []
        for tid in cur_cpm["critical_path"]:
            t = by_id[tid]
            cd = t.get("crash_duration")
            cc = t.get("crash_cost")
            cur_d = float(t.get("duration", 0.0))
            if cd is None or cc is None:
                continue
            avail = cur_d - float(cd)
            if avail > 1e-9:
                # Unit crash cost per time unit saved.
                slope = float(cc) / avail
                candidates.append((slope, tid, avail, float(cc)))
        if not candidates:
            break
        candidates.sort(key=lambda item: (item[0], item[1]))
        slope, chosen_id, avail, full_cost = candidates[0]
        needed = cur_dur - target_duration
        step_cut = min(avail, needed)
        step_cost = step_cut * slope

        old_d = float(by_id[chosen_id]["duration"])
        new_d = old_d - step_cut
        by_id[chosen_id]["duration"] = new_d
        # Adjust remaining crash_cost proportionally for subsequent iterations.
        by_id[chosen_id]["crash_cost"] = max(0.0, full_cost - step_cost)
        # Re-evaluate actual reduction in project duration (handles parallel critical paths).
        after_cpm = compute_cpm(working)
        actual_saved = cur_dur - after_cpm["project_duration"]
        total_cost += step_cost
        actions.append({
            "task_id": chosen_id,
            "duration_before": _round(old_d),
            "duration_after": _round(new_d),
            "task_cut": _round(step_cut),
            "project_saved": _round(actual_saved),
            "cost": _round(step_cost),
            "cost_per_unit": _round(slope),
        })

    final_cpm = compute_cpm(working)
    return {
        "initial_duration": _round(initial_dur),
        "target_duration": _round(target_duration),
        "final_duration": final_cpm["project_duration"],
        "target_met": final_cpm["project_duration"] <= target_duration + 1e-9,
        "total_saved": _round(initial_dur - final_cpm["project_duration"]),
        "total_crash_cost": _round(total_cost),
        "actions": actions,
        "final_critical_path": final_cpm["critical_path"],
    }


def export_schedule_report(tasks: list[dict[str, Any]], near_critical_slack: float = 1.0) -> dict[str, Any]:
    """Emit CPM schedule summary with bottlenecks and near-critical tasks."""
    cpm = compute_cpm(tasks)
    near_critical = [
        t["id"]
        for t in cpm["schedule"]
        if not t["is_critical"] and t["total_slack"] <= near_critical_slack
    ]
    total_work = sum(t["duration"] for t in cpm["schedule"])
    eff_par = (total_work / cpm["project_duration"]) if cpm["project_duration"] > 0 else 1.0
    return {
        "task_count": cpm["task_count"],
        "project_duration": cpm["project_duration"],
        "total_work_duration": _round(total_work),
        "avg_parallelism": _round(eff_par, 3),
        "critical_path": cpm["critical_path"],
        "near_critical_tasks": near_critical,
        "schedule": cpm["schedule"],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_dag":
            result = validate_dag(args["tasks"])
        elif tool_name == "compute_cpm":
            result = compute_cpm(args["tasks"])
        elif tool_name == "compute_pert":
            result = compute_pert(
                args["tasks"],
                deadline=float(args["deadline"]) if args.get("deadline") is not None else None,
            )
        elif tool_name == "suggest_crashing":
            result = suggest_crashing(args["tasks"], float(args["target_duration"]))
        elif tool_name == "export_schedule_report":
            result = export_schedule_report(args["tasks"], float(args.get("near_critical_slack", 1.0)))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Workflow DAG PERT/CPM critical-path analyzer")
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
