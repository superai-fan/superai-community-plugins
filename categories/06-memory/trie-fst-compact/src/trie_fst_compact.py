"""Pure-Python minimal DAWG/FST-lite prefix-suffix sharing dictionary."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-trie-fst-compact"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_dawg",
        "description": "Build a minimal DAWG/FST-lite automaton with prefix and suffix sharing.",
        "parameters": {
            "type": "object",
            "properties": {
                "words": {"type": "array"},
                "outputs": {"type": "object", "default": {}},
            },
            "required": ["words"],
        },
    },
    {
        "name": "exact_lookup",
        "description": "Perform exact membership and optional output lookups against the DAWG.",
        "parameters": {
            "type": "object",
            "properties": {
                "words": {"type": "array"},
                "outputs": {"type": "object", "default": {}},
                "queries": {"type": "array"},
            },
            "required": ["words", "queries"],
        },
    },
    {
        "name": "prefix_lookup",
        "description": "Return sorted dictionary words starting with the given prefix.",
        "parameters": {
            "type": "object",
            "properties": {
                "words": {"type": "array"},
                "prefix": {"type": "string", "default": ""},
                "limit": {"type": "integer", "default": 50},
            },
            "required": ["words"],
        },
    },
    {
        "name": "edit1_lookup",
        "description": "Automaton-guided Levenshtein distance-1 fuzzy search over the minimized DAWG.",
        "parameters": {
            "type": "object",
            "properties": {
                "words": {"type": "array"},
                "query": {"type": "string"},
                "include_transposition": {"type": "boolean", "default": True},
            },
            "required": ["words", "query"],
        },
    },
    {
        "name": "compression_report",
        "description": "Compare minimal DAWG state/edge counts against an uncompressed trie.",
        "parameters": {
            "type": "object",
            "properties": {
                "words": {"type": "array"},
            },
            "required": ["words"],
        },
    },
]


class _DawgNode:
    __slots__ = ("id", "final", "edges")

    def __init__(self, node_id: int) -> None:
        self.id = node_id
        self.final = False
        self.edges: dict[str, _DawgNode] = {}

    def signature(self) -> tuple[bool, tuple[tuple[str, int], ...]]:
        return (self.final, tuple((ch, self.edges[ch].id) for ch in sorted(self.edges.keys())))


class _MinimalDAWG:
    """Daciuk incremental minimal acyclic finite-state automaton."""

    def __init__(self, words: list[str], outputs: dict[str, Any] | None = None) -> None:
        self.next_id = 0
        self.root = self._new_node()
        self.prev_word = ""
        self.unchecked: list[tuple[_DawgNode, str, _DawgNode]] = []
        self.minimized: dict[tuple[bool, tuple[tuple[str, int], ...]], _DawgNode] = {}
        self.outputs: dict[str, Any] = dict(outputs or {})
        self.word_count = 0

        for word in sorted(set(words)):
            self._insert_sorted(word)
        self._minimize(0)

    def _new_node(self) -> _DawgNode:
        n = _DawgNode(self.next_id)
        self.next_id += 1
        return n

    def _insert_sorted(self, word: str) -> None:
        common = 0
        limit = min(len(word), len(self.prev_word))
        while common < limit and word[common] == self.prev_word[common]:
            common += 1
        self._minimize(common)
        node = self.root if not self.unchecked else self.unchecked[-1][2]
        for ch in word[common:]:
            nxt = self._new_node()
            node.edges[ch] = nxt
            self.unchecked.append((node, ch, nxt))
            node = nxt
        node.final = True
        self.prev_word = word
        self.word_count += 1

    def _minimize(self, down_to: int) -> None:
        while len(self.unchecked) > down_to:
            parent, ch, child = self.unchecked.pop()
            sig = child.signature()
            canon = self.minimized.get(sig)
            if canon is not None:
                parent.edges[ch] = canon
            else:
                self.minimized[sig] = child

    def _follow(self, text: str) -> _DawgNode | None:
        node = self.root
        for ch in text:
            nxt = node.edges.get(ch)
            if nxt is None:
                return None
            node = nxt
        return node

    def contains(self, word: str) -> bool:
        node = self._follow(word)
        return node is not None and node.final

    def prefix_scan(self, prefix: str, limit: int = 50) -> list[str]:
        start = self._follow(prefix)
        if start is None:
            return []
        out: list[str] = []

        def dfs(node: _DawgNode, acc: str) -> None:
            if len(out) >= limit:
                return
            if node.final:
                out.append(acc)
            for ch in sorted(node.edges.keys()):
                dfs(node.edges[ch], acc + ch)

        dfs(start, prefix)
        return out

    def edit1_search(self, query: str, include_transpose: bool = True) -> list[dict[str, Any]]:
        results: dict[str, dict[str, Any]] = {}
        qlen = len(query)

        def record(word: str, dist: int, edit_type: str) -> None:
            prev = results.get(word)
            if prev is None or dist < prev["distance"]:
                results[word] = {"word": word, "distance": dist, "edit_type": edit_type}

        def dfs(node: _DawgNode, pos: int, edits: int, built: str, kind: str) -> None:
            if pos == qlen:
                if node.final:
                    record(built, edits, kind)
                if edits == 0:
                    for ch, nxt in node.edges.items():
                        dfs(nxt, pos, 1, built + ch, "insertion")
                return

            qch = query[pos]
            # Exact character match
            if qch in node.edges:
                dfs(node.edges[qch], pos + 1, edits, built + qch, kind)

            if edits >= 1:
                return

            # Deletion (skip query char)
            dfs(node, pos + 1, 1, built, "deletion")
            # Substitution & Insertion
            for ch, nxt in node.edges.items():
                if ch != qch:
                    dfs(nxt, pos + 1, 1, built + ch, "substitution")
                dfs(nxt, pos, 1, built + ch, "insertion")
            # Adjacent transposition
            if include_transpose and pos + 1 < qlen and query[pos + 1] != qch:
                c1, c2 = query[pos + 1], qch
                mid = node.edges.get(c1)
                if mid is not None and c2 in mid.edges:
                    dfs(mid.edges[c2], pos + 2, 1, built + c1 + c2, "transposition")

        dfs(self.root, 0, 0, "", "exact")
        ordered = sorted(results.values(), key=lambda r: (r["distance"], r["word"]))
        return ordered

    def counts(self) -> tuple[int, int]:
        seen: set[int] = set()
        edges = 0
        stack = [self.root]
        while stack:
            n = stack.pop()
            if n.id in seen:
                continue
            seen.add(n.id)
            edges += len(n.edges)
            for child in n.edges.values():
                if child.id not in seen:
                    stack.append(child)
        return len(seen), edges


def _normalize_words(raw: Any) -> list[str]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("words must be a non-empty list of strings")
    words = [str(w) for w in raw if isinstance(w, str)]
    if not words:
        raise ValueError("words must contain at least one string")
    return sorted(set(words))


def _uncompressed_trie_counts(words: list[str]) -> tuple[int, int]:
    root: dict[str, Any] = {}
    nodes = 1
    edges = 0
    for w in words:
        cur = root
        for ch in w:
            if ch not in cur:
                cur[ch] = {}
                nodes += 1
                edges += 1
            cur = cur[ch]
    return nodes, edges


def _tool_build_dawg(args: dict[str, Any]) -> dict[str, Any]:
    words = _normalize_words(args.get("words"))
    outputs = dict(args.get("outputs") or {})
    dawg = _MinimalDAWG(words, outputs)
    states, trans = dawg.counts()
    trie_s, trie_e = _uncompressed_trie_counts(words)
    return {
        "word_count": dawg.word_count,
        "dawg_states": states,
        "dawg_transitions": trans,
        "trie_states": trie_s,
        "trie_transitions": trie_e,
        "state_reduction_ratio": round(1.0 - states / float(max(1, trie_s)), 4),
    }


def _tool_exact_lookup(args: dict[str, Any]) -> dict[str, Any]:
    words = _normalize_words(args.get("words"))
    outputs = dict(args.get("outputs") or {})
    queries = args.get("queries")
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    dawg = _MinimalDAWG(words, outputs)
    rows = []
    for q in queries:
        qs = str(q)
        found = dawg.contains(qs)
        rows.append({"query": qs, "found": found, "output": outputs.get(qs) if found else None})
    return {"query_count": len(rows), "hit_count": sum(1 for r in rows if r["found"]), "results": rows}


def _tool_prefix_lookup(args: dict[str, Any]) -> dict[str, Any]:
    words = _normalize_words(args.get("words"))
    prefix = str(args.get("prefix", ""))
    limit = max(1, int(args.get("limit", 50)))
    dawg = _MinimalDAWG(words)
    matches = dawg.prefix_scan(prefix, limit=limit)
    return {"prefix": prefix, "match_count": len(matches), "matches": matches}


def _tool_edit1_lookup(args: dict[str, Any]) -> dict[str, Any]:
    words = _normalize_words(args.get("words"))
    query = str(args.get("query", ""))
    if query == "":
        raise ValueError("query must be a non-empty string")
    inc_t = bool(args.get("include_transposition", True))
    dawg = _MinimalDAWG(words)
    matches = dawg.edit1_search(query, include_transpose=inc_t)
    return {"query": query, "match_count": len(matches), "matches": matches}


def _tool_compression_report(args: dict[str, Any]) -> dict[str, Any]:
    words = _normalize_words(args.get("words"))
    dawg = _MinimalDAWG(words)
    d_states, d_edges = dawg.counts()
    t_states, t_edges = _uncompressed_trie_counts(words)
    raw_chars = sum(len(w) for w in words)
    return {
        "word_count": len(words),
        "raw_total_chars": raw_chars,
        "trie_states": t_states,
        "trie_transitions": t_edges,
        "dawg_states": d_states,
        "dawg_transitions": d_edges,
        "states_saved_by_suffix_sharing": max(0, t_states - d_states),
        "state_reduction_ratio": round(max(0.0, 1.0 - d_states / float(max(1, t_states))), 4),
        "transition_reduction_ratio": round(max(0.0, 1.0 - d_edges / float(max(1, t_edges))), 4),
    }


_HANDLERS = {
    "build_dawg": _tool_build_dawg,
    "exact_lookup": _tool_exact_lookup,
    "prefix_lookup": _tool_prefix_lookup,
    "edit1_lookup": _tool_edit1_lookup,
    "compression_report": _tool_compression_report,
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
    parser = argparse.ArgumentParser(description="DAWG / FST Compact Dictionary CLI")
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
