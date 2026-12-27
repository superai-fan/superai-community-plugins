"""Pure-Python Robertson-Zaragoza BM25F multi-field weighted search index."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-bm25f-field-index"

_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]+")
_DEFAULT_WEIGHTS = {"title": 3.0, "tags": 2.2, "body": 1.0}
_DEFAULT_B = {"title": 0.4, "tags": 0.25, "body": 0.75}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_index",
        "description": "Build multi-field BM25F document statistics, avg field lengths, and IDF dictionary.",
        "parameters": {
            "type": "object",
            "properties": {
                "documents": {"type": "array"},
                "fields": {"type": "array", "default": ["title", "tags", "body"]},
            },
            "required": ["documents"],
        },
    },
    {
        "name": "search_bm25f",
        "description": "Search and rank multi-field documents using BM25F pseudo-TF saturation.",
        "parameters": {
            "type": "object",
            "properties": {
                "documents": {"type": "array"},
                "query": {"type": "string"},
                "fields": {"type": "array", "default": ["title", "tags", "body"]},
                "field_weights": {"type": "object"},
                "field_b": {"type": "object"},
                "k1": {"type": "number", "default": 1.2},
                "top_k": {"type": "integer", "default": 10},
            },
            "required": ["documents", "query"],
        },
    },
    {
        "name": "explain_score",
        "description": "Return a detailed term-by-term and field-by-field BM25F score breakdown for one document.",
        "parameters": {
            "type": "object",
            "properties": {
                "documents": {"type": "array"},
                "doc_id": {"type": "string"},
                "query": {"type": "string"},
                "fields": {"type": "array", "default": ["title", "tags", "body"]},
                "field_weights": {"type": "object"},
                "field_b": {"type": "object"},
                "k1": {"type": "number", "default": 1.2},
            },
            "required": ["documents", "doc_id", "query"],
        },
    },
    {
        "name": "tune_field_weights",
        "description": "Evaluate candidate field-weight presets on labeled queries via MRR and NDCG@K.",
        "parameters": {
            "type": "object",
            "properties": {
                "documents": {"type": "array"},
                "labeled_queries": {"type": "array"},
                "presets": {"type": "array"},
                "k": {"type": "integer", "default": 5},
            },
            "required": ["documents", "labeled_queries"],
        },
    },
    {
        "name": "compare_vs_flat_bm25",
        "description": "Compare BM25F multi-field ranking against flat concatenated BM25.",
        "parameters": {
            "type": "object",
            "properties": {
                "documents": {"type": "array"},
                "query": {"type": "string"},
                "field_weights": {"type": "object"},
                "top_k": {"type": "integer", "default": 10},
            },
            "required": ["documents", "query"],
        },
    },
]


def _tokenize(text: str) -> list[str]:
    lowered = text.casefold()
    tokens: list[str] = []
    for chunk in _TOKEN_RE.findall(lowered):
        if ord(chunk[0]) >= 0x4E00:
            if len(chunk) == 1:
                tokens.append(chunk)
            else:
                for i in range(len(chunk) - 1):
                    tokens.append(chunk[i:i + 2])
        else:
            tokens.append(chunk)
    return tokens


def _field_text(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, list):
        return " ".join(str(x) for x in val)
    return str(val)


def _build_corpus_stats(documents: Any, fields: list[str]) -> dict[str, Any]:
    if not isinstance(documents, list) or not documents:
        raise ValueError("documents must be a non-empty list")
    if not fields:
        raise ValueError("fields must be a non-empty list")

    doc_entries: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    df: Counter[str] = Counter()
    field_len_sum: Counter[str] = Counter()
    flat_len_sum = 0

    for idx, raw in enumerate(documents):
        if not isinstance(raw, dict):
            raise ValueError(f"documents[{idx}] must be an object")
        did = str(raw.get("id", f"doc_{idx}")).strip()
        if not did or did in seen_ids:
            raise ValueError(f"invalid or duplicate document id at index {idx}")
        seen_ids.add(did)

        field_tfs: dict[str, Counter[str]] = {}
        field_lens: dict[str, int] = {}
        doc_terms: set[str] = set()
        flat_tf: Counter[str] = Counter()
        for f in fields:
            toks = _tokenize(_field_text(raw.get(f)))
            cnt = Counter(toks)
            field_tfs[f] = cnt
            field_lens[f] = len(toks)
            field_len_sum[f] += len(toks)
            doc_terms.update(cnt.keys())
            flat_tf.update(cnt)
        flat_len = sum(field_lens.values())
        flat_len_sum += flat_len
        for term in doc_terms:
            df[term] += 1
        doc_entries.append({
            "id": did,
            "field_tfs": field_tfs,
            "field_lens": field_lens,
            "flat_tf": flat_tf,
            "flat_len": flat_len,
            "title_preview": _field_text(raw.get("title", ""))[:60],
        })

    n = len(doc_entries)
    avgdl = {f: (field_len_sum[f] / float(n)) for f in fields}
    idf = {
        term: math.log(((n - freq + 0.5) / (freq + 0.5)) + 1.0)
        for term, freq in df.items()
    }
    return {
        "n": n,
        "fields": fields,
        "docs": doc_entries,
        "avgdl": avgdl,
        "flat_avgdl": flat_len_sum / float(n),
        "df": dict(df),
        "idf": idf,
    }


def _score_doc_bm25f(
    doc: dict[str, Any],
    q_terms: list[str],
    index: dict[str, Any],
    weights: dict[str, float],
    b_map: dict[str, float],
    k1: float,
) -> tuple[float, list[dict[str, Any]]]:
    total = 0.0
    breakdown: list[dict[str, Any]] = []
    for term in q_terms:
        idf = index["idf"].get(term, 0.0)
        if idf <= 0.0:
            continue
        pseudo_tf = 0.0
        field_parts: dict[str, dict[str, float]] = {}
        for f in index["fields"]:
            raw_tf = doc["field_tfs"][f].get(term, 0)
            if raw_tf == 0:
                continue
            wf = float(weights.get(f, 1.0))
            bf = max(0.0, min(1.0, float(b_map.get(f, 0.5))))
            avg_f = max(1e-6, index["avgdl"][f])
            denom = (1.0 - bf) + bf * (doc["field_lens"][f] / avg_f)
            contrib = wf * (raw_tf / max(1e-6, denom))
            pseudo_tf += contrib
            field_parts[f] = {"raw_tf": raw_tf, "norm_denom": round(denom, 4), "weighted_tf": round(contrib, 4)}
        if pseudo_tf > 0.0:
            sat = pseudo_tf / (k1 + pseudo_tf)
            term_score = idf * sat
            total += term_score
            breakdown.append({
                "term": term,
                "idf": round(idf, 4),
                "pseudo_tf": round(pseudo_tf, 4),
                "saturation": round(sat, 4),
                "score": round(term_score, 4),
                "fields": field_parts,
            })
    return round(total, 6), breakdown


def _rank_bm25f(
    index: dict[str, Any],
    query: str,
    weights: dict[str, float],
    b_map: dict[str, float],
    k1: float,
) -> list[dict[str, Any]]:
    q_terms = list(dict.fromkeys(_tokenize(query)))
    hits = []
    for doc in index["docs"]:
        score, breakdown = _score_doc_bm25f(doc, q_terms, index, weights, b_map, k1)
        if score > 0.0:
            hits.append({
                "doc_id": doc["id"],
                "score": score,
                "matched_terms": [b["term"] for b in breakdown],
                "title_preview": doc["title_preview"],
            })
    hits.sort(key=lambda h: (-h["score"], h["doc_id"]))
    return hits


def _rank_flat_bm25(index: dict[str, Any], query: str, k1: float = 1.2, b: float = 0.75) -> list[dict[str, Any]]:
    q_terms = list(dict.fromkeys(_tokenize(query)))
    avgdl = max(1e-6, index["flat_avgdl"])
    hits = []
    for doc in index["docs"]:
        score = 0.0
        for term in q_terms:
            tf = doc["flat_tf"].get(term, 0)
            if tf == 0:
                continue
            idf = index["idf"].get(term, 0.0)
            denom = tf + k1 * (1.0 - b + b * (doc["flat_len"] / avgdl))
            score += idf * ((tf * (k1 + 1.0)) / max(1e-6, denom))
        if score > 0.0:
            hits.append({"doc_id": doc["id"], "score": round(score, 6)})
    hits.sort(key=lambda h: (-h["score"], h["doc_id"]))
    return hits


def _tool_build_index(args: dict[str, Any]) -> dict[str, Any]:
    fields = [str(f) for f in args.get("fields", ["title", "tags", "body"])]
    idx = _build_corpus_stats(args.get("documents"), fields)
    return {
        "doc_count": idx["n"],
        "fields": fields,
        "vocab_size": len(idx["df"]),
        "avg_field_lengths": {k: round(v, 3) for k, v in idx["avgdl"].items()},
        "top_df_terms": sorted(idx["df"].items(), key=lambda kv: (-kv[1], kv[0]))[:10],
    }


def _tool_search_bm25f(args: dict[str, Any]) -> dict[str, Any]:
    query = str(args.get("query", "")).strip()
    if not query:
        raise ValueError("query must be non-empty")
    fields = [str(f) for f in args.get("fields", ["title", "tags", "body"])]
    weights = {**_DEFAULT_WEIGHTS, **(args.get("field_weights") or {})}
    b_map = {**_DEFAULT_B, **(args.get("field_b") or {})}
    k1 = max(0.01, float(args.get("k1", 1.2)))
    top_k = max(1, int(args.get("top_k", 10)))

    idx = _build_corpus_stats(args.get("documents"), fields)
    hits = _rank_bm25f(idx, query, weights, b_map, k1)
    return {
        "query": query,
        "k1": k1,
        "field_weights": {f: weights.get(f, 1.0) for f in fields},
        "total_hits": len(hits),
        "hits": hits[:top_k],
    }


def _tool_explain_score(args: dict[str, Any]) -> dict[str, Any]:
    doc_id = str(args.get("doc_id", "")).strip()
    query = str(args.get("query", "")).strip()
    if not doc_id or not query:
        raise ValueError("doc_id and query are required")
    fields = [str(f) for f in args.get("fields", ["title", "tags", "body"])]
    weights = {**_DEFAULT_WEIGHTS, **(args.get("field_weights") or {})}
    b_map = {**_DEFAULT_B, **(args.get("field_b") or {})}
    k1 = max(0.01, float(args.get("k1", 1.2)))

    idx = _build_corpus_stats(args.get("documents"), fields)
    target = next((d for d in idx["docs"] if d["id"] == doc_id), None)
    if target is None:
        raise ValueError(f"document not found: {doc_id}")
    q_terms = list(dict.fromkeys(_tokenize(query)))
    score, breakdown = _score_doc_bm25f(target, q_terms, idx, weights, b_map, k1)
    return {"doc_id": doc_id, "query": query, "total_score": score, "terms": breakdown}


def _tool_tune_field_weights(args: dict[str, Any]) -> dict[str, Any]:
    labeled = args.get("labeled_queries")
    if not isinstance(labeled, list) or not labeled:
        raise ValueError("labeled_queries must be a non-empty list")
    k = max(1, int(args.get("k", 5)))
    presets = args.get("presets") or [
        {"name": "uniform", "weights": {"title": 1.0, "tags": 1.0, "body": 1.0}},
        {"name": "title_heavy", "weights": {"title": 4.0, "tags": 2.0, "body": 1.0}},
        {"name": "balanced_boost", "weights": {"title": 3.0, "tags": 2.2, "body": 1.0}},
        {"name": "tags_heavy", "weights": {"title": 2.0, "tags": 4.0, "body": 1.0}},
    ]
    idx = _build_corpus_stats(args.get("documents"), ["title", "tags", "body"])
    rows = []
    for preset in presets:
        w = preset["weights"]
        rr_sum = 0.0
        ndcg_sum = 0.0
        for lq in labeled:
            rel = set(str(x) for x in lq["relevant_ids"])
            ranked = [h["doc_id"] for h in _rank_bm25f(idx, str(lq["query"]), w, _DEFAULT_B, 1.2)[:k]]
            rr = 0.0
            dcg = 0.0
            for rank_i, did in enumerate(ranked, 1):
                if did in rel:
                    if rr == 0.0:
                        rr = 1.0 / rank_i
                    dcg += 1.0 / math.log2(rank_i + 1)
            idcg = sum(1.0 / math.log2(i + 1) for i in range(1, min(len(rel), k) + 1))
            rr_sum += rr
            ndcg_sum += (dcg / idcg) if idcg > 0 else 0.0
        mrr = round(rr_sum / float(len(labeled)), 4)
        ndcg = round(ndcg_sum / float(len(labeled)), 4)
        rows.append({"preset": preset["name"], "weights": w, "mrr": mrr, "ndcg_at_k": ndcg})
    rows.sort(key=lambda r: (-r["ndcg_at_k"], -r["mrr"], r["preset"]))
    return {"k": k, "best": rows[0], "results": rows}


def _tool_compare_vs_flat_bm25(args: dict[str, Any]) -> dict[str, Any]:
    query = str(args.get("query", "")).strip()
    if not query:
        raise ValueError("query must be non-empty")
    fields = ["title", "tags", "body"]
    weights = {**_DEFAULT_WEIGHTS, **(args.get("field_weights") or {})}
    top_k = max(1, int(args.get("top_k", 10)))
    idx = _build_corpus_stats(args.get("documents"), fields)
    bm25f_hits = _rank_bm25f(idx, query, weights, _DEFAULT_B, 1.2)[:top_k]
    flat_hits = _rank_flat_bm25(idx, query)[:top_k]
    bm25f_order = [h["doc_id"] for h in bm25f_hits]
    flat_order = [h["doc_id"] for h in flat_hits]
    return {
        "query": query,
        "bm25f_order": bm25f_order,
        "flat_bm25_order": flat_order,
        "top1_changed": (bm25f_order[:1] != flat_order[:1]),
        "bm25f_hits": bm25f_hits,
        "flat_bm25_hits": flat_hits,
    }


_HANDLERS = {
    "build_index": _tool_build_index,
    "search_bm25f": _tool_search_bm25f,
    "explain_score": _tool_explain_score,
    "tune_field_weights": _tool_tune_field_weights,
    "compare_vs_flat_bm25": _tool_compare_vs_flat_bm25,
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
    parser = argparse.ArgumentParser(description="BM25F Multi-Field Search Index CLI")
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
