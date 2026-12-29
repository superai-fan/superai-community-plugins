"""Pure-Python probabilistic Skip List ordered key-value memory store."""

from __future__ import annotations

import argparse
import json
import random
import sys
from typing import Any

PLUGIN_ID = "superai-skip-list-mem"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "skip_ops",
        "description": "Execute insert, delete, and exact search sequences on a seeded Skip List.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "default": []},
                "deletes": {"type": "array", "default": []},
                "searches": {"type": "array", "default": []},
                "p": {"type": "number", "default": 0.5},
                "max_level": {"type": "integer", "default": 16},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "range_scan",
        "description": "Return ordered key-value entries in [low, high] with hop statistics.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "low": {},
                "high": {},
                "inclusive_low": {"type": "boolean", "default": True},
                "inclusive_high": {"type": "boolean", "default": True},
                "limit": {"type": "integer", "default": 100},
                "p": {"type": "number", "default": 0.5},
                "max_level": {"type": "integer", "default": 16},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["items", "low", "high"],
        },
    },
    {
        "name": "neighbors",
        "description": "Query predecessor, floor, ceiling, and successor for each probe key.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "queries": {"type": "array"},
                "p": {"type": "number", "default": 0.5},
                "max_level": {"type": "integer", "default": 16},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["items", "queries"],
        },
    },
    {
        "name": "level_stats",
        "description": "Report empirical per-level node counts versus theoretical geometric expectation.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "p": {"type": "number", "default": 0.5},
                "max_level": {"type": "integer", "default": 16},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["items"],
        },
    },
    {
        "name": "benchmark_search",
        "description": "Compare average Skip List comparisons per lookup against linear scan.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {"type": "array"},
                "queries": {"type": "array"},
                "p": {"type": "number", "default": 0.5},
                "max_level": {"type": "integer", "default": 16},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["items", "queries"],
        },
    },
]


class _SkipNode:
    __slots__ = ("key", "value", "forward")

    def __init__(self, key: Any, value: Any, level: int) -> None:
        self.key = key
        self.value = value
        self.forward: list[_SkipNode | None] = [None] * level


class _SkipList:
    """Seeded probabilistic Skip List supporting ordered KV ops."""

    def __init__(self, p: float = 0.5, max_level: int = 16, seed: int = 42) -> None:
        if not (0.05 <= p <= 0.95):
            raise ValueError("p must be in [0.05, 0.95]")
        if not (2 <= max_level <= 32):
            raise ValueError("max_level must be between 2 and 32")
        self.p = p
        self.max_level = max_level
        self.rng = random.Random(seed)
        self.level = 1
        self.length = 0
        self.head = _SkipNode(None, None, max_level)

    def _random_level(self) -> int:
        lvl = 1
        while lvl < self.max_level and self.rng.random() < self.p:
            lvl += 1
        return lvl

    def insert(self, key: Any, value: Any) -> bool:
        update: list[_SkipNode] = [self.head] * self.max_level
        cur = self.head
        for i in range(self.level - 1, -1, -1):
            while cur.forward[i] is not None and cur.forward[i].key < key:
                cur = cur.forward[i]
            update[i] = cur
        nxt = cur.forward[0]
        if nxt is not None and nxt.key == key:
            nxt.value = value
            return False
        new_lvl = self._random_level()
        if new_lvl > self.level:
            for i in range(self.level, new_lvl):
                update[i] = self.head
            self.level = new_lvl
        node = _SkipNode(key, value, new_lvl)
        for i in range(new_lvl):
            node.forward[i] = update[i].forward[i]
            update[i].forward[i] = node
        self.length += 1
        return True

    def search(self, key: Any) -> tuple[bool, Any, int]:
        cur = self.head
        hops = 0
        for i in range(self.level - 1, -1, -1):
            while cur.forward[i] is not None and cur.forward[i].key < key:
                cur = cur.forward[i]
                hops += 1
            hops += 1
        nxt = cur.forward[0]
        if nxt is not None and nxt.key == key:
            return True, nxt.value, hops
        return False, None, hops

    def delete(self, key: Any) -> bool:
        update: list[_SkipNode] = [self.head] * self.max_level
        cur = self.head
        for i in range(self.level - 1, -1, -1):
            while cur.forward[i] is not None and cur.forward[i].key < key:
                cur = cur.forward[i]
            update[i] = cur
        target = cur.forward[0]
        if target is None or target.key != key:
            return False
        for i in range(self.level):
            if update[i].forward[i] is not target:
                break
            update[i].forward[i] = target.forward[i]
        while self.level > 1 and self.head.forward[self.level - 1] is None:
            self.level -= 1
        self.length -= 1
        return True

    def range_scan(
        self,
        low: Any,
        high: Any,
        inclusive_low: bool = True,
        inclusive_high: bool = True,
    ) -> tuple[list[tuple[Any, Any]], int]:
        if low > high:
            return [], 0
        cur = self.head
        hops = 0
        for i in range(self.level - 1, -1, -1):
            while cur.forward[i] is not None and (
                cur.forward[i].key < low if inclusive_low else cur.forward[i].key <= low
            ):
                cur = cur.forward[i]
                hops += 1
        out: list[tuple[Any, Any]] = []
        node = cur.forward[0]
        while node is not None:
            if (node.key > high) if inclusive_high else (node.key >= high):
                break
            out.append((node.key, node.value))
            node = node.forward[0]
            hops += 1
        return out, hops

    def neighbors(self, key: Any) -> dict[str, Any]:
        # Predecessor strictly < key and floor <= key.
        cur = self.head
        prev_strict: _SkipNode | None = None
        for i in range(self.level - 1, -1, -1):
            while cur.forward[i] is not None and cur.forward[i].key < key:
                cur = cur.forward[i]
        if cur is not self.head:
            prev_strict = cur
        nxt = cur.forward[0]
        exact = nxt if (nxt is not None and nxt.key == key) else None
        floor_node = exact if exact is not None else prev_strict
        ceil_node = exact if exact is not None else nxt
        succ_node = nxt.forward[0] if exact is not None else nxt
        return {
            "query": key,
            "predecessor": {"key": prev_strict.key, "value": prev_strict.value} if prev_strict else None,
            "floor": {"key": floor_node.key, "value": floor_node.value} if floor_node else None,
            "ceiling": {"key": ceil_node.key, "value": ceil_node.value} if ceil_node else None,
            "successor": {"key": succ_node.key, "value": succ_node.value} if succ_node else None,
        }

    def level_stats(self) -> dict[str, Any]:
        counts: list[int] = []
        for i in range(self.level):
            cnt = 0
            cur = self.head.forward[i]
            while cur is not None:
                cnt += 1
                cur = cur.forward[i]
            counts.append(cnt)
        expected = [round(self.length * (self.p ** i), 2) for i in range(self.level)]
        return {
            "node_count": self.length,
            "current_height": self.level,
            "max_level_limit": self.max_level,
            "p": self.p,
            "nodes_per_level": counts,
            "expected_geometric": expected,
        }


def _build_list(args: dict[str, Any]) -> _SkipList:
    items = args.get("items", [])
    if not isinstance(items, list):
        raise ValueError("items must be a list of [key, value] pairs or {key, value} objects")
    sl = _SkipList(
        p=float(args.get("p", 0.5)),
        max_level=int(args.get("max_level", 16)),
        seed=int(args.get("seed", 42)),
    )
    for idx, raw in enumerate(items):
        if isinstance(raw, list) and len(raw) == 2:
            k, v = raw[0], raw[1]
        elif isinstance(raw, dict) and "key" in raw:
            k, v = raw["key"], raw.get("value")
        else:
            raise ValueError(f"items[{idx}] must be [key, value] or {{key, value}}")
        sl.insert(k, v)
    return sl


def _tool_skip_ops(args: dict[str, Any]) -> dict[str, Any]:
    sl = _build_list(args)
    deletes = args.get("deletes", [])
    searches = args.get("searches", [])
    del_results = {str(k): sl.delete(k) for k in deletes}
    search_results = []
    for k in searches:
        found, val, hops = sl.search(k)
        search_results.append({"key": k, "found": found, "value": val, "hops": hops})
    return {
        "stats": sl.level_stats(),
        "delete_results": del_results,
        "search_results": search_results,
    }


def _tool_range_scan(args: dict[str, Any]) -> dict[str, Any]:
    sl = _build_list(args)
    limit = max(1, int(args.get("limit", 100)))
    rows, hops = sl.range_scan(
        args["low"],
        args["high"],
        inclusive_low=bool(args.get("inclusive_low", True)),
        inclusive_high=bool(args.get("inclusive_high", True)),
    )
    return {
        "low": args["low"],
        "high": args["high"],
        "total_matches": len(rows),
        "truncated": len(rows) > limit,
        "hops": hops,
        "matches": [{"key": k, "value": v} for k, v in rows[:limit]],
    }


def _tool_neighbors(args: dict[str, Any]) -> dict[str, Any]:
    sl = _build_list(args)
    queries = args.get("queries")
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    return {"results": [sl.neighbors(q) for q in queries]}


def _tool_level_stats(args: dict[str, Any]) -> dict[str, Any]:
    return _build_list(args).level_stats()


def _tool_benchmark_search(args: dict[str, Any]) -> dict[str, Any]:
    sl = _build_list(args)
    queries = args.get("queries")
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    total_hops = 0
    hits = 0
    for q in queries:
        found, _, hops = sl.search(q)
        total_hops += hops
        if found:
            hits += 1
    avg_hops = round(total_hops / float(len(queries)), 3)
    linear_avg = round(max(1.0, sl.length * 0.5), 3)
    return {
        "node_count": sl.length,
        "query_count": len(queries),
        "hit_count": hits,
        "avg_skip_hops": avg_hops,
        "expected_linear_ops": linear_avg,
        "speedup_ratio": round(linear_avg / max(1.0, avg_hops), 3),
        "current_height": sl.level,
    }


_HANDLERS = {
    "skip_ops": _tool_skip_ops,
    "range_scan": _tool_range_scan,
    "neighbors": _tool_neighbors,
    "level_stats": _tool_level_stats,
    "benchmark_search": _tool_benchmark_search,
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
    parser = argparse.ArgumentParser(description="Skip List Ordered Memory Store CLI")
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
