"""Pure-Python 2-SAT, Horn-SAT, DPLL CNF, DIMACS parser, and MAX-SAT solver."""

from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from typing import Any, Sequence

PLUGIN_ID = "superai-sat-cdcl-lite"

Clause = list[int]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "solve_2sat",
        "description": "Solve 2-SAT in linear time using Kosaraju SCCs on the implication graph.",
        "input_schema": {
            "type": "object",
            "properties": {
                "clauses": {"type": "array"},
                "dimacs": {"type": "string"},
            },
        },
    },
    {
        "name": "solve_horn_sat",
        "description": "Solve Horn-SAT (at most one positive literal per clause) via unit propagation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "clauses": {"type": "array"},
                "dimacs": {"type": "string"},
            },
        },
    },
    {
        "name": "solve_cnf",
        "description": "Solve general CNF using DPLL with unit propagation and pure literals.",
        "input_schema": {
            "type": "object",
            "properties": {
                "clauses": {"type": "array"},
                "dimacs": {"type": "string"},
                "max_decisions": {"type": "integer", "default": 50000},
            },
        },
    },
    {
        "name": "maxsat_greedy",
        "description": "Find high-satisfaction assignment via greedy + 1-flip local search.",
        "input_schema": {
            "type": "object",
            "properties": {
                "clauses": {"type": "array"},
                "dimacs": {"type": "string"},
                "weights": {"type": "array"},
            },
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_dimacs(text: str) -> tuple[list[Clause], int]:
    clauses: list[Clause] = []
    num_vars = 0
    cur: list[int] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("c"):
            continue
        if line.startswith("p"):
            parts = line.split()
            if len(parts) >= 3 and parts[1] == "cnf":
                num_vars = max(num_vars, int(parts[2]))
            continue
        if line.startswith("%"):
            break
        for tok in line.split():
            lit = int(tok)
            if lit == 0:
                clauses.append(cur)
                cur = []
            else:
                num_vars = max(num_vars, abs(lit))
                cur.append(lit)
    if cur:
        clauses.append(cur)
    return clauses, num_vars


def _parse_cnf(args: dict[str, Any]) -> tuple[list[Clause], list[int]]:
    if args.get("dimacs") is not None:
        if not isinstance(args["dimacs"], str):
            raise ValueError("dimacs must be a string")
        clauses, declared = _parse_dimacs(args["dimacs"])
        var_set = {abs(lit) for cl in clauses for lit in cl}
        if declared > 0 and not var_set:
            var_set = set(range(1, declared + 1))
        return clauses, sorted(var_set)

    raw = args.get("clauses")
    if not isinstance(raw, list):
        raise ValueError("provide either 'clauses' (list of int lists) or 'dimacs' text")
    clauses = []
    var_set = set()
    for idx, cl in enumerate(raw):
        if not isinstance(cl, list):
            raise ValueError(f"clauses[{idx}] must be a list of non-zero integers")
        parsed_cl: list[int] = []
        for lit in cl:
            if isinstance(lit, bool) or not isinstance(lit, int) or lit == 0:
                raise ValueError(f"clauses[{idx}] literals must be non-zero integers")
            parsed_cl.append(lit)
            var_set.add(abs(lit))
        clauses.append(parsed_cl)
    return clauses, sorted(var_set)


def _verify_model(clauses: Sequence[Clause], assign: dict[int, bool]) -> bool:
    for cl in clauses:
        if not any((assign.get(abs(lit), False) if lit > 0 else not assign.get(abs(lit), False)) for lit in cl):
            return False
    return True


def _fmt_assign(assign: dict[int, bool]) -> dict[str, bool]:
    return {str(k): v for k, v in sorted(assign.items())}


def _lit_to_node(lit: int, idx_map: dict[int, int]) -> int:
    v = idx_map[abs(lit)]
    return (2 * v) if lit > 0 else (2 * v + 1)


def _tool_solve_2sat(args: dict[str, Any]) -> dict[str, Any]:
    clauses, vars_sorted = _parse_cnf(args)
    for idx, cl in enumerate(clauses):
        if len(cl) == 0:
            return {"satisfiable": False, "assignment": None, "scc_count": 0, "reason": f"empty clause at {idx}"}
        if len(cl) > 2:
            raise ValueError(f"clause {idx} has {len(cl)} literals; 2-SAT requires length <= 2")

    n = len(vars_sorted)
    idx_map = {v: i for i, v in enumerate(vars_sorted)}
    total_nodes = 2 * n
    adj: list[list[int]] = [[] for _ in range(total_nodes)]
    radj: list[list[int]] = [[] for _ in range(total_nodes)]

    def _add_imp(u: int, v: int) -> None:
        adj[u].append(v)
        radj[v].append(u)

    for cl in clauses:
        a = cl[0]
        b = cl[1] if len(cl) == 2 else cl[0]
        na = _lit_to_node(-a, idx_map)
        nb = _lit_to_node(-b, idx_map)
        pa = _lit_to_node(a, idx_map)
        pb = _lit_to_node(b, idx_map)
        _add_imp(na, pb)
        _add_imp(nb, pa)

    # Iterative Kosaraju
    visited = [False] * total_nodes
    order: list[int] = []
    for start in range(total_nodes):
        if visited[start]:
            continue
        stack: list[tuple[int, int]] = [(start, 0)]
        visited[start] = True
        while stack:
            u, pos = stack[-1]
            if pos < len(adj[u]):
                stack[-1] = (u, pos + 1)
                w = adj[u][pos]
                if not visited[w]:
                    visited[w] = True
                    stack.append((w, 0))
            else:
                order.append(u)
                stack.pop()

    comp = [-1] * total_nodes
    cid = 0
    for start in reversed(order):
        if comp[start] != -1:
            continue
        q: deque[int] = deque([start])
        comp[start] = cid
        while q:
            u = q.popleft()
            for w in radj[u]:
                if comp[w] == -1:
                    comp[w] = cid
                    q.append(w)
        cid += 1

    assign: dict[int, bool] = {}
    for i, var in enumerate(vars_sorted):
        if comp[2 * i] == comp[2 * i + 1]:
            return {
                "satisfiable": False,
                "assignment": None,
                "var_count": n,
                "clause_count": len(clauses),
                "scc_count": cid,
                "conflict_var": var,
            }
        # In Kosaraju reverse-order IDs, larger cid comes later in topological order
        assign[var] = comp[2 * i] > comp[2 * i + 1]

    return {
        "satisfiable": True,
        "verified": _verify_model(clauses, assign),
        "var_count": n,
        "clause_count": len(clauses),
        "scc_count": cid,
        "assignment": _fmt_assign(assign),
    }


def _tool_horn_sat(args: dict[str, Any]) -> dict[str, Any]:
    clauses, vars_sorted = _parse_cnf(args)
    for idx, cl in enumerate(clauses):
        positives = [lit for lit in cl if lit > 0]
        if len(positives) > 1:
            raise ValueError(f"clause {idx} has {len(positives)} positive literals; not a Horn clause")

    assign = {v: False for v in vars_sorted}
    forced_true: set[int] = set()
    changed = True
    propagations = 0
    while changed:
        changed = False
        for cl in clauses:
            if not cl:
                return {"satisfiable": False, "assignment": None, "propagations": propagations}
            # Check if any negative literal is already False (i.e. var is False) -> clause satisfied
            sat = False
            pos_lit: int | None = None
            for lit in cl:
                if lit < 0:
                    if not assign[abs(lit)]:
                        sat = True
                        break
                else:
                    pos_lit = lit
            if sat:
                continue
            if pos_lit is None:
                return {"satisfiable": False, "assignment": None, "propagations": propagations}
            if not assign[pos_lit]:
                assign[pos_lit] = True
                forced_true.add(pos_lit)
                propagations += 1
                changed = True

    return {
        "satisfiable": True,
        "verified": _verify_model(clauses, assign),
        "propagations": propagations,
        "forced_true_count": len(forced_true),
        "assignment": _fmt_assign(assign),
    }


def _unit_propagate(
    clauses: Sequence[Clause], assign: dict[int, bool]
) -> tuple[bool, dict[int, bool], int]:
    cur = dict(assign)
    props = 0
    while True:
        found_unit = False
        for cl in clauses:
            sat = False
            unassigned: list[int] = []
            for lit in cl:
                v = abs(lit)
                if v in cur:
                    val = cur[v] if lit > 0 else not cur[v]
                    if val:
                        sat = True
                        break
                else:
                    unassigned.append(lit)
            if sat:
                continue
            if not unassigned:
                return False, cur, props
            if len(unassigned) == 1:
                u = unassigned[0]
                cur[abs(u)] = u > 0
                props += 1
                found_unit = True
                break
        if not found_unit:
            return True, cur, props


def _pure_literals(clauses: Sequence[Clause], assign: dict[int, bool]) -> dict[int, bool]:
    pol: dict[int, int] = {}
    for cl in clauses:
        if any((abs(l) in assign and (assign[abs(l)] if l > 0 else not assign[abs(l)])) for l in cl):
            continue
        for lit in cl:
            v = abs(lit)
            if v in assign:
                continue
            bit = 1 if lit > 0 else 2
            pol[v] = pol.get(v, 0) | bit
    return {v: (mask == 1) for v, mask in pol.items() if mask in (1, 2)}


def _tool_solve_cnf(args: dict[str, Any]) -> dict[str, Any]:
    clauses, vars_sorted = _parse_cnf(args)
    max_decisions = int(args.get("max_decisions", 50000))
    stats = {"decisions": 0, "conflicts": 0, "propagations": 0}

    def _dpll(assign: dict[int, bool]) -> dict[int, bool] | None:
        ok, cur, props = _unit_propagate(clauses, assign)
        stats["propagations"] += props
        if not ok:
            stats["conflicts"] += 1
            return None
        pures = _pure_literals(clauses, cur)
        cur.update(pures)
        if _verify_model(clauses, cur) and all(
            any((abs(l) in cur and (cur[abs(l)] if l > 0 else not cur[abs(l)])) for l in cl) for cl in clauses
        ):
            for v in vars_sorted:
                cur.setdefault(v, False)
            return cur
        if stats["decisions"] >= max_decisions:
            return None
        pick = next((v for v in vars_sorted if v not in cur), None)
        if pick is None:
            stats["conflicts"] += 1
            return None
        stats["decisions"] += 1
        for val in (True, False):
            trial = dict(cur)
            trial[pick] = val
            res = _dpll(trial)
            if res is not None:
                return res
        return None

    model = _dpll({})
    return {
        "satisfiable": model is not None,
        "verified": _verify_model(clauses, model) if model is not None else False,
        "var_count": len(vars_sorted),
        "clause_count": len(clauses),
        "decisions": stats["decisions"],
        "conflicts": stats["conflicts"],
        "propagations": stats["propagations"],
        "assignment": _fmt_assign(model) if model is not None else None,
    }


def _tool_maxsat(args: dict[str, Any]) -> dict[str, Any]:
    clauses, vars_sorted = _parse_cnf(args)
    raw_w = args.get("weights")
    if raw_w is not None:
        if not isinstance(raw_w, list) or len(raw_w) != len(clauses):
            raise ValueError("weights length must match clause count")
        weights = [float(w) for w in raw_w]
    else:
        weights = [1.0] * len(clauses)

    # Greedy initialization by weighted polarity count
    assign: dict[int, bool] = {}
    for v in vars_sorted:
        pos_w = sum(w for cl, w in zip(clauses, weights) if v in cl)
        neg_w = sum(w for cl, w in zip(clauses, weights) if -v in cl)
        assign[v] = pos_w >= neg_w

    def _score(model: dict[int, bool]) -> tuple[int, float]:
        sat_cnt = 0
        sat_w = 0.0
        for cl, w in zip(clauses, weights):
            if any((model[abs(l)] if l > 0 else not model[abs(l)]) for l in cl):
                sat_cnt += 1
                sat_w += w
        return sat_cnt, sat_w

    cur_cnt, cur_w = _score(assign)
    flips = 0
    for _ in range(max(10, len(vars_sorted) * 4)):
        best_v = None
        best_w = cur_w
        best_cnt = cur_cnt
        for v in vars_sorted:
            assign[v] = not assign[v]
            cnt, w = _score(assign)
            assign[v] = not assign[v]
            if w > best_w + 1e-12:
                best_w = w
                best_cnt = cnt
                best_v = v
        if best_v is None:
            break
        assign[best_v] = not assign[best_v]
        cur_cnt, cur_w = best_cnt, best_w
        flips += 1

    total_w = sum(weights)
    return {
        "clause_count": len(clauses),
        "satisfied_clauses": cur_cnt,
        "all_satisfied": cur_cnt == len(clauses),
        "satisfied_weight": round(cur_w, 6),
        "total_weight": round(total_w, 6),
        "satisfaction_ratio": round(cur_w / total_w, 6) if total_w > 0 else 1.0,
        "local_flips": flips,
        "assignment": _fmt_assign(assign),
    }


_DISPATCH = {
    "solve_2sat": _tool_solve_2sat,
    "solve_horn_sat": _tool_horn_sat,
    "solve_cnf": _tool_solve_cnf,
    "maxsat_greedy": _tool_maxsat,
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
    except (ValueError, TypeError) as exc:
        return _err(name, str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="sat_cdcl_lite")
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
