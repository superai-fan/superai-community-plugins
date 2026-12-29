"""Pure-Python self-adjusting Splay Tree memory index."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from typing import Any

PLUGIN_ID = "superai-splay-tree-mem"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "splay_ops",
        "description": "Execute insert, search, and delete ops on a Splay Tree tracking zig/zig-zig/zig-zag rotations.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "default": []},
                "searches": {"type": "array", "default": []},
                "deletes": {"type": "array", "default": []},
            },
        },
    },
    {
        "name": "split_join",
        "description": "Split a Splay Tree at pivot or join two disjoint ordered trees.",
        "parameters": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "default": "split"},
                "items": {"type": "array", "default": []},
                "pivot": {"type": "number"},
                "left_items": {"type": "array", "default": []},
                "right_items": {"type": "array", "default": []},
            },
        },
    },
    {
        "name": "range_query",
        "description": "Return ordered entries, count, and numeric sum over inclusive [low, high].",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "low": {"type": "number"},
                "high": {"type": "number"},
            },
            "required": ["items", "low", "high"],
        },
    },
    {
        "name": "benchmark_locality",
        "description": "Compare Splay Tree average lookup depth against a static BST on skewed hot-key access.",
        "parameters": {
            "type": "object",
            "properties": {
                "num_keys": {"type": "integer", "default": 64},
                "hot_keys": {"type": "integer", "default": 4},
                "hot_prob": {"type": "number", "default": 0.85},
                "num_queries": {"type": "integer", "default": 250},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "inspect_tree",
        "description": "Inspect root key, height, rotation telemetry, BST invariant, and inorder keys.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "searches": {"type": "array", "default": []},
            },
            "required": ["items"],
        },
    },
]


class _SNode:
    __slots__ = ("key", "value", "left", "right", "parent")

    def __init__(self, key: float, value: Any) -> None:
        self.key = key
        self.value = value
        self.left: _SNode | None = None
        self.right: _SNode | None = None
        self.parent: _SNode | None = None


class _SplayTree:
    """Bottom-up self-adjusting Splay Tree with rotation counters."""

    def __init__(self) -> None:
        self.root: _SNode | None = None
        self.size = 0
        self.zig_count = 0
        self.zig_zig_count = 0
        self.zig_zag_count = 0

    def _rotate_left(self, x: _SNode) -> None:
        y = x.right
        if y is None:
            return
        x.right = y.left
        if y.left is not None:
            y.left.parent = x
        y.parent = x.parent
        if x.parent is None:
            self.root = y
        elif x is x.parent.left:
            x.parent.left = y
        else:
            x.parent.right = y
        y.left = x
        x.parent = y

    def _rotate_right(self, x: _SNode) -> None:
        y = x.left
        if y is None:
            return
        x.left = y.right
        if y.right is not None:
            y.right.parent = x
        y.parent = x.parent
        if x.parent is None:
            self.root = y
        elif x is x.parent.right:
            x.parent.right = y
        else:
            x.parent.left = y
        y.right = x
        x.parent = y

    def _splay(self, x: _SNode) -> None:
        while x.parent is not None:
            p = x.parent
            g = p.parent
            if g is None:
                self.zig_count += 1
                if x is p.left:
                    self._rotate_right(p)
                else:
                    self._rotate_left(p)
            elif x is p.left and p is g.left:
                self.zig_zig_count += 1
                self._rotate_right(g)
                self._rotate_right(p)
            elif x is p.right and p is g.right:
                self.zig_zig_count += 1
                self._rotate_left(g)
                self._rotate_left(p)
            elif x is p.right and p is g.left:
                self.zig_zag_count += 1
                self._rotate_left(p)
                self._rotate_right(g)
            else:
                self.zig_zag_count += 1
                self._rotate_right(p)
                self._rotate_left(g)

    def insert(self, key: float, value: Any) -> bool:
        if self.root is None:
            self.root = _SNode(key, value)
            self.size = 1
            return True
        cur = self.root
        while True:
            if key == cur.key:
                cur.value = value
                self._splay(cur)
                return False
            if key < cur.key:
                if cur.left is None:
                    node = _SNode(key, value)
                    node.parent = cur
                    cur.left = node
                    self.size += 1
                    self._splay(node)
                    return True
                cur = cur.left
            else:
                if cur.right is None:
                    node = _SNode(key, value)
                    node.parent = cur
                    cur.right = node
                    self.size += 1
                    self._splay(node)
                    return True
                cur = cur.right

    def search(self, key: float) -> tuple[bool, Any, int]:
        cur = self.root
        last: _SNode | None = None
        depth = 0
        while cur is not None:
            depth += 1
            last = cur
            if key == cur.key:
                self._splay(cur)
                return True, cur.value, depth
            cur = cur.left if key < cur.key else cur.right
        if last is not None:
            self._splay(last)
        return False, None, depth

    def delete(self, key: float) -> bool:
        found, _, _ = self.search(key)
        if not found or self.root is None:
            return False
        left = self.root.left
        right = self.root.right
        if left is not None:
            left.parent = None
        if right is not None:
            right.parent = None
        self.size -= 1
        if left is None:
            self.root = right
            return True
        # Splay max node of left subtree to root, attach right.
        mx = left
        while mx.right is not None:
            mx = mx.right
        self.root = left
        self._splay(mx)
        mx.right = right
        if right is not None:
            right.parent = mx
        return True

    def split_at(self, pivot: float) -> tuple[_SplayTree, _SplayTree]:
        if self.root is None:
            return _SplayTree(), _SplayTree()
        self.search(pivot)
        assert self.root is not None
        left_t, right_t = _SplayTree(), _SplayTree()
        if self.root.key <= pivot:
            r = self.root.right
            self.root.right = None
            if r is not None:
                r.parent = None
            left_t.root = self.root
            right_t.root = r
        else:
            l_node = self.root.left
            self.root.left = None
            if l_node is not None:
                l_node.parent = None
            left_t.root = l_node
            right_t.root = self.root
        left_t.size = len(left_t.inorder())
        right_t.size = len(right_t.inorder())
        return left_t, right_t

    @classmethod
    def join(cls, left_t: _SplayTree, right_t: _SplayTree) -> _SplayTree:
        if left_t.root is None:
            return right_t
        if right_t.root is None:
            return left_t
        mx = left_t.root
        while mx.right is not None:
            mx = mx.right
        mn = right_t.root
        while mn.left is not None:
            mn = mn.left
        if mx.key >= mn.key:
            raise ValueError("join requires max(left_items) < min(right_items)")
        left_t._splay(mx)
        mx.right = right_t.root
        right_t.root.parent = mx
        left_t.size = left_t.size + right_t.size
        return left_t

    def inorder(self) -> list[tuple[float, Any]]:
        out: list[tuple[float, Any]] = []

        def walk(n: _SNode | None) -> None:
            if n is None:
                return
            walk(n.left)
            out.append((n.key, n.value))
            walk(n.right)

        walk(self.root)
        return out

    def height(self) -> int:
        def h(n: _SNode | None) -> int:
            return 0 if n is None else 1 + max(h(n.left), h(n.right))

        return h(self.root)

    def bst_valid(self) -> bool:
        def check(n: _SNode | None, lo: float, hi: float) -> bool:
            if n is None:
                return True
            if not (lo < n.key < hi):
                return False
            return check(n.left, lo, n.key) and check(n.right, n.key, hi)

        return check(self.root, -math.inf, math.inf)

    def rotations(self) -> dict[str, int]:
        return {
            "zig": self.zig_count,
            "zig_zig": self.zig_zig_count,
            "zig_zag": self.zig_zag_count,
            "total": self.zig_count + self.zig_zig_count + self.zig_zag_count,
        }


def _clean_key(k: float) -> int | float:
    return int(k) if float(k).is_integer() else k


def _load_tree(items: Any) -> _SplayTree:
    if not isinstance(items, list):
        raise ValueError("items must be a list of [key, value] pairs or {key, value}")
    tr = _SplayTree()
    for idx, raw in enumerate(items):
        if isinstance(raw, list) and len(raw) == 2:
            tr.insert(float(raw[0]), raw[1])
        elif isinstance(raw, dict) and "key" in raw:
            tr.insert(float(raw["key"]), raw.get("value", raw["key"]))
        else:
            raise ValueError(f"items[{idx}] must be [key, value] or {{key, value}}")
    return tr


def _tool_splay_ops(args: dict[str, Any]) -> dict[str, Any]:
    tr = _load_tree(args.get("items", []))
    search_res = []
    for k in args.get("searches", []):
        found, val, depth = tr.search(float(k))
        search_res.append({"key": k, "found": found, "value": val, "depth": depth})
    del_res = {str(k): tr.delete(float(k)) for k in args.get("deletes", [])}
    return {
        "size": tr.size,
        "root_key": _clean_key(tr.root.key) if tr.root else None,
        "height": tr.height(),
        "bst_valid": tr.bst_valid(),
        "rotations": tr.rotations(),
        "search_results": search_res,
        "delete_results": del_res,
    }


def _tool_split_join(args: dict[str, Any]) -> dict[str, Any]:
    mode = str(args.get("mode", "split")).lower()
    if mode == "split":
        tr = _load_tree(args.get("items", []))
        pivot = float(args["pivot"])
        lt, rt = tr.split_at(pivot)
        return {
            "mode": "split",
            "pivot": _clean_key(pivot),
            "left_keys": [_clean_key(k) for k, _ in lt.inorder()],
            "right_keys": [_clean_key(k) for k, _ in rt.inorder()],
            "bst_valid": lt.bst_valid() and rt.bst_valid(),
        }
    if mode == "join":
        lt = _load_tree(args.get("left_items", []))
        rt = _load_tree(args.get("right_items", []))
        joined = _SplayTree.join(lt, rt)
        return {
            "mode": "join",
            "size": joined.size,
            "keys": [_clean_key(k) for k, _ in joined.inorder()],
            "bst_valid": joined.bst_valid(),
        }
    raise ValueError("mode must be 'split' or 'join'")


def _tool_range_query(args: dict[str, Any]) -> dict[str, Any]:
    tr = _load_tree(args.get("items"))
    low, high = float(args["low"]), float(args["high"])
    hits = [(k, v) for k, v in tr.inorder() if low <= k <= high]
    num_sum = sum(float(v) for _, v in hits if isinstance(v, (int, float)) and not isinstance(v, bool))
    return {
        "low": _clean_key(low),
        "high": _clean_key(high),
        "count": len(hits),
        "numeric_sum": round(num_sum, 4),
        "matches": [{"key": _clean_key(k), "value": v} for k, v in hits],
    }


def _tool_benchmark_locality(args: dict[str, Any]) -> dict[str, Any]:
    n = max(5, int(args.get("num_keys", 64)))
    hot_n = max(1, min(n, int(args.get("hot_keys", 4))))
    hot_prob = max(0.0, min(1.0, float(args.get("hot_prob", 0.85))))
    q_count = max(10, int(args.get("num_queries", 250)))
    rng = random.Random(int(args.get("seed", 42)))

    tr = _SplayTree()
    keys = list(range(n))
    rng.shuffle(keys)
    for k in keys:
        tr.insert(float(k), k)
    hot_set = keys[:hot_n]
    queries = [rng.choice(hot_set) if rng.random() < hot_prob else rng.randrange(n) for _ in range(q_count)]

    total_depth = 0
    for q in queries:
        _, _, depth = tr.search(float(q))
        total_depth += depth
    avg_splay = round(total_depth / float(q_count), 3)
    balanced_baseline = round(math.log2(max(2, n)), 3)
    return {
        "num_keys": n,
        "hot_keys": hot_n,
        "hot_prob": hot_prob,
        "query_count": q_count,
        "avg_splay_depth": avg_splay,
        "balanced_bst_baseline": balanced_baseline,
        "speedup_ratio": round(balanced_baseline / max(1.0, avg_splay), 3),
        "rotations": tr.rotations(),
    }


def _tool_inspect_tree(args: dict[str, Any]) -> dict[str, Any]:
    tr = _load_tree(args.get("items"))
    for k in args.get("searches", []):
        tr.search(float(k))
    return {
        "size": tr.size,
        "root_key": _clean_key(tr.root.key) if tr.root else None,
        "height": tr.height(),
        "bst_valid": tr.bst_valid(),
        "rotations": tr.rotations(),
        "inorder_keys": [_clean_key(k) for k, _ in tr.inorder()],
    }


_HANDLERS = {
    "splay_ops": _tool_splay_ops,
    "split_join": _tool_split_join,
    "range_query": _tool_range_query,
    "benchmark_locality": _tool_benchmark_locality,
    "inspect_tree": _tool_inspect_tree,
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
    parser = argparse.ArgumentParser(description="Splay Tree Self-Adjusting Index CLI")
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
