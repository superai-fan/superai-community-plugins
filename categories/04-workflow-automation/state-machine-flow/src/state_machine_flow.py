"""Declarative FSM compiler and runner with guards, audit log, and Mermaid export."""

from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-state-machine-flow"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compile_fsm",
        "description": "Validate a declarative FSM definition, check reachability, and summarize states/transitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
            },
            "required": ["spec"],
        },
    },
    {
        "name": "run_fsm",
        "description": "Execute a sequence of events against a declarative FSM and return the transition audit log.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "events": {"type": "array", "items": {"type": "object"}},
                "context": {"type": "object", "default": {}},
                "start_state": {"type": "string"},
            },
            "required": ["spec", "events"],
        },
    },
    {
        "name": "export_mermaid",
        "description": "Export a declarative FSM specification as a Mermaid stateDiagram-v2 diagram.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
            },
            "required": ["spec"],
        },
    },
]


def _lookup_field(ctx: dict[str, Any], field: str) -> tuple[bool, Any]:
    cur: Any = ctx
    for part in field.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return False, None
    return True, cur


def evaluate_guard(guard: dict[str, Any] | bool | None, context: dict[str, Any]) -> bool:
    if guard is None or guard is True:
        return True
    if guard is False:
        return False
    if not isinstance(guard, dict):
        raise ValueError(f"Guard must be dict, bool, or None, got {type(guard).__name__}")
    if "and" in guard:
        return all(evaluate_guard(item, context) for item in guard["and"])
    if "or" in guard:
        return any(evaluate_guard(item, context) for item in guard["or"])
    if "not" in guard:
        return not evaluate_guard(guard["not"], context)

    field = str(guard.get("field", ""))
    op = str(guard.get("op", "eq"))
    target = guard.get("value")
    exists, actual = _lookup_field(context, field)
    if op == "exists":
        return exists if target is None else (exists == bool(target))
    if not exists:
        return op == "ne" and target is not None
    if op == "eq":
        return actual == target
    if op == "ne":
        return actual != target
    if op == "gt":
        return actual > target
    if op == "gte":
        return actual >= target
    if op == "lt":
        return actual < target
    if op == "lte":
        return actual <= target
    if op == "in":
        return actual in (target or [])
    raise ValueError(f"Unsupported guard operator: {op!r}")


def compile_fsm_spec(spec: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(spec, dict):
        raise ValueError("spec must be an object")
    raw_states = spec.get("states", [])
    states = [str(s).strip() for s in raw_states if str(s).strip()]
    if not states:
        raise ValueError("spec.states must be a non-empty list")
    state_set = set(states)
    initial = str(spec.get("initial", "")).strip()
    if initial not in state_set:
        raise ValueError(f"Initial state {initial!r} is not declared in states")

    terminals = [str(s).strip() for s in spec.get("terminals", [])]
    for term in terminals:
        if term not in state_set:
            raise ValueError(f"Terminal state {term!r} is not declared in states")

    transitions = spec.get("transitions", [])
    if not isinstance(transitions, list):
        raise ValueError("spec.transitions must be a list")

    adj: dict[str, list[str]] = {s: [] for s in states}
    normalized: list[dict[str, Any]] = []
    for idx, tr in enumerate(transitions):
        src = str(tr.get("from", "")).strip()
        dst = str(tr.get("to", "")).strip()
        ev = str(tr.get("event", "")).strip()
        if not ev:
            raise ValueError(f"Transition #{idx} missing event name")
        if src != "*" and src not in state_set:
            raise ValueError(f"Transition #{idx} references unknown source state {src!r}")
        if dst not in state_set:
            raise ValueError(f"Transition #{idx} references unknown target state {dst!r}")
        sources = states if src == "*" else [src]
        for s in sources:
            adj[s].append(dst)
        normalized.append(
            {
                "from": src,
                "event": ev,
                "to": dst,
                "guard": tr.get("guard"),
                "guard_label": str(tr.get("guard_label", "")),
                "actions": tr.get("actions", []),
            }
        )

    reachable: set[str] = {initial}
    queue: deque[str] = deque([initial])
    while queue:
        cur = queue.popleft()
        for nxt in adj[cur]:
            if nxt not in reachable:
                reachable.add(nxt)
                queue.append(nxt)

    unreachable = sorted(state_set - reachable)
    inferred_terminals = sorted(s for s in states if not adj[s])
    return {
        "valid": True,
        "initial": initial,
        "states": states,
        "terminals": terminals or inferred_terminals,
        "transition_count": len(normalized),
        "unreachable_states": unreachable,
        "transitions": normalized,
    }


def _apply_actions(actions: list[dict[str, Any]], context: dict[str, Any]) -> None:
    for act in actions:
        kind = str(act.get("op", ""))
        key = str(act.get("field", ""))
        if not key:
            continue
        if kind == "set":
            context[key] = act.get("value")
        elif kind == "inc":
            delta = act.get("value", 1)
            context[key] = context.get(key, 0) + delta
        elif kind == "delete":
            context.pop(key, None)
        else:
            raise ValueError(f"Unsupported transition action op: {kind!r}")


def run_fsm_events(
    spec: dict[str, Any],
    events: list[dict[str, Any]],
    context: dict[str, Any] | None = None,
    start_state: str | None = None,
) -> dict[str, Any]:
    compiled = compile_fsm_spec(spec)
    current = start_state or compiled["initial"]
    if current not in compiled["states"]:
        raise ValueError(f"start_state {current!r} is not declared in states")
    ctx = dict(context or {})
    audit: list[dict[str, Any]] = []
    accepted = 0
    rejected = 0

    for idx, ev_obj in enumerate(events):
        ev_name = str(ev_obj.get("event", "")).strip()
        merged_ctx = dict(ctx)
        if isinstance(ev_obj.get("data"), dict):
            merged_ctx.update(ev_obj["data"])

        matched_tr: dict[str, Any] | None = None
        guard_failed = False
        for tr in compiled["transitions"]:
            if tr["event"] == ev_name and (tr["from"] == current or tr["from"] == "*"):
                if evaluate_guard(tr["guard"], merged_ctx):
                    matched_tr = tr
                    break
                guard_failed = True

        if matched_tr is None:
            rejected += 1
            reason = "guard_rejected" if guard_failed else "no_matching_transition"
            audit.append({"step": idx + 1, "event": ev_name, "from": current, "to": current, "accepted": False, "reason": reason})
            continue

        prev = current
        ctx = merged_ctx
        _apply_actions(matched_tr["actions"], ctx)
        current = matched_tr["to"]
        accepted += 1
        audit.append({"step": idx + 1, "event": ev_name, "from": prev, "to": current, "accepted": True, "reason": "ok"})

    return {
        "final_state": current,
        "is_terminal": current in compiled["terminals"],
        "context": ctx,
        "accepted_count": accepted,
        "rejected_count": rejected,
        "audit_log": audit,
    }


def export_state_mermaid(spec: dict[str, Any]) -> str:
    compiled = compile_fsm_spec(spec)
    lines = ["stateDiagram-v2", f"    [*] --> {compiled['initial']}"]
    for tr in compiled["transitions"]:
        label = tr["event"]
        if tr["guard_label"]:
            label = f"{label} [{tr['guard_label']}]"
        elif tr["guard"] is not None:
            label = f"{label} [guard]"
        src = tr["from"]
        if src == "*":
            for s in compiled["states"]:
                lines.append(f"    {s} --> {tr['to']} : {label}")
        else:
            lines.append(f"    {src} --> {tr['to']} : {label}")
    for term in compiled["terminals"]:
        lines.append(f"    {term} --> [*]")
    return "\n".join(lines)


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    try:
        if tool_name == "compile_fsm":
            res = compile_fsm_spec(args.get("spec", {}))
            res_public = {k: v for k, v in res.items() if k != "transitions"}
            return {"ok": True, "result": res_public}
        if tool_name == "run_fsm":
            res = run_fsm_events(
                spec=args.get("spec", {}),
                events=args.get("events", []),
                context=args.get("context", {}),
                start_state=args.get("start_state"),
            )
            return {"ok": True, "result": res}
        if tool_name == "export_mermaid":
            return {"ok": True, "result": {"mermaid": export_state_mermaid(args.get("spec", {}))}}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="State Machine Flow plugin CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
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
