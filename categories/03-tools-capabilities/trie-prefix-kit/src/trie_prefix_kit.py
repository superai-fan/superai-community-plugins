"""Pure-stdlib Trie prefix-autocomplete and Aho-Corasick multi-pattern matcher."""

from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-trie-prefix-kit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "prefix_suggest",
        "description": "Return weighted top-K prefix autocomplete suggestions using a Trie.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "terms": {"type": "array"},
                "prefix": {"type": "string"},
                "top_k": {"type": "integer"},
                "case_sensitive": {"type": "boolean"},
            },
            "required": ["terms", "prefix"],
        },
    },
    {
        "name": "scan_patterns",
        "description": "Run single-pass Aho-Corasick multi-pattern scan returning exact spans.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "patterns": {"type": "array", "items": {"type": "string"}},
                "case_sensitive": {"type": "boolean"},
                "word_boundary": {"type": "boolean"},
                "allow_overlap": {"type": "boolean"},
            },
            "required": ["text", "patterns"],
        },
    },
    {
        "name": "mask_or_highlight",
        "description": "Mask or highlight matched keywords in text using Aho-Corasick spans.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "patterns": {"type": "array", "items": {"type": "string"}},
                "mode": {"type": "string", "enum": ["mask", "redact", "highlight"]},
                "mask_char": {"type": "string"},
                "open_tag": {"type": "string"},
                "close_tag": {"type": "string"},
                "case_sensitive": {"type": "boolean"},
            },
            "required": ["text", "patterns"],
        },
    },
    {
        "name": "trie_stats",
        "description": "Compute Trie node count, max depth, LCP, and prefix bucket distribution.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "terms": {"type": "array"},
            },
            "required": ["terms"],
        },
    },
    {
        "name": "longest_prefix_match",
        "description": "Find the longest matching dictionary prefix for each input string.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prefixes": {"type": "array", "items": {"type": "string"}},
                "inputs": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["prefixes", "inputs"],
        },
    },
]


class _TrieNode:
    __slots__ = ("children", "terminal", "weight", "original")

    def __init__(self) -> None:
        self.children: dict[str, _TrieNode] = {}
        self.terminal: bool = False
        self.weight: float = 0.0
        self.original: str = ""


def _build_trie(terms: list[Any], case_sensitive: bool) -> tuple[_TrieNode, int]:
    if not isinstance(terms, list):
        raise ValueError("terms must be a list of strings or {term, weight} objects")
    root = _TrieNode()
    node_count = 1
    for entry in terms:
        if isinstance(entry, dict):
            orig = str(entry["term"])
            weight = float(entry.get("weight", 1.0))
        else:
            orig = str(entry)
            weight = 1.0
        if not orig:
            continue
        key = orig if case_sensitive else orig.lower()
        cur = root
        for ch in key:
            nxt = cur.children.get(ch)
            if nxt is None:
                nxt = _TrieNode()
                cur.children[ch] = nxt
                node_count += 1
            cur = nxt
        cur.terminal = True
        cur.weight = max(cur.weight, weight)
        cur.original = orig
    return root, node_count


def prefix_suggest(
    terms: list[Any],
    prefix: str,
    top_k: int = 10,
    case_sensitive: bool = False,
) -> dict[str, Any]:
    """Return weighted top-K prefix completions from a Trie."""
    if not isinstance(prefix, str):
        raise ValueError("prefix must be a string")
    root, _ = _build_trie(terms, case_sensitive=case_sensitive)
    key = prefix if case_sensitive else prefix.lower()
    cur = root
    for ch in key:
        cur = cur.children.get(ch)  # type: ignore[assignment]
        if cur is None:
            return {"prefix": prefix, "count": 0, "suggestions": []}

    found: list[dict[str, Any]] = []
    stack = [cur]
    while stack:
        node = stack.pop()
        if node.terminal:
            found.append({"term": node.original, "weight": node.weight})
        for child in node.children.values():
            stack.append(child)
    found.sort(key=lambda x: (-x["weight"], x["term"]))
    return {"prefix": prefix, "count": len(found), "suggestions": found[: max(1, top_k)]}


def _aho_scan(
    text: str,
    patterns: list[str],
    case_sensitive: bool = False,
    word_boundary: bool = False,
    allow_overlap: bool = True,
) -> list[dict[str, Any]]:
    if not isinstance(text, str) or not isinstance(patterns, list):
        raise ValueError("text must be a string and patterns must be a list")
    cleaned: list[tuple[str, str]] = []
    for p in patterns:
        raw = str(p)
        if raw:
            cleaned.append((raw, raw if case_sensitive else raw.lower()))
    if not cleaned:
        return []

    # Build automaton trie using integer node IDs
    goto: list[dict[str, int]] = [{}]
    output: list[list[tuple[str, int]]] = [[]]  # (original_pattern, length)
    fail: list[int] = [0]

    for orig, key in cleaned:
        state = 0
        for ch in key:
            nxt = goto[state].get(ch)
            if nxt is None:
                nxt = len(goto)
                goto[state][ch] = nxt
                goto.append({})
                output.append([])
                fail.append(0)
            state = nxt
        output[state].append((orig, len(key)))

    # Build failure links with BFS
    q: deque[int] = deque()
    for ch, nxt in goto[0].items():
        fail[nxt] = 0
        q.append(nxt)
    while q:
        r = q.popleft()
        for ch, s in goto[r].items():
            q.append(s)
            f = fail[r]
            while f != 0 and ch not in goto[f]:
                f = fail[f]
            fail[s] = goto[f].get(ch, 0)
            if output[fail[s]]:
                output[s].extend(output[fail[s]])

    hay = text if case_sensitive else text.lower()
    state = 0
    hits: list[dict[str, Any]] = []
    for idx, ch in enumerate(hay):
        while state != 0 and ch not in goto[state]:
            state = fail[state]
        state = goto[state].get(ch, 0)
        if output[state]:
            for orig, plen in output[state]:
                start = idx - plen + 1
                end = idx + 1
                if word_boundary:
                    left_ok = start == 0 or not (text[start - 1].isalnum() or text[start - 1] == "_")
                    right_ok = end == len(text) or not (text[end].isalnum() or text[end] == "_")
                    if not (left_ok and right_ok):
                        continue
                hits.append({"pattern": orig, "matched": text[start:end], "start": start, "end": end})

    hits.sort(key=lambda h: (h["start"], -(h["end"] - h["start"]), h["pattern"]))
    if not allow_overlap:
        filtered: list[dict[str, Any]] = []
        last_end = -1
        for h in hits:
            if h["start"] >= last_end:
                filtered.append(h)
                last_end = h["end"]
        return filtered
    return hits


def scan_patterns(
    text: str,
    patterns: list[str],
    case_sensitive: bool = False,
    word_boundary: bool = False,
    allow_overlap: bool = True,
) -> dict[str, Any]:
    """Run single-pass Aho-Corasick multi-pattern scan."""
    hits = _aho_scan(text, patterns, case_sensitive=case_sensitive, word_boundary=word_boundary, allow_overlap=allow_overlap)
    counts: dict[str, int] = {}
    for h in hits:
        counts[h["pattern"]] = counts.get(h["pattern"], 0) + 1
    return {
        "match_count": len(hits),
        "unique_patterns_matched": len(counts),
        "counts": counts,
        "matches": hits,
    }


def mask_or_highlight(
    text: str,
    patterns: list[str],
    mode: str = "mask",
    mask_char: str = "*",
    open_tag: str = "[[",
    close_tag: str = "]]",
    case_sensitive: bool = False,
) -> dict[str, Any]:
    """Mask, redact, or highlight matched spans safely."""
    if mode not in ("mask", "redact", "highlight"):
        raise ValueError("mode must be 'mask', 'redact', or 'highlight'")
    hits = _aho_scan(text, patterns, case_sensitive=case_sensitive, word_boundary=False, allow_overlap=False)
    if not hits:
        return {"mode": mode, "replacement_count": 0, "output": text}
    mc = (mask_char or "*")[0]
    parts: list[str] = []
    cursor = 0
    for h in hits:
        parts.append(text[cursor : h["start"]])
        seg = h["matched"]
        if mode == "mask":
            parts.append(mc * len(seg))
        elif mode == "redact":
            parts.append("[REDACTED]")
        else:
            parts.append(f"{open_tag}{seg}{close_tag}")
        cursor = h["end"]
    parts.append(text[cursor:])
    return {"mode": mode, "replacement_count": len(hits), "output": "".join(parts)}


def trie_stats(terms: list[Any]) -> dict[str, Any]:
    """Compute Trie size, depth, longest common prefix, and root fan-out."""
    root, node_count = _build_trie(terms, case_sensitive=True)
    raw_terms = [str(t["term"] if isinstance(t, dict) else t) for t in terms if (t["term"] if isinstance(t, dict) else t)]
    total_chars = sum(len(s) for s in raw_terms)
    max_depth = max((len(s) for s in raw_terms), default=0)

    # Longest common prefix directly from trie spine
    lcp_chars: list[str] = []
    cur = root
    while len(cur.children) == 1 and not cur.terminal:
        ch, nxt = next(iter(cur.children.items()))
        lcp_chars.append(ch)
        cur = nxt

    buckets = {ch: _count_terminals(child) for ch, child in sorted(root.children.items())}
    return {
        "term_count": len(raw_terms),
        "total_characters": total_chars,
        "trie_node_count": node_count,
        "compression_ratio": round((node_count - 1) / total_chars, 4) if total_chars else 0.0,
        "max_depth": max_depth,
        "longest_common_prefix": "".join(lcp_chars),
        "first_char_buckets": buckets,
    }


def _count_terminals(node: _TrieNode) -> int:
    cnt = 1 if node.terminal else 0
    for child in node.children.values():
        cnt += _count_terminals(child)
    return cnt


def longest_prefix_match(prefixes: list[str], inputs: list[str]) -> dict[str, Any]:
    """Find the longest matching dictionary prefix for each input string."""
    if not isinstance(prefixes, list) or not isinstance(inputs, list):
        raise ValueError("prefixes and inputs must be lists of strings")
    root, _ = _build_trie(prefixes, case_sensitive=True)
    results: list[dict[str, Any]] = []
    for text in inputs:
        s = str(text)
        cur = root
        best: str | None = None
        for ch in s:
            nxt = cur.children.get(ch)
            if nxt is None:
                break
            cur = nxt
            if cur.terminal:
                best = cur.original
        results.append({"input": s, "matched_prefix": best, "matched": best is not None})
    return {"count": len(results), "results": results}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "prefix_suggest":
            res = prefix_suggest(
                terms=args["terms"],
                prefix=args["prefix"],
                top_k=int(args.get("top_k", 10)),
                case_sensitive=bool(args.get("case_sensitive", False)),
            )
        elif tool_name == "scan_patterns":
            res = scan_patterns(
                text=args["text"],
                patterns=args["patterns"],
                case_sensitive=bool(args.get("case_sensitive", False)),
                word_boundary=bool(args.get("word_boundary", False)),
                allow_overlap=bool(args.get("allow_overlap", True)),
            )
        elif tool_name == "mask_or_highlight":
            res = mask_or_highlight(
                text=args["text"],
                patterns=args["patterns"],
                mode=str(args.get("mode", "mask")),
                mask_char=str(args.get("mask_char", "*")),
                open_tag=str(args.get("open_tag", "[[")),
                close_tag=str(args.get("close_tag", "]]")),
                case_sensitive=bool(args.get("case_sensitive", False)),
            )
        elif tool_name == "trie_stats":
            res = trie_stats(terms=args["terms"])
        elif tool_name == "longest_prefix_match":
            res = longest_prefix_match(prefixes=args["prefixes"], inputs=args["inputs"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Trie & Aho-Corasick matcher")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
