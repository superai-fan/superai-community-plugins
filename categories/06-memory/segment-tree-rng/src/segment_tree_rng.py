"""Pure-Python Segment Tree and Fenwick/BIT range-query engine."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-segment-tree-rng"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "range_query",
        "description": "Build a Segment Tree for sum, min, max, or gcd with optional point updates and range queries.",
        "parameters": {
            "type": "object",
            "properties": {
                "values": {"type": "array"},
                "op": {"type": "string", "default": "sum"},
                "updates": {"type": "array", "default": []},
                "queries": {"type": "array", "default": []},
            },
            "required": ["values"],
        },
    },
    {
        "name": "range_add_query",
        "description": "Lazy-propagation Segment Tree supporting interleaved range-add updates and sum/min/max queries.",
        "parameters": {
            "type": "object",
            "properties": {
                "values": {"type": "array"},
                "ops": {"type": "array", "description": "List of {type: add|sum|min|max, l, r, delta?}."},
            },
            "required": ["values", "ops"],
        },
    },
    {
        "name": "fenwick_prefix_search",
        "description": "Fenwick/BIT supporting point-add updates, range sums, and O(log N) prefix lower_bound search.",
        "parameters": {
            "type": "object",
            "properties": {
                "values": {"type": "array"},
                "updates": {"type": "array", "default": []},
                "range_queries": {"type": "array", "default": []},
                "lower_bound_targets": {"type": "array", "default": []},
            },
            "required": ["values"],
        },
    },
    {
        "name": "timeline_window_stats",
        "description": "Compute sum, min, max, and average over named inclusive windows of a timeline array.",
        "parameters": {
            "type": "object",
            "properties": {
                "values": {"type": "array"},
                "windows": {"type": "array", "description": "List of {name, l, r} window definitions."},
            },
            "required": ["values", "windows"],
        },
    },
    {
        "name": "benchmark_ops",
        "description": "Compare Segment Tree operation count against naive O(N) scan for a workload.",
        "parameters": {
            "type": "object",
            "properties": {
                "values": {"type": "array"},
                "queries": {"type": "array"},
                "op": {"type": "string", "default": "sum"},
            },
            "required": ["values", "queries"],
        },
    },
]


def _normalize_values(raw: Any) -> list[int | float]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("values must be a non-empty numeric list")
    out: list[int | float] = []
    for v in raw:
        if isinstance(v, bool):
            raise ValueError("values cannot contain booleans")
        out.append(int(v) if isinstance(v, int) or (isinstance(v, float) and v.is_integer()) else float(v))
    return out


def _check_bounds(left: int, right: int, n: int) -> tuple[int, int]:
    if left < 0 or right < 0 or left > right or right >= n:
        raise ValueError(f"invalid inclusive range [{left}, {right}] for length {n}")
    return left, right


class _SegTree:
    """Iterative Segment Tree supporting sum, min, max, and gcd."""

    def __init__(self, values: list[int | float], op: str) -> None:
        if op not in ("sum", "min", "max", "gcd"):
            raise ValueError("op must be 'sum', 'min', 'max', or 'gcd'")
        self.op = op
        self.n = len(values)
        self.size = 1
        while self.size < self.n:
            self.size <<= 1
        self.identity = self._id_val()
        self.tree: list[int | float] = [self.identity] * (2 * self.size)
        for i, v in enumerate(values):
            self.tree[self.size + i] = abs(int(v)) if op == "gcd" else v
        for i in range(self.size - 1, 0, -1):
            self.tree[i] = self._combine(self.tree[2 * i], self.tree[2 * i + 1])

    def _id_val(self) -> int | float:
        if self.op == "sum" or self.op == "gcd":
            return 0
        if self.op == "min":
            return math.inf
        return -math.inf

    def _combine(self, a: int | float, b: int | float) -> int | float:
        if self.op == "sum":
            return a + b
        if self.op == "min":
            return a if a < b else b
        if self.op == "max":
            return a if a > b else b
        return math.gcd(int(a), int(b))

    def point_set(self, index: int, value: int | float) -> int:
        if not (0 <= index < self.n):
            raise ValueError(f"update index {index} out of range")
        pos = self.size + index
        self.tree[pos] = abs(int(value)) if self.op == "gcd" else value
        ops = 1
        pos >>= 1
        while pos >= 1:
            self.tree[pos] = self._combine(self.tree[2 * pos], self.tree[2 * pos + 1])
            pos >>= 1
            ops += 1
        return ops

    def query(self, left: int, right: int) -> tuple[int | float, int]:
        l_idx, r_idx = _check_bounds(left, right, self.n)
        l_idx += self.size
        r_idx += self.size
        res_l = self.identity
        res_r = self.identity
        ops = 0
        while l_idx <= r_idx:
            if l_idx & 1:
                res_l = self._combine(res_l, self.tree[l_idx])
                l_idx += 1
                ops += 1
            if not (r_idx & 1):
                res_r = self._combine(self.tree[r_idx], res_r)
                r_idx -= 1
                ops += 1
            l_idx >>= 1
            r_idx >>= 1
        return self._combine(res_l, res_r), max(1, ops)


class _LazySegTree:
    """Recursive lazy-propagation Segment Tree for range-add + sum/min/max."""

    def __init__(self, values: list[int | float]) -> None:
        self.n = len(values)
        self.size = 4 * max(1, self.n)
        self.sum_t: list[float] = [0.0] * self.size
        self.min_t: list[float] = [0.0] * self.size
        self.max_t: list[float] = [0.0] * self.size
        self.lazy: list[float] = [0.0] * self.size
        self._build(1, 0, self.n - 1, [float(v) for v in values])

    def _build(self, node: int, lo: int, hi: int, vals: list[float]) -> None:
        if lo == hi:
            v = vals[lo]
            self.sum_t[node] = v
            self.min_t[node] = v
            self.max_t[node] = v
            return
        mid = (lo + hi) // 2
        self._build(node * 2, lo, mid, vals)
        self._build(node * 2 + 1, mid + 1, hi, vals)
        self._pull(node)

    def _apply(self, node: int, lo: int, hi: int, delta: float) -> None:
        self.sum_t[node] += delta * (hi - lo + 1)
        self.min_t[node] += delta
        self.max_t[node] += delta
        self.lazy[node] += delta

    def _push(self, node: int, lo: int, hi: int) -> None:
        if self.lazy[node] != 0.0 and lo < hi:
            mid = (lo + hi) // 2
            d = self.lazy[node]
            self._apply(node * 2, lo, mid, d)
            self._apply(node * 2 + 1, mid + 1, hi, d)
            self.lazy[node] = 0.0

    def _pull(self, node: int) -> None:
        self.sum_t[node] = self.sum_t[node * 2] + self.sum_t[node * 2 + 1]
        self.min_t[node] = min(self.min_t[node * 2], self.min_t[node * 2 + 1])
        self.max_t[node] = max(self.max_t[node * 2], self.max_t[node * 2 + 1])

    def range_add(self, ql: int, qr: int, delta: float) -> None:
        _check_bounds(ql, qr, self.n)
        self._update(1, 0, self.n - 1, ql, qr, delta)

    def _update(self, node: int, lo: int, hi: int, ql: int, qr: int, delta: float) -> None:
        if ql <= lo and hi <= qr:
            self._apply(node, lo, hi, delta)
            return
        self._push(node, lo, hi)
        mid = (lo + hi) // 2
        if ql <= mid:
            self._update(node * 2, lo, mid, ql, qr, delta)
        if qr > mid:
            self._update(node * 2 + 1, mid + 1, hi, ql, qr, delta)
        self._pull(node)

    def range_query(self, ql: int, qr: int, op: str) -> float:
        _check_bounds(ql, qr, self.n)
        return self._query(1, 0, self.n - 1, ql, qr, op)

    def _query(self, node: int, lo: int, hi: int, ql: int, qr: int, op: str) -> float:
        if ql <= lo and hi <= qr:
            if op == "sum":
                return self.sum_t[node]
            if op == "min":
                return self.min_t[node]
            return self.max_t[node]
        self._push(node, lo, hi)
        mid = (lo + hi) // 2
        vals = []
        if ql <= mid:
            vals.append(self._query(node * 2, lo, mid, ql, qr, op))
        if qr > mid:
            vals.append(self._query(node * 2 + 1, mid + 1, hi, ql, qr, op))
        if op == "sum":
            return sum(vals)
        if op == "min":
            return min(vals)
        return max(vals)


class _FenwickTree:
    """1-indexed Binary Indexed Tree (BIT) with binary lifting lower_bound."""

    def __init__(self, values: list[int | float]) -> None:
        self.n = len(values)
        self.bit = [0.0] * (self.n + 1)
        for i, v in enumerate(values):
            if v < 0:
                raise ValueError("fenwick values must be non-negative for prefix binary search")
            self.add(i, float(v))

    def add(self, idx: int, delta: float) -> None:
        if not (0 <= idx < self.n):
            raise ValueError(f"index {idx} out of range")
        pos = idx + 1
        while pos <= self.n:
            self.bit[pos] += delta
            pos += pos & -pos

    def prefix_sum(self, idx: int) -> float:
        if idx < 0:
            return 0.0
        pos = min(idx + 1, self.n)
        total = 0.0
        while pos > 0:
            total += self.bit[pos]
            pos -= pos & -pos
        return total

    def range_sum(self, left: int, right: int) -> float:
        _check_bounds(left, right, self.n)
        return self.prefix_sum(right) - (self.prefix_sum(left - 1) if left > 0 else 0.0)

    def lower_bound(self, target: float) -> int:
        if target <= 0:
            return 0
        pos = 0
        step = 1 << self.n.bit_length()
        acc = 0.0
        while step > 0:
            nxt = pos + step
            if nxt <= self.n and acc + self.bit[nxt] < target:
                acc += self.bit[nxt]
                pos = nxt
            step >>= 1
        return pos if pos < self.n else -1


def _clean_num(val: int | float) -> int | float:
    if isinstance(val, float) and val.is_integer():
        return int(val)
    return round(val, 6) if isinstance(val, float) else val


def _tool_range_query(args: dict[str, Any]) -> dict[str, Any]:
    values = _normalize_values(args.get("values"))
    op = str(args.get("op", "sum")).lower()
    seg = _SegTree(values, op)
    for u in args.get("updates", []):
        seg.point_set(int(u["index"]), float(u["value"]))
    answers = []
    for q in args.get("queries", []):
        if isinstance(q, list) and len(q) == 2:
            l_i, r_i = int(q[0]), int(q[1])
        else:
            l_i, r_i = int(q["l"]), int(q["r"])
        val, ops = seg.query(l_i, r_i)
        answers.append({"l": l_i, "r": r_i, "value": _clean_num(val), "tree_ops": ops})
    return {"op": op, "length": len(values), "query_count": len(answers), "answers": answers}


def _tool_range_add_query(args: dict[str, Any]) -> dict[str, Any]:
    values = _normalize_values(args.get("values"))
    ops = args.get("ops")
    if not isinstance(ops, list) or not ops:
        raise ValueError("ops must be a non-empty list")
    lazy = _LazySegTree(values)
    results = []
    for step in ops:
        kind = str(step.get("type", "")).lower()
        l_i, r_i = int(step["l"]), int(step["r"])
        if kind == "add":
            lazy.range_add(l_i, r_i, float(step["delta"]))
        elif kind in ("sum", "min", "max"):
            val = lazy.range_query(l_i, r_i, kind)
            results.append({"type": kind, "l": l_i, "r": r_i, "value": _clean_num(val)})
        else:
            raise ValueError(f"unsupported lazy op type: {kind}")
    return {"length": len(values), "query_results": results}


def _tool_fenwick_prefix_search(args: dict[str, Any]) -> dict[str, Any]:
    values = _normalize_values(args.get("values"))
    bit = _FenwickTree(values)
    for u in args.get("updates", []):
        delta = float(u["delta"])
        if delta < 0:
            raise ValueError("fenwick update deltas must be non-negative")
        bit.add(int(u["index"]), delta)
    range_sums = []
    for q in args.get("range_queries", []):
        l_i, r_i = (int(q[0]), int(q[1])) if isinstance(q, list) else (int(q["l"]), int(q["r"]))
        range_sums.append({"l": l_i, "r": r_i, "sum": _clean_num(bit.range_sum(l_i, r_i))})
    bounds = []
    for tgt in args.get("lower_bound_targets", []):
        t_val = float(tgt)
        idx = bit.lower_bound(t_val)
        bounds.append({"target": _clean_num(t_val), "first_index": idx, "prefix_sum": _clean_num(bit.prefix_sum(idx)) if idx >= 0 else None})
    return {
        "length": len(values),
        "total_sum": _clean_num(bit.prefix_sum(len(values) - 1)),
        "range_sums": range_sums,
        "lower_bounds": bounds,
    }


def _tool_timeline_window_stats(args: dict[str, Any]) -> dict[str, Any]:
    values = _normalize_values(args.get("values"))
    windows = args.get("windows")
    if not isinstance(windows, list) or not windows:
        raise ValueError("windows must be a non-empty list")
    st_sum = _SegTree(values, "sum")
    st_min = _SegTree(values, "min")
    st_max = _SegTree(values, "max")
    out = []
    for idx, w in enumerate(windows):
        l_i, r_i = int(w["l"]), int(w["r"])
        s, _ = st_sum.query(l_i, r_i)
        mn, _ = st_min.query(l_i, r_i)
        mx, _ = st_max.query(l_i, r_i)
        span = r_i - l_i + 1
        out.append({
            "name": str(w.get("name", f"win_{idx}")),
            "l": l_i,
            "r": r_i,
            "count": span,
            "sum": _clean_num(s),
            "min": _clean_num(mn),
            "max": _clean_num(mx),
            "avg": round(float(s) / float(span), 4),
        })
    return {"length": len(values), "windows": out}


def _tool_benchmark_ops(args: dict[str, Any]) -> dict[str, Any]:
    values = _normalize_values(args.get("values"))
    queries = args.get("queries")
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    op = str(args.get("op", "sum")).lower()
    seg = _SegTree(values, op)
    tree_ops = 0
    naive_ops = 0
    for q in queries:
        l_i, r_i = (int(q[0]), int(q[1])) if isinstance(q, list) else (int(q["l"]), int(q["r"]))
        _, ops = seg.query(l_i, r_i)
        tree_ops += ops
        naive_ops += (r_i - l_i + 1)
    return {
        "op": op,
        "array_length": len(values),
        "query_count": len(queries),
        "segment_tree_ops": tree_ops,
        "naive_scan_ops": naive_ops,
        "speedup_ratio": round(naive_ops / float(max(1, tree_ops)), 3),
    }


_HANDLERS = {
    "range_query": _tool_range_query,
    "range_add_query": _tool_range_add_query,
    "fenwick_prefix_search": _tool_fenwick_prefix_search,
    "timeline_window_stats": _tool_timeline_window_stats,
    "benchmark_ops": _tool_benchmark_ops,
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
    parser = argparse.ArgumentParser(description="Segment Tree Range Engine CLI")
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
