"""Pure-Python N-dimensional KD-tree spatial and embedding index."""

from __future__ import annotations

import argparse
import heapq
import json
import math
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-kd-tree-spatial"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_index",
        "description": "Build a balanced N-D KD-tree over vectors and return structure statistics.",
        "parameters": {
            "type": "object",
            "properties": {
                "points": {"type": "array", "description": "List of {id, vec, meta?} objects."},
                "split_strategy": {"type": "string", "default": "max_spread"},
            },
            "required": ["points"],
        },
    },
    {
        "name": "query_knn",
        "description": "Exact k-NN search using hyperplane distance pruning.",
        "parameters": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "query": {"type": "array"},
                "k": {"type": "integer", "default": 3},
                "metric": {"type": "string", "default": "euclidean"},
                "split_strategy": {"type": "string", "default": "max_spread"},
            },
            "required": ["points", "query"],
        },
    },
    {
        "name": "query_radius",
        "description": "Exact radius search returning all vectors within radius distance.",
        "parameters": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "query": {"type": "array"},
                "radius": {"type": "number"},
                "metric": {"type": "string", "default": "euclidean"},
                "split_strategy": {"type": "string", "default": "max_spread"},
            },
            "required": ["points", "query", "radius"],
        },
    },
    {
        "name": "benchmark_vs_bruteforce",
        "description": "Benchmark KD-tree k-NN against brute-force scan and verify exact recall@K.",
        "parameters": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "queries": {"type": "array"},
                "k": {"type": "integer", "default": 3},
                "metric": {"type": "string", "default": "euclidean"},
                "split_strategy": {"type": "string", "default": "max_spread"},
            },
            "required": ["points", "queries"],
        },
    },
    {
        "name": "audit_balance",
        "description": "Report tree height skew, depth histogram, and per-axis spread variance.",
        "parameters": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "split_strategy": {"type": "string", "default": "max_spread"},
            },
            "required": ["points"],
        },
    },
]


def _normalize_points(raw: Any) -> tuple[list[dict[str, Any]], int]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("points must be a non-empty list")
    pts: list[dict[str, Any]] = []
    seen: set[str] = set()
    dim: int | None = None
    for idx, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"points[{idx}] must be an object")
        pid = str(item.get("id", f"p_{idx}")).strip()
        if not pid or pid in seen:
            raise ValueError(f"invalid or duplicate point id at index {idx}")
        seen.add(pid)
        vec_raw = item.get("vec")
        if not isinstance(vec_raw, list) or not vec_raw:
            raise ValueError(f"points[{idx}].vec must be a non-empty numeric list")
        vec = [float(v) for v in vec_raw]
        if dim is None:
            dim = len(vec)
        elif len(vec) != dim:
            raise ValueError("all point vectors must share identical dimension")
        pts.append({"id": pid, "vec": vec, "meta": item.get("meta")})
    return pts, dim or 0


def _distance(a: list[float], b: list[float], metric: str) -> float:
    if metric == "euclidean":
        return math.sqrt(sum((x - y) * (x - y) for x, y in zip(a, b)))
    if metric == "manhattan":
        return sum(abs(x - y) for x, y in zip(a, b))
    raise ValueError("metric must be 'euclidean' or 'manhattan'")


class _KDNode:
    __slots__ = ("point", "axis", "left", "right", "depth")

    def __init__(self, point: dict[str, Any], axis: int, depth: int) -> None:
        self.point = point
        self.axis = axis
        self.depth = depth
        self.left: _KDNode | None = None
        self.right: _KDNode | None = None


class _KDTree:
    def __init__(self, points: list[dict[str, Any]], dim: int, split_strategy: str = "max_spread") -> None:
        if split_strategy not in ("cyclic", "max_spread"):
            raise ValueError("split_strategy must be 'cyclic' or 'max_spread'")
        self.dim = dim
        self.size = len(points)
        self.split_strategy = split_strategy
        self.axis_counts: Counter[int] = Counter()
        self.root = self._build(list(points), 0)

    def _choose_axis(self, pts: list[dict[str, Any]], depth: int) -> int:
        if self.split_strategy == "cyclic" or len(pts) <= 1:
            return depth % self.dim
        best_axis = 0
        best_spread = -1.0
        for ax in range(self.dim):
            vals = [p["vec"][ax] for p in pts]
            spread = max(vals) - min(vals)
            if spread > best_spread:
                best_spread = spread
                best_axis = ax
        return best_axis

    def _build(self, pts: list[dict[str, Any]], depth: int) -> _KDNode | None:
        if not pts:
            return None
        axis = self._choose_axis(pts, depth)
        self.axis_counts[axis] += 1
        pts.sort(key=lambda p: (p["vec"][axis], p["id"]))
        mid = len(pts) // 2
        node = _KDNode(pts[mid], axis, depth)
        node.left = self._build(pts[:mid], depth + 1)
        node.right = self._build(pts[mid + 1:], depth + 1)
        return node

    def knn(self, query: list[float], k: int, metric: str) -> tuple[list[dict[str, Any]], int]:
        if k <= 0:
            raise ValueError("k must be positive")
        heap: list[tuple[float, str, dict[str, Any]]] = []
        visited = 0

        def search(node: _KDNode | None) -> None:
            nonlocal visited
            if node is None:
                return
            visited += 1
            d = _distance(query, node.point["vec"], metric)
            # Max-heap emulated with negated distances.
            if len(heap) < k:
                heapq.heappush(heap, (-d, node.point["id"], node.point))
            elif d < -heap[0][0]:
                heapq.heapreplace(heap, (-d, node.point["id"], node.point))

            diff = query[node.axis] - node.point["vec"][node.axis]
            first, second = (node.left, node.right) if diff <= 0.0 else (node.right, node.left)
            search(first)
            if len(heap) < k or abs(diff) <= -heap[0][0]:
                search(second)

        search(self.root)
        rows = sorted(heap, key=lambda x: (-x[0], x[1]))
        return [
            {"id": pt["id"], "distance": round(-neg_d, 6), "vec": pt["vec"], "meta": pt["meta"]}
            for neg_d, _, pt in rows
        ], visited

    def radius_search(self, query: list[float], radius: float, metric: str) -> tuple[list[dict[str, Any]], int]:
        if radius < 0.0:
            raise ValueError("radius must be >= 0")
        hits: list[dict[str, Any]] = []
        visited = 0

        def search(node: _KDNode | None) -> None:
            nonlocal visited
            if node is None:
                return
            visited += 1
            d = _distance(query, node.point["vec"], metric)
            if d <= radius:
                hits.append({"id": node.point["id"], "distance": round(d, 6), "vec": node.point["vec"], "meta": node.point["meta"]})
            diff = query[node.axis] - node.point["vec"][node.axis]
            first, second = (node.left, node.right) if diff <= 0.0 else (node.right, node.left)
            search(first)
            if abs(diff) <= radius:
                search(second)

        search(self.root)
        hits.sort(key=lambda h: (h["distance"], h["id"]))
        return hits, visited

    def balance_stats(self) -> dict[str, Any]:
        depth_hist: Counter[int] = Counter()
        leaf_depths: list[int] = []
        max_depth = 0

        def walk(node: _KDNode | None) -> None:
            nonlocal max_depth
            if node is None:
                return
            depth_hist[node.depth] += 1
            if node.depth > max_depth:
                max_depth = node.depth
            if node.left is None and node.right is None:
                leaf_depths.append(node.depth)
            else:
                walk(node.left)
                walk(node.right)

        walk(self.root)
        ideal_height = int(math.floor(math.log2(max(1, self.size))))
        min_leaf = min(leaf_depths) if leaf_depths else 0
        return {
            "point_count": self.size,
            "dimensions": self.dim,
            "split_strategy": self.split_strategy,
            "height": max_depth,
            "ideal_height": ideal_height,
            "leaf_count": len(leaf_depths),
            "min_leaf_depth": min_leaf,
            "height_skew": max_depth - min_leaf,
            "axis_split_counts": {str(k): v for k, v in sorted(self.axis_counts.items())},
            "depth_histogram": {str(k): v for k, v in sorted(depth_hist.items())},
        }


def _validate_query(query: Any, dim: int) -> list[float]:
    if not isinstance(query, list) or len(query) != dim:
        raise ValueError(f"query must be a numeric list of length {dim}")
    return [float(v) for v in query]


def _tool_build_index(args: dict[str, Any]) -> dict[str, Any]:
    pts, dim = _normalize_points(args.get("points"))
    tree = _KDTree(pts, dim, str(args.get("split_strategy", "max_spread")))
    return tree.balance_stats()


def _tool_query_knn(args: dict[str, Any]) -> dict[str, Any]:
    pts, dim = _normalize_points(args.get("points"))
    query = _validate_query(args.get("query"), dim)
    k = int(args.get("k", 3))
    metric = str(args.get("metric", "euclidean"))
    tree = _KDTree(pts, dim, str(args.get("split_strategy", "max_spread")))
    neighbors, visited = tree.knn(query, k, metric)
    prune_ratio = round(max(0.0, 1.0 - visited / float(len(pts))), 4)
    return {
        "metric": metric,
        "k": k,
        "nodes_visited": visited,
        "total_points": len(pts),
        "pruning_ratio": prune_ratio,
        "neighbors": neighbors,
    }


def _tool_query_radius(args: dict[str, Any]) -> dict[str, Any]:
    pts, dim = _normalize_points(args.get("points"))
    query = _validate_query(args.get("query"), dim)
    radius = float(args["radius"])
    metric = str(args.get("metric", "euclidean"))
    tree = _KDTree(pts, dim, str(args.get("split_strategy", "max_spread")))
    hits, visited = tree.radius_search(query, radius, metric)
    prune_ratio = round(max(0.0, 1.0 - visited / float(len(pts))), 4)
    return {
        "metric": metric,
        "radius": radius,
        "match_count": len(hits),
        "nodes_visited": visited,
        "total_points": len(pts),
        "pruning_ratio": prune_ratio,
        "matches": hits,
    }


def _tool_benchmark_vs_bruteforce(args: dict[str, Any]) -> dict[str, Any]:
    pts, dim = _normalize_points(args.get("points"))
    queries_raw = args.get("queries")
    if not isinstance(queries_raw, list) or not queries_raw:
        raise ValueError("queries must be a non-empty list of vectors")
    k = int(args.get("k", 3))
    metric = str(args.get("metric", "euclidean"))
    tree = _KDTree(pts, dim, str(args.get("split_strategy", "max_spread")))

    total_visits = 0
    exact_matches = 0
    for q_raw in queries_raw:
        q = _validate_query(q_raw, dim)
        kd_res, visited = tree.knn(q, k, metric)
        total_visits += visited
        bf_res = sorted(
            ((_distance(q, p["vec"], metric), p["id"]) for p in pts),
            key=lambda x: (x[0], x[1]),
        )[:k]
        kd_ids = [r["id"] for r in kd_res]
        bf_ids = [pid for _, pid in bf_res]
        if set(kd_ids) == set(bf_ids):
            exact_matches += 1

    avg_visits = round(total_visits / float(len(queries_raw)), 2)
    bruteforce_ops = len(pts)
    return {
        "query_count": len(queries_raw),
        "k": k,
        "recall_at_k_exact": round(exact_matches / float(len(queries_raw)), 4),
        "avg_kd_visits": avg_visits,
        "bruteforce_scans_per_query": bruteforce_ops,
        "avg_pruning_ratio": round(max(0.0, 1.0 - avg_visits / float(bruteforce_ops)), 4),
        "visit_reduction_factor": round(bruteforce_ops / max(1.0, avg_visits), 4),
    }


def _tool_audit_balance(args: dict[str, Any]) -> dict[str, Any]:
    pts, dim = _normalize_points(args.get("points"))
    strategy = str(args.get("split_strategy", "max_spread"))
    tree = _KDTree(pts, dim, strategy)
    stats = tree.balance_stats()
    spreads = []
    for ax in range(dim):
        vals = [p["vec"][ax] for p in pts]
        spreads.append({"axis": ax, "min": round(min(vals), 4), "max": round(max(vals), 4), "spread": round(max(vals) - min(vals), 4)})
    balanced = stats["height_skew"] <= 1
    stats["axis_spreads"] = spreads
    stats["is_balanced"] = balanced
    stats["recommendation"] = "optimal" if balanced else "prefer max_spread splitting or reduce correlated axes"
    return stats


_HANDLERS = {
    "build_index": _tool_build_index,
    "query_knn": _tool_query_knn,
    "query_radius": _tool_query_radius,
    "benchmark_vs_bruteforce": _tool_benchmark_vs_bruteforce,
    "audit_balance": _tool_audit_balance,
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
    parser = argparse.ArgumentParser(description="KD-Tree Spatial Embedding Index CLI")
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
