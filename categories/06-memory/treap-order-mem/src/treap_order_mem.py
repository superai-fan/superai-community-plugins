"""Pure-Python randomized Treap supporting split, merge, order stats, and range sums."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from typing import Any

PLUGIN_ID = "superai-treap-order-mem"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "treap_ops",
        "description": "Execute insert, delete, and lookup sequences on a seeded randomized Treap.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "default": []},
                "deletes": {"type": "array", "default": []},
                "lookups": {"type": "array", "default": []},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "order_stats",
        "description": "Query 0-indexed kth(k) elements and rank(key) counts on a Treap.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "kth": {"type": "array", "default": []},
                "rank": {"type": "array", "default": []},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["items"],
        },
    },
    {
        "name": "split_at",
        "description": "Split a Treap at pivot key into left (<= pivot) and right (> pivot) partitions.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "pivot": {"type": "number"},
                "inclusive_left": {"type": "boolean", "default": True},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["items", "pivot"],
        },
    },
    {
        "name": "range_sum",
        "description": "Compute exact count, value sum, and min/max keys over inclusive [low, high].",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "low": {"type": "number"},
                "high": {"type": "number"},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["items", "low", "high"],
        },
    },
    {
        "name": "merge_treaps",
        "description": "Merge two disjoint ordered Treaps (max(left) < min(right)) and verify invariants.",
        "parameters": {
            "type": "object",
            "properties": {
                "left_items": {"type": "array"},
                "right_items": {"type": "array"},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["left_items", "right_items"],
        },
    },
]


class _TNode:
    __slots__ = ("key", "value", "priority", "left", "right", "size", "sum_val")

    def __init__(self, key: float, value: float, priority: float) -> None:
        self.key = key
        self.value = value
        self.priority = priority
        self.left: _TNode | None = None
        self.right: _TNode | None = None
        self.size = 1
        self.sum_val = value


def _size(node: _TNode | None) -> int:
    return node.size if node is not None else 0


def _sum_val(node: _TNode | None) -> float:
    return node.sum_val if node is not None else 0.0


def _pull(node: _TNode | None) -> None:
    if node is None:
        return
    node.size = 1 + _size(node.left) + _size(node.right)
    node.sum_val = node.value + _sum_val(node.left) + _sum_val(node.right)


def _split(root: _TNode | None, key: float, inclusive_left: bool = True) -> tuple[_TNode | None, _TNode | None]:
    if root is None:
        return None, None
    go_left = (root.key <= key) if inclusive_left else (root.key < key)
    if go_left:
        r_left, r_right = _split(root.right, key, inclusive_left)
        root.right = r_left
        _pull(root)
        return root, r_right
    l_left, l_right = _split(root.left, key, inclusive_left)
    root.left = l_right
    _pull(root)
    return l_left, root


def _merge(left: _TNode | None, right: _TNode | None) -> _TNode | None:
    if left is None:
        return right
    if right is None:
        return left
    if left.priority >= right.priority:
        left.right = _merge(left.right, right)
        _pull(left)
        return left
    right.left = _merge(left, right.left)
    _pull(right)
    return right


def _clean_num(val: float) -> int | float:
    return int(val) if float(val).is_integer() else round(val, 6)


class _Treap:
    """Randomized split/merge Treap with subtree size and value-sum augmentation."""

    def __init__(self, seed: int = 42) -> None:
        self.rng = random.Random(seed)
        self.root: _TNode | None = None

    def insert(self, key: float, value: float) -> bool:
        left, mid_right = _split(self.root, key, inclusive_left=False)
        mid, right = _split(mid_right, key, inclusive_left=True)
        existed = mid is not None
        if mid is not None:
            mid.value = value
            _pull(mid)
        else:
            mid = _TNode(key, value, self.rng.random())
        self.root = _merge(_merge(left, mid), right)
        return not existed

    def delete(self, key: float) -> bool:
        left, mid_right = _split(self.root, key, inclusive_left=False)
        mid, right = _split(mid_right, key, inclusive_left=True)
        self.root = _merge(left, right)
        return mid is not None

    def lookup(self, key: float) -> tuple[bool, float | None]:
        cur = self.root
        while cur is not None:
            if key == cur.key:
                return True, cur.value
            cur = cur.left if key < cur.key else cur.right
        return False, None

    def kth(self, k: int) -> tuple[float, float] | None:
        if k < 0 or k >= _size(self.root):
            return None
        cur = self.root
        rem = k
        while cur is not None:
            ls = _size(cur.left)
            if rem < ls:
                cur = cur.left
            elif rem == ls:
                return cur.key, cur.value
            else:
                rem -= ls + 1
                cur = cur.right
        return None

    def rank(self, key: float) -> int:
        cur = self.root
        count = 0
        while cur is not None:
            if key <= cur.key:
                cur = cur.left
            else:
                count += _size(cur.left) + 1
                cur = cur.right
        return count

    def range_summary(self, low: float, high: float) -> dict[str, Any]:
        if low > high:
            return {"count": 0, "sum": 0, "min_key": None, "max_key": None}
        left, mid_right = _split(self.root, low, inclusive_left=False)
        mid, right = _split(mid_right, high, inclusive_left=True)
        cnt = _size(mid)
        s_val = _sum_val(mid)
        min_k = self._extreme_key(mid, leftmost=True)
        max_k = self._extreme_key(mid, leftmost=False)
        self.root = _merge(_merge(left, mid), right)
        return {
            "count": cnt,
            "sum": _clean_num(s_val),
            "min_key": _clean_num(min_k) if min_k is not None else None,
            "max_key": _clean_num(max_k) if max_k is not None else None,
        }

    @staticmethod
    def _extreme_key(node: _TNode | None, leftmost: bool) -> float | None:
        if node is None:
            return None
        cur = node
        while (cur.left if leftmost else cur.right) is not None:
            cur = cur.left if leftmost else cur.right  # type: ignore[assignment]
        return cur.key

    @staticmethod
    def inorder(node: _TNode | None) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []

        def walk(n: _TNode | None) -> None:
            if n is None:
                return
            walk(n.left)
            out.append({"key": _clean_num(n.key), "value": _clean_num(n.value)})
            walk(n.right)

        walk(node)
        return out

    @staticmethod
    def verify_invariants(node: _TNode | None) -> tuple[bool, int]:
        def check(n: _TNode | None, lo: float, hi: float) -> tuple[bool, int]:
            if n is None:
                return True, 0
            if not (lo < n.key < hi):
                return False, 0
            if n.left is not None and n.left.priority > n.priority:
                return False, 0
            if n.right is not None and n.right.priority > n.priority:
                return False, 0
            ok_l, h_l = check(n.left, lo, n.key)
            ok_r, h_r = check(n.right, n.key, hi)
            if not (ok_l and ok_r):
                return False, 0
            return (n.size == 1 + _size(n.left) + _size(n.right)), 1 + max(h_l, h_r)

        return check(node, -math.inf, math.inf)


def _load_treap(items: Any, seed: int) -> _Treap:
    if not isinstance(items, list):
        raise ValueError("items must be a list of [key, value] pairs or {key, value} objects")
    tr = _Treap(seed=seed)
    for idx, raw in enumerate(items):
        if isinstance(raw, list) and len(raw) == 2:
            k, v = float(raw[0]), float(raw[1])
        elif isinstance(raw, dict) and "key" in raw:
            k, v = float(raw["key"]), float(raw.get("value", raw["key"]))
        else:
            raise ValueError(f"items[{idx}] must be [key, value] or {{key, value}}")
        tr.insert(k, v)
    return tr


def _tool_treap_ops(args: dict[str, Any]) -> dict[str, Any]:
    tr = _load_treap(args.get("items", []), int(args.get("seed", 42)))
    del_res = {str(k): tr.delete(float(k)) for k in args.get("deletes", [])}
    look_res = {}
    for k in args.get("lookups", []):
        found, val = tr.lookup(float(k))
        look_res[str(k)] = {"found": found, "value": _clean_num(val) if val is not None else None}
    ok_inv, height = tr.verify_invariants(tr.root)
    return {
        "size": _size(tr.root),
        "total_sum": _clean_num(_sum_val(tr.root)),
        "height": height,
        "invariants_valid": ok_inv,
        "delete_results": del_res,
        "lookup_results": look_res,
        "ordered_items": tr.inorder(tr.root),
    }


def _tool_order_stats(args: dict[str, Any]) -> dict[str, Any]:
    tr = _load_treap(args.get("items"), int(args.get("seed", 42)))
    kth_out = {}
    for k in args.get("kth", []):
        pair = tr.kth(int(k))
        kth_out[str(k)] = {"key": _clean_num(pair[0]), "value": _clean_num(pair[1])} if pair else None
    rank_out = {str(key): tr.rank(float(key)) for key in args.get("rank", [])}
    return {"size": _size(tr.root), "kth": kth_out, "rank": rank_out}


def _tool_split_at(args: dict[str, Any]) -> dict[str, Any]:
    tr = _load_treap(args.get("items"), int(args.get("seed", 42)))
    pivot = float(args["pivot"])
    inc_l = bool(args.get("inclusive_left", True))
    left, right = _split(tr.root, pivot, inclusive_left=inc_l)
    ok_l, _ = tr.verify_invariants(left)
    ok_r, _ = tr.verify_invariants(right)
    return {
        "pivot": _clean_num(pivot),
        "inclusive_left": inc_l,
        "left": {"size": _size(left), "sum": _clean_num(_sum_val(left)), "invariants_valid": ok_l, "items": tr.inorder(left)},
        "right": {"size": _size(right), "sum": _clean_num(_sum_val(right)), "invariants_valid": ok_r, "items": tr.inorder(right)},
    }


def _tool_range_sum(args: dict[str, Any]) -> dict[str, Any]:
    tr = _load_treap(args.get("items"), int(args.get("seed", 42)))
    low, high = float(args["low"]), float(args["high"])
    stats = tr.range_summary(low, high)
    ok_inv, _ = tr.verify_invariants(tr.root)
    return {"low": _clean_num(low), "high": _clean_num(high), **stats, "invariants_valid": ok_inv}


def _tool_merge_treaps(args: dict[str, Any]) -> dict[str, Any]:
    seed = int(args.get("seed", 42))
    tl = _load_treap(args.get("left_items"), seed)
    tr = _load_treap(args.get("right_items"), seed + 1)
    max_l = tl._extreme_key(tl.root, leftmost=False)
    min_r = tr._extreme_key(tr.root, leftmost=True)
    if max_l is not None and min_r is not None and max_l >= min_r:
        raise ValueError("merge requires max(left_items) < min(right_items)")
    merged = _merge(tl.root, tr.root)
    ok_inv, height = _Treap.verify_invariants(merged)
    return {
        "size": _size(merged),
        "total_sum": _clean_num(_sum_val(merged)),
        "height": height,
        "invariants_valid": ok_inv,
        "items": _Treap.inorder(merged),
    }


_HANDLERS = {
    "treap_ops": _tool_treap_ops,
    "order_stats": _tool_order_stats,
    "split_at": _tool_split_at,
    "range_sum": _tool_range_sum,
    "merge_treaps": _tool_merge_treaps,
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
    parser = argparse.ArgumentParser(description="Randomized Treap Order Store CLI")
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
