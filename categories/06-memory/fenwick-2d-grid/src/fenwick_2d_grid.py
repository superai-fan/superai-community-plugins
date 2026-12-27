"""Pure-Python 2D Binary Indexed Tree (Fenwick) and sparse prefix-sum matrix."""

from __future__ import annotations

import argparse
import bisect
import json
import sys
from typing import Any

PLUGIN_ID = "superai-fenwick-2d-grid"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "rect_sum_queries",
        "description": "Build a 2D Fenwick Tree, apply optional point updates, and answer sub-rectangle sum/density queries.",
        "parameters": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array"},
                "updates": {"type": "array", "default": []},
                "queries": {"type": "array", "default": []},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "sparse_rect_query",
        "description": "Coordinate-compressed 2D rectangle sum queries over large sparse coordinate spaces.",
        "parameters": {
            "type": "object",
            "properties": {
                "points": {"type": "array", "description": "List of {r, c, value} objects."},
                "queries": {"type": "array", "description": "List of [r1, c1, r2, c2] inclusive bounds."},
            },
            "required": ["points", "queries"],
        },
    },
    {
        "name": "find_hot_regions",
        "description": "Slide a window across a 2D matrix via Fenwick Tree to find top-K highest-density regions.",
        "parameters": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array"},
                "window_h": {"type": "integer", "default": 2},
                "window_w": {"type": "integer", "default": 2},
                "top_k": {"type": "integer", "default": 5},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "matrix_diff",
        "description": "Apply delta events to a matrix and report total delta plus NW/NE/SW/SE quadrant sums.",
        "parameters": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array"},
                "updates": {"type": "array", "default": []},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "benchmark_2d",
        "description": "Compare 2D Fenwick Tree operation counts against naive sub-rectangle scans.",
        "parameters": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array"},
                "queries": {"type": "array"},
            },
            "required": ["matrix", "queries"],
        },
    },
]


def _clean_num(val: float) -> int | float:
    return int(val) if float(val).is_integer() else round(val, 6)


def _normalize_matrix(raw: Any) -> list[list[float]]:
    if not isinstance(raw, list) or not raw or not isinstance(raw[0], list) or not raw[0]:
        raise ValueError("matrix must be a non-empty 2D list")
    cols = len(raw[0])
    out: list[list[float]] = []
    for r_i, row in enumerate(raw):
        if not isinstance(row, list) or len(row) != cols:
            raise ValueError(f"matrix row {r_i} must have length {cols}")
        out.append([float(v) for v in row])
    return out


class _Fenwick2D:
    """1-indexed 2D Binary Indexed Tree with exact op counting."""

    def __init__(self, rows: int, cols: int) -> None:
        if rows <= 0 or cols <= 0:
            raise ValueError("rows and cols must be positive")
        self.rows = rows
        self.cols = cols
        self.grid = [[0.0] * cols for _ in range(rows)]
        self.bit = [[0.0] * (cols + 1) for _ in range(rows + 1)]

    def add(self, r: int, c: int, delta: float) -> int:
        if not (0 <= r < self.rows and 0 <= c < self.cols):
            raise ValueError(f"cell ({r}, {c}) out of bounds")
        self.grid[r][c] += delta
        ops = 0
        i = r + 1
        while i <= self.rows:
            j = c + 1
            while j <= self.cols:
                self.bit[i][j] += delta
                j += j & -j
                ops += 1
            i += i & -i
        return ops

    def set_val(self, r: int, c: int, value: float) -> int:
        delta = value - self.grid[r][c]
        return self.add(r, c, delta)

    def prefix_sum(self, r: int, c: int) -> tuple[float, int]:
        if r < 0 or c < 0:
            return 0.0, 0
        total = 0.0
        ops = 0
        i = min(r + 1, self.rows)
        while i > 0:
            j = min(c + 1, self.cols)
            while j > 0:
                total += self.bit[i][j]
                j -= j & -j
                ops += 1
            i -= i & -i
        return total, ops

    def rect_sum(self, r1: int, c1: int, r2: int, c2: int) -> tuple[float, int]:
        if r1 < 0 or c1 < 0 or r2 >= self.rows or c2 >= self.cols or r1 > r2 or c1 > c2:
            raise ValueError(f"invalid sub-rectangle [{r1},{c1},{r2},{c2}] for {self.rows}x{self.cols}")
        s1, o1 = self.prefix_sum(r2, c2)
        s2, o2 = self.prefix_sum(r1 - 1, c2)
        s3, o3 = self.prefix_sum(r2, c1 - 1)
        s4, o4 = self.prefix_sum(r1 - 1, c1 - 1)
        return s1 - s2 - s3 + s4, max(1, o1 + o2 + o3 + o4)

    @classmethod
    def from_matrix(cls, matrix: list[list[float]]) -> _Fenwick2D:
        bit = cls(len(matrix), len(matrix[0]))
        for r_i, row in enumerate(matrix):
            for c_i, val in enumerate(row):
                if val != 0.0:
                    bit.add(r_i, c_i, val)
        return bit


def _tool_rect_sum_queries(args: dict[str, Any]) -> dict[str, Any]:
    mat = _normalize_matrix(args.get("matrix"))
    bit = _Fenwick2D.from_matrix(mat)
    for u in args.get("updates", []):
        r, c = int(u["r"]), int(u["c"])
        if "delta" in u:
            bit.add(r, c, float(u["delta"]))
        elif "value" in u:
            bit.set_val(r, c, float(u["value"]))
        else:
            raise ValueError("update requires 'delta' or 'value'")
    answers = []
    for q in args.get("queries", []):
        r1, c1, r2, c2 = (int(q[0]), int(q[1]), int(q[2]), int(q[3])) if isinstance(q, list) else (int(q["r1"]), int(q["c1"]), int(q["r2"]), int(q["c2"]))
        s, ops = bit.rect_sum(r1, c1, r2, c2)
        area = (r2 - r1 + 1) * (c2 - c1 + 1)
        answers.append({
            "rect": [r1, c1, r2, c2],
            "area": area,
            "sum": _clean_num(s),
            "density": round(s / float(area), 4),
            "bit_ops": ops,
        })
    total_s, _ = bit.rect_sum(0, 0, bit.rows - 1, bit.cols - 1)
    return {
        "rows": bit.rows,
        "cols": bit.cols,
        "total_sum": _clean_num(total_s),
        "answers": answers,
    }


def _tool_sparse_rect_query(args: dict[str, Any]) -> dict[str, Any]:
    pts = args.get("points")
    queries = args.get("queries")
    if not isinstance(pts, list) or not pts:
        raise ValueError("points must be a non-empty list")
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")

    rs = sorted({float(p["r"]) for p in pts})
    cs = sorted({float(p["c"]) for p in pts})
    r_idx = {v: i for i, v in enumerate(rs)}
    c_idx = {v: i for i, v in enumerate(cs)}
    bit = _Fenwick2D(len(rs), len(cs))
    for p in pts:
        bit.add(r_idx[float(p["r"])], c_idx[float(p["c"])], float(p["value"]))

    answers = []
    for q in queries:
        r1, c1, r2, c2 = (float(q[0]), float(q[1]), float(q[2]), float(q[3]))
        ir1 = bisect.bisect_left(rs, r1)
        ir2 = bisect.bisect_right(rs, r2) - 1
        ic1 = bisect.bisect_left(cs, c1)
        ic2 = bisect.bisect_right(cs, c2) - 1
        if ir1 > ir2 or ic1 > ic2 or ir1 >= len(rs) or ic1 >= len(cs):
            answers.append({"rect": [r1, c1, r2, c2], "sum": 0})
        else:
            s, _ = bit.rect_sum(ir1, ic1, ir2, ic2)
            answers.append({"rect": [r1, c1, r2, c2], "sum": _clean_num(s)})
    return {
        "compressed_rows": len(rs),
        "compressed_cols": len(cs),
        "point_count": len(pts),
        "answers": answers,
    }


def _tool_find_hot_regions(args: dict[str, Any]) -> dict[str, Any]:
    mat = _normalize_matrix(args.get("matrix"))
    bit = _Fenwick2D.from_matrix(mat)
    wh = max(1, int(args.get("window_h", 2)))
    ww = max(1, int(args.get("window_w", 2)))
    top_k = max(1, int(args.get("top_k", 5)))
    if wh > bit.rows or ww > bit.cols:
        raise ValueError("window size exceeds matrix dimensions")

    regions = []
    area = wh * ww
    for r in range(bit.rows - wh + 1):
        for c in range(bit.cols - ww + 1):
            s, _ = bit.rect_sum(r, c, r + wh - 1, c + ww - 1)
            regions.append({
                "rect": [r, c, r + wh - 1, c + ww - 1],
                "sum": _clean_num(s),
                "density": round(s / float(area), 4),
            })
    regions.sort(key=lambda x: (-x["sum"], x["rect"]))
    return {"window_h": wh, "window_w": ww, "regions_scanned": len(regions), "top_regions": regions[:top_k]}


def _tool_matrix_diff(args: dict[str, Any]) -> dict[str, Any]:
    mat = _normalize_matrix(args.get("matrix"))
    bit = _Fenwick2D.from_matrix(mat)
    before_total, _ = bit.rect_sum(0, 0, bit.rows - 1, bit.cols - 1)
    applied = 0
    for u in args.get("updates", []):
        r, c = int(u["r"]), int(u["c"])
        bit.add(r, c, float(u["delta"]))
        applied += 1
    after_total, _ = bit.rect_sum(0, 0, bit.rows - 1, bit.cols - 1)
    mid_r = max(0, (bit.rows - 1) // 2)
    mid_c = max(0, (bit.cols - 1) // 2)
    quads: dict[str, int | float] = {}
    quads["NW"] = _clean_num(bit.rect_sum(0, 0, mid_r, mid_c)[0])
    quads["NE"] = _clean_num(bit.rect_sum(0, mid_c + 1, mid_r, bit.cols - 1)[0]) if mid_c + 1 < bit.cols else 0
    quads["SW"] = _clean_num(bit.rect_sum(mid_r + 1, 0, bit.rows - 1, mid_c)[0]) if mid_r + 1 < bit.rows else 0
    quads["SE"] = _clean_num(bit.rect_sum(mid_r + 1, mid_c + 1, bit.rows - 1, bit.cols - 1)[0]) if (mid_r + 1 < bit.rows and mid_c + 1 < bit.cols) else 0
    return {
        "updates_applied": applied,
        "total_before": _clean_num(before_total),
        "total_after": _clean_num(after_total),
        "total_delta": _clean_num(after_total - before_total),
        "quadrants": quads,
    }


def _tool_benchmark_2d(args: dict[str, Any]) -> dict[str, Any]:
    mat = _normalize_matrix(args.get("matrix"))
    queries = args.get("queries")
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    bit = _Fenwick2D.from_matrix(mat)
    bit_ops = 0
    naive_ops = 0
    for q in queries:
        r1, c1, r2, c2 = int(q[0]), int(q[1]), int(q[2]), int(q[3])
        _, ops = bit.rect_sum(r1, c1, r2, c2)
        bit_ops += ops
        naive_ops += (r2 - r1 + 1) * (c2 - c1 + 1)
    return {
        "rows": bit.rows,
        "cols": bit.cols,
        "query_count": len(queries),
        "fenwick_2d_ops": bit_ops,
        "naive_scan_ops": naive_ops,
        "speedup_ratio": round(naive_ops / float(max(1, bit_ops)), 3),
    }


_HANDLERS = {
    "rect_sum_queries": _tool_rect_sum_queries,
    "sparse_rect_query": _tool_sparse_rect_query,
    "find_hot_regions": _tool_find_hot_regions,
    "matrix_diff": _tool_matrix_diff,
    "benchmark_2d": _tool_benchmark_2d,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments if arguments is not None else {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="2D Fenwick Prefix Grid CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "Arguments JSON must be an object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
