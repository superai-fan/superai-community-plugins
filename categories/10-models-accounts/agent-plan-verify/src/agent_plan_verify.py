"""Offline pre-execution agent task-plan DAG verifier."""

from __future__ import annotations

import argparse
from collections import deque
import json
import sys
from typing import Any

PLUGIN_ID = "superai-agent-plan-verify"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "verify_plan_dag",
        "description": "Validate task dependencies, cycles, topological order, and goal coverage.",
        "inputSchema": {
            "type": "object",
            "required": ["tasks"],
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "initial_facts": {"type": "array", "items": {"type": "string"}},
                "goals": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "simulate_plan_state",
        "description": "Simulate symbolic precondition/effect state chaining over topological plan order.",
        "inputSchema": {
            "type": "object",
            "required": ["tasks"],
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "initial_facts": {"type": "array", "items": {"type": "string"}},
                "goals": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "audit_rollback_coverage",
        "description": "Audit whether side-effecting tasks declare rollback or compensation actions.",
        "inputSchema": {
            "type": "object",
            "required": ["tasks"],
            "properties": {"tasks": {"type": "array", "items": {"type": "object"}}},
        },
    },
    {
        "name": "check_plan_budget",
        "description": "Verify total cost, token, and critical-path duration caps for a task plan.",
        "inputSchema": {
            "type": "object",
            "required": ["tasks"],
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "max_cost_usd": {"type": "number"},
                "max_tokens": {"type": "integer"},
                "max_duration_ms": {"type": "number"},
            },
        },
    },
]


def _parse_tasks(raw_tasks: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_tasks, list) or not raw_tasks:
        raise ValueError("'tasks' must be a non-empty array.")
    seen: set[str] = set()
    tasks: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_tasks):
        if not isinstance(item, dict):
            raise ValueError(f"Task at index {idx} must be an object.")
        tid = str(item.get("id", "")).strip()
        if not tid:
            raise ValueError(f"Task at index {idx} missing non-empty 'id'.")
        if tid in seen:
            raise ValueError(f"Duplicate task id: {tid}")
        seen.add(tid)
        tasks.append(
            {
                **item,
                "id": tid,
                "depends_on": [str(d).strip() for d in item.get("depends_on", []) if str(d).strip()],
                "preconditions": [str(p).strip() for p in item.get("preconditions", []) if str(p).strip()],
                "effects": [str(e).strip() for e in item.get("effects", []) if str(e).strip()],
                "neg_effects": [str(e).strip() for e in item.get("neg_effects", []) if str(e).strip()],
            }
        )
    return tasks


def _build_dag(tasks: list[dict[str, Any]]) -> tuple[dict[str, list[str]], list[str], list[str], list[str]]:
    known = {t["id"] for t in tasks}
    deps: dict[str, list[str]] = {}
    rev: dict[str, list[str]] = {t["id"]: [] for t in tasks}
    missing_deps: list[str] = []

    for task in tasks:
        valid_deps: list[str] = []
        for dep in task["depends_on"]:
            if dep not in known:
                missing_deps.append(f"{task['id']}->{dep}")
            else:
                valid_deps.append(dep)
                rev[dep].append(task["id"])
        deps[task["id"]] = valid_deps

    indeg = {tid: len(dlist) for tid, dlist in deps.items()}
    queue = deque(sorted(tid for tid, deg in indeg.items() if deg == 0))
    order: list[str] = []
    while queue:
        cur = queue.popleft()
        order.append(cur)
        for nxt in rev.get(cur, []):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    cyclic = sorted(tid for tid in known if tid not in order)
    return deps, order, cyclic, missing_deps


def _tool_verify_plan_dag(args: dict[str, Any]) -> dict[str, Any]:
    tasks = _parse_tasks(args.get("tasks"))
    initial_facts = {str(f).strip() for f in args.get("initial_facts", []) if str(f).strip()}
    goals = [str(g).strip() for g in args.get("goals", []) if str(g).strip()]
    _, order, cyclic, missing_deps = _build_dag(tasks)

    produced = set(initial_facts)
    for t in tasks:
        produced.update(t["effects"])
    uncovered_goals = [g for g in goals if g not in produced]
    coverage = ((len(goals) - len(uncovered_goals)) / len(goals)) if goals else 1.0

    issues: list[str] = []
    if missing_deps:
        issues.append(f"Missing task dependencies: {', '.join(missing_deps)}.")
    if cyclic:
        issues.append(f"Circular dependency detected among: {', '.join(cyclic)}.")
    if uncovered_goals:
        issues.append(f"Goals not covered by any task effect: {', '.join(uncovered_goals)}.")

    return {
        "valid": len(issues) == 0,
        "task_count": len(tasks),
        "execution_order": order,
        "cyclic_tasks": cyclic,
        "missing_dependencies": missing_deps,
        "goal_coverage_ratio": round(coverage, 4),
        "uncovered_goals": uncovered_goals,
        "issues": issues,
    }


def _tool_simulate_plan_state(args: dict[str, Any]) -> dict[str, Any]:
    tasks = _parse_tasks(args.get("tasks"))
    state = {str(f).strip() for f in args.get("initial_facts", []) if str(f).strip()}
    goals = [str(g).strip() for g in args.get("goals", []) if str(g).strip()]
    _, order, cyclic, missing_deps = _build_dag(tasks)
    if cyclic:
        raise ValueError(f"Cannot simulate cyclic plan: {', '.join(cyclic)}")
    if missing_deps:
        raise ValueError(f"Cannot simulate plan with missing dependencies: {', '.join(missing_deps)}")

    by_id = {t["id"]: t for t in tasks}
    blocked_steps: list[dict[str, Any]] = []
    trace: list[dict[str, Any]] = []
    for tid in order:
        task = by_id[tid]
        unmet = [p for p in task["preconditions"] if p not in state]
        if unmet:
            blocked_steps.append({"task_id": tid, "unmet_preconditions": unmet})
            trace.append({"task_id": tid, "executed": False, "unmet_preconditions": unmet})
            continue
        state.difference_update(task["neg_effects"])
        state.update(task["effects"])
        trace.append({"task_id": tid, "executed": True, "added": task["effects"], "removed": task["neg_effects"]})

    unmet_goals = [g for g in goals if g not in state]
    return {
        "all_steps_executable": len(blocked_steps) == 0,
        "goals_satisfied": len(unmet_goals) == 0,
        "blocked_steps": blocked_steps,
        "unmet_goals": unmet_goals,
        "final_facts": sorted(state),
        "trace": trace,
    }


def _tool_audit_rollback_coverage(args: dict[str, Any]) -> dict[str, Any]:
    tasks = _parse_tasks(args.get("tasks"))
    side_effect_tasks = [t for t in tasks if bool(t.get("side_effect", False))]
    missing_rb: list[str] = []
    covered_rb: list[str] = []

    for task in side_effect_tasks:
        rb = str(task.get("rollback", "")).strip()
        comp = str(task.get("compensation", "")).strip()
        idemp = bool(task.get("idempotent", False))
        if rb or comp or idemp:
            covered_rb.append(task["id"])
        else:
            missing_rb.append(task["id"])

    ratio = (len(covered_rb) / len(side_effect_tasks)) if side_effect_tasks else 1.0
    return {
        "safe": len(missing_rb) == 0,
        "side_effect_count": len(side_effect_tasks),
        "covered_count": len(covered_rb),
        "coverage_ratio": round(ratio, 4),
        "covered_tasks": covered_rb,
        "missing_rollback_tasks": missing_rb,
    }


def _tool_check_plan_budget(args: dict[str, Any]) -> dict[str, Any]:
    tasks = _parse_tasks(args.get("tasks"))
    deps, order, cyclic, missing_deps = _build_dag(tasks)
    if cyclic or missing_deps:
        raise ValueError("Fix cycles and missing dependencies before checking budgets.")

    by_id = {t["id"]: t for t in tasks}
    finish_time: dict[str, float] = {}
    total_cost = 0.0
    total_tokens = 0
    seq_ms = 0.0

    for tid in order:
        task = by_id[tid]
        cost = max(0.0, float(task.get("cost_usd", 0.0)))
        toks = max(0, int(task.get("tokens", 0)))
        dur = max(0.0, float(task.get("duration_ms", 0.0)))
        total_cost += cost
        total_tokens += toks
        seq_ms += dur
        start = max((finish_time[d] for d in deps[tid]), default=0.0)
        finish_time[tid] = start + dur

    crit_ms = max(finish_time.values(), default=0.0)
    violations: list[str] = []
    if args.get("max_cost_usd") is not None and total_cost > float(args["max_cost_usd"]):
        violations.append(f"Total cost ${total_cost:.4f} exceeds max_cost_usd ${float(args['max_cost_usd']):.4f}.")
    if args.get("max_tokens") is not None and total_tokens > int(args["max_tokens"]):
        violations.append(f"Total tokens {total_tokens} exceed max_tokens {int(args['max_tokens'])}.")
    if args.get("max_duration_ms") is not None and crit_ms > float(args["max_duration_ms"]):
        violations.append(f"Critical duration {crit_ms:.1f}ms exceeds max_duration_ms {float(args['max_duration_ms']):.1f}ms.")

    return {
        "within_budget": len(violations) == 0,
        "total_cost_usd": round(total_cost, 6),
        "total_tokens": total_tokens,
        "sequential_duration_ms": round(seq_ms, 2),
        "critical_path_duration_ms": round(crit_ms, 2),
        "violations": violations,
    }


_DISPATCH = {
    "verify_plan_dag": _tool_verify_plan_dag,
    "simulate_plan_state": _tool_simulate_plan_state,
    "audit_rollback_coverage": _tool_audit_rollback_coverage,
    "check_plan_budget": _tool_check_plan_budget,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description="Agent Plan DAG Verifier CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
