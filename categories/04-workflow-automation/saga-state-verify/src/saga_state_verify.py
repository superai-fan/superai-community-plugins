"""Pure-stdlib FSM and Petri-net-lite workflow verifier."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict, deque
from typing import Any

PLUGIN_ID = "superai-saga-state-verify"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "verify_fsm",
        "description": "Verify FSM reachability, deadlocks, livelock traps, and terminal reachability.",
        "input_schema": {
            "type": "object",
            "required": ["initial", "terminals", "transitions"],
            "properties": {
                "states": {"type": "array"},
                "initial": {"type": "string"},
                "terminals": {"type": "array"},
                "transitions": {"type": "array"},
            },
        },
    },
    {
        "name": "check_trace_invariant",
        "description": "Replay an event sequence on an FSM and check forbidden states and completion.",
        "input_schema": {
            "type": "object",
            "required": ["initial", "transitions", "events"],
            "properties": {
                "initial": {"type": "string"},
                "terminals": {"type": "array"},
                "forbidden_states": {"type": "array"},
                "transitions": {"type": "array"},
                "events": {"type": "array"},
            },
        },
    },
    {
        "name": "verify_petri_net",
        "description": "Explore Petri-net markings for deadlocks and boundedness within step limits.",
        "input_schema": {
            "type": "object",
            "required": ["initial_marking", "transitions"],
            "properties": {
                "initial_marking": {"type": "object"},
                "transitions": {"type": "array"},
                "max_markings": {"type": "integer"},
                "token_bound": {"type": "integer"},
                "target_place": {"type": "string"},
            },
        },
    },
    {
        "name": "find_trap_sccs",
        "description": "Identify strongly connected components with no exit path to terminal states.",
        "input_schema": {
            "type": "object",
            "required": ["initial", "terminals", "transitions"],
            "properties": {
                "initial": {"type": "string"},
                "terminals": {"type": "array"},
                "transitions": {"type": "array"},
            },
        },
    },
    {
        "name": "audit_fsm_readiness",
        "description": "Score workflow FSM safety, liveness, and completeness.",
        "input_schema": {
            "type": "object",
            "required": ["initial", "terminals", "transitions"],
            "properties": {
                "states": {"type": "array"},
                "initial": {"type": "string"},
                "terminals": {"type": "array"},
                "transitions": {"type": "array"},
            },
        },
    },
]


def _build_fsm_graph(args: dict[str, Any]) -> tuple[str, set[str], set[str], dict[str, list[str]], dict[str, list[str]]]:
    initial = str(args.get("initial", "")).strip()
    if not initial:
        raise ValueError("initial state is required")
    terminals = {str(t) for t in (args.get("terminals") or [])}
    raw_tx = args.get("transitions")
    if not isinstance(raw_tx, list):
        raise ValueError("transitions must be a list")

    all_nodes: set[str] = {initial} | terminals | {str(s) for s in (args.get("states") or [])}
    fwd: dict[str, list[str]] = defaultdict(list)
    rev: dict[str, list[str]] = defaultdict(list)
    for idx, tx in enumerate(raw_tx):
        if not isinstance(tx, dict) or "from" not in tx or "to" not in tx:
            raise ValueError(f"transitions[{idx}] requires 'from' and 'to'")
        src, dst = str(tx["from"]), str(tx["to"])
        all_nodes.add(src)
        all_nodes.add(dst)
        if dst not in fwd[src]:
            fwd[src].append(dst)
        if src not in rev[dst]:
            rev[dst].append(src)
    return initial, terminals, all_nodes, fwd, rev


def _bfs(starts: set[str], adj: dict[str, list[str]]) -> set[str]:
    visited = set(starts)
    q = deque(starts)
    while q:
        cur = q.popleft()
        for nxt in adj.get(cur, []):
            if nxt not in visited:
                visited.add(nxt)
                q.append(nxt)
    return visited


def _tarjan_sccs(nodes: set[str], fwd: dict[str, list[str]]) -> list[list[str]]:
    ctx: dict[str, Any] = {"index": 0, "indices": {}, "lowlink": {}, "stack": [], "on_stack": set(), "sccs": []}

    def _strong(v: str) -> None:
        ctx["indices"][v] = ctx["index"]
        ctx["lowlink"][v] = ctx["index"]
        ctx["index"] += 1
        ctx["stack"].append(v)
        ctx["on_stack"].add(v)
        for w in fwd.get(v, []):
            if w not in ctx["indices"]:
                _strong(w)
                ctx["lowlink"][v] = min(ctx["lowlink"][v], ctx["lowlink"][w])
            elif w in ctx["on_stack"]:
                ctx["lowlink"][v] = min(ctx["lowlink"][v], ctx["indices"][w])
        if ctx["lowlink"][v] == ctx["indices"][v]:
            comp: list[str] = []
            while True:
                w = ctx["stack"].pop()
                ctx["on_stack"].remove(w)
                comp.append(w)
                if w == v:
                    break
            ctx["sccs"].append(sorted(comp))

    for n in sorted(nodes):
        if n not in ctx["indices"]:
            _strong(n)
    return ctx["sccs"]


def verify_fsm(args: dict[str, Any]) -> dict[str, Any]:
    """Check FSM reachability, deadlocks, unreachable terminals, and livelock traps."""
    initial, terminals, nodes, fwd, rev = _build_fsm_graph(args)
    reachable = _bfs({initial}, fwd)
    can_finish = _bfs(terminals, rev)

    unreachable_nodes = sorted(nodes - reachable)
    unreachable_terminals = sorted(terminals - reachable)
    deadlocks = sorted(n for n in reachable if n not in terminals and not fwd.get(n))
    cannot_reach_terminal = sorted(n for n in reachable if n not in can_finish and n not in deadlocks)

    valid = not (deadlocks or cannot_reach_terminal or unreachable_terminals)
    return {
        "valid": valid,
        "node_count": len(nodes),
        "reachable_count": len(reachable),
        "unreachable_states": unreachable_nodes,
        "unreachable_terminals": unreachable_terminals,
        "deadlock_states": deadlocks,
        "livelock_trap_states": cannot_reach_terminal,
    }


def find_trap_sccs(args: dict[str, Any]) -> dict[str, Any]:
    """Return strongly connected components unable to exit to any terminal."""
    initial, terminals, nodes, fwd, rev = _build_fsm_graph(args)
    reachable = _bfs({initial}, fwd)
    can_finish = _bfs(terminals, rev)
    sccs = _tarjan_sccs(reachable, fwd)
    traps = [
        comp
        for comp in sccs
        if not any(n in can_finish for n in comp)
        and (len(comp) > 1 or any(comp[0] in fwd.get(comp[0], []) for _ in [0]))
    ]
    return {"trap_count": len(traps), "trap_sccs": traps}


def check_trace_invariant(args: dict[str, Any]) -> dict[str, Any]:
    """Replay events across an FSM and check forbidden states and terminal completion."""
    initial = str(args.get("initial", "")).strip()
    if not initial:
        raise ValueError("initial is required")
    terminals = {str(t) for t in (args.get("terminals") or [])}
    forbidden = {str(f) for f in (args.get("forbidden_states") or [])}
    raw_tx = args.get("transitions")
    events = args.get("events")
    if not isinstance(raw_tx, list) or not isinstance(events, list):
        raise ValueError("transitions and events must be lists")

    tx_map: dict[tuple[str, str], str] = {}
    for tx in raw_tx:
        tx_map[(str(tx["from"]), str(tx.get("event", "")))] = str(tx["to"])

    cur = initial
    path = [cur]
    invalid_event: str | None = None
    violated_forbidden: str | None = None
    if cur in forbidden:
        violated_forbidden = cur

    for ev in events:
        key = (cur, str(ev))
        if key not in tx_map:
            invalid_event = f"{cur} --({ev})--> ?"
            break
        cur = tx_map[key]
        path.append(cur)
        if cur in forbidden:
            violated_forbidden = cur
            break

    reached_terminal = cur in terminals if terminals else None
    passed = invalid_event is None and violated_forbidden is None and (reached_terminal is not False)
    return {
        "passed": passed,
        "final_state": cur,
        "reached_terminal": reached_terminal,
        "invalid_transition": invalid_event,
        "forbidden_state_hit": violated_forbidden,
        "path": path,
    }


def verify_petri_net(args: dict[str, Any]) -> dict[str, Any]:
    """Explore bounded Petri-net markings for deadlocks and token bounds."""
    init_raw = args.get("initial_marking")
    transitions = args.get("transitions")
    if not isinstance(init_raw, dict) or not isinstance(transitions, list):
        raise ValueError("initial_marking must be a mapping and transitions a list")
    max_markings = max(1, int(args.get("max_markings", 200)))
    token_bound = max(1, int(args.get("token_bound", 10)))
    target_place = args.get("target_place")

    places = set(str(k) for k in init_raw.keys())
    norm_tx: list[dict[str, Any]] = []
    for tx in transitions:
        inp = {str(k): int(v) for k, v in (tx.get("inputs") or {}).items()}
        out = {str(k): int(v) for k, v in (tx.get("outputs") or {}).items()}
        places |= set(inp.keys()) | set(out.keys())
        norm_tx.append({"name": str(tx.get("name", "t")), "inputs": inp, "outputs": out})
    place_order = sorted(places)

    def _encode(m: dict[str, int]) -> tuple[int, ...]:
        return tuple(m.get(p, 0) for p in place_order)

    init_dict = {p: int(init_raw.get(p, 0)) for p in place_order}
    init_key = _encode(init_dict)
    visited: set[tuple[int, ...]] = {init_key}
    q: deque[tuple[int, ...]] = deque([init_key])
    dead_markings: list[dict[str, int]] = []
    unbounded = False
    target_reachable = False

    while q and len(visited) <= max_markings:
        cur = q.popleft()
        m_dict = dict(zip(place_order, cur))
        if target_place and m_dict.get(str(target_place), 0) > 0:
            target_reachable = True
        enabled = [tx for tx in norm_tx if all(m_dict[p] >= cnt for p, cnt in tx["inputs"].items())]
        if not enabled:
            dead_markings.append({p: c for p, c in m_dict.items() if c > 0})
            continue
        for tx in enabled:
            nxt = dict(m_dict)
            for p, cnt in tx["inputs"].items():
                nxt[p] -= cnt
            for p, cnt in tx["outputs"].items():
                nxt[p] += cnt
                if nxt[p] > token_bound:
                    unbounded = True
            key = _encode(nxt)
            if key not in visited and len(visited) < max_markings:
                visited.add(key)
                q.append(key)

    return {
        "markings_explored": len(visited),
        "bounded": not unbounded,
        "token_bound": token_bound,
        "deadlock_count": len(dead_markings),
        "dead_markings": dead_markings[:10],
        "target_reachable": target_reachable if target_place else None,
    }


def audit_fsm_readiness(args: dict[str, Any]) -> dict[str, Any]:
    """Audit an FSM specification and assign a pass/warn/fail score."""
    res = verify_fsm(args)
    findings: list[dict[str, str]] = []
    score = 100
    if res["deadlock_states"]:
        findings.append({"severity": "high", "issue": "deadlocks", "detail": f"deadlock states: {res['deadlock_states']}"})
        score -= 35
    if res["livelock_trap_states"]:
        findings.append({"severity": "high", "issue": "livelock_traps", "detail": f"trap states: {res['livelock_trap_states']}"})
        score -= 30
    if res["unreachable_terminals"]:
        findings.append({"severity": "high", "issue": "unreachable_terminals", "detail": f"unreachable terminals: {res['unreachable_terminals']}"})
        score -= 25
    if res["unreachable_states"]:
        findings.append({"severity": "low", "issue": "unreachable_states", "detail": f"unreachable states: {res['unreachable_states']}"})
        score -= 8
    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {"score": score, "grade": grade, "finding_count": len(findings), "findings": findings, "verification": res}


_DISPATCH = {
    "verify_fsm": verify_fsm,
    "check_trace_invariant": check_trace_invariant,
    "verify_petri_net": verify_petri_net,
    "find_trap_sccs": find_trap_sccs,
    "audit_fsm_readiness": audit_fsm_readiness,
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
