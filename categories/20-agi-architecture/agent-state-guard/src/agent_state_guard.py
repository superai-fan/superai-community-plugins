"""Finite-state-machine agent workflow validator, guarded trace simulator, and Mermaid renderer."""

from __future__ import annotations

import argparse
from collections import deque
import json
import sys
from typing import Any

PLUGIN_ID = "superai-agent-state-guard"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_fsm_spec",
        "description": "Validate an agent FSM for unreachable states, dead-ends, terminal reachability, and conflicting edges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fsm": {"type": "object"},
            },
            "required": ["fsm"],
        },
    },
    {
        "name": "simulate_fsm_trace",
        "description": "Replay an event trace against an FSM definition enforcing transition legality and context guards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fsm": {"type": "object"},
                "events": {"type": "array", "items": {"type": "object"}},
                "initial_context": {"type": "object"},
            },
            "required": ["fsm", "events"],
        },
    },
    {
        "name": "compute_allowed_events",
        "description": "List legal outgoing events, target states, and guard statuses from a given state and context.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fsm": {"type": "object"},
                "current_state": {"type": "string"},
                "context": {"type": "object"},
            },
            "required": ["fsm", "current_state"],
        },
    },
    {
        "name": "render_fsm_mermaid",
        "description": "Render an agent FSM spec as a Mermaid stateDiagram-v2 diagram string.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fsm": {"type": "object"},
            },
            "required": ["fsm"],
        },
    },
]


def _normalize_fsm(fsm: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(fsm, dict):
        raise ValueError("fsm must be a JSON object")
    states = [str(s) for s in fsm.get("states", [])]
    if not states:
        raise ValueError("fsm must define a non-empty 'states' list")
    initial = str(fsm.get("initial", ""))
    terminals = [str(s) for s in fsm.get("terminals", [])]
    transitions_raw = fsm.get("transitions", [])
    if not isinstance(transitions_raw, list):
        raise ValueError("fsm 'transitions' must be a list")

    transitions: list[dict[str, Any]] = []
    for idx, t in enumerate(transitions_raw):
        if not isinstance(t, dict):
            raise ValueError(f"transition at index {idx} must be an object")
        src = str(t.get("from", ""))
        evt = str(t.get("event", ""))
        dst = str(t.get("to", ""))
        guard = t.get("guard")
        transitions.append({"from": src, "event": evt, "to": dst, "guard": guard})
    return {
        "states": states,
        "state_set": set(states),
        "initial": initial,
        "terminals": terminals,
        "terminal_set": set(terminals),
        "transitions": transitions,
    }


def _check_guard(guard: Any, context: dict[str, Any]) -> tuple[bool, str]:
    if guard is None:
        return True, "unconditional"
    if not isinstance(guard, dict):
        return False, "invalid_guard_spec"
    key = str(guard.get("key", ""))
    op = str(guard.get("op", "eq")).lower()
    expected = guard.get("value")
    if key not in context:
        return False, f"missing_context_key:{key}"
    actual = context[key]
    if op == "eq":
        ok = actual == expected
    elif op == "ne":
        ok = actual != expected
    elif op == "gt":
        ok = float(actual) > float(expected)
    elif op == "gte":
        ok = float(actual) >= float(expected)
    elif op == "lt":
        ok = float(actual) < float(expected)
    elif op == "lte":
        ok = float(actual) <= float(expected)
    elif op == "in":
        ok = isinstance(expected, list) and actual in expected
    elif op == "truthy":
        ok = bool(actual)
    else:
        return False, f"unsupported_guard_op:{op}"
    return ok, f"{key} {op} {expected!r}" if ok else f"guard_failed:{key}({actual!r}) {op} {expected!r}"


def validate_fsm_spec(fsm: dict[str, Any]) -> dict[str, Any]:
    """Audit reachability, dead-end states, terminal paths, and ambiguous transitions."""
    spec = _normalize_fsm(fsm)
    state_set = spec["state_set"]
    term_set = spec["terminal_set"]
    issues: list[dict[str, str]] = []

    if spec["initial"] not in state_set:
        issues.append({"severity": "high", "code": "invalid_initial_state", "detail": spec["initial"]})
    for t_state in sorted(term_set - state_set):
        issues.append({"severity": "high", "code": "unknown_terminal_state", "detail": t_state})

    forward: dict[str, list[str]] = {s: [] for s in state_set}
    reverse: dict[str, list[str]] = {s: [] for s in state_set}
    seen_edges: set[tuple[str, str]] = set()
    ambiguous: list[str] = []

    for tr in spec["transitions"]:
        src, evt, dst = tr["from"], tr["event"], tr["to"]
        if src not in state_set or dst not in state_set:
            issues.append({"severity": "high", "code": "unknown_transition_state", "detail": f"{src}->{dst}"})
            continue
        if not evt:
            issues.append({"severity": "medium", "code": "empty_event_name", "detail": f"{src}->{dst}"})
        if (src, evt) in seen_edges and tr["guard"] is None:
            ambiguous.append(f"{src}:{evt}")
        seen_edges.add((src, evt))
        forward[src].append(dst)
        reverse[dst].append(src)

    for amb in sorted(set(ambiguous)):
        issues.append({"severity": "medium", "code": "ambiguous_transition", "detail": amb})

    # Forward BFS from initial state.
    reachable: set[str] = set()
    if spec["initial"] in state_set:
        q: deque[str] = deque([spec["initial"]])
        reachable.add(spec["initial"])
        while q:
            cur = q.popleft()
            for nxt in forward[cur]:
                if nxt not in reachable:
                    reachable.add(nxt)
                    q.append(nxt)
    unreachable = sorted(state_set - reachable)
    for st in unreachable:
        issues.append({"severity": "medium", "code": "unreachable_state", "detail": st})

    # Reverse BFS from terminals to detect stuck/dead-end non-terminal states.
    can_finish: set[str] = set(term_set & state_set)
    rq: deque[str] = deque(can_finish)
    while rq:
        cur = rq.popleft()
        for prev in reverse[cur]:
            if prev not in can_finish:
                can_finish.add(prev)
                rq.append(prev)
    dead_ends = sorted(s for s in state_set if s not in term_set and not forward[s])
    stuck_states = sorted(s for s in (reachable - term_set) if s not in can_finish) if term_set else []
    for st in dead_ends:
        issues.append({"severity": "high", "code": "dead_end_state", "detail": st})
    for st in stuck_states:
        if st not in dead_ends:
            issues.append({"severity": "medium", "code": "cannot_reach_terminal", "detail": st})

    return {
        "plugin_id": PLUGIN_ID,
        "valid": not any(i["severity"] == "high" for i in issues),
        "state_count": len(state_set),
        "transition_count": len(spec["transitions"]),
        "reachable_states": sorted(reachable),
        "unreachable_states": unreachable,
        "dead_end_states": dead_ends,
        "cannot_reach_terminal": stuck_states,
        "issue_count": len(issues),
        "issues": issues,
    }


def compute_allowed_events(
    fsm: dict[str, Any],
    current_state: str,
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return outgoing events and guard outcomes from current_state."""
    spec = _normalize_fsm(fsm)
    if current_state not in spec["state_set"]:
        raise ValueError(f"unknown current_state: {current_state}")
    ctx = context or {}
    allowed: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []
    for tr in spec["transitions"]:
        if tr["from"] != current_state:
            continue
        ok, detail = _check_guard(tr["guard"], ctx)
        row = {"event": tr["event"], "to": tr["to"], "guard_detail": detail}
        if ok:
            allowed.append(row)
        else:
            blocked.append(row)
    return {
        "plugin_id": PLUGIN_ID,
        "current_state": current_state,
        "is_terminal": current_state in spec["terminal_set"],
        "allowed": allowed,
        "blocked_by_guard": blocked,
    }


def simulate_fsm_trace(
    fsm: dict[str, Any],
    events: list[dict[str, Any]],
    initial_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministically replay a sequence of events against FSM transitions and guards."""
    spec = _normalize_fsm(fsm)
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    cur = spec["initial"]
    ctx = dict(initial_context or {})
    steps: list[dict[str, Any]] = []
    rejected = 0

    for idx, ev_obj in enumerate(events, start=1):
        if isinstance(ev_obj, str):
            evt_name = ev_obj
            patch: dict[str, Any] = {}
        elif isinstance(ev_obj, dict):
            evt_name = str(ev_obj.get("event", ""))
            patch = ev_obj.get("context_patch", {}) if isinstance(ev_obj.get("context_patch"), dict) else {}
        else:
            raise ValueError(f"event at index {idx - 1} must be a dict or string")
        ctx.update(patch)
        candidates = [tr for tr in spec["transitions"] if tr["from"] == cur and tr["event"] == evt_name]
        chosen = None
        fail_reason = "no_matching_transition"
        for cand in candidates:
            ok, reason = _check_guard(cand["guard"], ctx)
            if ok:
                chosen = cand
                break
            fail_reason = reason
        if chosen is None:
            rejected += 1
            steps.append({"step": idx, "from": cur, "event": evt_name, "accepted": False, "to": cur, "reason": fail_reason})
        else:
            prev = cur
            cur = chosen["to"]
            steps.append({"step": idx, "from": prev, "event": evt_name, "accepted": True, "to": cur, "reason": "ok"})

    return {
        "plugin_id": PLUGIN_ID,
        "initial_state": spec["initial"],
        "final_state": cur,
        "ended_in_terminal": cur in spec["terminal_set"],
        "total_events": len(events),
        "rejected_events": rejected,
        "trace_valid": rejected == 0,
        "steps": steps,
    }


def render_fsm_mermaid(fsm: dict[str, Any]) -> dict[str, Any]:
    """Emit a clean Mermaid stateDiagram-v2 diagram for an FSM."""
    spec = _normalize_fsm(fsm)
    lines = ["stateDiagram-v2"]
    if spec["initial"]:
        lines.append(f"    [*] --> {spec['initial']}")
    for tr in spec["transitions"]:
        label = tr["event"]
        if isinstance(tr["guard"], dict) and tr["guard"].get("key"):
            label = f"{label} [{tr['guard']['key']}]"
        lines.append(f"    {tr['from']} --> {tr['to']}: {label}")
    for term in sorted(spec["terminals"]):
        lines.append(f"    {term} --> [*]")
    return {"plugin_id": PLUGIN_ID, "mermaid": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "validate_fsm_spec":
        return validate_fsm_spec(fsm=args["fsm"])
    if name == "simulate_fsm_trace":
        return simulate_fsm_trace(
            fsm=args["fsm"],
            events=args["events"],
            initial_context=args.get("initial_context"),
        )
    if name == "compute_allowed_events":
        return compute_allowed_events(
            fsm=args["fsm"],
            current_state=str(args["current_state"]),
            context=args.get("context"),
        )
    if name == "render_fsm_mermaid":
        return render_fsm_mermaid(fsm=args["fsm"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Finite-State-Machine Agent Workflow Guard CLI")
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
