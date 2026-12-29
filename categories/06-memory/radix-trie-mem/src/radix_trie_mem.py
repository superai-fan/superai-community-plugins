"""Pure-Python compressed Radix/Patricia Trie key-value memory store."""

from __future__ import annotations

import argparse
import fnmatch
import json
import sys
from typing import Any

PLUGIN_ID = "superai-radix-trie-mem"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "trie_ops",
        "description": "Execute insert, delete, and exact lookup sequences on a compressed Radix Trie.",
        "parameters": {
            "type": "object",
            "properties": {
                "entries": {"type": "object", "default": {}},
                "deletes": {"type": "array", "default": []},
                "lookups": {"type": "array", "default": []},
            },
        },
    },
    {
        "name": "prefix_scan",
        "description": "Return sorted key-value entries matching a given prefix.",
        "parameters": {
            "type": "object",
            "properties": {
                "entries": {"type": "object"},
                "prefix": {"type": "string", "default": ""},
                "limit": {"type": "integer", "default": 50},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "longest_prefix_match",
        "description": "Find the longest stored prefix matching each query string.",
        "parameters": {
            "type": "object",
            "properties": {
                "entries": {"type": "object"},
                "queries": {"type": "array"},
                "boundary_char": {"type": "string", "default": ""},
            },
            "required": ["entries", "queries"],
        },
    },
    {
        "name": "wildcard_match",
        "description": "Match keys against wildcard segment patterns (* single segment, ** multi-segment, ? char).",
        "parameters": {
            "type": "object",
            "properties": {
                "entries": {"type": "object"},
                "pattern": {"type": "string"},
                "separator": {"type": "string", "default": "/"},
            },
            "required": ["entries", "pattern"],
        },
    },
    {
        "name": "compression_stats",
        "description": "Compare compressed Radix Trie node/edge counts against an uncompressed char-by-char trie.",
        "parameters": {
            "type": "object",
            "properties": {
                "entries": {"type": "object"},
            },
            "required": ["entries"],
        },
    },
]


def _common_prefix_len(a: str, b: str) -> int:
    limit = min(len(a), len(b))
    i = 0
    while i < limit and a[i] == b[i]:
        i += 1
    return i


class _RadixNode:
    __slots__ = ("has_value", "value", "children")

    def __init__(self, has_value: bool = False, value: Any = None) -> None:
        self.has_value = has_value
        self.value = value
        self.children: dict[str, _RadixNode] = {}


class _RadixTrie:
    """Compressed Radix/Patricia Trie supporting split on insert and merge on delete."""

    def __init__(self) -> None:
        self.root = _RadixNode()
        self.key_count = 0

    def insert(self, key: str, value: Any) -> bool:
        if not isinstance(key, str):
            raise ValueError("key must be a string")
        if key == "":
            existed = self.root.has_value
            self.root.has_value = True
            self.root.value = value
            if not existed:
                self.key_count += 1
            return not existed

        node = self.root
        rem = key
        while True:
            first_ch = rem[0]
            matched_edge = None
            for edge in node.children:
                if edge[0] == first_ch:
                    matched_edge = edge
                    break
            if matched_edge is None:
                node.children[rem] = _RadixNode(has_value=True, value=value)
                self.key_count += 1
                return True

            child = node.children[matched_edge]
            cp = _common_prefix_len(matched_edge, rem)
            if cp == len(matched_edge):
                if cp == len(rem):
                    existed = child.has_value
                    child.has_value = True
                    child.value = value
                    if not existed:
                        self.key_count += 1
                    return not existed
                node = child
                rem = rem[cp:]
            else:
                # Split existing edge at cp.
                prefix = matched_edge[:cp]
                old_suffix = matched_edge[cp:]
                new_suffix = rem[cp:]
                del node.children[matched_edge]
                mid = _RadixNode()
                mid.children[old_suffix] = child
                if new_suffix == "":
                    mid.has_value = True
                    mid.value = value
                else:
                    mid.children[new_suffix] = _RadixNode(has_value=True, value=value)
                node.children[prefix] = mid
                self.key_count += 1
                return True

    def lookup(self, key: str) -> tuple[bool, Any]:
        node = self.root
        rem = key
        while rem:
            found = False
            for edge, child in node.children.items():
                if rem.startswith(edge):
                    node = child
                    rem = rem[len(edge):]
                    found = True
                    break
            if not found:
                return False, None
        return (node.has_value, node.value if node.has_value else None)

    def delete(self, key: str) -> bool:
        deleted = self._delete_rec(self.root, key)
        if deleted:
            self.key_count -= 1
        return deleted

    def _delete_rec(self, node: _RadixNode, rem: str) -> bool:
        if rem == "":
            if not node.has_value:
                return False
            node.has_value = False
            node.value = None
            return True
        for edge in list(node.children.keys()):
            if rem.startswith(edge):
                child = node.children[edge]
                if not self._delete_rec(child, rem[len(edge):]):
                    return False
                if not child.has_value and not child.children:
                    del node.children[edge]
                elif not child.has_value and len(child.children) == 1:
                    sub_edge, grandchild = next(iter(child.children.items()))
                    del node.children[edge]
                    node.children[edge + sub_edge] = grandchild
                return True
        return False

    def _collect(self, node: _RadixNode, acc: str, out: list[tuple[str, Any]]) -> None:
        if node.has_value:
            out.append((acc, node.value))
        for edge in sorted(node.children.keys()):
            self._collect(node.children[edge], acc + edge, out)

    def prefix_scan(self, prefix: str) -> list[tuple[str, Any]]:
        node = self.root
        rem = prefix
        built = ""
        while rem:
            progressed = False
            for edge, child in node.children.items():
                if rem.startswith(edge):
                    node = child
                    built += edge
                    rem = rem[len(edge):]
                    progressed = True
                    break
                if edge.startswith(rem):
                    out: list[tuple[str, Any]] = []
                    self._collect(child, built + edge, out)
                    return out
            if not progressed:
                return []
        out = []
        self._collect(node, built, out)
        return out

    def longest_prefix_match(self, query: str, boundary_char: str = "") -> tuple[str | None, Any]:
        node = self.root
        best_key: str | None = None
        best_val: Any = None
        built = ""
        if node.has_value:
            best_key, best_val = "", node.value
        rem = query
        while rem:
            progressed = False
            for edge, child in node.children.items():
                if rem.startswith(edge):
                    node = child
                    built += edge
                    rem = rem[len(edge):]
                    if node.has_value:
                        if not boundary_char or rem == "" or rem.startswith(boundary_char) or built.endswith(boundary_char):
                            best_key, best_val = built, node.value
                    progressed = True
                    break
            if not progressed:
                break
        return best_key, best_val

    def stats(self) -> dict[str, Any]:
        node_count = 0
        edge_count = 0
        edge_chars = 0
        max_depth = 0
        leaf_count = 0

        def walk(node: _RadixNode, depth: int) -> None:
            nonlocal node_count, edge_count, edge_chars, max_depth, leaf_count
            node_count += 1
            if depth > max_depth:
                max_depth = depth
            if not node.children:
                leaf_count += 1
            for edge, child in node.children.items():
                edge_count += 1
                edge_chars += len(edge)
                walk(child, depth + 1)

        walk(self.root, 0)
        return {
            "key_count": self.key_count,
            "node_count": node_count,
            "edge_count": edge_count,
            "leaf_count": leaf_count,
            "max_depth": max_depth,
            "avg_edge_length": round(edge_chars / float(edge_count), 4) if edge_count else 0.0,
        }


def _build_from_entries(entries: Any) -> _RadixTrie:
    if not isinstance(entries, dict):
        raise ValueError("entries must be a JSON object mapping string keys to values")
    trie = _RadixTrie()
    for k, v in entries.items():
        trie.insert(str(k), v)
    return trie


def _uncompressed_node_count(keys: list[str]) -> int:
    root: dict[str, Any] = {}
    nodes = 1
    for k in keys:
        cur = root
        for ch in k:
            if ch not in cur:
                cur[ch] = {}
                nodes += 1
            cur = cur[ch]
    return nodes


def _match_segments(key_segs: list[str], pat_segs: list[str]) -> bool:
    ki = pi = 0
    memo: dict[tuple[int, int], bool] = {}

    def dp(i: int, j: int) -> bool:
        if (i, j) in memo:
            return memo[(i, j)]
        if j == len(pat_segs):
            return i == len(key_segs)
        pat = pat_segs[j]
        if pat == "**":
            ans = dp(i, j + 1) or (i < len(key_segs) and dp(i + 1, j))
        elif i < len(key_segs) and fnmatch.fnmatchcase(key_segs[i], pat):
            ans = dp(i + 1, j + 1)
        else:
            ans = False
        memo[(i, j)] = ans
        return ans

    return dp(ki, pi)


def _tool_trie_ops(args: dict[str, Any]) -> dict[str, Any]:
    trie = _build_from_entries(args.get("entries", {}))
    deletes = [str(k) for k in args.get("deletes", [])]
    lookups = [str(k) for k in args.get("lookups", [])]
    del_results = {k: trie.delete(k) for k in deletes}
    lookup_results = {}
    for k in lookups:
        found, val = trie.lookup(k)
        lookup_results[k] = {"found": found, "value": val}
    return {
        "stats": trie.stats(),
        "delete_results": del_results,
        "lookup_results": lookup_results,
    }


def _tool_prefix_scan(args: dict[str, Any]) -> dict[str, Any]:
    trie = _build_from_entries(args.get("entries"))
    prefix = str(args.get("prefix", ""))
    limit = max(1, int(args.get("limit", 50)))
    matches = trie.prefix_scan(prefix)
    return {
        "prefix": prefix,
        "total_matches": len(matches),
        "truncated": len(matches) > limit,
        "matches": [{"key": k, "value": v} for k, v in matches[:limit]],
    }


def _tool_longest_prefix_match(args: dict[str, Any]) -> dict[str, Any]:
    trie = _build_from_entries(args.get("entries"))
    queries = args.get("queries")
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    boundary = str(args.get("boundary_char", ""))
    results = []
    for q in queries:
        q_str = str(q)
        k, v = trie.longest_prefix_match(q_str, boundary_char=boundary)
        results.append({"query": q_str, "matched_key": k, "value": v, "matched": k is not None})
    return {"query_count": len(results), "results": results}


def _tool_wildcard_match(args: dict[str, Any]) -> dict[str, Any]:
    trie = _build_from_entries(args.get("entries"))
    pattern = str(args.get("pattern", ""))
    if not pattern:
        raise ValueError("pattern must be a non-empty string")
    sep = str(args.get("separator", "/")) or "/"
    pat_segs = pattern.split(sep)
    all_items = trie.prefix_scan("")
    matched = [
        {"key": k, "value": v}
        for k, v in all_items
        if _match_segments(k.split(sep), pat_segs)
    ]
    return {"pattern": pattern, "separator": sep, "match_count": len(matched), "matches": matched}


def _tool_compression_stats(args: dict[str, Any]) -> dict[str, Any]:
    entries = args.get("entries")
    trie = _build_from_entries(entries)
    st = trie.stats()
    naive_nodes = _uncompressed_node_count([str(k) for k in entries.keys()])
    reduction = round(1.0 - (st["node_count"] / float(max(1, naive_nodes))), 4)
    return {
        **st,
        "uncompressed_trie_nodes": naive_nodes,
        "nodes_saved": max(0, naive_nodes - st["node_count"]),
        "node_reduction_ratio": max(0.0, reduction),
    }


_HANDLERS = {
    "trie_ops": _tool_trie_ops,
    "prefix_scan": _tool_prefix_scan,
    "longest_prefix_match": _tool_longest_prefix_match,
    "wildcard_match": _tool_wildcard_match,
    "compression_stats": _tool_compression_stats,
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
    parser = argparse.ArgumentParser(description="Radix Trie Memory Store CLI")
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
