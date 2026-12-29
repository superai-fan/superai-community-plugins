"""Pure-Python CSR/COO sparse matrix toolkit and Conjugate Gradient solver."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-sparse-matrix-kit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "convert_sparse",
        "description": "Convert between dense, COO, and CSR formats with memory savings stats.",
        "input_schema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "object", "description": "Dict with dense, or shape+coo, or shape+csr."},
                "eps": {"type": "number", "default": 1e-12},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "sparse_matvec",
        "description": "Compute sparse matrix-vector product y = A * x.",
        "input_schema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "object"},
                "vector": {"type": "array"},
            },
            "required": ["matrix", "vector"],
        },
    },
    {
        "name": "sparse_transpose",
        "description": "Compute transpose A^T in CSR and COO formats.",
        "input_schema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "object"},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "sparse_matmul",
        "description": "Multiply two sparse matrices C = A * B.",
        "input_schema": {
            "type": "object",
            "properties": {
                "a": {"type": "object"},
                "b": {"type": "object"},
                "eps": {"type": "number", "default": 1e-12},
            },
            "required": ["a", "b"],
        },
    },
    {
        "name": "solve_cg",
        "description": "Solve symmetric positive-definite linear system A * x = b using Conjugate Gradient.",
        "input_schema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "object"},
                "b": {"type": "array"},
                "x0": {"type": "array"},
                "tol": {"type": "number", "default": 1e-10},
                "max_iter": {"type": "integer", "default": 1000},
            },
            "required": ["matrix", "b"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


class _CSRMatrix:
    def __init__(self, rows: int, cols: int, indptr: list[int], indices: list[int], data: list[float]) -> None:
        self.rows = rows
        self.cols = cols
        self.indptr = indptr
        self.indices = indices
        self.data = data

    @property
    def nnz(self) -> int:
        return len(self.data)

    def to_coo(self) -> list[list[int | float]]:
        entries: list[list[int | float]] = []
        for r in range(self.rows):
            for idx in range(self.indptr[r], self.indptr[r + 1]):
                entries.append([r, self.indices[idx], round(self.data[idx], 12)])
        return entries

    def to_dict(self) -> dict[str, Any]:
        return {
            "shape": [self.rows, self.cols],
            "nnz": self.nnz,
            "csr": {
                "indptr": self.indptr,
                "indices": self.indices,
                "data": [round(v, 12) for v in self.data],
            },
            "coo": self.to_coo(),
        }

    def memory_stats(self) -> dict[str, Any]:
        total_cells = self.rows * self.cols
        dense_bytes = total_cells * 8
        csr_bytes = (self.rows + 1) * 4 + self.nnz * 12
        coo_bytes = self.nnz * 16
        sparsity = 1.0 - (self.nnz / total_cells) if total_cells > 0 else 0.0
        savings = (1.0 - csr_bytes / dense_bytes) if dense_bytes > 0 else 0.0
        return {
            "total_entries": total_cells,
            "nnz": self.nnz,
            "sparsity": round(sparsity, 6),
            "dense_bytes": dense_bytes,
            "csr_bytes": csr_bytes,
            "coo_bytes": coo_bytes,
            "csr_savings_ratio": round(savings, 6),
        }


def _build_csr_from_coo(rows: int, cols: int, entries: Sequence[tuple[int, int, float]], eps: float = 1e-12) -> _CSRMatrix:
    accum: dict[tuple[int, int], float] = {}
    for r, c, v in entries:
        if not (0 <= r < rows and 0 <= c < cols):
            raise ValueError(f"index ({r}, {c}) out of bounds for shape ({rows}, {cols})")
        if not math.isfinite(v):
            raise ValueError("matrix values must be finite")
        accum[(r, c)] = accum.get((r, c), 0.0) + v

    row_buckets: list[list[tuple[int, float]]] = [[] for _ in range(rows)]
    for (r, c), val in sorted(accum.items()):
        if abs(val) > eps:
            row_buckets[r].append((c, val))

    indptr = [0]
    indices: list[int] = []
    data: list[float] = []
    for bucket in row_buckets:
        for c, val in bucket:
            indices.append(c)
            data.append(val)
        indptr.append(len(data))
    return _CSRMatrix(rows, cols, indptr, indices, data)


def _parse_shape(raw: Any) -> tuple[int, int]:
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        raise ValueError("shape must be [rows, cols]")
    r, c = raw
    if isinstance(r, bool) or isinstance(c, bool) or not isinstance(r, int) or not isinstance(c, int):
        raise ValueError("shape dimensions must be integers")
    if r <= 0 or c <= 0:
        raise ValueError("shape dimensions must be > 0")
    return (r, c)


def _parse_matrix(raw: Any, eps: float = 1e-12) -> _CSRMatrix:
    if isinstance(raw, list):
        raw = {"dense": raw}
    if not isinstance(raw, dict):
        raise ValueError("matrix must be a dict with dense, coo, or csr data")

    if "dense" in raw:
        grid = raw["dense"]
        if not isinstance(grid, list) or not grid or not all(isinstance(row, list) for row in grid):
            raise ValueError("dense must be a non-empty 2D list")
        rows = len(grid)
        cols = len(grid[0])
        if cols == 0 or any(len(row) != cols for row in grid):
            raise ValueError("dense rows must all have equal positive length")
        entries: list[tuple[int, int, float]] = []
        for i, row in enumerate(grid):
            for j, val in enumerate(row):
                if isinstance(val, bool) or not isinstance(val, (int, float)):
                    raise ValueError(f"dense[{i}][{j}] must be numeric")
                fv = float(val)
                if abs(fv) > eps:
                    entries.append((i, j, fv))
        return _build_csr_from_coo(rows, cols, entries, eps=eps)

    rows, cols = _parse_shape(raw.get("shape"))
    if "coo" in raw:
        coo = raw["coo"]
        if not isinstance(coo, list):
            raise ValueError("coo must be a list of [row, col, value] triples")
        entries = []
        for idx, item in enumerate(coo):
            if not isinstance(item, (list, tuple)) or len(item) != 3:
                raise ValueError(f"coo[{idx}] must be [row, col, value]")
            r, c, v = item
            if isinstance(r, bool) or isinstance(c, bool) or not isinstance(r, int) or not isinstance(c, int):
                raise ValueError(f"coo[{idx}] indices must be integers")
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise ValueError(f"coo[{idx}] value must be numeric")
            entries.append((r, c, float(v)))
        return _build_csr_from_coo(rows, cols, entries, eps=eps)

    if "csr" in raw:
        csr = raw["csr"]
        if not isinstance(csr, dict):
            raise ValueError("csr must be an object with indptr, indices, data")
        indptr = csr.get("indptr")
        indices = csr.get("indices")
        data = csr.get("data")
        if not (isinstance(indptr, list) and isinstance(indices, list) and isinstance(data, list)):
            raise ValueError("csr requires indptr, indices, data lists")
        if len(indptr) != rows + 1 or len(indices) != len(data):
            raise ValueError("invalid CSR array lengths")
        entries = []
        for r in range(rows):
            start, end = indptr[r], indptr[r + 1]
            if start < 0 or end < start or end > len(data):
                raise ValueError("invalid CSR indptr monotonicity")
            for idx in range(start, end):
                entries.append((r, int(indices[idx]), float(data[idx])))
        return _build_csr_from_coo(rows, cols, entries, eps=eps)

    raise ValueError("matrix dict must specify 'dense', 'coo', or 'csr'")


def _parse_vec(raw: Any, expected_len: int, label: str) -> list[float]:
    if not isinstance(raw, list) or len(raw) != expected_len:
        raise ValueError(f"{label} must be a list of length {expected_len}")
    out: list[float] = []
    for i, val in enumerate(raw):
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            raise ValueError(f"{label}[{i}] must be numeric")
        fv = float(val)
        if not math.isfinite(fv):
            raise ValueError(f"{label}[{i}] must be finite")
        out.append(fv)
    return out


def _matvec(mat: _CSRMatrix, vec: Sequence[float]) -> list[float]:
    y = [0.0] * mat.rows
    for r in range(mat.rows):
        acc = 0.0
        for idx in range(mat.indptr[r], mat.indptr[r + 1]):
            acc += mat.data[idx] * vec[mat.indices[idx]]
        y[r] = acc
    return y


def _transpose(mat: _CSRMatrix) -> _CSRMatrix:
    entries: list[tuple[int, int, float]] = []
    for r in range(mat.rows):
        for idx in range(mat.indptr[r], mat.indptr[r + 1]):
            entries.append((mat.indices[idx], r, mat.data[idx]))
    return _build_csr_from_coo(mat.cols, mat.rows, entries, eps=0.0)


def _matmul(a: _CSRMatrix, b: _CSRMatrix, eps: float = 1e-12) -> _CSRMatrix:
    if a.cols != b.rows:
        raise ValueError(f"incompatible shapes ({a.rows}, {a.cols}) * ({b.rows}, {b.cols})")
    entries: list[tuple[int, int, float]] = []
    for r in range(a.rows):
        row_acc: dict[int, float] = {}
        for i in range(a.indptr[r], a.indptr[r + 1]):
            k = a.indices[i]
            aik = a.data[i]
            for j in range(b.indptr[k], b.indptr[k + 1]):
                col = b.indices[j]
                row_acc[col] = row_acc.get(col, 0.0) + aik * b.data[j]
        for col, val in row_acc.items():
            if abs(val) > eps:
                entries.append((r, col, val))
    return _build_csr_from_coo(a.rows, b.cols, entries, eps=eps)


def _is_symmetric(mat: _CSRMatrix, tol: float = 1e-9) -> bool:
    if mat.rows != mat.cols:
        return False
    lookup: dict[tuple[int, int], float] = {}
    for r in range(mat.rows):
        for i in range(mat.indptr[r], mat.indptr[r + 1]):
            lookup[(r, mat.indices[i])] = mat.data[i]
    for (r, c), v in lookup.items():
        if abs(v - lookup.get((c, r), 0.0)) > tol:
            return False
    return True


def _dot(u: Sequence[float], v: Sequence[float]) -> float:
    return sum(a * b for a, b in zip(u, v))


def _norm2(u: Sequence[float]) -> float:
    return math.sqrt(_dot(u, u))


def _tool_convert(args: dict[str, Any]) -> dict[str, Any]:
    eps = float(args.get("eps", 1e-12))
    mat = _parse_matrix(args.get("matrix"), eps=eps)
    out = mat.to_dict()
    out["memory"] = mat.memory_stats()
    return out


def _tool_matvec(args: dict[str, Any]) -> dict[str, Any]:
    mat = _parse_matrix(args.get("matrix"))
    vec = _parse_vec(args.get("vector"), mat.cols, "vector")
    y = _matvec(mat, vec)
    return {
        "shape": [mat.rows, mat.cols],
        "nnz": mat.nnz,
        "y": [round(v, 10) for v in y],
        "norm2": round(_norm2(y), 10),
    }


def _tool_transpose(args: dict[str, Any]) -> dict[str, Any]:
    mat = _parse_matrix(args.get("matrix"))
    tr = _transpose(mat)
    out = tr.to_dict()
    out["memory"] = tr.memory_stats()
    return out


def _tool_matmul(args: dict[str, Any]) -> dict[str, Any]:
    eps = float(args.get("eps", 1e-12))
    a = _parse_matrix(args.get("a"), eps=eps)
    b = _parse_matrix(args.get("b"), eps=eps)
    c = _matmul(a, b, eps=eps)
    out = c.to_dict()
    out["memory"] = c.memory_stats()
    return out


def _tool_solve_cg(args: dict[str, Any]) -> dict[str, Any]:
    mat = _parse_matrix(args.get("matrix"))
    if mat.rows != mat.cols:
        raise ValueError("matrix must be square for Conjugate Gradient")
    if not _is_symmetric(mat):
        raise ValueError("matrix must be symmetric for Conjugate Gradient")
    n = mat.rows
    b = _parse_vec(args.get("b"), n, "b")
    x = _parse_vec(args.get("x0"), n, "x0") if args.get("x0") is not None else [0.0] * n
    tol = float(args.get("tol", 1e-10))
    max_iter = args.get("max_iter", 1000)
    if isinstance(max_iter, bool) or not isinstance(max_iter, int) or max_iter < 1:
        raise ValueError("max_iter must be a positive integer")

    ax = _matvec(mat, x)
    r = [b[i] - ax[i] for i in range(n)]
    p = r[:]
    rs_old = _dot(r, r)
    b_norm = max(_norm2(b), 1.0)
    converged = math.sqrt(rs_old) <= tol * b_norm
    iters = 0

    for it in range(1, max_iter + 1):
        if converged:
            break
        ap = _matvec(mat, p)
        denom = _dot(p, ap)
        if denom <= 1e-18:
            raise ValueError("matrix is not positive definite (p^T A p <= 0)")
        alpha = rs_old / denom
        x = [x[i] + alpha * p[i] for i in range(n)]
        r = [r[i] - alpha * ap[i] for i in range(n)]
        rs_new = _dot(r, r)
        iters = it
        if math.sqrt(rs_new) <= tol * b_norm:
            rs_old = rs_new
            converged = True
            break
        beta = rs_new / rs_old
        p = [r[i] + beta * p[i] for i in range(n)]
        rs_old = rs_new

    return {
        "n": n,
        "nnz": mat.nnz,
        "converged": converged,
        "iterations": iters,
        "residual_norm": round(math.sqrt(rs_old), 12),
        "x": [round(v, 9) for v in x],
    }


_DISPATCH = {
    "convert_sparse": _tool_convert,
    "sparse_matvec": _tool_matvec,
    "sparse_transpose": _tool_transpose,
    "sparse_matmul": _tool_matmul,
    "solve_cg": _tool_solve_cg,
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
    parser = argparse.ArgumentParser(prog="sparse_matrix_kit")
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
