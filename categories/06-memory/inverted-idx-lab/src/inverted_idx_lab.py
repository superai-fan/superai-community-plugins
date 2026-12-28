"""Pure-stdlib positional inverted index with boolean, phrase, and proximity search."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import defaultdict
from typing import Any

PLUGIN_ID = "superai-inverted-idx-lab"

_WORD_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]|[A-Za-z0-9_]+")
_QTOK_RE = re.compile(r'"([^"]+)"|\(|\)|\b(?:AND|OR|NOT)\b|[\u3400-\u4dbf\u4e00-\u9fff]|[A-Za-z0-9_]+', re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "boolean_search",
        "description": "Evaluate boolean AND/OR/NOT, parentheses, and quoted-phrase queries over documents.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "items": {"type": "object"}},
                "query": {"type": "string"},
                "top_k": {"type": "integer"},
            },
            "required": ["documents", "query"],
        },
    },
    {
        "name": "phrase_search",
        "description": "Match an exact ordered phrase using positional posting lists.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "items": {"type": "object"}},
                "phrase": {"type": "string"},
            },
            "required": ["documents", "phrase"],
        },
    },
    {
        "name": "proximity_search",
        "description": "Match documents where term_a and term_b appear within max_distance tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "items": {"type": "object"}},
                "term_a": {"type": "string"},
                "term_b": {"type": "string"},
                "max_distance": {"type": "integer"},
                "ordered": {"type": "boolean"},
            },
            "required": ["documents", "term_a", "term_b"],
        },
    },
    {
        "name": "posting_stats",
        "description": "Compute delta-gap posting list varint compression stats and top terms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "items": {"type": "object"}},
                "top_k": {"type": "integer"},
            },
            "required": ["documents"],
        },
    },
    {
        "name": "explain_boolean",
        "description": "Return per-term TF-IDF breakdown and token positions for one document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "items": {"type": "object"}},
                "query": {"type": "string"},
                "doc_id": {"type": "string"},
            },
            "required": ["documents", "query", "doc_id"],
        },
    },
]


def _tokenize(text: str) -> list[str]:
    return [m.group(0).lower() for m in _WORD_RE.finditer(str(text or ""))]


def _varint_len(n: int) -> int:
    val = max(0, int(n))
    size = 1
    while val >= 128:
        val >>= 7
        size += 1
    return size


def _build_index(documents: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(documents, list):
        raise ValueError("documents must be a list")
    postings: dict[str, dict[str, list[int]]] = defaultdict(dict)
    doc_lens: dict[str, int] = {}
    doc_order: list[str] = []
    seen: set[str] = set()
    for idx, raw in enumerate(documents):
        if not isinstance(raw, dict):
            raise ValueError(f"Document {idx} must be an object")
        did = str(raw.get("id", f"doc-{idx + 1}")).strip()
        if not did or did in seen:
            raise ValueError(f"Invalid or duplicate document id: {did!r}")
        seen.add(did)
        doc_order.append(did)
        toks = _tokenize(f"{raw.get('title', '')} {raw.get('text', raw.get('content', ''))}")
        doc_lens[did] = len(toks)
        pos_map: dict[str, list[int]] = defaultdict(list)
        for pos, tok in enumerate(toks):
            pos_map[tok].append(pos)
        for tok, positions in pos_map.items():
            postings[tok][did] = positions

    n_docs = len(doc_order)
    idf = {
        term: math.log(1.0 + (n_docs + 1) / (len(p_docs) + 1))
        for term, p_docs in postings.items()
    }
    return {
        "doc_order": doc_order,
        "all_docs": set(doc_order),
        "doc_lens": doc_lens,
        "postings": dict(postings),
        "idf": idf,
    }


def _phrase_positions(index: dict[str, Any], phrase: str) -> dict[str, list[int]]:
    toks = _tokenize(phrase)
    if not toks:
        return {}
    first = index["postings"].get(toks[0], {})
    if len(toks) == 1:
        return {did: list(pos) for did, pos in first.items()}
    hits: dict[str, list[int]] = {}
    for did, starts in first.items():
        if not all(did in index["postings"].get(t, {}) for t in toks[1:]):
            continue
        pos_sets = [set(index["postings"][t][did]) for t in toks[1:]]
        matched = [
            s for s in starts
            if all((s + offset) in pset for offset, pset in enumerate(pos_sets, start=1))
        ]
        if matched:
            hits[did] = matched
    return hits


def _parse_query_tokens(query: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    for m in _QTOK_RE.finditer(query):
        raw = m.group(0)
        if m.group(1) is not None:
            tokens.append(("PHRASE", m.group(1)))
        elif raw == "(":
            tokens.append(("LPAREN", raw))
        elif raw == ")":
            tokens.append(("RPAREN", raw))
        elif raw.upper() in ("AND", "OR", "NOT"):
            tokens.append((raw.upper(), raw.upper()))
        else:
            tokens.append(("TERM", raw.lower()))
    if not tokens:
        raise ValueError("query contains no searchable tokens")
    # Insert implicit AND between adjacent operands.
    expanded: list[tuple[str, str]] = []
    for i, tok in enumerate(tokens):
        if i > 0:
            prev_t = expanded[-1][0]
            if prev_t in ("TERM", "PHRASE", "RPAREN") and tok[0] in ("TERM", "PHRASE", "LPAREN", "NOT"):
                expanded.append(("AND", "AND"))
        expanded.append(tok)
    return expanded


def _eval_boolean(index: dict[str, Any], query: str) -> tuple[set[str], list[str]]:
    tokens = _parse_query_tokens(query)
    pos = [0]
    positive_terms: list[str] = []

    def peek() -> tuple[str, str] | None:
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def consume() -> tuple[str, str]:
        tok = tokens[pos[0]]
        pos[0] += 1
        return tok

    def parse_or() -> set[str]:
        left = parse_and()
        while (p := peek()) is not None and p[0] == "OR":
            consume()
            left = left.union(parse_and())
        return left

    def parse_and() -> set[str]:
        left = parse_not()
        while (p := peek()) is not None and p[0] == "AND":
            consume()
            left = left.intersection(parse_not())
        return left

    def parse_not() -> set[str]:
        if (p := peek()) is not None and p[0] == "NOT":
            consume()
            return index["all_docs"] - parse_not()
        return parse_primary()

    def parse_primary() -> set[str]:
        p = peek()
        if p is None:
            raise ValueError("Unexpected end of boolean query")
        kind, val = consume()
        if kind == "LPAREN":
            res = parse_or()
            nxt = peek()
            if nxt is None or nxt[0] != "RPAREN":
                raise ValueError("Unbalanced parentheses in boolean query")
            consume()
            return res
        if kind == "TERM":
            positive_terms.append(val)
            return set(index["postings"].get(val, {}).keys())
        if kind == "PHRASE":
            positive_terms.extend(_tokenize(val))
            return set(_phrase_positions(index, val).keys())
        raise ValueError(f"Unexpected token in boolean query: {val!r}")

    matched = parse_or()
    if pos[0] != len(tokens):
        raise ValueError(f"Unexpected trailing token: {tokens[pos[0]][1]!r}")
    return matched, sorted(set(positive_terms))


def _tfidf_score(index: dict[str, Any], did: str, terms: list[str]) -> tuple[float, list[dict[str, Any]]]:
    dl = max(1, index["doc_lens"].get(did, 1))
    total = 0.0
    details = []
    for t in terms:
        pos_list = index["postings"].get(t, {}).get(did, [])
        if not pos_list:
            continue
        tf = len(pos_list)
        idf = index["idf"].get(t, 0.0)
        sc = (1.0 + math.log(tf)) * idf / math.sqrt(dl)
        total += sc
        details.append({"term": t, "tf": tf, "idf": round(idf, 4), "score": round(sc, 5), "positions": pos_list[:10]})
    details.sort(key=lambda r: (-r["score"], r["term"]))
    return total, details


def boolean_search(documents: list[dict[str, Any]], query: str, top_k: int = 10) -> dict[str, Any]:
    """Execute boolean AND/OR/NOT and phrase query with TF-IDF ranking."""
    idx = _build_index(documents)
    matched, pos_terms = _eval_boolean(idx, query)
    rows = []
    for did in matched:
        sc, _ = _tfidf_score(idx, did, pos_terms)
        rows.append({"id": did, "score": round(sc, 5)})
    rows.sort(key=lambda r: (-r["score"], r["id"]))
    trimmed = rows[: max(1, int(top_k))]
    return {
        "query": query,
        "match_count": len(rows),
        "matched_ids": [r["id"] for r in trimmed],
        "results": trimmed,
    }


def phrase_search(documents: list[dict[str, Any]], phrase: str) -> dict[str, Any]:
    """Find documents containing an exact ordered phrase."""
    if not isinstance(phrase, str) or not phrase.strip():
        raise ValueError("phrase must be a non-empty string")
    idx = _build_index(documents)
    hits = _phrase_positions(idx, phrase)
    results = [{"id": did, "count": len(pos), "positions": pos} for did, pos in sorted(hits.items())]
    return {"phrase": phrase, "match_count": len(results), "results": results}


def proximity_search(
    documents: list[dict[str, Any]],
    term_a: str,
    term_b: str,
    max_distance: int = 5,
    ordered: bool = False,
) -> dict[str, Any]:
    """Find documents where two terms appear within max_distance tokens."""
    if max_distance < 1:
        raise ValueError("max_distance must be positive")
    ta = _tokenize(term_a)
    tb = _tokenize(term_b)
    if not ta or not tb:
        raise ValueError("term_a and term_b must contain valid tokens")
    a_tok, b_tok = ta[0], tb[0]
    idx = _build_index(documents)
    pa = idx["postings"].get(a_tok, {})
    pb = idx["postings"].get(b_tok, {})
    results = []
    for did in sorted(set(pa).intersection(pb)):
        best_dist: int | None = None
        pairs = []
        for pos_a in pa[did]:
            for pos_b in pb[did]:
                diff = pos_b - pos_a
                if ordered:
                    if 0 < diff <= max_distance:
                        pairs.append([pos_a, pos_b])
                        best_dist = diff if best_dist is None else min(best_dist, diff)
                else:
                    ad = abs(diff)
                    if 0 < ad <= max_distance:
                        pairs.append([pos_a, pos_b])
                        best_dist = ad if best_dist is None else min(best_dist, ad)
        if pairs:
            results.append({"id": did, "min_distance": best_dist, "pair_count": len(pairs), "pairs": pairs[:10]})
    results.sort(key=lambda r: (r["min_distance"], r["id"]))
    return {"term_a": a_tok, "term_b": b_tok, "max_distance": max_distance, "ordered": ordered, "match_count": len(results), "results": results}


def posting_stats(documents: list[dict[str, Any]], top_k: int = 10) -> dict[str, Any]:
    """Compute delta-gap varint posting compression stats and top DF terms."""
    idx = _build_index(documents)
    doc_to_num = {did: i for i, did in enumerate(idx["doc_order"])}
    raw_bytes = 0
    gap_bytes = 0
    term_rows = []
    for term, p_docs in idx["postings"].items():
        ids = sorted(doc_to_num[d] for d in p_docs)
        raw_bytes += len(ids) * 4
        prev = 0
        for num in ids:
            gap_bytes += _varint_len(num - prev)
            prev = num
        for pos_list in p_docs.values():
            raw_bytes += len(pos_list) * 4
            p_prev = 0
            for p in pos_list:
                gap_bytes += _varint_len(p - p_prev)
                p_prev = p
        term_rows.append({"term": term, "df": len(p_docs), "idf": round(idx["idf"][term], 4)})
    term_rows.sort(key=lambda r: (-r["df"], r["term"]))
    ratio = (gap_bytes / raw_bytes) if raw_bytes else 1.0
    return {
        "doc_count": len(idx["doc_order"]),
        "vocab_size": len(idx["postings"]),
        "raw_posting_bytes": raw_bytes,
        "delta_gap_varint_bytes": gap_bytes,
        "compression_ratio": round(ratio, 4),
        "savings_ratio": round(1.0 - ratio, 4),
        "top_terms": term_rows[: max(1, int(top_k))],
    }


def explain_boolean(documents: list[dict[str, Any]], query: str, doc_id: str) -> dict[str, Any]:
    """Explain boolean match outcome and per-term TF-IDF score for one document."""
    idx = _build_index(documents)
    if doc_id not in idx["all_docs"]:
        raise ValueError(f"Document not found: {doc_id}")
    matched, pos_terms = _eval_boolean(idx, query)
    sc, details = _tfidf_score(idx, doc_id, pos_terms)
    return {
        "doc_id": doc_id,
        "query": query,
        "matched": doc_id in matched,
        "score": round(sc, 5),
        "term_breakdown": details,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "boolean_search":
            result = boolean_search(args["documents"], args["query"], top_k=int(args.get("top_k", 10)))
        elif tool_name == "phrase_search":
            result = phrase_search(args["documents"], args["phrase"])
        elif tool_name == "proximity_search":
            result = proximity_search(
                args["documents"],
                args["term_a"],
                args["term_b"],
                max_distance=int(args.get("max_distance", 5)),
                ordered=bool(args.get("ordered", False)),
            )
        elif tool_name == "posting_stats":
            result = posting_stats(args["documents"], top_k=int(args.get("top_k", 10)))
        elif tool_name == "explain_boolean":
            result = explain_boolean(args["documents"], args["query"], args["doc_id"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Positional inverted index lab")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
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
