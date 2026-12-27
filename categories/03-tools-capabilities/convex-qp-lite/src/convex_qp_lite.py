"""Pure-Python convex QP (PGD, Frank-Wolfe), Ridge/Lasso, and KKT checker."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-convex-qp-lite"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "solve_qp_pgd",
        "description": "Minimize 0.5 x^T Q x + c^T x via projected gradient descent (box/simplex).",
        "input_schema": {
            "type": "object",
            "properties": {
                "Q": {"type": "array"},
                "c": {"type": "array"},
                "constraint": {"type": "string", "enum": ["box", "simplex", "unconstrained"], "default": "box"},
                "lower": {"type": "array"},
                "upper": {"type": "array"},
                "max_iter": {"type": "integer", "default": 1000},
                "tol": {"type": "number", "default": 1e-7},
            },
            "required": ["Q", "c"],
        },
    },
    {
        "name": "solve_qp_frank_wolfe",
        "description": "Minimize 0.5 x^T Q x + c^T x over the probability simplex using Frank-Wolfe.",
        "input_schema": {
            "type": "object",
            "properties": {
                "Q": {"type": "array"},
                "c": {"type": "array"},
                "max_iter": {"type": "integer", "default": 500},
                "tol": {"type": "number", "default": 1e-6},
            },
            "required": ["Q", "c"],
        },
    },
    {
        "name": "solve_ridge_lasso",
        "description": "Fit Ridge (L2) or Lasso (L1) linear regression with optional intercept.",
        "input_schema": {
            "type": "object",
            "properties": {
                "X": {"type": "array"},
                "y": {"type": "array"},
                "alpha": {"type": "number", "default": 0.1},
                "penalty": {"type": "string", "enum": ["ridge", "lasso"], "default": "ridge"},
                "max_iter": {"type": "integer", "default": 500},
            },
            "required": ["X", "y"],
        },
    },
    {
        "name": "check_kkt",
        "description": "Evaluate objective, gradient, feasibility, and KKT residual for a candidate x.",
        "input_schema": {
            "type": "object",
            "properties": {
                "Q": {"type": "array"},
                "c": {"type": "array"},
                "x": {"type": "array"},
                "lower": {"type": "array"},
                "upper": {"type": "array"},
            },
            "required": ["Q", "c", "x"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _matvec(m: Sequence[Sequence[float]], x: Sequence[float]) -> list[float]:
    return [_dot(row, x) for row in m]


def _norm2(v: Sequence[float]) -> float:
    return math.sqrt(sum(x * x for x in v))


def _parse_qc(args: dict[str, Any]) -> tuple[list[list[float]], list[float]]:
    raw_q = args.get("Q")
    raw_c = args.get("c")
    if not isinstance(raw_q, list) or not raw_q or not isinstance(raw_c, list):
        raise ValueError("Q (square 2D list) and c (1D list) are required")
    n = len(raw_c)
    if len(raw_q) != n or any(not isinstance(r, list) or len(r) != n for r in raw_q):
        raise ValueError(f"Q must be {n}x{n} matching len(c)")
    q = [[0.5 * (float(raw_q[i][j]) + float(raw_q[j][i])) for j in range(n)] for i in range(n)]
    c = [float(v) for v in raw_c]
    return q, c


def _qp_obj_grad(q: list[list[float]], c: list[float], x: Sequence[float]) -> tuple[float, list[float]]:
    qx = _matvec(q, x)
    obj = 0.5 * _dot(x, qx) + _dot(c, x)
    grad = [qx[i] + c[i] for i in range(len(c))]
    return obj, grad


def _estimate_lipschitz(q: list[list[float]]) -> float:
    # Gershgorin upper bound on largest eigenvalue
    bound = max(abs(q[i][i]) + sum(abs(q[i][j]) for j in range(len(q)) if j != i) for i in range(len(q)))
    return max(bound, 1e-6)


def _project_box(x: Sequence[float], lo: Sequence[float], hi: Sequence[float]) -> list[float]:
    return [min(hi[i], max(lo[i], x[i])) for i in range(len(x))]


def _project_simplex(v: Sequence[float], z: float = 1.0) -> list[float]:
    # Duchi et al. O(n log n) Euclidean projection onto {x >= 0, sum x = z}
    n = len(v)
    u = sorted(v, reverse=True)
    cssv = 0.0
    rho = -1
    for i in range(n):
        cssv += u[i]
        t = (cssv - z) / (i + 1)
        if u[i] - t > 0:
            rho = i
    theta = (sum(u[: rho + 1]) - z) / (rho + 1)
    return [max(0.0, vi - theta) for vi in v]


def _box_kkt_residual(x: Sequence[float], grad: Sequence[float], lo: Sequence[float], hi: Sequence[float]) -> float:
    proj = _project_box([x[i] - grad[i] for i in range(len(x))], lo, hi)
    return _norm2([x[i] - proj[i] for i in range(len(x))])


def _solve_linear(a: list[list[float]], rhs: list[float]) -> list[float]:
    n = len(rhs)
    aug = [a[i][:] + [rhs[i]] for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[piv][col]) < 1e-14:
            raise ValueError("singular normal matrix")
        if piv != col:
            aug[col], aug[piv] = aug[piv], aug[col]
        d = aug[col][col]
        for j in range(col, n + 1):
            aug[col][j] /= d
        for r in range(n):
            if r != col:
                f = aug[r][col]
                for j in range(col, n + 1):
                    aug[r][j] -= f * aug[col][j]
    return [aug[i][n] for i in range(n)]


def _tool_pgd(args: dict[str, Any]) -> dict[str, Any]:
    q, c = _parse_qc(args)
    n = len(c)
    con = str(args.get("constraint", "box"))
    max_iter = int(args.get("max_iter", 1000))
    tol = float(args.get("tol", 1e-7))

    if con == "box":
        lo = [float(v) for v in args.get("lower", [0.0] * n)]
        hi = [float(v) for v in args.get("upper", [1e6] * n)]
        if len(lo) != n or len(hi) != n or any(lo[i] > hi[i] for i in range(n)):
            raise ValueError("invalid lower/upper box bounds")
        x = [0.5 * (lo[i] + hi[i]) if hi[i] < 1e5 else lo[i] for i in range(n)]
        proj_fn = lambda v: _project_box(v, lo, hi)
    elif con == "simplex":
        x = [1.0 / n] * n
        lo, hi = [0.0] * n, [1.0] * n
        proj_fn = lambda v: _project_simplex(v, 1.0)
    elif con == "unconstrained":
        x = [0.0] * n
        lo, hi = [-math.inf] * n, [math.inf] * n
        proj_fn = lambda v: list(v)
    else:
        raise ValueError("constraint must be 'box', 'simplex', or 'unconstrained'")

    step = 1.0 / _estimate_lipschitz(q)
    converged = False
    iters = 0
    kkt_res = 0.0

    for it in range(1, max_iter + 1):
        _, grad = _qp_obj_grad(q, c, x)
        x_next = proj_fn([x[i] - step * grad[i] for i in range(n)])
        diff = _norm2([x_next[i] - x[i] for i in range(n)])
        x = x_next
        iters = it
        _, g_after = _qp_obj_grad(q, c, x)
        if con == "simplex":
            kkt_res = diff / step
        else:
            kkt_res = _box_kkt_residual(x, g_after, lo, hi)
        if kkt_res <= tol:
            converged = True
            break

    obj, grad = _qp_obj_grad(q, c, x)
    return {
        "constraint": con,
        "converged": converged,
        "iterations": iters,
        "objective": round(obj, 9),
        "x": [round(v, 9) for v in x],
        "gradient": [round(v, 9) for v in grad],
        "kkt_residual": round(kkt_res, 10),
    }


def _tool_frank_wolfe(args: dict[str, Any]) -> dict[str, Any]:
    q, c = _parse_qc(args)
    n = len(c)
    max_iter = int(args.get("max_iter", 500))
    tol = float(args.get("tol", 1e-6))

    x = [1.0 / n] * n
    gap = math.inf
    iters = 0
    converged = False
    for it in range(1, max_iter + 1):
        _, grad = _qp_obj_grad(q, c, x)
        s_idx = min(range(n), key=lambda i: grad[i])
        gap = _dot(grad, x) - grad[s_idx]
        iters = it
        if gap <= tol:
            converged = True
            break
        # Exact line search along d = e_{s_idx} - x
        d = [((1.0 if i == s_idx else 0.0) - x[i]) for i in range(n)]
        qd = _matvec(q, d)
        denom = _dot(d, qd)
        if denom > 1e-15:
            gamma = max(0.0, min(1.0, gap / denom))
        else:
            gamma = 2.0 / (it + 2.0)
        x = [x[i] + gamma * d[i] for i in range(n)]

    obj, _ = _qp_obj_grad(q, c, x)
    return {
        "constraint": "simplex",
        "converged": converged,
        "iterations": iters,
        "objective": round(obj, 9),
        "duality_gap": round(max(0.0, gap), 10),
        "x": [round(v, 9) for v in x],
    }


def _tool_ridge_lasso(args: dict[str, Any]) -> dict[str, Any]:
    raw_x = args.get("X")
    raw_y = args.get("y")
    if not isinstance(raw_x, list) or not raw_x or not isinstance(raw_y, list):
        raise ValueError("X (2D array) and y (1D array) are required")
    m = len(raw_x)
    d = len(raw_x[0])
    if len(raw_y) != m or d == 0 or any(len(r) != d for r in raw_x):
        raise ValueError("X and y dimensions do not match")
    x_mat = [[float(v) for v in r] for r in raw_x]
    y_vec = [float(v) for v in raw_y]
    alpha = float(args.get("alpha", 0.1))
    penalty = str(args.get("penalty", "ridge"))
    max_iter = int(args.get("max_iter", 500))
    if alpha < 0:
        raise ValueError("alpha must be >= 0")

    if penalty == "ridge":
        xtx = [[sum(x_mat[i][j] * x_mat[i][k] for i in range(m)) for k in range(d)] for j in range(d)]
        for j in range(d):
            xtx[j][j] += alpha
        xty = [sum(x_mat[i][j] * y_vec[i] for i in range(m)) for j in range(d)]
        w = _solve_linear(xtx, xty)
        iters = 1
    elif penalty == "lasso":
        w = [0.0] * d
        col_norms = [sum(x_mat[i][j] ** 2 for i in range(m)) for j in range(d)]
        iters = 0
        for it in range(1, max_iter + 1):
            max_delta = 0.0
            for j in range(d):
                if col_norms[j] <= 1e-12:
                    continue
                rho = 0.0
                for i in range(m):
                    pred_other = sum(x_mat[i][k] * w[k] for k in range(d) if k != j)
                    rho += x_mat[i][j] * (y_vec[i] - pred_other)
                thresh = alpha * m
                if rho < -thresh:
                    new_wj = (rho + thresh) / col_norms[j]
                elif rho > thresh:
                    new_wj = (rho - thresh) / col_norms[j]
                else:
                    new_wj = 0.0
                max_delta = max(max_delta, abs(new_wj - w[j]))
                w[j] = new_wj
            iters = it
            if max_delta < 1e-8:
                break
    else:
        raise ValueError("penalty must be 'ridge' or 'lasso'")

    preds = [_dot(x_mat[i], w) for i in range(m)]
    mse = sum((preds[i] - y_vec[i]) ** 2 for i in range(m)) / m
    mean_y = sum(y_vec) / m
    sst = sum((yi - mean_y) ** 2 for yi in y_vec)
    r2 = 1.0 - (sum((preds[i] - y_vec[i]) ** 2 for i in range(m)) / sst) if sst > 1e-15 else 1.0
    zero_count = sum(1 for wi in w if abs(wi) < 1e-9)
    return {
        "penalty": penalty,
        "alpha": alpha,
        "iterations": iters,
        "weights": [round(wi, 9) for wi in w],
        "zero_weights": zero_count,
        "mse": round(mse, 9),
        "r2": round(r2, 6),
    }


def _tool_check_kkt(args: dict[str, Any]) -> dict[str, Any]:
    q, c = _parse_qc(args)
    n = len(c)
    raw_x = args.get("x")
    if not isinstance(raw_x, list) or len(raw_x) != n:
        raise ValueError(f"x must have length {n}")
    x = [float(v) for v in raw_x]
    lo = [float(v) for v in args.get("lower", [-math.inf] * n)]
    hi = [float(v) for v in args.get("upper", [math.inf] * n)]
    obj, grad = _qp_obj_grad(q, c, x)
    feasible = all(lo[i] - 1e-9 <= x[i] <= hi[i] + 1e-9 for i in range(n))
    kkt_res = _box_kkt_residual(x, grad, lo, hi)
    return {
        "objective": round(obj, 9),
        "gradient": [round(g, 9) for g in grad],
        "feasible": feasible,
        "kkt_residual": round(kkt_res, 10),
        "is_kkt_optimal": feasible and kkt_res <= 1e-6,
    }


_DISPATCH = {
    "solve_qp_pgd": _tool_pgd,
    "solve_qp_frank_wolfe": _tool_frank_wolfe,
    "solve_ridge_lasso": _tool_ridge_lasso,
    "check_kkt": _tool_check_kkt,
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
    except (ValueError, TypeError, ZeroDivisionError) as exc:
        return _err(name, str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="convex_qp_lite")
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
