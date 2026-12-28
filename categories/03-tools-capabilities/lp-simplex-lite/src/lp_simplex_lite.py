"""Pure-stdlib two-phase Simplex linear programming solver with Bland's rule."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-lp-simplex-lite"
_EPS = 1e-9

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "solve_lp",
        "description": "Solve a linear program (max/min, x >= 0) with <=, >=, and = constraints via two-phase Simplex.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sense": {"type": "string", "enum": ["max", "min"]},
                "c": {"type": "array", "items": {"type": "number"}},
                "constraints": {"type": "array", "items": {"type": "object"}},
                "var_names": {"type": "array", "items": {"type": "string"}},
                "max_iter": {"type": "integer"},
            },
            "required": ["sense", "c", "constraints"],
        },
    },
    {
        "name": "check_feasibility",
        "description": "Check whether a candidate vector x satisfies all LP constraints and compute slack.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "c": {"type": "array", "items": {"type": "number"}},
                "constraints": {"type": "array", "items": {"type": "object"}},
                "x": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["constraints", "x"],
        },
    },
    {
        "name": "sensitivity_sweep",
        "description": "Sweep one constraint's RHS value and report optimal objective and binding changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sense": {"type": "string", "enum": ["max", "min"]},
                "c": {"type": "array", "items": {"type": "number"}},
                "constraints": {"type": "array", "items": {"type": "object"}},
                "constraint_index": {"type": "integer"},
                "deltas": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["sense", "c", "constraints", "constraint_index", "deltas"],
        },
    },
    {
        "name": "solve_blend_problem",
        "description": "Solve a named resource-allocation/blending LP returning quantities and bottlenecks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sense": {"type": "string", "enum": ["max", "min"]},
                "products": {"type": "array", "items": {"type": "object"}},
                "resources": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["products", "resources"],
        },
    },
    {
        "name": "verify_duality",
        "description": "Verify weak/strong duality between primal LP objective and shadow prices.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sense": {"type": "string", "enum": ["max", "min"]},
                "c": {"type": "array", "items": {"type": "number"}},
                "constraints": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["sense", "c", "constraints"],
        },
    },
]


def _validate_lp(sense: str, c: Any, constraints: Any) -> tuple[list[float], list[dict[str, Any]]]:
    if sense not in ("max", "min"):
        raise ValueError("sense must be 'max' or 'min'")
    if not isinstance(c, list) or not c:
        raise ValueError("c must be a non-empty list of objective coefficients")
    c_vec = [float(v) for v in c]
    n = len(c_vec)
    if not isinstance(constraints, list) or not constraints:
        raise ValueError("constraints must be a non-empty list")
    norm_cons: list[dict[str, Any]] = []
    for idx, con in enumerate(constraints):
        if not isinstance(con, dict) or "a" not in con or "b" not in con:
            raise ValueError(f"Constraint {idx} must include 'a' and 'b'")
        a_vec = [float(v) for v in con["a"]]
        if len(a_vec) != n:
            raise ValueError(f"Constraint {idx} length {len(a_vec)} != variable count {n}")
        op = str(con.get("op", "<="))
        if op not in ("<=", ">=", "="):
            raise ValueError(f"Unsupported constraint op {op!r}")
        b_val = float(con["b"])
        norm_cons.append({"a": a_vec, "op": op, "b": b_val, "name": str(con.get("name", f"c{idx}"))})
    return c_vec, norm_cons


def _pivot(tab: list[list[float]], row: int, col: int) -> None:
    piv = tab[row][col]
    width = len(tab[0])
    for j in range(width):
        tab[row][j] /= piv
    for i in range(len(tab)):
        if i == row:
            continue
        fac = tab[i][col]
        if abs(fac) > _EPS:
            for j in range(width):
                tab[i][j] -= fac * tab[row][j]


def _run_simplex(tab: list[list[float]], basis: list[int], num_cols: int, max_iter: int) -> str:
    m = len(tab) - 1
    obj_row = m
    for _ in range(max_iter):
        # Bland's rule: pick smallest column index with negative reduced cost
        enter = -1
        for j in range(num_cols):
            if tab[obj_row][j] < -_EPS:
                enter = j
                break
        if enter == -1:
            return "optimal"
        leave = -1
        best_ratio = float("inf")
        for i in range(m):
            aij = tab[i][enter]
            if aij > _EPS:
                ratio = tab[i][-1] / aij
                if ratio < best_ratio - _EPS or (abs(ratio - best_ratio) <= _EPS and (leave == -1 or basis[i] < basis[leave])):
                    best_ratio = ratio
                    leave = i
        if leave == -1:
            return "unbounded"
        _pivot(tab, leave, enter)
        basis[leave] = enter
    return "iteration_limit"


def solve_lp(
    sense: str,
    c: list[float],
    constraints: list[dict[str, Any]],
    var_names: list[str] | None = None,
    max_iter: int = 500,
) -> dict[str, Any]:
    """Solve LP using two-phase Simplex (max/min, x >= 0)."""
    c_vec, norm_cons = _validate_lp(sense, c, constraints)
    n = len(c_vec)
    m = len(norm_cons)
    names = [str(var_names[i]) for i in range(n)] if var_names and len(var_names) == n else [f"x{i}" for i in range(n)]

    # Internally maximize obj_c * x
    obj_c = c_vec[:] if sense == "max" else [-v for v in c_vec]

    # Flip rows with negative RHS so all b >= 0
    rows_a: list[list[float]] = []
    rows_op: list[str] = []
    rows_b: list[float] = []
    row_flipped: list[bool] = []
    for con in norm_cons:
        a_r, op, b = con["a"][:], con["op"], con["b"]
        flipped = False
        if b < -_EPS:
            a_r = [-v for v in a_r]
            b = -b
            op = ">=" if op == "<=" else ("<=" if op == ">=" else "=")
            flipped = True
        rows_a.append(a_r)
        rows_op.append(op)
        rows_b.append(max(0.0, b))
        row_flipped.append(flipped)

    slack_idx = n
    slack_cols: list[tuple[int, float]] = []  # (col, sign)
    art_cols: list[int] = []
    row_slack_col: list[int] = [-1] * m
    row_art_col: list[int] = [-1] * m

    for i in range(m):
        if rows_op[i] == "<=":
            row_slack_col[i] = slack_idx
            slack_cols.append((slack_idx, 1.0))
            slack_idx += 1
        elif rows_op[i] == ">=":
            row_slack_col[i] = slack_idx
            slack_cols.append((slack_idx, -1.0))
            slack_idx += 1

    num_real = slack_idx
    art_start = num_real
    art_ptr = art_start
    for i in range(m):
        if rows_op[i] in (">=", "="):
            row_art_col[i] = art_ptr
            art_cols.append(art_ptr)
            art_ptr += 1

    total_vars = art_ptr
    tab = [[0.0] * (total_vars + 1) for _ in range(m + 1)]
    basis = [-1] * m
    for i in range(m):
        for j in range(n):
            tab[i][j] = rows_a[i][j]
        if row_slack_col[i] != -1:
            sc = row_slack_col[i]
            tab[i][sc] = 1.0 if rows_op[i] == "<=" else -1.0
        if row_art_col[i] != -1:
            ac = row_art_col[i]
            tab[i][ac] = 1.0
            basis[i] = ac
        else:
            basis[i] = row_slack_col[i]
        tab[i][-1] = rows_b[i]

    # Phase I if artificial variables exist
    if art_cols:
        for ac in art_cols:
            tab[m][ac] = 1.0
        for i in range(m):
            if row_art_col[i] != -1:
                for j in range(total_vars + 1):
                    tab[m][j] -= tab[i][j]
        st1 = _run_simplex(tab, basis, total_vars, max_iter)
        if st1 != "optimal" or abs(tab[m][-1]) > 1e-6:
            return {"status": "infeasible", "sense": sense, "objective": None, "solution": {}, "slacks": [], "shadow_prices": []}

        # Drive any remaining artificial variables out of basis
        for i in range(m):
            if basis[i] >= art_start:
                piv_col = next((j for j in range(num_real) if abs(tab[i][j]) > _EPS), -1)
                if piv_col != -1:
                    _pivot(tab, i, piv_col)
                    basis[i] = piv_col

    # Phase II tableau without artificial columns
    p2 = [[0.0] * (num_real + 1) for _ in range(m + 1)]
    for i in range(m):
        for j in range(num_real):
            p2[i][j] = tab[i][j]
        p2[i][-1] = tab[i][-1]
    for j in range(n):
        p2[m][j] = -obj_c[j]
    for i in range(m):
        bv = basis[i]
        if 0 <= bv < n:
            fac = p2[m][bv]
            if abs(fac) > _EPS:
                for j in range(num_real + 1):
                    p2[m][j] -= fac * p2[i][j]

    status = _run_simplex(p2, basis, num_real, max_iter)
    if status != "optimal":
        return {"status": status, "sense": sense, "objective": None, "solution": {}, "slacks": [], "shadow_prices": []}

    x = [0.0] * n
    for i in range(m):
        if 0 <= basis[i] < n:
            x[basis[i]] = max(0.0, p2[i][-1])

    obj_val = sum(c_vec[j] * x[j] for j in range(n))
    slacks: list[dict[str, Any]] = []
    shadow_prices: list[float] = []
    for i, con in enumerate(norm_cons):
        lhs = sum(con["a"][j] * x[j] for j in range(n))
        gap = con["b"] - lhs if con["op"] == "<=" else (lhs - con["b"] if con["op"] == ">=" else 0.0)
        slacks.append({
            "name": con["name"],
            "op": con["op"],
            "lhs": round(lhs, 6),
            "rhs": round(con["b"], 6),
            "slack": round(max(0.0, gap), 6),
            "binding": abs(gap) < 1e-5,
        })
        sc = row_slack_col[i]
        if sc != -1:
            sp_raw = p2[m][sc] if rows_op[i] == "<=" else -p2[m][sc]
            sp = sp_raw if sense == "max" else -sp_raw
            if row_flipped[i]:
                sp = -sp
            shadow_prices.append(round(0.0 if abs(sp) < 1e-9 else sp, 6))
        else:
            shadow_prices.append(0.0)

    return {
        "status": "optimal",
        "sense": sense,
        "objective": round(obj_val, 8),
        "solution": {names[j]: round(0.0 if abs(x[j]) < 1e-9 else x[j], 8) for j in range(n)},
        "solution_vector": [round(0.0 if abs(v) < 1e-9 else v, 8) for v in x],
        "slacks": slacks,
        "shadow_prices": shadow_prices,
        "binding_constraints": [s["name"] for s in slacks if s["binding"]],
    }


def check_feasibility(
    constraints: list[dict[str, Any]],
    x: list[float],
    c: list[float] | None = None,
) -> dict[str, Any]:
    """Check whether a candidate vector x is feasible."""
    xv = [float(v) for v in x]
    non_neg_ok = all(v >= -1e-9 for v in xv)
    details: list[dict[str, Any]] = []
    violations = 0
    for idx, con in enumerate(constraints):
        a_vec = [float(v) for v in con["a"]]
        op = str(con.get("op", "<="))
        b = float(con["b"])
        lhs = sum(a_vec[j] * xv[j] for j in range(len(xv)))
        if op == "<=":
            ok = lhs <= b + 1e-7
            slack = b - lhs
        elif op == ">=":
            ok = lhs >= b - 1e-7
            slack = lhs - b
        else:
            ok = abs(lhs - b) <= 1e-7
            slack = 0.0
        if not ok:
            violations += 1
        details.append({"name": str(con.get("name", f"c{idx}")), "lhs": round(lhs, 6), "op": op, "rhs": round(b, 6), "slack": round(slack, 6), "satisfied": ok})
    out: dict[str, Any] = {
        "feasible": non_neg_ok and violations == 0,
        "non_negative_ok": non_neg_ok,
        "violation_count": violations,
        "constraints": details,
    }
    if c is not None:
        out["objective"] = round(sum(float(ci) * xi for ci, xi in zip(c, xv)), 8)
    return out


def sensitivity_sweep(
    sense: str,
    c: list[float],
    constraints: list[dict[str, Any]],
    constraint_index: int,
    deltas: list[float],
) -> dict[str, Any]:
    """Sweep one constraint's RHS by delta offsets."""
    if not (0 <= constraint_index < len(constraints)):
        raise ValueError("constraint_index out of range")
    points: list[dict[str, Any]] = []
    for d in deltas:
        mod_cons = [dict(con) for con in constraints]
        mod_cons[constraint_index]["b"] = float(mod_cons[constraint_index]["b"]) + float(d)
        sol = solve_lp(sense, c, mod_cons)
        points.append({
            "delta": float(d),
            "rhs": mod_cons[constraint_index]["b"],
            "status": sol["status"],
            "objective": sol["objective"],
            "binding": sol.get("binding_constraints", []),
        })
    return {"constraint_index": constraint_index, "points": points}


def solve_blend_problem(
    products: list[dict[str, Any]],
    resources: list[dict[str, Any]],
    sense: str = "max",
) -> dict[str, Any]:
    """Solve a named resource-allocation/blending LP."""
    if not products or not resources:
        raise ValueError("products and resources must be non-empty lists")
    names = [str(p["name"]) for p in products]
    c_vec = [float(p["value"]) for p in products]
    cons = [
        {"name": str(r["name"]), "a": [float(p["usage"].get(r["name"], 0.0)) for p in products], "op": str(r.get("op", "<=")), "b": float(r["limit"])}
        for r in resources
    ]
    return solve_lp(sense, c_vec, cons, var_names=names)


def verify_duality(sense: str, c: list[float], constraints: list[dict[str, Any]]) -> dict[str, Any]:
    """Verify strong duality between primal objective and sum(shadow_price * rhs)."""
    sol = solve_lp(sense, c, constraints)
    if sol["status"] != "optimal":
        return {"status": sol["status"], "dual_verified": False}
    has_eq = any(con.get("op") == "=" for con in constraints)
    dual_obj = sum(sp * float(con["b"]) for sp, con in zip(sol["shadow_prices"], constraints))
    gap = abs(sol["objective"] - dual_obj)
    return {
        "status": "optimal",
        "primal_objective": sol["objective"],
        "dual_objective": round(dual_obj, 8),
        "duality_gap": round(gap, 8),
        "dual_verified": (not has_eq) and gap < 1e-4,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "solve_lp":
            res = solve_lp(
                sense=str(args["sense"]),
                c=args["c"],
                constraints=args["constraints"],
                var_names=args.get("var_names"),
                max_iter=int(args.get("max_iter", 500)),
            )
        elif tool_name == "check_feasibility":
            res = check_feasibility(constraints=args["constraints"], x=args["x"], c=args.get("c"))
        elif tool_name == "sensitivity_sweep":
            res = sensitivity_sweep(
                sense=str(args["sense"]),
                c=args["c"],
                constraints=args["constraints"],
                constraint_index=int(args["constraint_index"]),
                deltas=args["deltas"],
            )
        elif tool_name == "solve_blend_problem":
            res = solve_blend_problem(
                products=args["products"],
                resources=args["resources"],
                sense=str(args.get("sense", "max")),
            )
        elif tool_name == "verify_duality":
            res = verify_duality(sense=str(args["sense"]), c=args["c"], constraints=args["constraints"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Two-phase Simplex LP solver")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
