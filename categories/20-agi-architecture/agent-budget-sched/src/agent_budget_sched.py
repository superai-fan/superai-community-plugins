"""Multi-agent DAG critical-path analyzer, budget allocator, preemption simulator, and early-stop planner."""

from __future__ import annotations

import argparse
from collections import deque
import json
import sys
from typing import Any

PLUGIN_ID = "superai-agent-budget-sched"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_critical_path",
        "description": "Compute topological order, earliest/latest times, slack, and critical path for a multi-agent task DAG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}, "description": "List of {id, duration_ms, deps, tokens, priority}."},
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "allocate_budgets",
        "description": "Allocate global token and latency budgets across agent tasks respecting minimums, priorities, and critical-path weights.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "total_tokens": {"type": "integer"},
                "total_latency_ms": {"type": "integer", "default": 10000},
                "reserve_ratio": {"type": "number", "default": 0.1},
            },
            "required": ["tasks", "total_tokens"],
        },
    },
    {
        "name": "simulate_preemption",
        "description": "Simulate discrete-time multi-agent execution with bounded concurrency and priority preemption.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "max_concurrency": {"type": "integer", "default": 2},
                "tick_ms": {"type": "integer", "default": 50},
                "deadline_ms": {"type": "integer"},
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "plan_early_stop",
        "description": "Build early-stop budget checkpoints and degrade/fallback rules along a task execution order.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "token_ceiling": {"type": "integer"},
                "latency_ceiling_ms": {"type": "integer"},
                "min_quality_floor": {"type": "number", "default": 0.7},
            },
            "required": ["tasks", "token_ceiling", "latency_ceiling_ms"],
        },
    },
]


def _normalize_tasks(tasks: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], dict[str, list[str]], dict[str, list[str]]]:
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list")
    task_map: dict[str, dict[str, Any]] = {}
    for item in tasks:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"].strip():
            raise ValueError(f"invalid task entry: {item!r}")
        tid = item["id"]
        if tid in task_map:
            raise ValueError(f"duplicate task id: '{tid}'")
        dur = int(item.get("duration_ms", 100))
        if dur < 0:
            raise ValueError(f"task '{tid}' duration_ms must be non-negative")
        toks = int(item.get("tokens", 1000))
        if toks < 0:
            raise ValueError(f"task '{tid}' tokens must be non-negative")
        task_map[tid] = {
            "id": tid,
            "duration_ms": dur,
            "deps": [str(d) for d in item.get("deps", [])],
            "tokens": toks,
            "min_tokens": int(item.get("min_tokens", min(toks, max(0, toks // 2)))),
            "priority": int(item.get("priority", 5)),
            "optional": bool(item.get("optional", False)),
            "quality_value": float(item.get("quality_value", 1.0)),
            "arrival_ms": max(0, int(item.get("arrival_ms", 0))),
            "degrade_action": str(item.get("degrade_action", "use_cached_summary")),
        }

    children: dict[str, list[str]] = {tid: [] for tid in task_map}
    parents: dict[str, list[str]] = {tid: [] for tid in task_map}
    for tid, t in task_map.items():
        for dep in t["deps"]:
            if dep not in task_map:
                raise ValueError(f"task '{tid}' depends on unknown task '{dep}'")
            if dep == tid:
                raise ValueError(f"task '{tid}' cannot depend on itself")
            children[dep].append(tid)
            parents[tid].append(dep)
    return task_map, parents, children


def _topo_sort(task_map: dict[str, dict[str, Any]], parents: dict[str, list[str]], children: dict[str, list[str]]) -> list[str]:
    indeg = {tid: len(parents[tid]) for tid in task_map}
    queue: deque[str] = deque(sorted(tid for tid, deg in indeg.items() if deg == 0))
    order: list[str] = []
    while queue:
        cur = queue.popleft()
        order.append(cur)
        for nxt in sorted(children[cur]):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    if len(order) != len(task_map):
        raise ValueError("task graph contains a cycle")
    return order


def analyze_critical_path(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute earliest/latest schedule times, slack, and critical path."""
    task_map, parents, children = _normalize_tasks(tasks)
    order = _topo_sort(task_map, parents, children)

    earliest_start: dict[str, int] = {}
    earliest_finish: dict[str, int] = {}
    for tid in order:
        es = max((earliest_finish[p] for p in parents[tid]), default=0)
        earliest_start[tid] = es
        earliest_finish[tid] = es + task_map[tid]["duration_ms"]

    makespan = max(earliest_finish.values(), default=0)
    latest_finish: dict[str, int] = {}
    latest_start: dict[str, int] = {}
    for tid in reversed(order):
        lf = min((latest_start[c] for c in children[tid]), default=makespan)
        latest_finish[tid] = lf
        latest_start[tid] = lf - task_map[tid]["duration_ms"]

    schedule: list[dict[str, Any]] = []
    critical_path: list[str] = []
    for tid in order:
        slack = latest_start[tid] - earliest_start[tid]
        is_crit = slack == 0
        if is_crit:
            critical_path.append(tid)
        schedule.append(
            {
                "id": tid,
                "duration_ms": task_map[tid]["duration_ms"],
                "earliest_start_ms": earliest_start[tid],
                "earliest_finish_ms": earliest_finish[tid],
                "latest_start_ms": latest_start[tid],
                "latest_finish_ms": latest_finish[tid],
                "slack_ms": slack,
                "on_critical_path": is_crit,
            }
        )

    total_work = sum(t["duration_ms"] for t in task_map.values())
    parallelism = round(total_work / makespan, 3) if makespan > 0 else 1.0
    return {
        "plugin_id": PLUGIN_ID,
        "makespan_ms": makespan,
        "total_work_ms": total_work,
        "effective_parallelism": parallelism,
        "topological_order": order,
        "critical_path": critical_path,
        "schedule": schedule,
    }


def allocate_budgets(
    tasks: list[dict[str, Any]],
    total_tokens: int,
    total_latency_ms: int = 10000,
    reserve_ratio: float = 0.1,
) -> dict[str, Any]:
    """Allocate token and latency budgets across tasks respecting floors and critical path."""
    if total_tokens < 0 or total_latency_ms < 0:
        raise ValueError("total_tokens and total_latency_ms must be non-negative")
    if not (0.0 <= reserve_ratio < 1.0):
        raise ValueError("reserve_ratio must be in [0, 1)")

    task_map, _, _ = _normalize_tasks(tasks)
    cp = analyze_critical_path(tasks)
    crit_set = set(cp["critical_path"])

    reserve_tokens = int(total_tokens * reserve_ratio)
    distributable = max(0, total_tokens - reserve_tokens)
    total_min = sum(t["min_tokens"] for t in task_map.values())
    feasible = total_min <= distributable

    allocations: list[dict[str, Any]] = []
    if total_min > distributable and total_min > 0:
        scale = distributable / total_min
        for tid in cp["topological_order"]:
            t = task_map[tid]
            assigned = int(t["min_tokens"] * scale)
            allocations.append(
                {
                    "id": tid,
                    "allocated_tokens": assigned,
                    "min_tokens": t["min_tokens"],
                    "requested_tokens": t["tokens"],
                    "latency_budget_ms": min(t["duration_ms"], total_latency_ms),
                    "on_critical_path": tid in crit_set,
                    "underfunded": assigned < t["min_tokens"],
                }
            )
    else:
        leftover = distributable - total_min
        weights: dict[str, float] = {}
        for tid, t in task_map.items():
            headroom = max(0, t["tokens"] - t["min_tokens"])
            crit_mult = 1.35 if tid in crit_set else 1.0
            weights[tid] = max(0.1, (t["priority"] / 5.0) * crit_mult * (1.0 if headroom > 0 else 0.15))
        w_sum = sum(weights.values()) or 1.0
        used = 0
        raw_extra: dict[str, int] = {}
        for tid in cp["topological_order"]:
            share = int(round(leftover * (weights[tid] / w_sum)))
            raw_extra[tid] = share
            used += share
        diff = leftover - used
        if diff != 0 and cp["critical_path"]:
            raw_extra[cp["critical_path"][0]] = max(0, raw_extra[cp["critical_path"][0]] + diff)
        for tid in cp["topological_order"]:
            t = task_map[tid]
            assigned = t["min_tokens"] + raw_extra[tid]
            lat_budget = int(round(t["duration_ms"] * (total_latency_ms / max(1, cp["makespan_ms"])))) if cp["makespan_ms"] > 0 else t["duration_ms"]
            allocations.append(
                {
                    "id": tid,
                    "allocated_tokens": assigned,
                    "min_tokens": t["min_tokens"],
                    "requested_tokens": t["tokens"],
                    "latency_budget_ms": lat_budget,
                    "on_critical_path": tid in crit_set,
                    "underfunded": False,
                }
            )

    allocated_sum = sum(a["allocated_tokens"] for a in allocations)
    return {
        "plugin_id": PLUGIN_ID,
        "feasible": feasible,
        "total_tokens": total_tokens,
        "reserve_tokens": reserve_tokens,
        "allocated_tokens": allocated_sum,
        "unallocated_tokens": max(0, total_tokens - reserve_tokens - allocated_sum),
        "projected_makespan_ms": cp["makespan_ms"],
        "within_latency_sla": cp["makespan_ms"] <= total_latency_ms,
        "allocations": allocations,
    }


def simulate_preemption(
    tasks: list[dict[str, Any]],
    max_concurrency: int = 2,
    tick_ms: int = 50,
    deadline_ms: int | None = None,
) -> dict[str, Any]:
    """Simulate priority-preemptive scheduling with bounded concurrency."""
    if max_concurrency < 1 or tick_ms < 1:
        raise ValueError("max_concurrency and tick_ms must be positive integers")
    task_map, parents, _ = _normalize_tasks(tasks)
    _topo_sort(task_map, parents, {tid: [] for tid in task_map})  # Validate DAG.

    remaining = {tid: t["duration_ms"] for tid, t in task_map.items()}
    started: dict[str, int] = {}
    finished: dict[str, int] = {}
    preemptions: dict[str, int] = {tid: 0 for tid in task_map}
    prev_running: set[str] = set()
    timeline: list[dict[str, Any]] = []

    now = 0
    max_ticks = 2000
    ticks = 0
    while len(finished) < len(task_map) and ticks < max_ticks:
        for tid in list(remaining.keys()):
            if tid not in finished and remaining[tid] <= 0:
                finished[tid] = now

        ready = [
            tid
            for tid, t in task_map.items()
            if tid not in finished
            and t["arrival_ms"] <= now
            and all(p in finished for p in parents[tid])
        ]
        ready.sort(key=lambda tid: (-task_map[tid]["priority"], task_map[tid]["arrival_ms"], tid))
        chosen = ready[:max_concurrency]
        chosen_set = set(chosen)

        for preempted in prev_running - chosen_set:
            if preempted not in finished and remaining[preempted] > 0:
                preemptions[preempted] += 1

        for tid in chosen:
            started.setdefault(tid, now)
            remaining[tid] = max(0, remaining[tid] - tick_ms)

        if timeline and timeline[-1]["running"] == chosen:
            timeline[-1]["end_ms"] = now + tick_ms
        else:
            timeline.append({"start_ms": now, "end_ms": now + tick_ms, "running": list(chosen)})

        for tid in chosen:
            if remaining[tid] <= 0:
                finished[tid] = now + tick_ms

        prev_running = chosen_set
        now += tick_ms
        ticks += 1

    makespan = max(finished.values(), default=0)
    sla_misses = []
    if deadline_ms is not None and makespan > deadline_ms:
        sla_misses = sorted(tid for tid, end in finished.items() if end > deadline_ms)

    return {
        "plugin_id": PLUGIN_ID,
        "makespan_ms": makespan,
        "max_concurrency": max_concurrency,
        "tick_ms": tick_ms,
        "total_preemptions": sum(preemptions.values()),
        "preemptions_by_task": preemptions,
        "sla_met": (deadline_ms is None) or (makespan <= deadline_ms),
        "sla_misses": sla_misses,
        "task_windows": {
            tid: {"start_ms": started.get(tid), "finish_ms": finished.get(tid)}
            for tid in sorted(task_map.keys())
        },
        "timeline": timeline,
    }


def plan_early_stop(
    tasks: list[dict[str, Any]],
    token_ceiling: int,
    latency_ceiling_ms: int,
    min_quality_floor: float = 0.7,
) -> dict[str, Any]:
    """Generate cumulative budget checkpoints with early-stop and degrade actions."""
    if token_ceiling < 1 or latency_ceiling_ms < 1:
        raise ValueError("token_ceiling and latency_ceiling_ms must be positive")
    task_map, _, _ = _normalize_tasks(tasks)
    cp = analyze_critical_path(tasks)
    total_quality = sum(t["quality_value"] for t in task_map.values()) or 1.0

    checkpoints: list[dict[str, Any]] = []
    cum_tokens = 0
    cum_quality = 0.0
    ef_map = {row["id"]: row["earliest_finish_ms"] for row in cp["schedule"]}
    stop_at: str | None = None

    for tid in cp["topological_order"]:
        t = task_map[tid]
        proj_tokens = cum_tokens + t["tokens"]
        proj_latency = ef_map[tid]
        over_token = proj_tokens > token_ceiling
        over_latency = proj_latency > latency_ceiling_ms

        if over_token or over_latency:
            action = "skip_optional" if t["optional"] else "degrade"
            if stop_at is None and not t["optional"]:
                stop_at = tid
            reason = "token_ceiling" if over_token else "latency_ceiling"
        else:
            cum_tokens = proj_tokens
            cum_quality += t["quality_value"]
            action = "execute"
            reason = "within_budget"

        quality_ratio = round(cum_quality / total_quality, 4)
        checkpoints.append(
            {
                "id": tid,
                "action": action,
                "reason": reason,
                "cumulative_tokens": cum_tokens,
                "projected_tokens_if_run": proj_tokens,
                "projected_finish_ms": proj_latency,
                "cumulative_quality_ratio": quality_ratio,
                "meets_quality_floor": quality_ratio >= min_quality_floor,
                "degrade_action": t["degrade_action"] if action != "execute" else None,
            }
        )

    final_quality = round(cum_quality / total_quality, 4)
    return {
        "plugin_id": PLUGIN_ID,
        "token_ceiling": token_ceiling,
        "latency_ceiling_ms": latency_ceiling_ms,
        "first_stop_task": stop_at,
        "tokens_planned": cum_tokens,
        "final_quality_ratio": final_quality,
        "meets_quality_floor": final_quality >= min_quality_floor,
        "checkpoints": checkpoints,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "analyze_critical_path":
        return analyze_critical_path(tasks=args["tasks"])
    if name == "allocate_budgets":
        return allocate_budgets(
            tasks=args["tasks"],
            total_tokens=int(args["total_tokens"]),
            total_latency_ms=int(args.get("total_latency_ms", 10000)),
            reserve_ratio=float(args.get("reserve_ratio", 0.1)),
        )
    if name == "simulate_preemption":
        return simulate_preemption(
            tasks=args["tasks"],
            max_concurrency=int(args.get("max_concurrency", 2)),
            tick_ms=int(args.get("tick_ms", 50)),
            deadline_ms=int(args["deadline_ms"]) if args.get("deadline_ms") is not None else None,
        )
    if name == "plan_early_stop":
        return plan_early_stop(
            tasks=args["tasks"],
            token_ceiling=int(args["token_ceiling"]),
            latency_ceiling_ms=int(args["latency_ceiling_ms"]),
            min_quality_floor=float(args.get("min_quality_floor", 0.7)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Multi-Agent Token & Time Budget Scheduler CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
