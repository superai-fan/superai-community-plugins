"""Pure-Python Branch-and-Bound ILP / 0-1 MIP solver with two-phase simplex LP."""

from __future__ import annotations

import argparse
import heapq
import json
import math
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-simplex-integer"
EPS = 1e-8
INT_TOL = 1e-6

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "solve_ilp",
        "description": "Solve ILP or 0-1 MIP via Branch-and-Bound with LP relaxation bounds.",
        "input_schema": {
            "type": "object",
            "properties": {
                "sense": {"type": "string", "enum": ["maximize", "minimize"], "default": "maximize"},
                "c": {"type": "array"},
                "constraints": {"type": "array", "description": "Objects {a: [...], op: '<='|'>='|'=', b: num}."},
                "int_vars": {"type": "array", "description": "Indices constrained to integers (default: all)."},
                "binary_vars": {"type": "array", "default": []},
                "max_nodes": {"type": "integer", "default": 500},
            },
            "required": ["c", "constraints"],
        },
    },
    {
        "name": "solve_relaxation",
        "description": "Solve the root continuous LP relaxation and list fractional integer variables.",
        "input_schema": {
            "type": "object",
            "properties": {
                "sense": {"type": "string", "enum": ["maximize", "minimize"], "default": "maximize"},
                "c": {"type": "array"},
                "constraints": {"type": "array"},
                "int_vars": {"type": "array"},
                "binary_vars": {"type": "array", "default": []},
            },
            "required": ["c", "constraints"],
        },
    },
    {
        "name": "verify_solution",
        "description": "Check constraint feasibility, integrality/binary rules, and objective value.",
        "input_schema": {
            "type": "object",
            "properties": {
                "sense": {"type": "string", "enum": ["maximize", "minimize"], "default": "maximize"},
                "c": {"type": "array"},
                "constraints": {"type": "array"},
                "x": {"type": "array"},
                "int_vars": {"type": "array"},
                "binary_vars": {"type": "array", "default": []},
            },
            "required": ["c", "constraints", "x"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_problem(args: dict[str, Any]) -> tuple[str, list[float], list[tuple[list[float], str, float]], list[int], list[int]]:
    sense = str(args.get("sense", "maximize"))
    if sense not in {"maximize", "minimize"}:
        raise ValueError("sense must be 'maximize' or 'minimize'")
    raw_c = args.get("c")
    if not isinstance(raw_c, list) or not raw_c:
        raise ValueError("c must be a non-empty numeric list")
    c = [float(v) for v in raw_c]
    n = len(c)

    raw_cons = args.get("constraints")
    if not isinstance(raw_cons, list):
        raise ValueError("constraints must be a list of objects")
    cons: list[tuple[list[float], str, float]] = []
    for idx, item in enumerate(raw_cons):
        if not isinstance(item, dict) or "a" not in item or "b" not in item:
            raise ValueError(f"constraints[{idx}] requires 'a', 'op', and 'b'")
        a = item["a"]
        if not isinstance(a, list) or len(a) != n:
            raise ValueError(f"constraints[{idx}].a must have length {n}")
        op = str(item.get("op", "<="))
        if op not in {"<=", ">=", "="}:
            raise ValueError(f"constraints[{idx}].op must be '<=', '>=', or '='")
        cons.append(([float(v) for v in a], op, float(item["b"])))

    raw_bin = args.get("binary_vars", [])
    bin_vars = sorted({int(i) for i in raw_bin})
    for i in bin_vars:
        if not (0 <= i < n):
            raise ValueError(f"binary_vars index {i} out of range")

    raw_int = args.get("int_vars")
    if raw_int is None:
        int_vars = list(range(n))
    else:
        int_vars = sorted({int(i) for i in raw_int} | set(bin_vars))
        for i in int_vars:
            if not (0 <= i < n):
                raise ValueError(f"int_vars index {i} out of range")
    return sense, c, cons, int_vars, bin_vars


def _simplex_pivot(tab: list[list[float]], basis: list[int], row: int, col: int) -> None:
    piv = tab[row][col]
    n_cols = len(tab[0])
    inv = 1.0 / piv
    for j in range(n_cols):
        tab[row][j] *= inv
    for i in range(len(tab)):
        if i == row:
            continue
        f = tab[i][col]
        if abs(f) > 1e-15:
            for j in range(n_cols):
                tab[i][j] -= f * tab[row][j]
    basis[row] = col


def _simplex_run(tab: list[list[float]], basis: list[int], n_vars: int, max_iter: int = 2000) -> str:
    obj_row = len(tab) - 1
    rhs_col = len(tab[0]) - 1
    for _ in range(max_iter):
        # Bland's rule for anti-cycling: pick smallest column index with negative reduced cost
        enter = -1
        for j in range(n_vars):
            if tab[obj_row][j] < -EPS:
                enter = j
                break
        if enter == -1:
            return "optimal"
        leave = -1
        best_ratio = math.inf
        for i in range(obj_row):
            aij = tab[i][enter]
            if aij > EPS:
                ratio = max(0.0, tab[i][rhs_col]) / aij
                if ratio < best_ratio - 1e-11 or (abs(ratio - best_ratio) <= 1e-11 and (leave == -1 or basis[i] < basis[leave])):
                    best_ratio = ratio
                    leave = i
        if leave == -1:
            return "unbounded"
        _simplex_pivot(tab, basis, leave, enter)
    return "iter_limit"


def _solve_lp_maximize(c_max: list[float], cons: Sequence[tuple[list[float], str, float]]) -> tuple[str, list[float], float]:
    n = len(c_max)
    norm_cons: list[tuple[list[float], str, float]] = []
    for a, op, b in cons:
        if b < 0:
            neg_a = [-v for v in a]
            flip = {">=": "<=", "<=": ">=", "=": "="}[op]
            norm_cons.append((neg_a, flip, -b))
        else:
            norm_cons.append((list(a), op, b))

    m = len(norm_cons)
    slack_idx: list[int] = []
    art_idx: list[int] = []
    cols = n
    row_meta: list[tuple[int | None, int | None, float]] = []
    for _, op, _ in norm_cons:
        if op == "<=":
            s_col = cols
            cols += 1
            slack_idx.append(s_col)
            row_meta.append((s_col, None, 1.0))
        elif op == ">=":
            s_col = cols
            cols += 1
            a_col = cols
            cols += 1
            slack_idx.append(s_col)
            art_idx.append(a_col)
            row_meta.append((s_col, a_col, -1.0))
        else:
            a_col = cols
            cols += 1
            art_idx.append(a_col)
            row_meta.append((None, a_col, 0.0))

    total_cols = cols + 1
    tab = [[0.0] * total_cols for _ in range(m + 1)]
    basis = [-1] * m
    for i, (a, _, b) in enumerate(norm_cons):
        for j in range(n):
            tab[i][j] = a[j]
        s_col, a_col, s_sign = row_meta[i]
        if s_col is not None:
            tab[i][s_col] = s_sign
        if a_col is not None:
            tab[i][a_col] = 1.0
            basis[i] = a_col
        else:
            basis[i] = s_col  # type: ignore[assignment]
        tab[i][-1] = b

    if art_idx:
        art_set = set(art_idx)
        for a_col in art_idx:
            tab[m][a_col] = 1.0
        for i, b_col in enumerate(basis):
            if b_col in art_set:
                for j in range(total_cols):
                    tab[m][j] -= tab[i][j]
        status = _simplex_run(tab, basis, cols)
        if status != "optimal" or tab[m][-1] < -1e-6:
            return ("infeasible", [], 0.0)
        # Pivot out any artificial variable remaining in basis at zero level
        for i in range(m):
            if basis[i] in art_set:
                for j in range(cols):
                    if j not in art_set and abs(tab[i][j]) > EPS:
                        _simplex_pivot(tab, basis, i, j)
                        break
        # Drop artificial columns
        keep_cols = [j for j in range(cols) if j not in art_set]
        col_remap = {old: new for new, old in enumerate(keep_cols)}
        new_cols = len(keep_cols)
        new_tab = [[tab[i][old] for old in keep_cols] + [tab[i][-1]] for i in range(m + 1)]
        new_basis = [col_remap.get(b, -1) for b in basis]
        tab, basis, cols = new_tab, new_basis, new_cols

    # Phase II objective row: minimize -c^T x
    tab[m] = [0.0] * (cols + 1)
    for j in range(n):
        tab[m][j] = -c_max[j]
    for i, b_col in enumerate(basis):
        if 0 <= b_col < n:
            coef = tab[m][b_col]
            if abs(coef) > 1e-15:
                for j in range(cols + 1):
                    tab[m][j] -= coef * tab[i][j]

    status = _simplex_run(tab, basis, cols)
    if status != "optimal":
        return (status, [], 0.0)
    x = [0.0] * n
    for i, b_col in enumerate(basis):
        if 0 <= b_col < n:
            x[b_col] = max(0.0, tab[i][-1])
    obj = sum(c_max[j] * x[j] for j in range(n))
    return ("optimal", x, obj)


def _first_fractional(x: Sequence[float], int_vars: Sequence[int]) -> tuple[int, float] | None:
    best_idx = -1
    best_dist = 0.0
    for i in int_vars:
        frac = abs(x[i] - round(x[i]))
        if frac > INT_TOL and frac > best_dist:
            best_dist = frac
            best_idx = i
    if best_idx == -1:
        return None
    return (best_idx, x[best_idx])


def _clean_solution(x: Sequence[float], int_vars: Sequence[int]) -> list[float]:
    int_set = set(int_vars)
    return [float(round(v)) if i in int_set else round(v, 9) for i, v in enumerate(x)]


def _tool_solve_ilp(args: dict[str, Any]) -> dict[str, Any]:
    sense, c, base_cons, int_vars, bin_vars = _parse_problem(args)
    max_nodes = int(args.get("max_nodes", 500))
    if max_nodes < 1 or max_nodes > 10000:
        raise ValueError("max_nodes must be between 1 and 10000")
    sign = 1.0 if sense == "maximize" else -1.0
    c_max = [sign * v for v in c]
    n = len(c)

    root_cons = list(base_cons)
    for b_idx in bin_vars:
        row = [0.0] * n
        row[b_idx] = 1.0
        root_cons.append((row, "<=", 1.0))

    root_status, root_x, root_obj_m = _solve_lp_maximize(c_max, root_cons)
    if root_status != "optimal":
        return {"status": root_status, "sense": sense, "objective": None, "x": None, "nodes_explored": 1, "nodes_pruned": 0}

    heap: list[tuple[float, int, list[tuple[list[float], str, float]]]] = []
    node_id = 0
    heapq.heappush(heap, (-root_obj_m, node_id, root_cons))
    best_obj_m = -math.inf
    best_x: list[float] | None = None
    explored = 0
    pruned = 0
    pruning_log: list[dict[str, Any]] = []

    while heap and explored < max_nodes:
        neg_bound, nid, node_cons = heapq.heappop(heap)
        upper_bound = -neg_bound
        if upper_bound <= best_obj_m + EPS:
            pruned += 1
            if len(pruning_log) < 20:
                pruning_log.append({"node": nid, "reason": "bound", "bound": round(sign * upper_bound, 6)})
            continue

        status, x_lp, obj_m = _solve_lp_maximize(c_max, node_cons)
        explored += 1
        if status != "optimal":
            pruned += 1
            if len(pruning_log) < 20:
                pruning_log.append({"node": nid, "reason": status})
            continue
        if obj_m <= best_obj_m + EPS:
            pruned += 1
            if len(pruning_log) < 20:
                pruning_log.append({"node": nid, "reason": "bound", "bound": round(sign * obj_m, 6)})
            continue

        frac_info = _first_fractional(x_lp, int_vars)
        if frac_info is None:
            best_obj_m = obj_m
            best_x = _clean_solution(x_lp, int_vars)
            continue

        var_idx, var_val = frac_info
        fl = math.floor(var_val)
        cl = math.ceil(var_val)
        e_row = [0.0] * n
        e_row[var_idx] = 1.0
        for child_cons in (node_cons + [(e_row, "<=", float(fl))], node_cons + [(e_row, ">=", float(cl))]):
            node_id += 1
            heapq.heappush(heap, (-obj_m, node_id, child_cons))

    if best_x is None:
        status = "node_limit" if heap else "infeasible"
        return {"status": status, "sense": sense, "objective": None, "x": None, "nodes_explored": explored, "nodes_pruned": pruned}

    best_obj = sign * best_obj_m
    root_obj = sign * root_obj_m
    gap = abs(root_obj - best_obj) / max(1.0, abs(best_obj))
    return {
        "status": "optimal" if not heap else "feasible_limit",
        "sense": sense,
        "objective": round(best_obj, 9),
        "x": [int(round(v)) if i in set(int_vars) else round(v, 9) for i, v in enumerate(best_x)],
        "lp_relaxation_objective": round(root_obj, 9),
        "integrality_gap_ratio": round(gap, 6),
        "nodes_explored": explored,
        "nodes_pruned": pruned,
        "pruning_log": pruning_log,
    }


def _tool_relaxation(args: dict[str, Any]) -> dict[str, Any]:
    sense, c, base_cons, int_vars, bin_vars = _parse_problem(args)
    sign = 1.0 if sense == "maximize" else -1.0
    c_max = [sign * v for v in c]
    n = len(c)
    cons = list(base_cons)
    for b_idx in bin_vars:
        row = [0.0] * n
        row[b_idx] = 1.0
        cons.append((row, "<=", 1.0))
    status, x, obj_m = _solve_lp_maximize(c_max, cons)
    if status != "optimal":
        return {"status": status, "objective": None, "x": None, "is_integral": False, "fractional_vars": []}
    fracs = [
        {"index": i, "value": round(x[i], 9)}
        for i in int_vars
        if abs(x[i] - round(x[i])) > INT_TOL
    ]
    return {
        "status": "optimal",
        "sense": sense,
        "objective": round(sign * obj_m, 9),
        "x": [round(v, 9) for v in x],
        "is_integral": len(fracs) == 0,
        "fractional_vars": fracs,
    }


def _tool_verify(args: dict[str, Any]) -> dict[str, Any]:
    sense, c, cons, int_vars, bin_vars = _parse_problem(args)
    raw_x = args.get("x")
    if not isinstance(raw_x, list) or len(raw_x) != len(c):
        raise ValueError(f"x must be a list of length {len(c)}")
    x = [float(v) for v in raw_x]
    violations: list[dict[str, Any]] = []
    for i, val in enumerate(x):
        if val < -EPS:
            violations.append({"type": "non_negativity", "var": i, "value": val})
    for i in int_vars:
        if abs(x[i] - round(x[i])) > INT_TOL:
            violations.append({"type": "integrality", "var": i, "value": x[i]})
    for i in bin_vars:
        if x[i] > 1.0 + EPS:
            violations.append({"type": "binary_upper_bound", "var": i, "value": x[i]})
    for idx, (a, op, b) in enumerate(cons):
        lhs = sum(ai * xi for ai, xi in zip(a, x))
        ok = (lhs <= b + 1e-6) if op == "<=" else ((lhs >= b - 1e-6) if op == ">=" else abs(lhs - b) <= 1e-6)
        if not ok:
            violations.append({"type": "constraint", "index": idx, "lhs": round(lhs, 6), "op": op, "rhs": b})
    return {
        "sense": sense,
        "feasible": len(violations) == 0,
        "objective": round(sum(ci * xi for ci, xi in zip(c, x)), 9),
        "violation_count": len(violations),
        "violations": violations,
    }


_DISPATCH = {
    "solve_ilp": _tool_solve_ilp,
    "solve_relaxation": _tool_relaxation,
    "verify_solution": _tool_verify,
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
    parser = argparse.ArgumentParser(prog="simplex_integer")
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
