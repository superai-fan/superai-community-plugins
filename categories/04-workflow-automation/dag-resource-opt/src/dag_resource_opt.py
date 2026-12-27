"""Pure-stdlib RCPSP-lite resource-constrained DAG workflow scheduler."""

from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-dag-resource-opt"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "schedule_rcpsp",
        "description": "Schedule DAG tasks honoring precedence and multi-pool resource capacities.",
        "input_schema": {
            "type": "object",
            "required": ["tasks", "capacities"],
            "properties": {
                "tasks": {"type": "array"},
                "capacities": {"type": "object"},
                "priority_rule": {"type": "string"},
            },
        },
    },
    {
        "name": "compare_priority_rules",
        "description": "Compare critical_path, shortest_first, and most_demanding heuristics.",
        "input_schema": {
            "type": "object",
            "required": ["tasks", "capacities"],
            "properties": {
                "tasks": {"type": "array"},
                "capacities": {"type": "object"},
            },
        },
    },
    {
        "name": "analyze_pool_utilization",
        "description": "Measure peak/average utilization and identify the primary bottleneck pool.",
        "input_schema": {
            "type": "object",
            "required": ["tasks", "capacities"],
            "properties": {
                "tasks": {"type": "array"},
                "capacities": {"type": "object"},
            },
        },
    },
    {
        "name": "suggest_capacity_upgrade",
        "description": "Evaluate makespan reduction from adding units to each resource pool.",
        "input_schema": {
            "type": "object",
            "required": ["tasks", "capacities"],
            "properties": {
                "tasks": {"type": "array"},
                "capacities": {"type": "object"},
                "increment": {"type": "integer"},
            },
        },
    },
    {
        "name": "audit_resource_plan",
        "description": "Validate DAG cycles, infeasible demands, and pool contention risk.",
        "input_schema": {
            "type": "object",
            "required": ["tasks", "capacities"],
            "properties": {
                "tasks": {"type": "array"},
                "capacities": {"type": "object"},
            },
        },
    },
]

_RULES = ("critical_path", "shortest_first", "most_demanding")


def _parse_graph(tasks: Any, capacities: Any) -> tuple[dict[str, dict[str, Any]], dict[str, int], dict[str, list[str]], dict[str, int]]:
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list")
    if not isinstance(capacities, dict) or not capacities:
        raise ValueError("capacities must be a non-empty mapping")

    caps = {str(k): int(v) for k, v in capacities.items()}
    for k, v in caps.items():
        if v < 1:
            raise ValueError(f"capacity for pool '{k}' must be >= 1")

    by_id: dict[str, dict[str, Any]] = {}
    adj: dict[str, list[str]] = {}
    indeg: dict[str, int] = {}
    for raw in tasks:
        if not isinstance(raw, dict) or not raw.get("id"):
            raise ValueError("each task requires a non-empty id")
        tid = str(raw["id"])
        if tid in by_id:
            raise ValueError(f"duplicate task id: {tid}")
        dur = max(1, int(raw.get("duration", 1)))
        reqs = {str(rk): int(rv) for rk, rv in (raw.get("requires") or {}).items() if int(rv) > 0}
        for rk, rv in reqs.items():
            if rk not in caps:
                raise ValueError(f"task '{tid}' requires unknown pool '{rk}'")
            if rv > caps[rk]:
                raise ValueError(f"task '{tid}' requires {rv} units of '{rk}' exceeding capacity {caps[rk]}")
        by_id[tid] = {"id": tid, "duration": dur, "deps": [str(d) for d in raw.get("deps", [])], "requires": reqs}
        adj[tid] = []
        indeg[tid] = 0

    for tid, node in by_id.items():
        for dep in node["deps"]:
            if dep not in by_id:
                raise ValueError(f"task '{tid}' references unknown dep '{dep}'")
            adj[dep].append(tid)
            indeg[tid] += 1

    tmp_in = dict(indeg)
    q = deque(tid for tid, d in tmp_in.items() if d == 0)
    seen = 0
    while q:
        cur = q.popleft()
        seen += 1
        for nxt in adj[cur]:
            tmp_in[nxt] -= 1
            if tmp_in[nxt] == 0:
                q.append(nxt)
    if seen != len(by_id):
        raise ValueError("DAG contains a dependency cycle")
    return by_id, caps, adj, indeg


def _solve_rcpsp(tasks: Any, capacities: Any, rule: str = "critical_path") -> dict[str, Any]:
    if rule not in _RULES:
        raise ValueError(f"priority_rule must be one of {_RULES}")
    by_id, caps, adj, indeg = _parse_graph(tasks, capacities)

    cp_memo: dict[str, int] = {}

    def _cp(tid: str) -> int:
        if tid in cp_memo:
            return cp_memo[tid]
        best = max((_cp(ch) for ch in adj[tid]), default=0)
        cp_memo[tid] = by_id[tid]["duration"] + best
        return cp_memo[tid]

    for tid in by_id:
        _cp(tid)

    remaining_deps = dict(indeg)
    unscheduled = set(by_id.keys())
    usage: dict[str, dict[int, int]] = {pool: {} for pool in caps}
    start_times: dict[str, int] = {}
    end_times: dict[str, int] = {}

    while unscheduled:
        eligible = [tid for tid in unscheduled if remaining_deps[tid] == 0]
        if rule == "critical_path":
            eligible.sort(key=lambda t: (-cp_memo[t], -by_id[t]["duration"], t))
        elif rule == "shortest_first":
            eligible.sort(key=lambda t: (by_id[t]["duration"], -cp_memo[t], t))
        else:
            eligible.sort(key=lambda t: (-sum(by_id[t]["requires"].values()), -cp_memo[t], t))

        chosen = eligible[0]
        node = by_id[chosen]
        earliest = max((end_times[d] for d in node["deps"]), default=0)
        dur = node["duration"]
        reqs = node["requires"]

        t = earliest
        while True:
            fits = True
            for tick in range(t, t + dur):
                for pool, need in reqs.items():
                    if usage[pool].get(tick, 0) + need > caps[pool]:
                        fits = False
                        break
                if not fits:
                    break
            if fits:
                break
            t += 1

        for tick in range(t, t + dur):
            for pool, need in reqs.items():
                usage[pool][tick] = usage[pool].get(tick, 0) + need

        start_times[chosen] = t
        end_times[chosen] = t + dur
        unscheduled.remove(chosen)
        for nxt in adj[chosen]:
            remaining_deps[nxt] -= 1

    makespan = max(end_times.values(), default=0)
    schedule = [
        {"id": tid, "start": start_times[tid], "end": end_times[tid], "duration": by_id[tid]["duration"], "requires": by_id[tid]["requires"]}
        for tid in sorted(by_id.keys(), key=lambda x: (start_times[x], x))
    ]
    return {"priority_rule": rule, "makespan": makespan, "task_count": len(by_id), "schedule": schedule, "_usage": usage, "_caps": caps}


def schedule_rcpsp(args: dict[str, Any]) -> dict[str, Any]:
    """Schedule a DAG under multi-pool resource constraints."""
    res = _solve_rcpsp(args.get("tasks"), args.get("capacities"), str(args.get("priority_rule", "critical_path")))
    return {k: v for k, v in res.items() if not k.startswith("_")}


def compare_priority_rules(args: dict[str, Any]) -> dict[str, Any]:
    """Compare all three priority heuristics and return the lowest-makespan winner."""
    runs = []
    for rule in _RULES:
        res = _solve_rcpsp(args.get("tasks"), args.get("capacities"), rule)
        runs.append({"priority_rule": rule, "makespan": res["makespan"]})
    runs.sort(key=lambda r: (r["makespan"], r["priority_rule"]))
    return {"best_rule": runs[0]["priority_rule"], "best_makespan": runs[0]["makespan"], "comparison": runs}


def analyze_pool_utilization(args: dict[str, Any]) -> dict[str, Any]:
    """Compute per-pool utilization, peak demand, and saturation tick counts."""
    res = _solve_rcpsp(args.get("tasks"), args.get("capacities"), "critical_path")
    makespan = max(1, res["makespan"])
    usage = res["_usage"]
    caps = res["_caps"]
    pools: dict[str, dict[str, Any]] = {}
    for pool, cap in sorted(caps.items()):
        used_map = usage[pool]
        total_used = sum(used_map.values())
        peak = max(used_map.values(), default=0)
        saturated_ticks = sum(1 for v in used_map.values() if v >= cap)
        pools[pool] = {
            "capacity": cap,
            "peak_used": peak,
            "avg_utilization": round(total_used / (cap * makespan), 4),
            "saturated_ticks": saturated_ticks,
            "saturation_ratio": round(saturated_ticks / makespan, 4),
        }
    bottleneck = max(pools.items(), key=lambda kv: (kv[1]["avg_utilization"], kv[1]["saturated_ticks"]))[0]
    return {"makespan": res["makespan"], "bottleneck_pool": bottleneck, "pools": pools}


def suggest_capacity_upgrade(args: dict[str, Any]) -> dict[str, Any]:
    """Evaluate makespan improvement from upgrading each pool by increment units."""
    inc = max(1, int(args.get("increment", 1)))
    base = _solve_rcpsp(args.get("tasks"), args.get("capacities"), "critical_path")
    base_ms = base["makespan"]
    caps = dict(base["_caps"])
    options: list[dict[str, Any]] = []
    for pool in sorted(caps.keys()):
        trial_caps = dict(caps)
        trial_caps[pool] += inc
        trial = _solve_rcpsp(args.get("tasks"), trial_caps, "critical_path")
        saved = base_ms - trial["makespan"]
        options.append(
            {
                "pool": pool,
                "new_capacity": trial_caps[pool],
                "new_makespan": trial["makespan"],
                "time_saved": saved,
                "speedup_pct": round((saved / base_ms) * 100.0, 2) if base_ms > 0 else 0.0,
            }
        )
    options.sort(key=lambda o: (-o["time_saved"], o["pool"]))
    return {"base_makespan": base_ms, "recommended_pool": options[0]["pool"] if options and options[0]["time_saved"] > 0 else None, "options": options}


def audit_resource_plan(args: dict[str, Any]) -> dict[str, Any]:
    """Audit resource-constrained DAG plan for feasibility and saturation risks."""
    util = analyze_pool_utilization(args)
    findings: list[dict[str, str]] = []
    score = 100
    for pool, info in util["pools"].items():
        if info["saturation_ratio"] > 0.7:
            findings.append({"severity": "high", "issue": f"heavy_saturation:{pool}", "detail": f"{pool} saturated {info['saturation_ratio'] * 100:.1f}% of makespan"})
            score -= 22
        elif info["avg_utilization"] < 0.2:
            findings.append({"severity": "low", "issue": f"underutilized:{pool}", "detail": f"{pool} avg utilization is {info['avg_utilization']}"})
            score -= 8
    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {"score": score, "grade": grade, "bottleneck_pool": util["bottleneck_pool"], "finding_count": len(findings), "findings": findings}


_DISPATCH = {
    "schedule_rcpsp": schedule_rcpsp,
    "compare_priority_rules": compare_priority_rules,
    "analyze_pool_utilization": analyze_pool_utilization,
    "suggest_capacity_upgrade": suggest_capacity_upgrade,
    "audit_resource_plan": audit_resource_plan,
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
