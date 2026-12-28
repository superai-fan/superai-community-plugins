"""Pure-stdlib dense matrix linear algebra toolkit."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-matrix-linalg-kit"

Matrix = list[list[float]]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "matrix_basic_op",
        "description": "Compute matrix add, subtract, multiply, transpose, trace, scale, or norms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": ["add", "subtract", "multiply", "transpose", "trace", "scale", "norms"]},
                "a": {"type": "array"},
                "b": {"type": "array"},
                "scalar": {"type": "number"},
            },
            "required": ["op", "a"],
        },
    },
    {
        "name": "lu_solve_and_inv",
        "description": "Compute determinant, solve Ax = b, matrix inverse, and condition number via LU.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "a": {"type": "array"},
                "b": {"type": "array"},
                "compute_inverse": {"type": "boolean"},
            },
            "required": ["a"],
        },
    },
    {
        "name": "qr_decompose",
        "description": "Compute modified Gram-Schmidt QR decomposition with orthogonality and residual checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "a": {"type": "array"},
            },
            "required": ["a"],
        },
    },
    {
        "name": "power_eigen",
        "description": "Estimate dominant eigenvalue and unit eigenvector using power iteration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "a": {"type": "array"},
                "max_iter": {"type": "integer"},
                "tol": {"type": "number"},
            },
            "required": ["a"],
        },
    },
    {
        "name": "vector_similarity",
        "description": "Compute cosine similarity, dot product, L1/L2 distances, or pairwise matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "u": {"type": "array"},
                "v": {"type": "array"},
                "vectors": {"type": "array"},
            },
        },
    },
]


def _validate_matrix(mat: Any, name: str = "a") -> Matrix:
    if not isinstance(mat, list) or not mat or not all(isinstance(r, list) and r for r in mat):
        raise ValueError(f"{name} must be a non-empty 2D list of numbers")
    cols = len(mat[0])
    out: Matrix = []
    for r in mat:
        if len(r) != cols:
            raise ValueError(f"{name} rows must all have equal length")
        row: list[float] = []
        for x in r:
            if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(float(x)):
                raise ValueError(f"{name} contains non-finite or non-numeric value: {x!r}")
            row.append(float(x))
        out.append(row)
    return out


def _validate_vector(vec: Any, name: str = "v") -> list[float]:
    if not isinstance(vec, list) or not vec:
        raise ValueError(f"{name} must be a non-empty list of numbers")
    out: list[float] = []
    for x in vec:
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(float(x)):
            raise ValueError(f"{name} contains non-finite or non-numeric value: {x!r}")
        out.append(float(x))
    return out


def _round_mat(mat: Matrix, digits: int = 8) -> Matrix:
    return [[round(0.0 if abs(x) < 1e-12 else x, digits) for x in r] for r in mat]


def _round_vec(vec: list[float], digits: int = 8) -> list[float]:
    return [round(0.0 if abs(x) < 1e-12 else x, digits) for x in vec]


def _matmul(a: Matrix, b: Matrix) -> Matrix:
    m, k = len(a), len(a[0])
    if len(b) != k:
        raise ValueError(f"Dimension mismatch for multiply: ({m}x{k}) * ({len(b)}x{len(b[0])})")
    n = len(b[0])
    out = [[0.0] * n for _ in range(m)]
    for i in range(m):
        for p in range(k):
            aip = a[i][p]
            for j in range(n):
                out[i][j] += aip * b[p][j]
    return out


def _transpose(a: Matrix) -> Matrix:
    return [[a[i][j] for i in range(len(a))] for j in range(len(a[0]))]


def _frobenius(a: Matrix) -> float:
    return math.sqrt(sum(x * x for r in a for x in r))


def _norm_1(a: Matrix) -> float:
    return max(sum(abs(a[i][j]) for i in range(len(a))) for j in range(len(a[0])))


def _norm_inf(a: Matrix) -> float:
    return max(sum(abs(x) for x in r) for r in a)


def matrix_basic_op(
    op: str,
    a: Matrix,
    b: Matrix | None = None,
    scalar: float | None = None,
) -> dict[str, Any]:
    """Perform basic dense matrix operations."""
    ma = _validate_matrix(a, "a")
    m, n = len(ma), len(ma[0])
    if op == "transpose":
        return {"op": op, "shape": [n, m], "result": _round_mat(_transpose(ma))}
    if op == "trace":
        if m != n:
            raise ValueError("trace requires a square matrix")
        return {"op": op, "shape": [m, n], "result": round(sum(ma[i][i] for i in range(m)), 8)}
    if op == "norms":
        return {
            "op": op,
            "shape": [m, n],
            "frobenius": round(_frobenius(ma), 8),
            "norm_1": round(_norm_1(ma), 8),
            "norm_inf": round(_norm_inf(ma), 8),
        }
    if op == "scale":
        if scalar is None or isinstance(scalar, bool):
            raise ValueError("scale requires numeric 'scalar'")
        s = float(scalar)
        res = [[x * s for x in r] for r in ma]
        return {"op": op, "shape": [m, n], "result": _round_mat(res)}
    if b is None:
        raise ValueError(f"{op} requires matrix 'b'")
    mb = _validate_matrix(b, "b")
    if op in ("add", "subtract"):
        if len(mb) != m or len(mb[0]) != n:
            raise ValueError(f"Shape mismatch for {op}: ({m}x{n}) vs ({len(mb)}x{len(mb[0])})")
        sign = 1.0 if op == "add" else -1.0
        res = [[ma[i][j] + sign * mb[i][j] for j in range(n)] for i in range(m)]
        return {"op": op, "shape": [m, n], "result": _round_mat(res)}
    if op == "multiply":
        res = _matmul(ma, mb)
        return {"op": op, "shape": [len(res), len(res[0])], "result": _round_mat(res)}
    raise ValueError(f"Unsupported op: {op!r}")


def _lu_factor(a: Matrix) -> tuple[Matrix, list[int], int]:
    n = len(a)
    lu = [row[:] for row in a]
    piv = list(range(n))
    swaps = 0
    for k in range(n):
        pivot_row = max(range(k, n), key=lambda i: abs(lu[i][k]))
        if abs(lu[pivot_row][k]) < 1e-12:
            raise ValueError("Matrix is singular or numerically rank-deficient")
        if pivot_row != k:
            lu[k], lu[pivot_row] = lu[pivot_row], lu[k]
            piv[k], piv[pivot_row] = piv[pivot_row], piv[k]
            swaps += 1
        diag = lu[k][k]
        for i in range(k + 1, n):
            lu[i][k] /= diag
            factor = lu[i][k]
            for j in range(k + 1, n):
                lu[i][j] -= factor * lu[k][j]
    return lu, piv, swaps


def _lu_solve(lu: Matrix, piv: list[int], b: list[float]) -> list[float]:
    n = len(lu)
    y = [b[piv[i]] for i in range(n)]
    for i in range(n):
        for j in range(i):
            y[i] -= lu[i][j] * y[j]
    x = y[:]
    for i in range(n - 1, -1, -1):
        for j in range(i + 1, n):
            x[i] -= lu[i][j] * x[j]
        x[i] /= lu[i][i]
    return x


def lu_solve_and_inv(a: Matrix, b: list[float] | None = None, compute_inverse: bool = True) -> dict[str, Any]:
    """Compute determinant, solve Ax = b, matrix inverse, and condition number via LU."""
    ma = _validate_matrix(a, "a")
    n = len(ma)
    if len(ma[0]) != n:
        raise ValueError("LU decomposition requires a square matrix")
    try:
        lu, piv, swaps = _lu_factor(ma)
    except ValueError:
        return {"singular": True, "determinant": 0.0, "condition_number_inf": None, "solution": None, "inverse": None}

    det = -1.0 if swaps % 2 else 1.0
    for i in range(n):
        det *= lu[i][i]

    out: dict[str, Any] = {"singular": False, "determinant": round(det, 8)}
    if b is not None:
        vb = _validate_vector(b, "b")
        if len(vb) != n:
            raise ValueError(f"Vector b length {len(vb)} must match matrix size {n}")
        out["solution"] = _round_vec(_lu_solve(lu, piv, vb))
    if compute_inverse:
        inv_cols: list[list[float]] = []
        for j in range(n):
            e_j = [1.0 if i == j else 0.0 for i in range(n)]
            inv_cols.append(_lu_solve(lu, piv, e_j))
        inv = _transpose(inv_cols)
        cond_inf = _norm_inf(ma) * _norm_inf(inv)
        out["inverse"] = _round_mat(inv)
        out["condition_number_inf"] = round(cond_inf, 6)
        out["ill_conditioned"] = cond_inf > 1e6
    return out


def qr_decompose(a: Matrix) -> dict[str, Any]:
    """Compute modified Gram-Schmidt QR decomposition A = Q R."""
    ma = _validate_matrix(a, "a")
    m, n = len(ma), len(ma[0])
    if m < n:
        raise ValueError("QR decomposition requires rows >= columns")
    cols = [[ma[i][j] for i in range(m)] for j in range(n)]
    q_cols: list[list[float]] = []
    r = [[0.0] * n for _ in range(n)]
    for j in range(n):
        v = cols[j][:]
        for i in range(j):
            r[i][j] = sum(q_cols[i][k] * v[k] for k in range(m))
            for k in range(m):
                v[k] -= r[i][j] * q_cols[i][k]
        norm = math.sqrt(sum(x * x for x in v))
        if norm < 1e-12:
            raise ValueError(f"Column {j} is linearly dependent (rank-deficient matrix)")
        r[j][j] = norm
        q_cols.append([x / norm for x in v])
    q = _transpose(q_cols)
    recon = _matmul(q, r)
    recon_err = _frobenius([[recon[i][j] - ma[i][j] for j in range(n)] for i in range(m)])
    qtq = _matmul(_transpose(q), q)
    orth_err = _frobenius([[qtq[i][j] - (1.0 if i == j else 0.0) for j in range(n)] for i in range(n)])
    return {
        "q": _round_mat(q),
        "r": _round_mat(r),
        "reconstruction_error": round(recon_err, 12),
        "orthogonality_error": round(orth_err, 12),
    }


def power_eigen(a: Matrix, max_iter: int = 200, tol: float = 1e-9) -> dict[str, Any]:
    """Estimate dominant eigenvalue and unit eigenvector via power iteration."""
    ma = _validate_matrix(a, "a")
    n = len(ma)
    if len(ma[0]) != n:
        raise ValueError("Eigenvalue calculation requires a square matrix")
    if max_iter < 1 or max_iter > 5000:
        raise ValueError("max_iter must be between 1 and 5000")
    v = [1.0 / math.sqrt(n) for _ in range(n)]
    lam = 0.0
    converged = False
    iters = 0
    for step in range(1, max_iter + 1):
        iters = step
        w = [sum(ma[i][j] * v[j] for j in range(n)) for i in range(n)]
        norm = math.sqrt(sum(x * x for x in w))
        if norm < 1e-15:
            return {"eigenvalue": 0.0, "eigenvector": _round_vec(v), "iterations": step, "converged": True, "residual": 0.0}
        v_next = [x / norm for x in w]
        av_next = [sum(ma[i][j] * v_next[j] for j in range(n)) for i in range(n)]
        lam_next = sum(v_next[i] * av_next[i] for i in range(n))
        res_next = math.sqrt(sum((av_next[i] - lam_next * v_next[i]) ** 2 for i in range(n)))
        diff = abs(lam_next - lam)
        v = v_next
        lam = lam_next
        if diff < tol and res_next < tol and step > 1:
            converged = True
            break
    av = [sum(ma[i][j] * v[j] for j in range(n)) for i in range(n)]
    residual = math.sqrt(sum((av[i] - lam * v[i]) ** 2 for i in range(n)))
    return {
        "eigenvalue": round(lam, 8),
        "eigenvector": _round_vec(v),
        "iterations": iters,
        "converged": converged,
        "residual": round(residual, 10),
    }


def _cosine(u: list[float], v: list[float]) -> float:
    nu = math.sqrt(sum(x * x for x in u))
    nv = math.sqrt(sum(x * x for x in v))
    if nu == 0 or nv == 0:
        return 0.0
    return sum(a * b for a, b in zip(u, v)) / (nu * nv)


def vector_similarity(
    u: list[float] | None = None,
    v: list[float] | None = None,
    vectors: list[list[float]] | None = None,
) -> dict[str, Any]:
    """Compute pairwise cosine similarity matrix or vector-pair distance metrics."""
    if vectors is not None:
        mat = _validate_matrix(vectors, "vectors")
        k = len(mat)
        sim = [[round(_cosine(mat[i], mat[j]), 8) for j in range(k)] for i in range(k)]
        return {"count": k, "cosine_matrix": sim}
    if u is None or v is None:
        raise ValueError("Provide either ('u' and 'v') or 'vectors'")
    vu = _validate_vector(u, "u")
    vv = _validate_vector(v, "v")
    if len(vu) != len(vv):
        raise ValueError(f"Vector length mismatch: {len(vu)} vs {len(vv)}")
    dot = sum(a * b for a, b in zip(vu, vv))
    l2 = math.sqrt(sum((a - b) ** 2 for a, b in zip(vu, vv)))
    l1 = sum(abs(a - b) for a, b in zip(vu, vv))
    return {
        "dimension": len(vu),
        "dot_product": round(dot, 8),
        "cosine_similarity": round(_cosine(vu, vv), 8),
        "euclidean_distance": round(l2, 8),
        "manhattan_distance": round(l1, 8),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "matrix_basic_op":
            res = matrix_basic_op(op=str(args["op"]), a=args["a"], b=args.get("b"), scalar=args.get("scalar"))
        elif tool_name == "lu_solve_and_inv":
            res = lu_solve_and_inv(a=args["a"], b=args.get("b"), compute_inverse=bool(args.get("compute_inverse", True)))
        elif tool_name == "qr_decompose":
            res = qr_decompose(a=args["a"])
        elif tool_name == "power_eigen":
            res = power_eigen(a=args["a"], max_iter=int(args.get("max_iter", 200)), tol=float(args.get("tol", 1e-9)))
        elif tool_name == "vector_similarity":
            res = vector_similarity(u=args.get("u"), v=args.get("v"), vectors=args.get("vectors"))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Pure-Python matrix linear algebra kit")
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
