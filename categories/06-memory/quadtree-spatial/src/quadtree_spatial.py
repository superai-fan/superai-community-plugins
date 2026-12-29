"""Pure-Python 2D Quadtree spatial memory index with range, k-NN, and density clustering."""

from __future__ import annotations

import argparse
import heapq
import json
import math
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-quadtree-spatial"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_index",
        "description": "Build a 2D Quadtree over points and/or bounding boxes and return summary telemetry.",
        "parameters": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "boxes": {"type": "array"},
                "bounds": {"type": "array", "description": "[x_min, y_min, x_max, y_max]"},
                "capacity": {"type": "integer", "default": 4},
                "max_depth": {"type": "integer", "default": 8},
            },
        },
    },
    {
        "name": "query_range",
        "description": "Execute a pruned rectangular bbox or circular radius query on a 2D Quadtree.",
        "parameters": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "boxes": {"type": "array"},
                "bounds": {"type": "array"},
                "capacity": {"type": "integer", "default": 4},
                "max_depth": {"type": "integer", "default": 8},
                "bbox": {"type": "array", "description": "[x_min, y_min, x_max, y_max]"},
                "circle": {"type": "object", "description": "{x, y, radius}"},
            },
        },
    },
    {
        "name": "query_knn",
        "description": "Best-first heap k-NN query using exact point-to-AABB lower-bound distance pruning.",
        "parameters": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "bounds": {"type": "array"},
                "capacity": {"type": "integer", "default": 4},
                "max_depth": {"type": "integer", "default": 8},
                "x": {"type": "number"},
                "y": {"type": "number"},
                "k": {"type": "integer", "default": 3},
            },
            "required": ["points", "x", "y"],
        },
    },
    {
        "name": "density_clusters",
        "description": "Identify dense Quadtree leaf cells and merge adjacent ones into spatial clusters.",
        "parameters": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "bounds": {"type": "array"},
                "capacity": {"type": "integer", "default": 4},
                "max_depth": {"type": "integer", "default": 6},
                "min_points": {"type": "integer", "default": 2},
            },
            "required": ["points"],
        },
    },
    {
        "name": "get_telemetry",
        "description": "Inspect Quadtree depth histogram, split count, quadrant balance, and leaf occupancy.",
        "parameters": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "boxes": {"type": "array"},
                "bounds": {"type": "array"},
                "capacity": {"type": "integer", "default": 4},
                "max_depth": {"type": "integer", "default": 8},
            },
        },
    },
]


def _normalize_items(points: Any, boxes: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    if points is not None:
        if not isinstance(points, list):
            raise ValueError("points must be a list")
        for idx, p in enumerate(points):
            if not isinstance(p, dict):
                raise ValueError(f"points[{idx}] must be an object")
            iid = str(p.get("id", f"pt_{idx}")).strip()
            if not iid or iid in seen:
                raise ValueError(f"invalid or duplicate item id: {iid}")
            seen.add(iid)
            x, y = float(p["x"]), float(p["y"])
            items.append({"id": iid, "kind": "point", "x": x, "y": y, "bbox": (x, y, x, y), "meta": p.get("meta")})
    if boxes is not None:
        if not isinstance(boxes, list):
            raise ValueError("boxes must be a list")
        for idx, b in enumerate(boxes):
            if not isinstance(b, dict):
                raise ValueError(f"boxes[{idx}] must be an object")
            iid = str(b.get("id", f"box_{idx}")).strip()
            if not iid or iid in seen:
                raise ValueError(f"invalid or duplicate item id: {iid}")
            seen.add(iid)
            x0, y0, x1, y1 = float(b["x_min"]), float(b["y_min"]), float(b["x_max"]), float(b["y_max"])
            if x1 < x0 or y1 < y0:
                raise ValueError(f"boxes[{idx}] has inverted coordinates")
            cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
            items.append({"id": iid, "kind": "box", "x": cx, "y": cy, "bbox": (x0, y0, x1, y1), "meta": b.get("meta")})
    if not items:
        raise ValueError("provide non-empty points and/or boxes")
    return items


def _auto_bounds(items: list[dict[str, Any]], explicit: Any) -> tuple[float, float, float, float]:
    if explicit is not None:
        if not isinstance(explicit, list) or len(explicit) != 4:
            raise ValueError("bounds must be [x_min, y_min, x_max, y_max]")
        x0, y0, x1, y1 = (float(v) for v in explicit)
        if x1 <= x0 or y1 <= y0:
            raise ValueError("bounds max must exceed min")
        return (x0, y0, x1, y1)
    xs0 = min(it["bbox"][0] for it in items)
    ys0 = min(it["bbox"][1] for it in items)
    xs1 = max(it["bbox"][2] for it in items)
    ys1 = max(it["bbox"][3] for it in items)
    pad_x = max(1.0, (xs1 - xs0) * 0.05)
    pad_y = max(1.0, (ys1 - ys0) * 0.05)
    return (xs0 - pad_x, ys0 - pad_y, xs1 + pad_x, ys1 + pad_y)


def _bboxes_intersect(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    return not (a[2] < b[0] or a[0] > b[2] or a[3] < b[1] or a[1] > b[3])


def _point_to_bbox_dist(px: float, py: float, b: tuple[float, float, float, float]) -> float:
    dx = 0.0 if b[0] <= px <= b[2] else min(abs(px - b[0]), abs(px - b[2]))
    dy = 0.0 if b[1] <= py <= b[3] else min(abs(py - b[1]), abs(py - b[3]))
    return math.hypot(dx, dy)


class _QNode:
    __slots__ = ("bounds", "depth", "items", "children", "quadrant")

    def __init__(self, bounds: tuple[float, float, float, float], depth: int, quadrant: str = "root") -> None:
        self.bounds = bounds
        self.depth = depth
        self.quadrant = quadrant
        self.items: list[dict[str, Any]] = []
        self.children: list[_QNode] | None = None

    def subdivide(self) -> None:
        x0, y0, x1, y1 = self.bounds
        mx, my = (x0 + x1) * 0.5, (y0 + y1) * 0.5
        nd = self.depth + 1
        self.children = [
            _QNode((x0, my, mx, y1), nd, "NW"),
            _QNode((mx, my, x1, y1), nd, "NE"),
            _QNode((x0, y0, mx, my), nd, "SW"),
            _QNode((mx, y0, x1, my), nd, "SE"),
        ]


class _Quadtree:
    def __init__(self, bounds: tuple[float, float, float, float], capacity: int = 4, max_depth: int = 8) -> None:
        if capacity < 1:
            raise ValueError("capacity must be >= 1")
        if max_depth < 1:
            raise ValueError("max_depth must be >= 1")
        self.root = _QNode(bounds, 0, "root")
        self.capacity = capacity
        self.max_depth = max_depth
        self.splits = 0
        self.total_nodes = 1
        self.inserted = 0

    def insert(self, item: dict[str, Any]) -> bool:
        ok = self._insert_node(self.root, item)
        if ok:
            self.inserted += 1
        return ok

    def _insert_node(self, node: _QNode, item: dict[str, Any]) -> bool:
        if not _bboxes_intersect(node.bounds, item["bbox"]):
            return False
        if node.children is None:
            if len(node.items) < self.capacity or node.depth >= self.max_depth:
                node.items.append(item)
                return True
            node.subdivide()
            self.splits += 1
            self.total_nodes += 4
            existing = node.items
            node.items = []
            for old in existing:
                placed = False
                for child in node.children:
                    if self._point_in_bounds(old["x"], old["y"], child.bounds):
                        child.items.append(old)
                        placed = True
                        break
                if not placed:
                    node.items.append(old)
        # Insert by item center so every item resides in exactly one node (no duplicates).
        for child in node.children:
            if self._point_in_bounds(item["x"], item["y"], child.bounds):
                return self._insert_node(child, item)
        node.items.append(item)
        return True

    @staticmethod
    def _point_in_bounds(px: float, py: float, b: tuple[float, float, float, float]) -> bool:
        return b[0] <= px <= b[2] and b[1] <= py <= b[3]

    def telemetry(self) -> dict[str, Any]:
        depth_hist: Counter[int] = Counter()
        leaf_counts: list[int] = []
        quad_counts: Counter[str] = Counter()
        max_depth_used = 0
        leaves = 0

        def walk(node: _QNode, top_quad: str | None) -> None:
            nonlocal max_depth_used, leaves
            depth_hist[node.depth] += 1
            if node.depth > max_depth_used:
                max_depth_used = node.depth
            q = node.quadrant if node.depth == 1 else top_quad
            if q and node.items:
                quad_counts[q] += len(node.items)
            if node.children is None:
                leaves += 1
                leaf_counts.append(len(node.items))
            else:
                for ch in node.children:
                    walk(ch, q)

        walk(self.root, None)
        non_empty = [c for c in leaf_counts if c > 0]
        return {
            "bounds": list(self.root.bounds),
            "inserted_items": self.inserted,
            "capacity": self.capacity,
            "max_depth_limit": self.max_depth,
            "max_depth_used": max_depth_used,
            "total_nodes": self.total_nodes,
            "leaf_count": leaves,
            "non_empty_leaves": len(non_empty),
            "split_count": self.splits,
            "avg_items_per_non_empty_leaf": round(sum(non_empty) / float(len(non_empty)), 4) if non_empty else 0.0,
            "depth_histogram": {str(k): v for k, v in sorted(depth_hist.items())},
            "quadrant_distribution": dict(sorted(quad_counts.items())),
        }

    def query_bbox(self, qbox: tuple[float, float, float, float]) -> tuple[list[dict[str, Any]], int]:
        hits: list[dict[str, Any]] = []
        visited = 0

        def walk(node: _QNode) -> None:
            nonlocal visited
            if not _bboxes_intersect(node.bounds, qbox):
                return
            visited += 1
            for it in node.items:
                if _bboxes_intersect(it["bbox"], qbox):
                    hits.append(it)
            if node.children is not None:
                for ch in node.children:
                    walk(ch)

        walk(self.root)
        return hits, visited

    def query_circle(self, cx: float, cy: float, radius: float) -> tuple[list[dict[str, Any]], int]:
        if radius < 0:
            raise ValueError("radius must be >= 0")
        hits: list[dict[str, Any]] = []
        visited = 0

        def walk(node: _QNode) -> None:
            nonlocal visited
            if _point_to_bbox_dist(cx, cy, node.bounds) > radius:
                return
            visited += 1
            for it in node.items:
                if _point_to_bbox_dist(cx, cy, it["bbox"]) <= radius:
                    hits.append(it)
            if node.children is not None:
                for ch in node.children:
                    walk(ch)

        walk(self.root)
        return hits, visited

    def query_knn(self, qx: float, qy: float, k: int) -> tuple[list[dict[str, Any]], int]:
        if k <= 0:
            raise ValueError("k must be positive")
        pq: list[tuple[float, int, str, Any]] = []
        seq = 0
        heapq.heappush(pq, (_point_to_bbox_dist(qx, qy, self.root.bounds), seq, "node", self.root))
        seq += 1
        results: list[dict[str, Any]] = []
        visited = 0
        while pq and len(results) < k:
            dist, _, kind, obj = heapq.heappop(pq)
            if kind == "item":
                results.append({"id": obj["id"], "x": obj["x"], "y": obj["y"], "distance": round(dist, 6), "meta": obj["meta"]})
            else:
                visited += 1
                for it in obj.items:
                    d_it = math.hypot(qx - it["x"], qy - it["y"])
                    heapq.heappush(pq, (d_it, seq, "item", it))
                    seq += 1
                if obj.children is not None:
                    for ch in obj.children:
                        d_ch = _point_to_bbox_dist(qx, qy, ch.bounds)
                        heapq.heappush(pq, (d_ch, seq, "node", ch))
                        seq += 1
        return results, visited

    def dense_leaves(self, min_points: int) -> list[_QNode]:
        out: list[_QNode] = []

        def walk(node: _QNode) -> None:
            if node.children is None:
                if len(node.items) >= min_points:
                    out.append(node)
            else:
                for ch in node.children:
                    walk(ch)

        walk(self.root)
        return out


def _build_tree(args: dict[str, Any]) -> _Quadtree:
    items = _normalize_items(args.get("points"), args.get("boxes"))
    bounds = _auto_bounds(items, args.get("bounds"))
    tree = _Quadtree(bounds, capacity=int(args.get("capacity", 4)), max_depth=int(args.get("max_depth", 8)))
    for it in items:
        tree.insert(it)
    return tree


def _tool_build_index(args: dict[str, Any]) -> dict[str, Any]:
    tree = _build_tree(args)
    return tree.telemetry()


def _tool_query_range(args: dict[str, Any]) -> dict[str, Any]:
    tree = _build_tree(args)
    if args.get("bbox") is not None:
        raw_b = args["bbox"]
        if not isinstance(raw_b, list) or len(raw_b) != 4:
            raise ValueError("bbox must be [x_min, y_min, x_max, y_max]")
        hits, visited = tree.query_bbox((float(raw_b[0]), float(raw_b[1]), float(raw_b[2]), float(raw_b[3])))
        mode = "bbox"
    elif args.get("circle") is not None:
        c = args["circle"]
        if not isinstance(c, dict):
            raise ValueError("circle must be {x, y, radius}")
        hits, visited = tree.query_circle(float(c["x"]), float(c["y"]), float(c["radius"]))
        mode = "circle"
    else:
        raise ValueError("provide bbox or circle for query_range")
    hits.sort(key=lambda h: h["id"])
    prune_eff = round(max(0.0, 1.0 - (visited / float(max(1, tree.total_nodes)))), 4)
    return {
        "query_mode": mode,
        "match_count": len(hits),
        "nodes_visited": visited,
        "total_nodes": tree.total_nodes,
        "pruning_efficiency": prune_eff,
        "matches": [{"id": h["id"], "kind": h["kind"], "x": h["x"], "y": h["y"], "meta": h["meta"]} for h in hits],
    }


def _tool_query_knn(args: dict[str, Any]) -> dict[str, Any]:
    tree = _build_tree(args)
    qx, qy = float(args["x"]), float(args["y"])
    k = int(args.get("k", 3))
    neighbors, visited = tree.query_knn(qx, qy, k)
    return {
        "query": {"x": qx, "y": qy, "k": k},
        "nodes_visited": visited,
        "total_nodes": tree.total_nodes,
        "neighbors": neighbors,
    }


def _tool_density_clusters(args: dict[str, Any]) -> dict[str, Any]:
    tree = _build_tree(args)
    min_pts = max(1, int(args.get("min_points", 2)))
    leaves = tree.dense_leaves(min_pts)
    if not leaves:
        return {"min_points": min_pts, "cluster_count": 0, "clusters": []}

    parent = list(range(len(leaves)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    eps = 1e-9
    for i in range(len(leaves)):
        bi = leaves[i].bounds
        for j in range(i + 1, len(leaves)):
            bj = leaves[j].bounds
            expanded = (bi[0] - eps, bi[1] - eps, bi[2] + eps, bi[3] + eps)
            if _bboxes_intersect(expanded, bj):
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[rj] = ri

    groups: dict[int, list[_QNode]] = {}
    for i, leaf in enumerate(leaves):
        groups.setdefault(find(i), []).append(leaf)

    clusters = []
    for idx, members in enumerate(sorted(groups.values(), key=lambda g: -sum(len(n.items) for n in g)), 1):
        all_items = [it for n in members for it in n.items]
        cx = round(sum(it["x"] for it in all_items) / float(len(all_items)), 4)
        cy = round(sum(it["y"] for it in all_items) / float(len(all_items)), 4)
        bx0 = min(n.bounds[0] for n in members)
        by0 = min(n.bounds[1] for n in members)
        bx1 = max(n.bounds[2] for n in members)
        by1 = max(n.bounds[3] for n in members)
        clusters.append({
            "cluster_id": f"cluster_{idx}",
            "cell_count": len(members),
            "item_count": len(all_items),
            "centroid": {"x": cx, "y": cy},
            "bbox": [round(bx0, 4), round(by0, 4), round(bx1, 4), round(by1, 4)],
            "member_ids": sorted(it["id"] for it in all_items),
        })
    return {"min_points": min_pts, "cluster_count": len(clusters), "clusters": clusters}


def _tool_get_telemetry(args: dict[str, Any]) -> dict[str, Any]:
    return _build_tree(args).telemetry()


_HANDLERS = {
    "build_index": _tool_build_index,
    "query_range": _tool_query_range,
    "query_knn": _tool_query_knn,
    "density_clusters": _tool_density_clusters,
    "get_telemetry": _tool_get_telemetry,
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
    parser = argparse.ArgumentParser(description="Quadtree Spatial Memory Index CLI")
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
