"""Pure-Python transportation cost optimizer (NW, Least-Cost, VAM, MODI)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-simplex-transport"
EPS = 1e-9

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "solve_transport",
        "description": "Solve optimal transportation plan using NW/Least-Cost/VAM + MODI stepping-stone.",
        "input_schema": {
            "type": "object",
            "properties": {
                "supply": {"type": "array"},
                "demand": {"type": "array"},
                "costs": {"type": "array"},
                "method": {"type": "string", "enum": ["vam", "least_cost", "northwest"], "default": "vam"},
                "max_iter": {"type": "integer", "default": 500},
            },
            "required": ["supply", "demand", "costs"],
        },
    },
    {
        "name": "compare_initializers",
        "description": "Compare NW-corner, least-cost, and VAM initial costs against MODI optimal.",
        "input_schema": {
            "type": "object",
            "properties": {
                "supply": {"type": "array"},
                "demand": {"type": "array"},
                "costs": {"type": "array"},
            },
            "required": ["supply", "demand", "costs"],
        },
    },
    {
        "name": "balance_problem",
        "description": "Inspect supply/demand balance and return dummy source/sink padding.",
        "input_schema": {
            "type": "object",
            "properties": {
                "supply": {"type": "array"},
                "demand": {"type": "array"},
                "costs": {"type": "array"},
            },
            "required": ["supply", "demand", "costs"],
        },
    },
    {
        "name": "evaluate_plan",
        "description": "Check feasibility and compute total cost of a shipment matrix.",
        "input_schema": {
            "type": "object",
            "properties": {
                "supply": {"type": "array"},
                "demand": {"type": "array"},
                "costs": {"type": "array"},
                "shipments": {"type": "array"},
            },
            "required": ["supply", "demand", "costs", "shipments"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_vec(raw: Any, label: str) -> list[float]:
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"{label} must be a non-empty list of non-negative numbers")
    out: list[float] = []
    for i, x in enumerate(raw):
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            raise ValueError(f"{label}[{i}] must be numeric")
        fv = float(x)
        if not math.isfinite(fv) or fv < 0:
            raise ValueError(f"{label}[{i}] must be finite and >= 0")
        out.append(fv)
    return out


def _parse_mat(raw: Any, rows: int, cols: int, label: str) -> list[list[float]]:
    if not isinstance(raw, list) or len(raw) != rows:
        raise ValueError(f"{label} must have {rows} rows")
    out: list[list[float]] = []
    for i, row in enumerate(raw):
        if not isinstance(row, list) or len(row) != cols:
            raise ValueError(f"{label}[{i}] must have {cols} columns")
        parsed: list[float] = []
        for j, x in enumerate(row):
            if isinstance(x, bool) or not isinstance(x, (int, float)):
                raise ValueError(f"{label}[{i}][{j}] must be numeric")
            fv = float(x)
            if not math.isfinite(fv):
                raise ValueError(f"{label}[{i}][{j}] must be finite")
            parsed.append(fv)
        out.append(parsed)
    return out


def _balance(
    supply: list[float], demand: list[float], costs: list[list[float]]
) -> tuple[list[float], list[float], list[list[float]], str | None, float]:
    s_tot = sum(supply)
    d_tot = sum(demand)
    sup = list(supply)
    dem = list(demand)
    c_mat = [row[:] for row in costs]
    if abs(s_tot - d_tot) <= EPS:
        return sup, dem, c_mat, None, 0.0
    if s_tot > d_tot:
        diff = s_tot - d_tot
        dem.append(diff)
        for row in c_mat:
            row.append(0.0)
        return sup, dem, c_mat, "dummy_demand", diff
    diff = d_tot - s_tot
    sup.append(diff)
    c_mat.append([0.0] * len(dem))
    return sup, dem, c_mat, "dummy_supply", diff


def _plan_cost(alloc: list[list[float]], costs: list[list[float]]) -> float:
    return sum(alloc[i][j] * costs[i][j] for i in range(len(alloc)) for j in range(len(alloc[0])))


def _init_northwest(sup: list[float], dem: list[float]) -> tuple[list[list[float]], set[tuple[int, int]]]:
    m, n = len(sup), len(dem)
    s, d = sup[:], dem[:]
    alloc = [[0.0] * n for _ in range(m)]
    basis: set[tuple[int, int]] = set()
    i = j = 0
    while i < m and j < n:
        qty = min(s[i], d[j])
        alloc[i][j] = qty
        basis.add((i, j))
        s[i] -= qty
        d[j] -= qty
        if i == m - 1 and j == n - 1:
            break
        if s[i] <= EPS and i < m - 1:
            i += 1
        else:
            j += 1
    return alloc, _complete_basis(basis, m, n)


def _init_least_cost(
    sup: list[float], dem: list[float], costs: list[list[float]]
) -> tuple[list[list[float]], set[tuple[int, int]]]:
    m, n = len(sup), len(dem)
    s, d = sup[:], dem[:]
    alloc = [[0.0] * n for _ in range(m)]
    basis: set[tuple[int, int]] = set()
    active_r = [True] * m
    active_c = [True] * n
    while any(active_r) and any(active_c):
        best = min(
            ((costs[i][j], i, j) for i in range(m) if active_r[i] for j in range(n) if active_c[j]),
            default=None,
        )
        if best is None:
            break
        _, r, c = best
        qty = min(s[r], d[c])
        alloc[r][c] = qty
        basis.add((r, c))
        s[r] -= qty
        d[c] -= qty
        if s[r] <= EPS and sum(active_r) > 1:
            active_r[r] = False
        elif d[c] <= EPS and sum(active_c) > 1:
            active_c[c] = False
        else:
            active_r[r] = False
            active_c[c] = False
    return alloc, _complete_basis(basis, m, n)


def _init_vam(
    sup: list[float], dem: list[float], costs: list[list[float]]
) -> tuple[list[list[float]], set[tuple[int, int]]]:
    m, n = len(sup), len(dem)
    s, d = sup[:], dem[:]
    alloc = [[0.0] * n for _ in range(m)]
    basis: set[tuple[int, int]] = set()
    active_r = [True] * m
    active_c = [True] * n

    while any(active_r) and any(active_c):
        rows = [i for i in range(m) if active_r[i]]
        cols = [j for j in range(n) if active_c[j]]
        if len(rows) == 1 and len(cols) == 1:
            r, c = rows[0], cols[0]
            alloc[r][c] = min(s[r], d[c])
            basis.add((r, c))
            break

        best_pen = -1.0
        pick_r = rows[0]
        pick_c = cols[0]
        for r in rows:
            vals = sorted(costs[r][c] for c in cols)
            pen = (vals[1] - vals[0]) if len(vals) >= 2 else vals[0]
            if pen > best_pen:
                best_pen = pen
                pick_r = r
                pick_c = min(cols, key=lambda c: costs[r][c])
        for c in cols:
            vals = sorted(costs[r][c] for r in rows)
            pen = (vals[1] - vals[0]) if len(vals) >= 2 else vals[0]
            if pen > best_pen:
                best_pen = pen
                pick_c = c
                pick_r = min(rows, key=lambda r: costs[r][c])

        qty = min(s[pick_r], d[pick_c])
        alloc[pick_r][pick_c] = qty
        basis.add((pick_r, pick_c))
        s[pick_r] -= qty
        d[pick_c] -= qty
        if s[pick_r] <= EPS and len(rows) > 1:
            active_r[pick_r] = False
        elif d[pick_c] <= EPS and len(cols) > 1:
            active_c[pick_c] = False
        else:
            if len(rows) == 1:
                active_c[pick_c] = False
            else:
                active_r[pick_r] = False

    return alloc, _complete_basis(basis, m, n)


def _find_cycle(basis: set[tuple[int, int]], start: tuple[int, int]) -> list[tuple[int, int]]:
    # Build alternating row/col DFS from start through basis cells back to start
    adj_rows: dict[int, list[tuple[int, int]]] = {}
    adj_cols: dict[int, list[tuple[int, int]]] = {}
    for cell in basis:
        adj_rows.setdefault(cell[0], []).append(cell)
        adj_cols.setdefault(cell[1], []).append(cell)

    def _dfs(cur: tuple[int, int], move_row: bool, path: list[tuple[int, int]], visited: set[tuple[int, int]]) -> list[tuple[int, int]] | None:
        if len(path) >= 4:
            if move_row and cur[0] == start[0]:
                return path
            if not move_row and cur[1] == start[1]:
                return path
        cands = adj_rows.get(cur[0], []) if move_row else adj_cols.get(cur[1], [])
        for nxt in cands:
            if nxt in visited or nxt == cur:
                continue
            visited.add(nxt)
            path.append(nxt)
            found = _dfs(nxt, not move_row, path, visited)
            if found is not None:
                return found
            path.pop()
            visited.remove(nxt)
        return None

    res = _dfs(start, True, [start], {start})
    if res is not None:
        return res
    res = _dfs(start, False, [start], {start})
    return res or []


def _complete_basis(basis: set[tuple[int, int]], m: int, n: int) -> set[tuple[int, int]]:
    target = m + n - 1
    out = set(basis)
    if len(out) >= target:
        return out
    # Add zero-cost dummy basic cells that do not create a cycle
    for r in range(m):
        for c in range(n):
            if (r, c) in out:
                continue
            if not _find_cycle(out, (r, c)):
                out.add((r, c))
                if len(out) == target:
                    return out
    return out


def _compute_potentials(basis: set[tuple[int, int]], costs: list[list[float]], m: int, n: int) -> tuple[list[float], list[float]]:
    u: list[float | None] = [None] * m
    v: list[float | None] = [None] * n
    u[0] = 0.0
    changed = True
    while changed:
        changed = False
        for r, c in basis:
            if u[r] is not None and v[c] is None:
                v[c] = costs[r][c] - u[r]  # type: ignore[operator]
                changed = True
            elif v[c] is not None and u[r] is None:
                u[r] = costs[r][c] - v[c]  # type: ignore[operator]
                changed = True
    return [x if x is not None else 0.0 for x in u], [x if x is not None else 0.0 for x in v]


def _modi_optimize(
    alloc: list[list[float]],
    basis: set[tuple[int, int]],
    costs: list[list[float]],
    max_iter: int = 500,
) -> tuple[list[list[float]], set[tuple[int, int]], list[float], list[float], int, bool]:
    m, n = len(costs), len(costs[0])
    cur_alloc = [row[:] for row in alloc]
    cur_basis = _complete_basis(basis, m, n)
    optimal = False
    iters = 0
    u: list[float] = [0.0] * m
    v: list[float] = [0.0] * n

    for it in range(1, max_iter + 1):
        u, v = _compute_potentials(cur_basis, costs, m, n)
        best_delta = -EPS
        enter: tuple[int, int] | None = None
        for r in range(m):
            for c in range(n):
                if (r, c) in cur_basis:
                    continue
                delta = costs[r][c] - u[r] - v[c]
                if delta < best_delta:
                    best_delta = delta
                    enter = (r, c)
        if enter is None:
            optimal = True
            break
        iters = it
        cycle = _find_cycle(cur_basis, enter)
        if not cycle:
            break
        minus_cells = [cycle[idx] for idx in range(1, len(cycle), 2)]
        theta = min(cur_alloc[r][c] for r, c in minus_cells)
        for idx, (r, c) in enumerate(cycle):
            if idx % 2 == 0:
                cur_alloc[r][c] += theta
            else:
                cur_alloc[r][c] -= theta
        # Leave the first minus cell attaining theta
        leave = min(minus_cells, key=lambda cell: cur_alloc[cell[0]][cell[1]])
        cur_basis.add(enter)
        cur_basis.remove(leave)
        cur_alloc[leave[0]][leave[1]] = 0.0

    return cur_alloc, cur_basis, u, v, iters, optimal


def _make_initial(method: str, sup: list[float], dem: list[float], costs: list[list[float]]) -> tuple[list[list[float]], set[tuple[int, int]]]:
    if method == "northwest":
        return _init_northwest(sup, dem)
    if method == "least_cost":
        return _init_least_cost(sup, dem, costs)
    if method == "vam":
        return _init_vam(sup, dem, costs)
    raise ValueError("method must be 'vam', 'least_cost', or 'northwest'")


def _tool_solve(args: dict[str, Any]) -> dict[str, Any]:
    raw_sup = _parse_vec(args.get("supply"), "supply")
    raw_dem = _parse_vec(args.get("demand"), "demand")
    raw_costs = _parse_mat(args.get("costs"), len(raw_sup), len(raw_dem), "costs")
    method = str(args.get("method", "vam"))
    max_iter = int(args.get("max_iter", 500))

    sup, dem, costs, dummy, pad = _balance(raw_sup, raw_dem, raw_costs)
    init_alloc, init_basis = _make_initial(method, sup, dem, costs)
    init_cost = _plan_cost(init_alloc, costs)
    opt_alloc, _, u, v, iters, optimal = _modi_optimize(init_alloc, init_basis, costs, max_iter=max_iter)
    opt_cost = _plan_cost(opt_alloc, costs)
    trimmed = [row[: len(raw_dem)] for row in opt_alloc[: len(raw_sup)]]

    return {
        "method": method,
        "optimal": optimal,
        "modi_iterations": iters,
        "balanced_with": dummy,
        "dummy_amount": round(pad, 9),
        "initial_cost": round(init_cost, 9),
        "total_cost": round(opt_cost, 9),
        "savings_vs_initial": round(init_cost - opt_cost, 9),
        "shipments": [[round(x, 9) for x in row] for row in trimmed],
        "u_potentials": [round(x, 9) for x in u[: len(raw_sup)]],
        "v_potentials": [round(x, 9) for x in v[: len(raw_dem)]],
    }


def _tool_compare(args: dict[str, Any]) -> dict[str, Any]:
    raw_sup = _parse_vec(args.get("supply"), "supply")
    raw_dem = _parse_vec(args.get("demand"), "demand")
    raw_costs = _parse_mat(args.get("costs"), len(raw_sup), len(raw_dem), "costs")
    sup, dem, costs, dummy, pad = _balance(raw_sup, raw_dem, raw_costs)
    summary: dict[str, Any] = {}
    opt_cost = None
    for m in ("northwest", "least_cost", "vam"):
        alloc, basis = _make_initial(m, sup, dem, costs)
        ic = _plan_cost(alloc, costs)
        opt_alloc, _, _, _, iters, _ = _modi_optimize(alloc, basis, costs)
        oc = _plan_cost(opt_alloc, costs)
        opt_cost = oc
        summary[m] = {"initial_cost": round(ic, 9), "modi_iterations": iters, "optimal_cost": round(oc, 9)}
    return {
        "balanced_with": dummy,
        "dummy_amount": round(pad, 9),
        "optimal_cost": round(opt_cost or 0.0, 9),
        "comparison": summary,
    }


def _tool_balance(args: dict[str, Any]) -> dict[str, Any]:
    raw_sup = _parse_vec(args.get("supply"), "supply")
    raw_dem = _parse_vec(args.get("demand"), "demand")
    raw_costs = _parse_mat(args.get("costs"), len(raw_sup), len(raw_dem), "costs")
    sup, dem, _, dummy, pad = _balance(raw_sup, raw_dem, raw_costs)
    return {
        "is_balanced": dummy is None,
        "supply_total": round(sum(raw_sup), 9),
        "demand_total": round(sum(raw_dem), 9),
        "balanced_with": dummy,
        "dummy_amount": round(pad, 9),
        "balanced_shape": [len(sup), len(dem)],
    }


def _tool_evaluate(args: dict[str, Any]) -> dict[str, Any]:
    sup = _parse_vec(args.get("supply"), "supply")
    dem = _parse_vec(args.get("demand"), "demand")
    costs = _parse_mat(args.get("costs"), len(sup), len(dem), "costs")
    ship = _parse_mat(args.get("shipments"), len(sup), len(dem), "shipments")
    neg_cells = sum(1 for r in ship for x in r if x < -EPS)
    row_sums = [sum(r) for r in ship]
    col_sums = [sum(ship[i][j] for i in range(len(sup))) for j in range(len(dem))]
    row_ok = all(row_sums[i] <= sup[i] + EPS for i in range(len(sup)))
    col_ok = all(col_sums[j] <= dem[j] + EPS for j in range(len(dem)))
    exact_ok = all(abs(row_sums[i] - sup[i]) <= EPS for i in range(len(sup))) and all(
        abs(col_sums[j] - dem[j]) <= EPS for j in range(len(dem))
    )
    return {
        "feasible_le": neg_cells == 0 and row_ok and col_ok,
        "exact_match": neg_cells == 0 and exact_ok,
        "negative_cells": neg_cells,
        "row_totals": [round(x, 9) for x in row_sums],
        "col_totals": [round(x, 9) for x in col_sums],
        "total_cost": round(_plan_cost(ship, costs), 9),
    }


_DISPATCH = {
    "solve_transport": _tool_solve,
    "compare_initializers": _tool_compare,
    "balance_problem": _tool_balance,
    "evaluate_plan": _tool_evaluate,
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
    parser = argparse.ArgumentParser(prog="simplex_transport")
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
