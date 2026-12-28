"""Pure-Python symmetric Jacobi eigendecomposition, PCA, and thin SVD toolkit."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-matrix-svd-pca"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "jacobi_eigen",
        "description": "Compute eigenvalues and orthonormal eigenvectors of a symmetric matrix.",
        "input_schema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array"},
                "tol": {"type": "number", "default": 1e-10},
                "max_iter": {"type": "integer", "default": 500},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "fit_pca",
        "description": "Center/standardize data and run PCA returning loadings, scree table, and scores.",
        "input_schema": {
            "type": "object",
            "properties": {
                "data": {"type": "array", "description": "2D array [n_samples][n_features]."},
                "n_components": {"type": "integer"},
                "standardize": {"type": "boolean", "default": False},
                "feature_names": {"type": "array"},
            },
            "required": ["data"],
        },
    },
    {
        "name": "compute_svd",
        "description": "Compute thin SVD (U, S, Vt), numerical rank, condition number, and error.",
        "input_schema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array"},
                "tol": {"type": "number", "default": 1e-10},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "covariance_matrix",
        "description": "Compute sample/population covariance or Pearson correlation matrix.",
        "input_schema": {
            "type": "object",
            "properties": {
                "data": {"type": "array"},
                "ddof": {"type": "integer", "default": 1},
                "correlation": {"type": "boolean", "default": False},
            },
            "required": ["data"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_matrix(raw: Any, label: str = "matrix", min_rows: int = 1, min_cols: int = 1) -> list[list[float]]:
    if not isinstance(raw, list) or len(raw) < min_rows:
        raise ValueError(f"{label} must be a 2D array with at least {min_rows} rows")
    if not all(isinstance(r, list) for r in raw):
        raise ValueError(f"{label} rows must be lists")
    cols = len(raw[0])
    if cols < min_cols or any(len(r) != cols for r in raw):
        raise ValueError(f"{label} rows must have equal length >= {min_cols}")
    out: list[list[float]] = []
    for i, row in enumerate(raw):
        parsed: list[float] = []
        for j, val in enumerate(row):
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise ValueError(f"{label}[{i}][{j}] must be numeric")
            fv = float(val)
            if not math.isfinite(fv):
                raise ValueError(f"{label}[{i}][{j}] must be finite")
            parsed.append(fv)
        out.append(parsed)
    return out


def _transpose(mat: Sequence[Sequence[float]]) -> list[list[float]]:
    rows, cols = len(mat), len(mat[0])
    return [[mat[r][c] for r in range(rows)] for c in range(cols)]


def _matmul(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]]) -> list[list[float]]:
    m, k_len, n = len(a), len(a[0]), len(b[0])
    out = [[0.0] * n for _ in range(m)]
    for i in range(m):
        for k in range(k_len):
            aik = a[i][k]
            if aik == 0.0:
                continue
            for j in range(n):
                out[i][j] += aik * b[k][j]
    return out


def _round_mat(mat: Sequence[Sequence[float]], digits: int = 9) -> list[list[float]]:
    return [[round(x, digits) for x in row] for row in mat]


def _is_symmetric(mat: Sequence[Sequence[float]], tol: float = 1e-8) -> bool:
    n = len(mat)
    if n != len(mat[0]):
        return False
    for i in range(n):
        for j in range(i + 1, n):
            if abs(mat[i][j] - mat[j][i]) > tol:
                return False
    return True


def _jacobi_eigen(
    mat: Sequence[Sequence[float]], tol: float = 1e-10, max_iter: int = 500
) -> tuple[list[float], list[list[float]], int, float]:
    n = len(mat)
    a = [[0.5 * (mat[i][j] + mat[j][i]) for j in range(n)] for i in range(n)]
    v = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    if n == 1:
        return ([a[0][0]], [[1.0]], 0, 0.0)

    iters = 0
    max_off = 0.0
    for it in range(1, max_iter + 1):
        p, q = 0, 1
        max_off = 0.0
        for i in range(n):
            for j in range(i + 1, n):
                val = abs(a[i][j])
                if val > max_off:
                    max_off = val
                    p, q = i, j
        iters = it
        if max_off <= tol:
            break
        diff = a[q][q] - a[p][p]
        if abs(diff) < 1e-15:
            theta = math.pi / 4.0
        else:
            theta = 0.5 * math.atan2(2.0 * a[p][q], diff)
        c = math.cos(theta)
        s = math.sin(theta)

        app, aqq, apq = a[p][p], a[q][q], a[p][q]
        a[p][p] = c * c * app - 2.0 * s * c * apq + s * s * aqq
        a[q][q] = s * s * app + 2.0 * s * c * apq + c * c * aqq
        a[p][q] = 0.0
        a[q][p] = 0.0

        for k in range(n):
            if k == p or k == q:
                continue
            akp, akq = a[k][p], a[k][q]
            a[k][p] = a[p][k] = c * akp - s * akq
            a[k][q] = a[q][k] = s * akp + c * akq

        for k in range(n):
            vkp, vkq = v[k][p], v[k][q]
            v[k][p] = c * vkp - s * vkq
            v[k][q] = s * vkp + c * vkq

    # Sort descending by eigenvalue; columns of v are eigenvectors
    order = sorted(range(n), key=lambda idx: -a[idx][idx])
    evals = [a[idx][idx] for idx in order]
    evecs = [[v[r][idx] for idx in order] for r in range(n)]
    # Deterministic sign convention: largest abs element positive
    for c_idx in range(n):
        pivot_r = max(range(n), key=lambda r: abs(evecs[r][c_idx]))
        if evecs[pivot_r][c_idx] < 0:
            for r in range(n):
                evecs[r][c_idx] = -evecs[r][c_idx]
    return evals, evecs, iters, max_off


def _center_and_scale(
    data: Sequence[Sequence[float]], standardize: bool = False, ddof: int = 1
) -> tuple[list[list[float]], list[float], list[float]]:
    n = len(data)
    d = len(data[0])
    means = [sum(data[i][j] for i in range(n)) / n for j in range(d)]
    stds: list[float] = []
    denom = max(1, n - ddof)
    for j in range(d):
        var = sum((data[i][j] - means[j]) ** 2 for i in range(n)) / denom
        stds.append(math.sqrt(var))
    centered: list[list[float]] = []
    for i in range(n):
        row = []
        for j in range(d):
            val = data[i][j] - means[j]
            if standardize:
                val = val / stds[j] if stds[j] > 1e-12 else 0.0
            row.append(val)
        centered.append(row)
    return centered, means, stds


def _tool_jacobi_eigen(args: dict[str, Any]) -> dict[str, Any]:
    mat = _parse_matrix(args.get("matrix"), min_rows=1, min_cols=1)
    if not _is_symmetric(mat):
        raise ValueError("matrix must be square and symmetric")
    tol = float(args.get("tol", 1e-10))
    max_iter = int(args.get("max_iter", 500))
    evals, evecs, iters, residual = _jacobi_eigen(mat, tol=tol, max_iter=max_iter)
    return {
        "dimension": len(mat),
        "eigenvalues": [round(x, 9) for x in evals],
        "eigenvectors_columns": _round_mat(evecs),
        "iterations": iters,
        "max_off_diagonal": round(residual, 12),
        "trace": round(sum(evals), 9),
    }


def _tool_covariance(args: dict[str, Any]) -> dict[str, Any]:
    data = _parse_matrix(args.get("data"), label="data", min_rows=2, min_cols=1)
    ddof = int(args.get("ddof", 1))
    correlation = bool(args.get("correlation", False))
    n = len(data)
    if ddof < 0 or n - ddof <= 0:
        raise ValueError("ddof must satisfy 0 <= ddof < n_samples")
    x, means, stds = _center_and_scale(data, standardize=correlation, ddof=ddof)
    denom = float(n - ddof)
    xt = _transpose(x)
    cov = _matmul(xt, x)
    cov = [[val / denom for val in row] for row in cov]
    return {
        "n_samples": n,
        "n_features": len(data[0]),
        "ddof": ddof,
        "type": "correlation" if correlation else "covariance",
        "means": [round(m, 9) for m in means],
        "stds": [round(s, 9) for s in stds],
        "matrix": _round_mat(cov),
    }


def _tool_fit_pca(args: dict[str, Any]) -> dict[str, Any]:
    data = _parse_matrix(args.get("data"), label="data", min_rows=2, min_cols=1)
    n = len(data)
    d = len(data[0])
    standardize = bool(args.get("standardize", False))
    k_raw = args.get("n_components")
    k = d if k_raw is None else int(k_raw)
    if k < 1 or k > d:
        raise ValueError(f"n_components must be between 1 and {d}")
    names = args.get("feature_names")
    if names is not None:
        if not isinstance(names, list) or len(names) != d:
            raise ValueError(f"feature_names must have length {d}")
        feat_names = [str(s) for s in names]
    else:
        feat_names = [f"f{j}" for j in range(d)]

    xc, means, stds = _center_and_scale(data, standardize=standardize, ddof=1)
    xt = _transpose(xc)
    cov = [[val / (n - 1) for val in row] for row in _matmul(xt, xc)]
    evals, evecs, _, _ = _jacobi_eigen(cov)
    evals = [max(0.0, e) for e in evals]
    total_var = sum(evals)
    ratios = [(e / total_var) if total_var > 1e-15 else 0.0 for e in evals]

    cum = 0.0
    scree: list[dict[str, Any]] = []
    for idx in range(d):
        cum += ratios[idx]
        scree.append(
            {
                "component": idx + 1,
                "eigenvalue": round(evals[idx], 9),
                "explained_ratio": round(ratios[idx], 9),
                "cumulative_ratio": round(cum, 9),
            }
        )

    # Components as rows [k][d]
    comp_k = [[evecs[r][c] for r in range(d)] for c in range(k)]
    scores = _matmul(xc, _transpose(comp_k))
    recon = _matmul(scores, comp_k)
    mse = sum((xc[i][j] - recon[i][j]) ** 2 for i in range(n) for j in range(d)) / (n * d)

    return {
        "n_samples": n,
        "n_features": d,
        "n_components": k,
        "standardize": standardize,
        "feature_names": feat_names,
        "means": [round(m, 9) for m in means],
        "stds": [round(s, 9) for s in stds],
        "explained_variance": [round(evals[i], 9) for i in range(k)],
        "explained_variance_ratio": [round(ratios[i], 9) for i in range(k)],
        "cumulative_variance_ratio": round(sum(ratios[:k]), 9),
        "components": _round_mat(comp_k),
        "scores": _round_mat(scores),
        "reconstruction_mse": round(mse, 12),
        "scree": scree,
    }


def _tool_compute_svd(args: dict[str, Any]) -> dict[str, Any]:
    mat = _parse_matrix(args.get("matrix"), min_rows=1, min_cols=1)
    tol = float(args.get("tol", 1e-10))
    m, n = len(mat), len(mat[0])
    transposed = False
    work = mat
    if m < n:
        work = _transpose(mat)
        m, n = n, m
        transposed = True

    wt = _transpose(work)
    gram = _matmul(wt, work)
    evals, v_cols, _, _ = _jacobi_eigen(gram, tol=tol)
    s_vals = [math.sqrt(max(0.0, e)) for e in evals]
    u_cols: list[list[float]] = []
    for j in range(n):
        sig = s_vals[j]
        vj = [v_cols[r][j] for r in range(n)]
        if sig > tol:
            col = [sum(work[i][k] * vj[k] for k in range(n)) / sig for i in range(m)]
        else:
            col = [0.0] * m
        u_cols.append(col)
    u = _transpose(u_cols)
    vt = _transpose(v_cols)

    # Reconstruct A = U * diag(S) * Vt
    us = [[u[i][j] * s_vals[j] for j in range(n)] for i in range(m)]
    recon = _matmul(us, vt)
    err_sq = sum((work[i][j] - recon[i][j]) ** 2 for i in range(m) for j in range(n))
    frob_err = math.sqrt(err_sq)

    if transposed:
        u, vt = _transpose(vt), _transpose(u)

    rank = sum(1 for s in s_vals if s > tol)
    cond = (s_vals[0] / s_vals[-1]) if s_vals[-1] > tol else None
    return {
        "shape": [len(mat), len(mat[0])],
        "singular_values": [round(s, 9) for s in s_vals],
        "rank": rank,
        "condition_number": round(cond, 6) if cond is not None else None,
        "frobenius_error": round(frob_err, 12),
        "U": _round_mat(u),
        "Vt": _round_mat(vt),
    }


_DISPATCH = {
    "jacobi_eigen": _tool_jacobi_eigen,
    "fit_pca": _tool_fit_pca,
    "compute_svd": _tool_compute_svd,
    "covariance_matrix": _tool_covariance,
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
    parser = argparse.ArgumentParser(prog="matrix_svd_pca")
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
