"""Clean-room STRIPS/GOAP goal-oriented action planner with A*/BFS search, replanning diff, and Mermaid export."""

from __future__ import annotations

import argparse
from collections import deque
import heapq
import json
import sys
from typing import Any

PLUGIN_ID = "superai-world-state-planner"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "plan_actions",
        "description": "Find a valid action sequence from initial_state to goal using A* or BFS symbolic planning.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "initial_state": {"type": "object", "description": "Key-value symbolic world state."},
                "goal": {"type": "object", "description": "Desired predicate key-value assignments."},
                "actions": {"type": "array", "items": {"type": "object"}, "description": "Action specs with name, cost, pre (preconditions), eff (effects)."},
                "algorithm": {"type": "string", "enum": ["astar", "bfs"], "default": "astar"},
                "max_expansions": {"type": "integer", "default": 5000},
            },
            "required": ["initial_state", "goal", "actions"],
        },
    },
    {
        "name": "replan_diff",
        "description": "Replan from a new runtime state and diff against the previous plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "previous_plan": {"type": "array", "items": {"type": "string"}},
                "new_state": {"type": "object"},
                "goal": {"type": "object"},
                "actions": {"type": "array", "items": {"type": "object"}},
                "algorithm": {"type": "string", "enum": ["astar", "bfs"], "default": "astar"},
            },
            "required": ["previous_plan", "new_state", "goal", "actions"],
        },
    },
    {
        "name": "validate_plan",
        "description": "Simulate an explicit action name sequence against initial_state and check preconditions and goal.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "initial_state": {"type": "object"},
                "goal": {"type": "object"},
                "actions": {"type": "array", "items": {"type": "object"}},
                "plan": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["initial_state", "goal", "actions", "plan"],
        },
    },
    {
        "name": "render_plan_mermaid",
        "description": "Render a plan trace as a Mermaid flowchart showing action costs and state deltas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plan_result": {"type": "object", "description": "Output from plan_actions or validate_plan."},
                "direction": {"type": "string", "enum": ["TD", "LR"], "default": "LR"},
            },
            "required": ["plan_result"],
        },
    },
]


def _freeze_state(state: dict[str, Any]) -> tuple[tuple[str, Any], ...]:
    items = []
    for k, v in state.items():
        if isinstance(v, (dict, list)):
            items.append((str(k), json.dumps(v, sort_keys=True, ensure_ascii=False)))
        else:
            items.append((str(k), v))
    return tuple(sorted(items, key=lambda pair: pair[0]))


def _normalize_actions(actions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(actions, list) or not actions:
        raise ValueError("actions must be a non-empty list")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in actions:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"].strip():
            raise ValueError(f"invalid action definition: {item!r}")
        name = item["name"].strip()
        if name in seen:
            raise ValueError(f"duplicate action name: '{name}'")
        seen.add(name)
        cost = float(item.get("cost", 1.0))
        if cost < 0:
            raise ValueError(f"action '{name}' cost must be non-negative")
        pre = item.get("pre", item.get("preconditions", {}))
        eff = item.get("eff", item.get("effects", {}))
        delete_keys = item.get("delete", [])
        if not isinstance(pre, dict) or not isinstance(eff, dict):
            raise ValueError(f"action '{name}' pre and eff must be objects")
        normalized.append(
            {
                "name": name,
                "cost": cost,
                "pre": dict(pre),
                "eff": dict(eff),
                "delete": [str(k) for k in delete_keys] if isinstance(delete_keys, list) else [],
            }
        )
    return normalized


def _satisfies(state: dict[str, Any], predicates: dict[str, Any]) -> bool:
    for key, expected in predicates.items():
        if expected is None:
            if key in state:
                return False
        elif state.get(key) != expected:
            return False
    return True


def _apply_action(state: dict[str, Any], action: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    nxt = dict(state)
    deltas: dict[str, Any] = {}
    for del_key in action["delete"]:
        if del_key in nxt:
            nxt.pop(del_key, None)
            deltas[del_key] = None
    for key, val in action["eff"].items():
        if val is None:
            if key in nxt:
                nxt.pop(key, None)
                deltas[key] = None
        elif nxt.get(key) != val:
            nxt[key] = val
            deltas[key] = val
    return nxt, deltas


def _heuristic(state: dict[str, Any], goal: dict[str, Any], min_cost: float) -> float:
    unmet = 0
    for key, expected in goal.items():
        if expected is None:
            if key in state:
                unmet += 1
        elif state.get(key) != expected:
            unmet += 1
    return unmet * max(0.0, min_cost)


def _reconstruct_trace(
    came_from: dict[tuple[tuple[str, Any], ...], tuple[tuple[tuple[str, Any], ...] | None, dict[str, Any] | None, dict[str, Any]]],
    goal_key: tuple[tuple[str, Any], ...],
    actions_map: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    cur: tuple[tuple[str, Any], ...] | None = goal_key
    while cur is not None:
        prev, action, deltas = came_from[cur]
        if action is not None:
            steps.append(
                {
                    "action": action["name"],
                    "cost": action["cost"],
                    "deltas": deltas,
                    "state_after": dict(cur),
                }
            )
        cur = prev
    steps.reverse()
    for idx, step in enumerate(steps, start=1):
        step["step"] = idx
    return steps


def plan_actions(
    initial_state: dict[str, Any],
    goal: dict[str, Any],
    actions: list[dict[str, Any]],
    algorithm: str = "astar",
    max_expansions: int = 5000,
) -> dict[str, Any]:
    """Compute a symbolic action plan from initial_state to goal using A* or BFS."""
    if not isinstance(initial_state, dict) or not isinstance(goal, dict):
        raise ValueError("initial_state and goal must be objects")
    if algorithm not in {"astar", "bfs"}:
        raise ValueError("algorithm must be 'astar' or 'bfs'")
    if max_expansions < 1:
        raise ValueError("max_expansions must be positive")

    norm_actions = _normalize_actions(actions)
    actions_map = {a["name"]: a for a in norm_actions}
    start_state = dict(initial_state)
    start_key = _freeze_state(start_state)

    if _satisfies(start_state, goal):
        return {
            "plugin_id": PLUGIN_ID,
            "found": True,
            "algorithm": algorithm,
            "expanded_nodes": 0,
            "total_cost": 0.0,
            "plan": [],
            "trace": [],
            "final_state": start_state,
        }

    expansions = 0
    if algorithm == "bfs":
        queue: deque[tuple[tuple[tuple[str, Any], ...], dict[str, Any], float]] = deque([(start_key, start_state, 0.0)])
        came_from_bfs: dict[tuple[tuple[str, Any], ...], tuple[tuple[tuple[str, Any], ...] | None, dict[str, Any] | None, dict[str, Any]]] = {
            start_key: (None, None, {})
        }
        while queue and expansions < max_expansions:
            cur_key, cur_state, cur_cost = queue.popleft()
            expansions += 1
            for action in norm_actions:
                if not _satisfies(cur_state, action["pre"]):
                    continue
                nxt_state, deltas = _apply_action(cur_state, action)
                nxt_key = _freeze_state(nxt_state)
                if nxt_key in came_from_bfs:
                    continue
                came_from_bfs[nxt_key] = (cur_key, action, deltas)
                nxt_cost = round(cur_cost + action["cost"], 4)
                if _satisfies(nxt_state, goal):
                    trace = _reconstruct_trace(came_from_bfs, nxt_key, actions_map)
                    return {
                        "plugin_id": PLUGIN_ID,
                        "found": True,
                        "algorithm": "bfs",
                        "expanded_nodes": expansions,
                        "total_cost": nxt_cost,
                        "plan": [s["action"] for s in trace],
                        "trace": trace,
                        "final_state": nxt_state,
                    }
                queue.append((nxt_key, nxt_state, nxt_cost))
    else:
        min_cost = min(a["cost"] for a in norm_actions)
        counter = 0
        heap: list[tuple[float, float, int, tuple[tuple[str, Any], ...], dict[str, Any]]] = [
            (_heuristic(start_state, goal, min_cost), 0.0, counter, start_key, start_state)
        ]
        g_scores: dict[tuple[tuple[str, Any], ...], float] = {start_key: 0.0}
        came_from_a: dict[tuple[tuple[str, Any], ...], tuple[tuple[tuple[str, Any], ...] | None, dict[str, Any] | None, dict[str, Any]]] = {
            start_key: (None, None, {})
        }
        while heap and expansions < max_expansions:
            _, g_val, _, cur_key, cur_state = heapq.heappop(heap)
            if g_val > g_scores.get(cur_key, float("inf")):
                continue
            expansions += 1
            if _satisfies(cur_state, goal):
                trace = _reconstruct_trace(came_from_a, cur_key, actions_map)
                return {
                    "plugin_id": PLUGIN_ID,
                    "found": True,
                    "algorithm": "astar",
                    "expanded_nodes": expansions,
                    "total_cost": round(g_val, 4),
                    "plan": [s["action"] for s in trace],
                    "trace": trace,
                    "final_state": cur_state,
                }
            for action in norm_actions:
                if not _satisfies(cur_state, action["pre"]):
                    continue
                nxt_state, deltas = _apply_action(cur_state, action)
                nxt_key = _freeze_state(nxt_state)
                tentative_g = round(g_val + action["cost"], 4)
                if tentative_g < g_scores.get(nxt_key, float("inf")):
                    g_scores[nxt_key] = tentative_g
                    came_from_a[nxt_key] = (cur_key, action, deltas)
                    counter += 1
                    f_val = tentative_g + _heuristic(nxt_state, goal, min_cost)
                    heapq.heappush(heap, (f_val, tentative_g, counter, nxt_key, nxt_state))

    return {
        "plugin_id": PLUGIN_ID,
        "found": False,
        "algorithm": algorithm,
        "expanded_nodes": expansions,
        "total_cost": None,
        "plan": [],
        "trace": [],
        "final_state": None,
        "reason": "max_expansions_reached" if expansions >= max_expansions else "goal_unreachable",
    }


def replan_diff(
    previous_plan: list[str],
    new_state: dict[str, Any],
    goal: dict[str, Any],
    actions: list[dict[str, Any]],
    algorithm: str = "astar",
) -> dict[str, Any]:
    """Replan from new_state and compute differences from previous_plan."""
    fresh = plan_actions(new_state, goal, actions, algorithm=algorithm)
    old_set = [str(a) for a in previous_plan]
    new_list = fresh["plan"]

    norm_actions = {a["name"]: a for a in _normalize_actions(actions)}
    old_cost = round(sum(norm_actions[a]["cost"] for a in old_set if a in norm_actions), 4)
    new_cost = fresh["total_cost"]

    retained = [a for a in new_list if a in old_set]
    dropped = [a for a in old_set if a not in new_list]
    inserted = [a for a in new_list if a not in old_set]

    return {
        "plugin_id": PLUGIN_ID,
        "replanned_found": fresh["found"],
        "previous_plan": old_set,
        "new_plan": new_list,
        "retained_actions": retained,
        "dropped_actions": dropped,
        "inserted_actions": inserted,
        "previous_estimated_cost": old_cost,
        "new_cost": new_cost,
        "cost_delta": round(new_cost - old_cost, 4) if new_cost is not None else None,
        "plan_changed": old_set != new_list,
        "trace": fresh["trace"],
    }


def validate_plan(
    initial_state: dict[str, Any],
    goal: dict[str, Any],
    actions: list[dict[str, Any]],
    plan: list[str],
) -> dict[str, Any]:
    """Simulate an explicit action sequence checking preconditions and final goal."""
    actions_map = {a["name"]: a for a in _normalize_actions(actions)}
    state = dict(initial_state)
    trace: list[dict[str, Any]] = []
    total_cost = 0.0

    for idx, act_name in enumerate(plan, start=1):
        action = actions_map.get(act_name)
        if action is None:
            return {
                "plugin_id": PLUGIN_ID,
                "valid": False,
                "failed_step": idx,
                "reason": f"unknown action '{act_name}'",
                "trace": trace,
                "final_state": state,
            }
        if not _satisfies(state, action["pre"]):
            return {
                "plugin_id": PLUGIN_ID,
                "valid": False,
                "failed_step": idx,
                "reason": f"preconditions not satisfied for '{act_name}'",
                "missing_preconditions": {k: v for k, v in action["pre"].items() if state.get(k) != v},
                "trace": trace,
                "final_state": state,
            }
        state, deltas = _apply_action(state, action)
        total_cost = round(total_cost + action["cost"], 4)
        trace.append({"step": idx, "action": act_name, "cost": action["cost"], "deltas": deltas, "state_after": dict(state)})

    goal_met = _satisfies(state, goal)
    return {
        "plugin_id": PLUGIN_ID,
        "valid": goal_met,
        "goal_met": goal_met,
        "total_cost": total_cost,
        "plan": list(plan),
        "trace": trace,
        "final_state": state,
        "unmet_goals": {k: v for k, v in goal.items() if (k in state if v is None else state.get(k) != v)},
    }


def _safe_id(name: str) -> str:
    return "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in name)


def render_plan_mermaid(plan_result: dict[str, Any], direction: str = "LR") -> dict[str, Any]:
    """Render a plan trace as a Mermaid flowchart."""
    if direction not in {"TD", "LR"}:
        raise ValueError("direction must be 'TD' or 'LR'")
    trace = plan_result.get("trace", [])
    lines = [f"flowchart {direction}", '    start_state(["Initial State"])']
    prev_id = "start_state"
    for step in trace:
        sid = f"s{step.get('step', 0)}_{_safe_id(str(step.get('action', 'act')))}"
        cost = step.get("cost", 1)
        deltas = step.get("deltas", {})
        delta_label = ", ".join(f"{k}={v}" for k, v in sorted(deltas.items())) if deltas else "noop"
        label = f"{step.get('action')} (cost={cost})".replace('"', "'")
        lines.append(f'    {sid}["{label}"]')
        lines.append(f'    {prev_id} -->|"{delta_label.replace(chr(34), chr(39))}"| {sid}')
        prev_id = sid
    lines.append('    goal_state(("Goal State"))')
    lines.append(f"    {prev_id} --> goal_state")
    return {
        "plugin_id": PLUGIN_ID,
        "direction": direction,
        "step_count": len(trace),
        "mermaid": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "plan_actions":
        return plan_actions(
            initial_state=args["initial_state"],
            goal=args["goal"],
            actions=args["actions"],
            algorithm=str(args.get("algorithm", "astar")),
            max_expansions=int(args.get("max_expansions", 5000)),
        )
    if name == "replan_diff":
        return replan_diff(
            previous_plan=args["previous_plan"],
            new_state=args["new_state"],
            goal=args["goal"],
            actions=args["actions"],
            algorithm=str(args.get("algorithm", "astar")),
        )
    if name == "validate_plan":
        return validate_plan(
            initial_state=args["initial_state"],
            goal=args["goal"],
            actions=args["actions"],
            plan=args["plan"],
        )
    if name == "render_plan_mermaid":
        return render_plan_mermaid(
            plan_result=args["plan_result"],
            direction=str(args.get("direction", "LR")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="STRIPS / GOAP Goal-State Action Planner CLI")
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
