"""Pure-Python Suffix Array, Kasai LCP array, and multi-doc substring index."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-suffix-array-idx"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_index",
        "description": "Build a prefix-doubling suffix array and Kasai LCP array over one or more documents.",
        "parameters": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "description": "List of {id, text} document objects."},
                "case_sensitive": {"type": "boolean", "default": True},
                "include_arrays": {"type": "boolean", "default": True},
            },
            "required": ["documents"],
        },
    },
    {
        "name": "search_substring",
        "description": "Exact substring lookup via binary search on the suffix array with offsets and context snippets.",
        "parameters": {
            "type": "object",
            "properties": {
                "documents": {"type": "array", "description": "List of {id, text} document objects."},
                "index": {"type": "object", "description": "Optional prebuilt index from build_index."},
                "query": {"type": "string", "description": "Exact substring or phrase to find."},
                "case_sensitive": {"type": "boolean", "default": True},
                "doc_filter": {"type": "array", "description": "Optional whitelist of document IDs."},
                "window_chars": {"type": "integer", "default": 24},
                "max_results": {"type": "integer", "default": 50},
            },
            "required": ["query"],
        },
    },
    {
        "name": "longest_repeated",
        "description": "Find top-K longest repeated substrings using the Kasai LCP array.",
        "parameters": {
            "type": "object",
            "properties": {
                "documents": {"type": "array"},
                "index": {"type": "object"},
                "case_sensitive": {"type": "boolean", "default": True},
                "min_len": {"type": "integer", "default": 3},
                "min_occurrences": {"type": "integer", "default": 2},
                "cross_doc_only": {"type": "boolean", "default": False},
                "top_k": {"type": "integer", "default": 10},
                "strip_whitespace": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "count_distinct_substrings",
        "description": "Compute exact distinct non-empty substring counts and repetition ratio per doc and corpus.",
        "parameters": {
            "type": "object",
            "properties": {
                "documents": {"type": "array"},
                "index": {"type": "object"},
                "case_sensitive": {"type": "boolean", "default": True},
                "ngram_len": {"type": "integer", "default": 0},
                "top_k_ngrams": {"type": "integer", "default": 10},
            },
        },
    },
    {
        "name": "extract_snippets",
        "description": "Batch multi-phrase exact lookup returning ranked docs and merged non-overlapping snippets.",
        "parameters": {
            "type": "object",
            "properties": {
                "documents": {"type": "array"},
                "index": {"type": "object"},
                "queries": {"type": "array", "description": "List of exact phrase strings."},
                "case_sensitive": {"type": "boolean", "default": True},
                "window_chars": {"type": "integer", "default": 20},
                "max_docs": {"type": "integer", "default": 10},
            },
            "required": ["queries"],
        },
    },
]


def _normalize_documents(documents: Any) -> list[dict[str, str]]:
    if not isinstance(documents, list) or len(documents) == 0:
        raise ValueError("documents must be a non-empty list of {id, text} objects")
    normalized: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for idx, doc in enumerate(documents):
        if isinstance(doc, str):
            doc_id = f"doc_{idx}"
            text = doc
        elif isinstance(doc, dict):
            doc_id = str(doc.get("id", f"doc_{idx}")).strip()
            if not doc_id:
                raise ValueError(f"documents[{idx}].id cannot be empty")
            text = doc.get("text")
            if not isinstance(text, str):
                raise ValueError(f"documents[{idx}].text must be a string")
        else:
            raise ValueError(f"documents[{idx}] must be an object or string")
        if doc_id in seen_ids:
            raise ValueError(f"duplicate document id: {doc_id}")
        seen_ids.add(doc_id)
        normalized.append({"id": doc_id, "text": text})
    return normalized


def _build_int_corpus(
    docs: list[dict[str, str]],
    case_sensitive: bool,
) -> tuple[list[int], list[int], list[int], list[int], list[int], list[str]]:
    """Concatenate docs into integer ranks with unique negative sentinels."""
    tokens: list[int] = []
    doc_of_pos: list[int] = []
    local_of_pos: list[int] = []
    doc_starts: list[int] = []
    doc_lengths: list[int] = []
    norm_texts: list[str] = []

    for doc_idx, doc in enumerate(docs):
        text = doc["text"] if case_sensitive else doc["text"].casefold()
        norm_texts.append(text)
        doc_starts.append(len(tokens))
        doc_lengths.append(len(text))
        for local_idx, ch in enumerate(text):
            tokens.append(ord(ch))
            doc_of_pos.append(doc_idx)
            local_of_pos.append(local_idx)
        # Unique sentinel strictly less than any non-negative Unicode code point.
        tokens.append(-(doc_idx + 1))
        doc_of_pos.append(-1)
        local_of_pos.append(-1)
    return tokens, doc_of_pos, local_of_pos, doc_starts, doc_lengths, norm_texts


def _build_suffix_array(values: list[int]) -> list[int]:
    """Prefix-doubling suffix array construction in O(N log^2 N)."""
    n = len(values)
    if n == 0:
        return []
    sa = list(range(n))
    rank = list(values)
    tmp = [0] * n
    k = 1
    while k < n:
        def key_fn(pos: int, step: int = k, cur_rank: list[int] = rank) -> tuple[int, int]:
            nxt = cur_rank[pos + step] if pos + step < n else -10_000_000 - n
            return (cur_rank[pos], nxt)

        sa.sort(key=key_fn)
        tmp[sa[0]] = 0
        for i in range(1, n):
            prev_p = sa[i - 1]
            curr_p = sa[i]
            prev_k = (rank[prev_p], rank[prev_p + k] if prev_p + k < n else -10_000_000 - n)
            curr_k = (rank[curr_p], rank[curr_p + k] if curr_p + k < n else -10_000_000 - n)
            tmp[curr_p] = tmp[prev_p] + (1 if curr_k != prev_k else 0)
        rank, tmp = tmp, rank
        if rank[sa[-1]] == n - 1:
            break
        k <<= 1
    return sa


def _build_lcp_kasai(values: list[int], sa: list[int]) -> list[int]:
    """Compute Kasai LCP array where lcp[i] = LCP(sa[i-1], sa[i]), lcp[0] = 0."""
    n = len(values)
    if n == 0:
        return []
    inv = [0] * n
    for idx, pos in enumerate(sa):
        inv[pos] = idx
    lcp = [0] * n
    h = 0
    for i in range(n):
        r = inv[i]
        if r == 0:
            h = 0
            continue
        j = sa[r - 1]
        while i + h < n and j + h < n and values[i + h] == values[j + h] and values[i + h] >= 0:
            h += 1
        lcp[r] = h
        if h > 0:
            h -= 1
    return lcp


def _construct_index(docs: list[dict[str, str]], case_sensitive: bool = True) -> dict[str, Any]:
    tokens, doc_of_pos, local_of_pos, doc_starts, doc_lengths, norm_texts = _build_int_corpus(
        docs, case_sensitive
    )
    sa = _build_suffix_array(tokens)
    lcp = _build_lcp_kasai(tokens, sa)
    total_chars = sum(doc_lengths)
    max_lcp = max(lcp) if lcp else 0
    avg_lcp = round(sum(lcp) / len(lcp), 4) if lcp else 0.0
    return {
        "case_sensitive": case_sensitive,
        "doc_ids": [d["id"] for d in docs],
        "doc_texts": [d["text"] for d in docs],
        "norm_texts": norm_texts,
        "doc_starts": doc_starts,
        "doc_lengths": doc_lengths,
        "doc_of_pos": doc_of_pos,
        "local_of_pos": local_of_pos,
        "sa": sa,
        "lcp": lcp,
        "tokens": tokens,
        "stats": {
            "doc_count": len(docs),
            "total_chars": total_chars,
            "corpus_length": len(tokens),
            "max_lcp": max_lcp,
            "avg_lcp": avg_lcp,
        },
    }


def _resolve_index(args: dict[str, Any]) -> dict[str, Any]:
    if "index" in args and args["index"] is not None:
        idx = args["index"]
        required = ("doc_ids", "doc_texts", "doc_starts", "doc_lengths", "sa", "lcp")
        if not isinstance(idx, dict) or not all(k in idx for k in required):
            raise ValueError("index must be a valid dict returned by build_index")
        if "tokens" not in idx or "doc_of_pos" not in idx or "local_of_pos" not in idx:
            docs = [{"id": i, "text": t} for i, t in zip(idx["doc_ids"], idx["doc_texts"])]
            return _construct_index(docs, bool(idx.get("case_sensitive", True)))
        return idx
    docs = _normalize_documents(args.get("documents"))
    return _construct_index(docs, bool(args.get("case_sensitive", True)))


def _compare_suffix_prefix(tokens: list[int], pos: int, q_codes: list[int]) -> int:
    n = len(tokens)
    m = len(q_codes)
    for offset in range(m):
        if pos + offset >= n:
            return -1
        tv = tokens[pos + offset]
        qv = q_codes[offset]
        if tv < qv:
            return -1
        if tv > qv:
            return 1
    return 0


def _search_range(idx: dict[str, Any], query: str) -> tuple[int, int]:
    tokens = idx["tokens"]
    sa = idx["sa"]
    n = len(sa)
    q_norm = query if idx["case_sensitive"] else query.casefold()
    q_codes = [ord(ch) for ch in q_norm]
    if not q_codes or n == 0:
        return 0, 0

    lo, hi = 0, n
    while lo < hi:
        mid = (lo + hi) // 2
        if _compare_suffix_prefix(tokens, sa[mid], q_codes) < 0:
            lo = mid + 1
        else:
            hi = mid
    left = lo

    lo, hi = left, n
    while lo < hi:
        mid = (lo + hi) // 2
        if _compare_suffix_prefix(tokens, sa[mid], q_codes) <= 0:
            lo = mid + 1
        else:
            hi = mid
    return left, lo


def _format_snippet(text: str, start: int, length: int, window_chars: int) -> dict[str, Any]:
    s = max(0, start - window_chars)
    e = min(len(text), start + length + window_chars)
    prefix = "..." if s > 0 else ""
    suffix = "..." if e < len(text) else ""
    return {
        "start": start,
        "end": start + length,
        "snippet_start": s,
        "snippet_end": e,
        "snippet": f"{prefix}{text[s:e]}{suffix}",
    }


def _tool_build_index(args: dict[str, Any]) -> dict[str, Any]:
    docs = _normalize_documents(args.get("documents"))
    case_sensitive = bool(args.get("case_sensitive", True))
    include_arrays = bool(args.get("include_arrays", True))
    idx = _construct_index(docs, case_sensitive)
    result: dict[str, Any] = {
        "case_sensitive": idx["case_sensitive"],
        "doc_ids": idx["doc_ids"],
        "doc_starts": idx["doc_starts"],
        "doc_lengths": idx["doc_lengths"],
        "stats": idx["stats"],
    }
    if include_arrays:
        result["sa"] = idx["sa"]
        result["lcp"] = idx["lcp"]
        result["doc_texts"] = idx["doc_texts"]
    return result


def _tool_search_substring(args: dict[str, Any]) -> dict[str, Any]:
    query = args.get("query")
    if not isinstance(query, str) or not query:
        raise ValueError("query must be a non-empty string")
    window_chars = max(0, int(args.get("window_chars", 24)))
    max_results = max(1, int(args.get("max_results", 50)))
    doc_filter_raw = args.get("doc_filter")
    doc_filter = set(str(x) for x in doc_filter_raw) if isinstance(doc_filter_raw, list) else None

    idx = _resolve_index(args)
    left, right = _search_range(idx, query)
    q_len = len(query)
    hits: list[dict[str, Any]] = []
    counts_by_doc: Counter[str] = Counter()

    for sa_i in range(left, right):
        pos = idx["sa"][sa_i]
        d_idx = idx["doc_of_pos"][pos]
        if d_idx < 0:
            continue
        doc_id = idx["doc_ids"][d_idx]
        if doc_filter is not None and doc_id not in doc_filter:
            continue
        local_pos = idx["local_of_pos"][pos]
        if local_pos + q_len > idx["doc_lengths"][d_idx]:
            continue
        counts_by_doc[doc_id] += 1
        snip = _format_snippet(idx["doc_texts"][d_idx], local_pos, q_len, window_chars)
        hits.append({"doc_id": doc_id, "matched": idx["doc_texts"][d_idx][local_pos:local_pos + q_len], **snip})

    hits.sort(key=lambda h: (h["doc_id"], h["start"]))
    total_hits = len(hits)
    return {
        "query": query,
        "case_sensitive": idx["case_sensitive"],
        "total_hits": total_hits,
        "truncated": total_hits > max_results,
        "counts_by_doc": dict(sorted(counts_by_doc.items())),
        "hits": hits[:max_results],
    }


def _tool_longest_repeated(args: dict[str, Any]) -> dict[str, Any]:
    min_len = max(1, int(args.get("min_len", 3)))
    min_occ = max(2, int(args.get("min_occurrences", 2)))
    cross_doc_only = bool(args.get("cross_doc_only", False))
    top_k = max(1, int(args.get("top_k", 10)))
    strip_ws = bool(args.get("strip_whitespace", True))

    idx = _resolve_index(args)
    lcp = idx["lcp"]
    sa = idx["sa"]
    n = len(lcp)
    best_by_text: dict[str, dict[str, Any]] = {}

    for i in range(1, n):
        length = lcp[i]
        if length < min_len:
            continue
        pos = sa[i]
        d_idx = idx["doc_of_pos"][pos]
        if d_idx < 0:
            continue
        local_pos = idx["local_of_pos"][pos]
        raw = idx["norm_texts"][d_idx][local_pos:local_pos + length]
        if strip_ws:
            raw_stripped = raw.strip()
            if len(raw_stripped) < min_len:
                continue
            cand = raw_stripped
        else:
            cand = raw
        if cand in best_by_text:
            continue

        left_i = i - 1
        while left_i >= 0 and lcp[left_i + 1] >= len(cand):
            left_i -= 1
        # Confirm exact occurrence range via binary search for trimmed/exact candidate.
        r_left, r_right = _search_range(idx, cand)
        occ_by_doc: dict[str, list[int]] = {}
        total_occ = 0
        for sa_j in range(r_left, r_right):
            p2 = sa[sa_j]
            d2 = idx["doc_of_pos"][p2]
            if d2 < 0:
                continue
            lp2 = idx["local_of_pos"][p2]
            if lp2 + len(cand) > idx["doc_lengths"][d2]:
                continue
            doc_id = idx["doc_ids"][d2]
            occ_by_doc.setdefault(doc_id, []).append(lp2)
            total_occ += 1
        if total_occ < min_occ:
            continue
        if cross_doc_only and len(occ_by_doc) < 2:
            continue
        for doc_id in occ_by_doc:
            occ_by_doc[doc_id].sort()
        best_by_text[cand] = {
            "substring": cand,
            "length": len(cand),
            "occurrences": total_occ,
            "doc_count": len(occ_by_doc),
            "positions": dict(sorted(occ_by_doc.items())),
        }

    ranked = sorted(
        best_by_text.values(),
        key=lambda r: (-r["length"], -r["doc_count"], -r["occurrences"], r["substring"]),
    )
    return {
        "min_len": min_len,
        "min_occurrences": min_occ,
        "cross_doc_only": cross_doc_only,
        "total_found": len(ranked),
        "patterns": ranked[:top_k],
    }


def _distinct_substrings_single(text: str) -> tuple[int, int]:
    n = len(text)
    if n == 0:
        return 0, 0
    codes = [ord(c) for c in text]
    sa = _build_suffix_array(codes)
    lcp = _build_lcp_kasai(codes, sa)
    total_possible = n * (n + 1) // 2
    distinct = total_possible - sum(lcp)
    return distinct, total_possible


def _tool_count_distinct_substrings(args: dict[str, Any]) -> dict[str, Any]:
    ngram_len = max(0, int(args.get("ngram_len", 0)))
    top_k = max(1, int(args.get("top_k_ngrams", 10)))
    idx = _resolve_index(args)

    per_doc: list[dict[str, Any]] = []
    for doc_id, norm_text in zip(idx["doc_ids"], idx["norm_texts"]):
        distinct, total_possible = _distinct_substrings_single(norm_text)
        rep_ratio = round(1.0 - (distinct / total_possible), 4) if total_possible else 0.0
        per_doc.append({
            "doc_id": doc_id,
            "length": len(norm_text),
            "total_substrings": total_possible,
            "distinct_substrings": distinct,
            "repetition_ratio": rep_ratio,
        })

    # Corpus-wide distinct count via the concatenated SA & LCP, excluding sentinel-bearing suffixes.
    total_valid = 0
    for pos in idx["sa"]:
        d_idx = idx["doc_of_pos"][pos]
        if d_idx < 0:
            continue
        local_pos = idx["local_of_pos"][pos]
        total_valid += idx["doc_lengths"][d_idx] - local_pos
    corpus_distinct = total_valid - sum(idx["lcp"])
    corpus_rep = round(1.0 - (corpus_distinct / total_valid), 4) if total_valid else 0.0

    result: dict[str, Any] = {
        "corpus": {
            "doc_count": len(idx["doc_ids"]),
            "total_substrings": total_valid,
            "distinct_substrings": corpus_distinct,
            "repetition_ratio": corpus_rep,
        },
        "per_doc": per_doc,
    }
    if ngram_len > 0:
        counter: Counter[str] = Counter()
        for norm_text in idx["norm_texts"]:
            for i in range(max(0, len(norm_text) - ngram_len + 1)):
                counter[norm_text[i:i + ngram_len]] += 1
        result["top_ngrams"] = [
            {"ngram": gram, "count": cnt}
            for gram, cnt in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))[:top_k]
        ]
    return result


def _merge_spans(spans: list[tuple[int, int, str]]) -> list[dict[str, Any]]:
    if not spans:
        return []
    ordered = sorted(spans, key=lambda x: (x[0], x[1]))
    merged: list[dict[str, Any]] = []
    cur_s, cur_e, cur_q = ordered[0]
    matched_set = [cur_q]
    for s, e, q in ordered[1:]:
        if s <= cur_e:
            if e > cur_e:
                cur_e = e
            if q not in matched_set:
                matched_set.append(q)
        else:
            merged.append({"start": cur_s, "end": cur_e, "matched_queries": matched_set})
            cur_s, cur_e, matched_set = s, e, [q]
    merged.append({"start": cur_s, "end": cur_e, "matched_queries": matched_set})
    return merged


def _tool_extract_snippets(args: dict[str, Any]) -> dict[str, Any]:
    queries_raw = args.get("queries")
    if not isinstance(queries_raw, list) or not queries_raw:
        raise ValueError("queries must be a non-empty list of strings")
    queries = [q for q in queries_raw if isinstance(q, str) and q]
    if not queries:
        raise ValueError("queries must contain at least one non-empty string")
    window_chars = max(0, int(args.get("window_chars", 20)))
    max_docs = max(1, int(args.get("max_docs", 10)))

    idx = _resolve_index(args)
    doc_spans: dict[int, list[tuple[int, int, str]]] = {}
    doc_query_hits: dict[int, Counter[str]] = {}

    for q in dict.fromkeys(queries):
        left, right = _search_range(idx, q)
        for sa_i in range(left, right):
            pos = idx["sa"][sa_i]
            d_idx = idx["doc_of_pos"][pos]
            if d_idx < 0:
                continue
            lp = idx["local_of_pos"][pos]
            if lp + len(q) > idx["doc_lengths"][d_idx]:
                continue
            text_len = idx["doc_lengths"][d_idx]
            s = max(0, lp - window_chars)
            e = min(text_len, lp + len(q) + window_chars)
            doc_spans.setdefault(d_idx, []).append((s, e, q))
            doc_query_hits.setdefault(d_idx, Counter())[q] += 1

    ranked_docs: list[dict[str, Any]] = []
    unique_queries = list(dict.fromkeys(queries))
    for d_idx, q_counter in doc_query_hits.items():
        text = idx["doc_texts"][d_idx]
        merged = _merge_spans(doc_spans[d_idx])
        snippets = []
        for span in merged:
            prefix = "..." if span["start"] > 0 else ""
            suffix = "..." if span["end"] < len(text) else ""
            snippets.append({
                **span,
                "text": f"{prefix}{text[span['start']:span['end']]}{suffix}",
            })
        matched_count = len(q_counter)
        total_hits = sum(q_counter.values())
        ranked_docs.append({
            "doc_id": idx["doc_ids"][d_idx],
            "matched_queries": matched_count,
            "coverage": round(matched_count / len(unique_queries), 4),
            "total_hits": total_hits,
            "hits_by_query": dict(sorted(q_counter.items())),
            "snippets": snippets,
        })

    ranked_docs.sort(key=lambda d: (-d["matched_queries"], -d["total_hits"], d["doc_id"]))
    return {
        "queries": unique_queries,
        "matched_doc_count": len(ranked_docs),
        "results": ranked_docs[:max_docs],
    }


_HANDLERS = {
    "build_index": _tool_build_index,
    "search_substring": _tool_search_substring,
    "longest_repeated": _tool_longest_repeated,
    "count_distinct_substrings": _tool_count_distinct_substrings,
    "extract_snippets": _tool_extract_snippets,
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
    parser = argparse.ArgumentParser(description="Suffix Array Substring Index CLI")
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
