"""Pure-Python 2D R-Tree spatial bounding-box index with Guttman quadratic split."""

from __future__ import annotations

import argparse
import heapq
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-r-tree-spatial"

BBox = tuple[float, float, float, float]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_rtree",
        "description": "Build a 2D R-Tree using Guttman quadratic splitting and report structure metrics.",
        "parameters": {
            "type": "object",
            "properties": {
                "boxes": {"type": "array", "description": "List of {id, bbox: [x0, y0, x1, y1], meta?}."},
                "max_entries": {"type": "integer", "default": 4},
                "min_entries": {"type": "integer", "default": 2},
            },
            "required": ["boxes"],
        },
    },
    {
        "name": "query_intersect",
        "description": "Find all indexed bounding boxes intersecting a query rectangle.",
        "parameters": {
            "type": "object",
            "properties": {
                "boxes": {"type": "array"},
                "query": {"type": "array", "description": "[x0, y0, x1, y1]"},
                "max_entries": {"type": "integer", "default": 4},
            },
            "required": ["boxes", "query"],
        },
    },
    {
        "name": "query_nearest",
        "description": "Best-first k-nearest bounding-box search from a 2D query point.",
        "parameters": {
            "type": "object",
            "properties": {
                "boxes": {"type": "array"},
                "x": {"type": "number"},
                "y": {"type": "number"},
                "k": {"type": "integer", "default": 3},
                "max_entries": {"type": "integer", "default": 4},
            },
            "required": ["boxes", "x", "y"],
        },
    },
    {
        "name": "audit_overlap",
        "description": "Measure sibling MBR overlap areas and dead-space ratio across the R-Tree.",
        "parameters": {
            "type": "object",
            "properties": {
                "boxes": {"type": "array"},
                "max_entries": {"type": "integer", "default": 4},
            },
            "required": ["boxes"],
        },
    },
    {
        "name": "benchmark_queries",
        "description": "Run batch intersection queries comparing R-Tree visits vs brute-force scan with recall check.",
        "parameters": {
            "type": "object",
            "properties": {
                "boxes": {"type": "array"},
                "queries": {"type": "array"},
                "max_entries": {"type": "integer", "default": 4},
            },
            "required": ["boxes", "queries"],
        },
    },
]


def _validate_bbox(raw: Any, label: str = "bbox") -> BBox:
    if not isinstance(raw, list) or len(raw) != 4:
        raise ValueError(f"{label} must be [x0, y0, x1, y1]")
    x0, y0, x1, y1 = (float(v) for v in raw)
    if x1 < x0 or y1 < y0:
        raise ValueError(f"{label} has inverted coordinates")
    return (x0, y0, x1, y1)


def _area(b: BBox) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def _union(a: BBox, b: BBox) -> BBox:
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def _union_all(boxes: list[BBox]) -> BBox:
    res = boxes[0]
    for b in boxes[1:]:
        res = _union(res, b)
    return res


def _intersects(a: BBox, b: BBox) -> bool:
    return not (a[2] < b[0] or a[0] > b[2] or a[3] < b[1] or a[1] > b[3])


def _overlap_area(a: BBox, b: BBox) -> float:
    ox = min(a[2], b[2]) - max(a[0], b[0])
    oy = min(a[3], b[3]) - max(a[1], b[1])
    return (ox * oy) if (ox > 0.0 and oy > 0.0) else 0.0


def _mindist(px: float, py: float, b: BBox) -> float:
    dx = 0.0 if b[0] <= px <= b[2] else min(abs(px - b[0]), abs(px - b[2]))
    dy = 0.0 if b[1] <= py <= b[3] else min(abs(py - b[1]), abs(py - b[3]))
    return math.hypot(dx, dy)


class _RNode:
    __slots__ = ("is_leaf", "entries", "parent")

    def __init__(self, is_leaf: bool) -> None:
        self.is_leaf = is_leaf
        # Leaf entries: (bbox, item_dict). Internal entries: (bbox, child_node).
        self.entries: list[tuple[BBox, Any]] = []
        self.parent: _RNode | None = None

    def mbr(self) -> BBox:
        return _union_all([e[0] for e in self.entries])


class _RTree:
    """2D R-Tree with Guttman quadratic split."""

    def __init__(self, max_entries: int = 4, min_entries: int | None = None) -> None:
        if max_entries < 2:
            raise ValueError("max_entries must be >= 2")
        self.M = max_entries
        self.m = max(1, min(max_entries // 2, min_entries if min_entries is not None else max_entries // 2))
        self.root = _RNode(is_leaf=True)
        self.splits = 0
        self.count = 0

    def insert(self, bbox: BBox, item: dict[str, Any]) -> None:
        leaf = self._choose_leaf(self.root, bbox)
        leaf.entries.append((bbox, item))
        self.count += 1
        split_node = self._quadratic_split(leaf) if len(leaf.entries) > self.M else None
        self._adjust_tree(leaf, split_node)

    def _choose_leaf(self, node: _RNode, bbox: BBox) -> _RNode:
        if node.is_leaf:
            return node
        best_child: _RNode | None = None
        best_key: tuple[float, float] = (math.inf, math.inf)
        for eb, child in node.entries:
            enlarged = _area(_union(eb, bbox)) - _area(eb)
            key = (enlarged, _area(eb))
            if key < best_key:
                best_key = key
                best_child = child
        assert best_child is not None
        return self._choose_leaf(best_child, bbox)

    def _quadratic_split(self, node: _RNode) -> _RNode:
        self.splits += 1
        pool = list(node.entries)
        # PickSeeds: pair maximizing wasted area d = area(U(E1,E2)) - area(E1) - area(E2).
        best_pair = (0, 1)
        worst_d = -math.inf
        for i in range(len(pool)):
            ai = _area(pool[i][0])
            for j in range(i + 1, len(pool)):
                d = _area(_union(pool[i][0], pool[j][0])) - ai - _area(pool[j][0])
                if d > worst_d:
                    worst_d = d
                    best_pair = (i, j)
        s1 = pool.pop(best_pair[1])
        s0 = pool.pop(best_pair[0])

        node.entries = [s0]
        sibling = _RNode(is_leaf=node.is_leaf)
        sibling.entries = [s1]
        if not node.is_leaf:
            s0[1].parent = node
            s1[1].parent = sibling

        while pool:
            if len(node.entries) + len(pool) == self.m:
                for entry in pool:
                    node.entries.append(entry)
                    if not node.is_leaf:
                        entry[1].parent = node
                break
            if len(sibling.entries) + len(pool) == self.m:
                for entry in pool:
                    sibling.entries.append(entry)
                    if not sibling.is_leaf:
                        entry[1].parent = sibling
                break

            mbr_a = node.mbr()
            mbr_b = sibling.mbr()
            area_a = _area(mbr_a)
            area_b = _area(mbr_b)
            # PickNext: entry maximizing |d1 - d2|.
            pick_idx = 0
            max_diff = -1.0
            pick_to_a = True
            for idx, (eb, _) in enumerate(pool):
                d_a = _area(_union(mbr_a, eb)) - area_a
                d_b = _area(_union(mbr_b, eb)) - area_b
                diff = abs(d_a - d_b)
                if diff > max_diff:
                    max_diff = diff
                    pick_idx = idx
                    if d_a < d_b:
                        pick_to_a = True
                    elif d_b < d_a:
                        pick_to_a = False
                    elif area_a < area_b:
                        pick_to_a = True
                    elif area_b < area_a:
                        pick_to_a = False
                    else:
                        pick_to_a = len(node.entries) <= len(sibling.entries)

            chosen = pool.pop(pick_idx)
            target = node if pick_to_a else sibling
            target.entries.append(chosen)
            if not target.is_leaf:
                chosen[1].parent = target
        return sibling

    def _adjust_tree(self, node: _RNode, sibling: _RNode | None) -> None:
        cur = node
        split_cur = sibling
        while cur is not None:
            parent = cur.parent
            if parent is None:
                if split_cur is not None:
                    new_root = _RNode(is_leaf=False)
                    new_root.entries = [(cur.mbr(), cur), (split_cur.mbr(), split_cur)]
                    cur.parent = new_root
                    split_cur.parent = new_root
                    self.root = new_root
                return
            for i, (_, ch) in enumerate(parent.entries):
                if ch is cur:
                    parent.entries[i] = (cur.mbr(), cur)
                    break
            next_split: _RNode | None = None
            if split_cur is not None:
                split_cur.parent = parent
                parent.entries.append((split_cur.mbr(), split_cur))
                if len(parent.entries) > self.M:
                    next_split = self._quadratic_split(parent)
            cur = parent
            split_cur = next_split

    def stats(self) -> dict[str, Any]:
        node_count = 0
        leaf_count = 0
        max_depth = 0
        overlap_total = 0.0
        dead_space_sum = 0.0
        internal_nodes = 0

        def walk(node: _RNode, depth: int) -> None:
            nonlocal node_count, leaf_count, max_depth, overlap_total, dead_space_sum, internal_nodes
            node_count += 1
            if depth > max_depth:
                max_depth = depth
            if len(node.entries) > 1:
                for i in range(len(node.entries)):
                    for j in range(i + 1, len(node.entries)):
                        overlap_total += _overlap_area(node.entries[i][0], node.entries[j][0])
            if node.is_leaf:
                leaf_count += 1
            else:
                internal_nodes += 1
                p_area = _area(node.mbr())
                c_area = sum(_area(e[0]) for e in node.entries)
                if p_area > 0:
                    dead_space_sum += max(0.0, (p_area - min(p_area, c_area)) / p_area)
                for _, child in node.entries:
                    walk(child, depth + 1)

        if self.root.entries:
            walk(self.root, 0)
        return {
            "entry_count": self.count,
            "node_count": node_count,
            "leaf_count": leaf_count,
            "internal_nodes": internal_nodes,
            "height": max_depth + 1 if self.count else 0,
            "split_count": self.splits,
            "root_mbr": list(self.root.mbr()) if self.root.entries else None,
            "total_sibling_overlap_area": round(overlap_total, 4),
            "avg_dead_space_ratio": round(dead_space_sum / float(internal_nodes), 4) if internal_nodes else 0.0,
        }

    def query_intersect(self, qbox: BBox) -> tuple[list[dict[str, Any]], int]:
        hits: list[dict[str, Any]] = []
        visited = 0

        def walk(node: _RNode) -> None:
            nonlocal visited
            visited += 1
            for eb, payload in node.entries:
                if _intersects(eb, qbox):
                    if node.is_leaf:
                        hits.append(payload)
                    else:
                        walk(payload)

        if self.root.entries:
            walk(self.root)
        return hits, visited

    def query_nearest(self, qx: float, qy: float, k: int) -> tuple[list[dict[str, Any]], int]:
        if k <= 0:
            raise ValueError("k must be positive")
        pq: list[tuple[float, int, str, Any]] = []
        seq = 0
        if self.root.entries:
            heapq.heappush(pq, (_mindist(qx, qy, self.root.mbr()), seq, "node", self.root))
            seq += 1
        visited = 0
        out: list[dict[str, Any]] = []
        while pq and len(out) < k:
            dist, _, kind, payload = heapq.heappop(pq)
            if kind == "item":
                out.append({**payload, "distance": round(dist, 6)})
            else:
                visited += 1
                for eb, child in payload.entries:
                    d = _mindist(qx, qy, eb)
                    if payload.is_leaf:
                        heapq.heappush(pq, (d, seq, "item", child))
                    else:
                        heapq.heappush(pq, (d, seq, "node", child))
                    seq += 1
        return out, visited


def _build_from_args(args: dict[str, Any]) -> tuple[_RTree, list[dict[str, Any]]]:
    raw_boxes = args.get("boxes")
    if not isinstance(raw_boxes, list) or not raw_boxes:
        raise ValueError("boxes must be a non-empty list")
    max_e = int(args.get("max_entries", 4))
    min_e_raw = args.get("min_entries")
    min_e = int(min_e_raw) if min_e_raw is not None else None
    tree = _RTree(max_entries=max_e, min_entries=min_e)
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(raw_boxes):
        if not isinstance(raw, dict):
            raise ValueError(f"boxes[{idx}] must be an object")
        bid = str(raw.get("id", f"b_{idx}")).strip()
        if not bid or bid in seen:
            raise ValueError(f"invalid or duplicate box id at index {idx}")
        seen.add(bid)
        bbox = _validate_bbox(raw.get("bbox"), f"boxes[{idx}].bbox")
        item = {"id": bid, "bbox": list(bbox), "meta": raw.get("meta")}
        items.append(item)
        tree.insert(bbox, item)
    return tree, items


def _tool_build_rtree(args: dict[str, Any]) -> dict[str, Any]:
    tree, _ = _build_from_args(args)
    return tree.stats()


def _tool_query_intersect(args: dict[str, Any]) -> dict[str, Any]:
    tree, _ = _build_from_args(args)
    qbox = _validate_bbox(args.get("query"), "query")
    hits, visited = tree.query_intersect(qbox)
    hits.sort(key=lambda h: h["id"])
    st = tree.stats()
    return {
        "match_count": len(hits),
        "nodes_visited": visited,
        "total_nodes": st["node_count"],
        "matches": hits,
    }


def _tool_query_nearest(args: dict[str, Any]) -> dict[str, Any]:
    tree, _ = _build_from_args(args)
    qx, qy = float(args["x"]), float(args["y"])
    k = int(args.get("k", 3))
    neighbors, visited = tree.query_nearest(qx, qy, k)
    return {"query": {"x": qx, "y": qy, "k": k}, "nodes_visited": visited, "neighbors": neighbors}


def _tool_audit_overlap(args: dict[str, Any]) -> dict[str, Any]:
    tree, _ = _build_from_args(args)
    st = tree.stats()
    health = round(max(0.0, 100.0 * (1.0 - min(0.6, st["avg_dead_space_ratio"]))), 2)
    return {**st, "index_health_score": health}


def _tool_benchmark_queries(args: dict[str, Any]) -> dict[str, Any]:
    tree, items = _build_from_args(args)
    queries_raw = args.get("queries")
    if not isinstance(queries_raw, list) or not queries_raw:
        raise ValueError("queries must be a non-empty list")
    total_visits = 0
    exact_matches = 0
    for idx, qr in enumerate(queries_raw):
        qbox = _validate_bbox(qr, f"queries[{idx}]")
        hits, visited = tree.query_intersect(qbox)
        total_visits += visited
        bf_ids = {it["id"] for it in items if _intersects(tuple(it["bbox"]), qbox)}
        if {h["id"] for h in hits} == bf_ids:
            exact_matches += 1
    avg_v = round(total_visits / float(len(queries_raw)), 2)
    return {
        "query_count": len(queries_raw),
        "exact_recall_ratio": round(exact_matches / float(len(queries_raw)), 4),
        "avg_rtree_visits": avg_v,
        "bruteforce_scans": len(items),
        "total_nodes": tree.stats()["node_count"],
    }


_HANDLERS = {
    "build_rtree": _tool_build_rtree,
    "query_intersect": _tool_query_intersect,
    "query_nearest": _tool_query_nearest,
    "audit_overlap": _tool_audit_overlap,
    "benchmark_queries": _tool_benchmark_queries,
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
    parser = argparse.ArgumentParser(description="R-Tree Spatial BBox Index CLI")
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
