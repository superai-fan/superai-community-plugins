"""Pure-Python Thompson NFA, subset DFA, Hopcroft minimization, and equivalence."""

from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from typing import Any, Sequence

PLUGIN_ID = "superai-automata-dfa-min"

_EPS = ""
_CONCAT = "\x01"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "regex_to_min_dfa",
        "description": "Compile a regex into NFA, subset DFA, and Hopcroft minimal DFA.",
        "input_schema": {
            "type": "object",
            "properties": {
                "regex": {"type": "string"},
            },
            "required": ["regex"],
        },
    },
    {
        "name": "test_strings",
        "description": "Match strings against a regex using its minimized DFA.",
        "input_schema": {
            "type": "object",
            "properties": {
                "regex": {"type": "string"},
                "strings": {"type": "array"},
            },
            "required": ["regex", "strings"],
        },
    },
    {
        "name": "check_equivalence",
        "description": "Decide exact language equivalence of two regexes with counterexample.",
        "input_schema": {
            "type": "object",
            "properties": {
                "regex_a": {"type": "string"},
                "regex_b": {"type": "string"},
            },
            "required": ["regex_a", "regex_b"],
        },
    },
    {
        "name": "minimize_dfa",
        "description": "Minimize an explicit DFA definition via Hopcroft refinement.",
        "input_schema": {
            "type": "object",
            "properties": {
                "states": {"type": "array"},
                "alphabet": {"type": "array"},
                "start": {"type": "string"},
                "accept": {"type": "array"},
                "transitions": {"type": "object"},
            },
            "required": ["states", "alphabet", "start", "accept", "transitions"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _tokenize_regex(pattern: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    i = 0
    while i < len(pattern):
        ch = pattern[i]
        if ch == "\\":
            if i + 1 >= len(pattern):
                raise ValueError("trailing backslash in regex")
            tokens.append(("LIT", pattern[i + 1]))
            i += 2
        elif ch in ("(", ")", "|", "*", "+", "?"):
            tokens.append((ch, ch))
            i += 1
        else:
            tokens.append(("LIT", ch))
            i += 1

    # Insert explicit concatenation markers and empty atoms for empty alternation branches
    if not tokens:
        return [("EMPTY", "")]
    out: list[tuple[str, str]] = []
    prev_kind: str | None = None
    prev_can_end = False
    for kind, val in tokens:
        if kind == "|" and (prev_kind is None or prev_kind in ("(", "|")):
            out.append(("EMPTY", ""))
        elif kind == ")" and prev_kind in ("(", "|"):
            out.append(("EMPTY", ""))
        cur_can_start = kind in ("LIT", "(")
        if prev_can_end and cur_can_start:
            out.append(("CAT", _CONCAT))
        out.append((kind, val))
        prev_kind = kind
        prev_can_end = kind in ("LIT", ")", "*", "+", "?")
    if prev_kind == "|":
        out.append(("EMPTY", ""))
    return out


def _to_postfix(tokens: Sequence[tuple[str, str]]) -> list[tuple[str, str]]:
    prec = {"|": 1, "CAT": 2, "*": 3, "+": 3, "?": 3}
    output: list[tuple[str, str]] = []
    ops: list[tuple[str, str]] = []
    for kind, val in tokens:
        if kind in ("LIT", "EMPTY"):
            output.append((kind, val))
        elif kind == "(":
            ops.append((kind, val))
        elif kind == ")":
            while ops and ops[-1][0] != "(":
                output.append(ops.pop())
            if not ops:
                raise ValueError("unmatched ')' in regex")
            ops.pop()
        elif kind in prec:
            while ops and ops[-1][0] != "(" and prec.get(ops[-1][0], 0) >= prec[kind]:
                output.append(ops.pop())
            ops.append((kind, val))
        else:
            raise ValueError(f"unexpected token: {kind}")
    while ops:
        op = ops.pop()
        if op[0] == "(":
            raise ValueError("unmatched '(' in regex")
        output.append(op)
    return output


class _NFA:
    def __init__(self) -> None:
        self.trans: list[dict[str, set[int]]] = []
        self.alphabet: set[str] = set()

    def new_state(self) -> int:
        idx = len(self.trans)
        self.trans.append({})
        return idx

    def add_edge(self, u: int, sym: str, v: int) -> None:
        if sym != _EPS:
            self.alphabet.add(sym)
        self.trans[u].setdefault(sym, set()).add(v)


def _thompson_build(pattern: str) -> tuple[_NFA, int, int]:
    tokens = _tokenize_regex(pattern)
    postfix = _to_postfix(tokens)
    nfa = _NFA()
    stack: list[tuple[int, int]] = []
    for kind, val in postfix:
        if kind == "EMPTY":
            s = nfa.new_state()
            stack.append((s, s))
        elif kind == "LIT":
            s = nfa.new_state()
            e = nfa.new_state()
            nfa.add_edge(s, val, e)
            stack.append((s, e))
        elif kind == "CAT":
            if len(stack) < 2:
                raise ValueError("invalid concatenation in regex")
            s2, e2 = stack.pop()
            s1, e1 = stack.pop()
            nfa.add_edge(e1, _EPS, s2)
            stack.append((s1, e2))
        elif kind == "|":
            if len(stack) < 2:
                raise ValueError("invalid alternation '|' in regex")
            s2, e2 = stack.pop()
            s1, e1 = stack.pop()
            s = nfa.new_state()
            e = nfa.new_state()
            nfa.add_edge(s, _EPS, s1)
            nfa.add_edge(s, _EPS, s2)
            nfa.add_edge(e1, _EPS, e)
            nfa.add_edge(e2, _EPS, e)
            stack.append((s, e))
        elif kind == "*":
            if not stack:
                raise ValueError("dangling '*' quantifier")
            s1, e1 = stack.pop()
            s = nfa.new_state()
            e = nfa.new_state()
            nfa.add_edge(s, _EPS, s1)
            nfa.add_edge(s, _EPS, e)
            nfa.add_edge(e1, _EPS, s1)
            nfa.add_edge(e1, _EPS, e)
            stack.append((s, e))
        elif kind == "+":
            if not stack:
                raise ValueError("dangling '+' quantifier")
            s1, e1 = stack.pop()
            s = nfa.new_state()
            e = nfa.new_state()
            nfa.add_edge(s, _EPS, s1)
            nfa.add_edge(e1, _EPS, s1)
            nfa.add_edge(e1, _EPS, e)
            stack.append((s, e))
        elif kind == "?":
            if not stack:
                raise ValueError("dangling '?' quantifier")
            s1, e1 = stack.pop()
            s = nfa.new_state()
            e = nfa.new_state()
            nfa.add_edge(s, _EPS, s1)
            nfa.add_edge(s, _EPS, e)
            nfa.add_edge(e1, _EPS, e)
            stack.append((s, e))
    if len(stack) != 1:
        raise ValueError("malformed regex expression")
    return nfa, stack[0][0], stack[0][1]


def _eps_closure(nfa: _NFA, states: set[int]) -> frozenset[int]:
    closure = set(states)
    stack = list(states)
    while stack:
        u = stack.pop()
        for nxt in nfa.trans[u].get(_EPS, ()):
            if nxt not in closure:
                closure.add(nxt)
                stack.append(nxt)
    return frozenset(closure)


def _nfa_to_dfa(nfa: _NFA, start: int, accept: int) -> dict[str, Any]:
    alphabet = sorted(nfa.alphabet)
    s0 = _eps_closure(nfa, {start})
    state_ids: dict[frozenset[int], int] = {s0: 0}
    queue: deque[frozenset[int]] = deque([s0])
    trans: dict[int, dict[str, int]] = {}
    accepts: set[int] = set()

    while queue:
        cur_set = queue.popleft()
        cur_id = state_ids[cur_set]
        if accept in cur_set:
            accepts.add(cur_id)
        trans[cur_id] = {}
        for sym in alphabet:
            move: set[int] = set()
            for u in cur_set:
                move.update(nfa.trans[u].get(sym, ()))
            nxt = _eps_closure(nfa, move) if move else frozenset()
            if nxt not in state_ids:
                state_ids[nxt] = len(state_ids)
                queue.append(nxt)
            trans[cur_id][sym] = state_ids[nxt]

    return {
        "n_states": len(state_ids),
        "alphabet": alphabet,
        "start": 0,
        "accept": accepts,
        "trans": trans,
    }


def _hopcroft_minimize(dfa: dict[str, Any]) -> dict[str, Any]:
    alphabet: list[str] = list(dfa["alphabet"])
    n_states: int = dfa["n_states"]
    trans: dict[int, dict[str, int]] = dfa["trans"]
    accepts: set[int] = set(dfa["accept"])
    start: int = dfa["start"]

    # Prune unreachable states first
    reachable: set[int] = {start}
    q: deque[int] = deque([start])
    while q:
        u = q.popleft()
        for sym in alphabet:
            v = trans[u].get(sym)
            if v is not None and v not in reachable:
                reachable.add(v)
                q.append(v)

    acc_r = reachable & accepts
    non_r = reachable - accepts
    partitions: list[set[int]] = [p for p in (acc_r, non_r) if p]
    if not partitions:
        return {"n_states": 1, "alphabet": alphabet, "start": 0, "accept": set(), "trans": {0: {s: 0 for s in alphabet}}}

    # Reverse transition index
    inv: dict[tuple[int, str], set[int]] = {}
    for u in reachable:
        for sym in alphabet:
            v = trans[u].get(sym)
            if v is not None:
                inv.setdefault((v, sym), set()).add(u)

    worklist: deque[frozenset[int]] = deque([frozenset(p) for p in partitions])
    while worklist:
        splitter = worklist.popleft()
        for sym in alphabet:
            x: set[int] = set()
            for st in splitter:
                x.update(inv.get((st, sym), ()))
            if not x:
                continue
            new_parts: list[set[int]] = []
            for p in partitions:
                inter = p & x
                diff = p - x
                if inter and diff:
                    new_parts.append(inter)
                    new_parts.append(diff)
                    fp = frozenset(p)
                    if fp in worklist:
                        worklist.remove(fp)
                        worklist.append(frozenset(inter))
                        worklist.append(frozenset(diff))
                    else:
                        worklist.append(frozenset(inter if len(inter) <= len(diff) else diff))
                else:
                    new_parts.append(p)
            partitions = new_parts

    # Canonical BFS numbering from start partition
    part_of: dict[int, int] = {}
    for pid, p in enumerate(partitions):
        for st in p:
            part_of[st] = pid

    start_pid = part_of[start]
    remap: dict[int, int] = {start_pid: 0}
    order_q: deque[int] = deque([start_pid])
    while order_q:
        pid = order_q.popleft()
        rep = next(iter(partitions[pid]))
        for sym in alphabet:
            nxt_st = trans[rep].get(sym)
            if nxt_st is None:
                continue
            npid = part_of[nxt_st]
            if npid not in remap:
                remap[npid] = len(remap)
                order_q.append(npid)

    min_trans: dict[int, dict[str, int]] = {}
    min_accepts: set[int] = set()
    for old_pid, new_id in remap.items():
        rep = next(iter(partitions[old_pid]))
        if rep in accepts:
            min_accepts.add(new_id)
        min_trans[new_id] = {}
        for sym in alphabet:
            nxt_st = trans[rep].get(sym)
            if nxt_st is not None:
                min_trans[new_id][sym] = remap[part_of[nxt_st]]

    return {
        "n_states": len(remap),
        "alphabet": alphabet,
        "start": 0,
        "accept": min_accepts,
        "trans": min_trans,
    }


def _compile_regex(pattern: str) -> tuple[_NFA, dict[str, Any], dict[str, Any]]:
    if not isinstance(pattern, str):
        raise ValueError("regex must be a string")
    nfa, s, e = _thompson_build(pattern)
    dfa = _nfa_to_dfa(nfa, s, e)
    min_dfa = _hopcroft_minimize(dfa)
    return nfa, dfa, min_dfa


def _dfa_to_json(dfa: dict[str, Any]) -> dict[str, Any]:
    return {
        "state_count": dfa["n_states"],
        "alphabet": dfa["alphabet"],
        "start_state": f"q{dfa['start']}",
        "accept_states": [f"q{i}" for i in sorted(dfa["accept"])],
        "transitions": {
            f"q{u}": {sym: f"q{v}" for sym, v in sorted(row.items())}
            for u, row in sorted(dfa["trans"].items())
        },
    }


def _tool_regex_to_min_dfa(args: dict[str, Any]) -> dict[str, Any]:
    pattern = args.get("regex")
    nfa, dfa, min_dfa = _compile_regex(pattern)  # type: ignore[arg-type]
    return {
        "regex": pattern,
        "nfa_states": len(nfa.trans),
        "dfa_states": dfa["n_states"],
        "min_dfa_states": min_dfa["n_states"],
        "states_saved": dfa["n_states"] - min_dfa["n_states"],
        "min_dfa": _dfa_to_json(min_dfa),
    }


def _tool_test_strings(args: dict[str, Any]) -> dict[str, Any]:
    pattern = args.get("regex")
    strings = args.get("strings")
    if not isinstance(strings, list):
        raise ValueError("strings must be a list of strings")
    _, _, min_dfa = _compile_regex(pattern)  # type: ignore[arg-type]
    trans = min_dfa["trans"]
    accepts = min_dfa["accept"]
    results: list[dict[str, Any]] = []
    for raw in strings:
        s = str(raw)
        cur = min_dfa["start"]
        trace = [f"q{cur}"]
        matched = True
        for ch in s:
            if ch not in trans[cur]:
                matched = False
                trace.append("DEAD")
                break
            cur = trans[cur][ch]
            trace.append(f"q{cur}")
        accepted = matched and cur in accepts
        results.append({"input": s, "accepted": accepted, "trace": trace})
    return {
        "regex": pattern,
        "tested_count": len(results),
        "accepted_count": sum(1 for r in results if r["accepted"]),
        "results": results,
    }


def _tool_check_equivalence(args: dict[str, Any]) -> dict[str, Any]:
    ra = args.get("regex_a")
    rb = args.get("regex_b")
    _, _, da = _compile_regex(ra)  # type: ignore[arg-type]
    _, _, db = _compile_regex(rb)  # type: ignore[arg-type]
    alpha = sorted(set(da["alphabet"]) | set(db["alphabet"]))

    q: deque[tuple[int | None, int | None, str]] = deque([(da["start"], db["start"], "")])
    seen: set[tuple[int | None, int | None]] = {(da["start"], db["start"])}
    while q:
        sa, sb, word = q.popleft()
        acc_a = (sa is not None) and (sa in da["accept"])
        acc_b = (sb is not None) and (sb in db["accept"])
        if acc_a != acc_b:
            return {
                "equivalent": False,
                "counterexample": word,
                "accepted_by_a": acc_a,
                "accepted_by_b": acc_b,
                "min_states_a": da["n_states"],
                "min_states_b": db["n_states"],
            }
        for sym in alpha:
            na = da["trans"][sa].get(sym) if sa is not None else None
            nb = db["trans"][sb].get(sym) if sb is not None else None
            key = (na, nb)
            if key not in seen:
                seen.add(key)
                q.append((na, nb, word + sym))

    return {
        "equivalent": True,
        "counterexample": None,
        "min_states_a": da["n_states"],
        "min_states_b": db["n_states"],
        "product_states_visited": len(seen),
    }


def _tool_minimize_dfa(args: dict[str, Any]) -> dict[str, Any]:
    states = args.get("states")
    alphabet = args.get("alphabet")
    start = args.get("start")
    accept = args.get("accept")
    transitions = args.get("transitions")
    if not isinstance(states, list) or not states:
        raise ValueError("states must be a non-empty list")
    if not isinstance(alphabet, list) or not isinstance(accept, list) or not isinstance(transitions, dict):
        raise ValueError("invalid DFA specification")
    s_map = {str(st): idx for idx, st in enumerate(states)}
    if str(start) not in s_map:
        raise ValueError("start state not in states")
    trans_int: dict[int, dict[str, int]] = {}
    for st in states:
        st_s = str(st)
        row = transitions.get(st_s, {})
        trans_int[s_map[st_s]] = {str(k): s_map[str(v)] for k, v in row.items() if str(v) in s_map}
    dfa = {
        "n_states": len(states),
        "alphabet": [str(a) for a in alphabet],
        "start": s_map[str(start)],
        "accept": {s_map[str(a)] for a in accept if str(a) in s_map},
        "trans": trans_int,
    }
    min_dfa = _hopcroft_minimize(dfa)
    return {
        "original_states": len(states),
        "minimized_states": min_dfa["n_states"],
        "states_saved": len(states) - min_dfa["n_states"],
        "min_dfa": _dfa_to_json(min_dfa),
    }


_DISPATCH = {
    "regex_to_min_dfa": _tool_regex_to_min_dfa,
    "test_strings": _tool_test_strings,
    "check_equivalence": _tool_check_equivalence,
    "minimize_dfa": _tool_minimize_dfa,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return the standard SuperAI envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return _err(str(name), f"Unknown tool: {name}")
    if args is not None and not isinstance(args, dict):
        return _err(name, "args must be a JSON object")
    try:
        return _ok(name, handler(args or {}))
    except (ValueError, TypeError, KeyError) as exc:
        return _err(name, str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="automata_dfa_min")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps(_err(parsed.tool, f"Invalid JSON args: {exc}"), ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
