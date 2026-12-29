"""Offline BM25 hyperparameter (k1, b) and stopword tuner reporting MRR, NDCG@k, and Recall@k."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
import re
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-rag-bm25-tuner"

DEFAULT_STOPWORDS = frozenset({
    "the", "a", "an", "is", "are", "was", "were", "be", "to", "of", "in", "on",
    "at", "for", "and", "or", "with", "that", "this", "it", "as", "by", "from",
    "has", "have", "had", "not", "but", "will", "can", "into", "about",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "search_bm25",
        "description": "Score and rank documents for a single query with explicit BM25 k1, b, and stopword settings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "docs": {"type": "array", "items": {"type": "object"}},
                "k1": {"type": "number", "default": 1.5},
                "b": {"type": "number", "default": 0.75},
                "top_k": {"type": "integer", "default": 5},
                "use_stopwords": {"type": "boolean", "default": True},
                "custom_stopwords": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["query", "docs"],
        },
    },
    {
        "name": "grid_tune_bm25",
        "description": "Grid-search BM25 (k1, b) values over labeled queries reporting MRR, NDCG@k, and Recall@k.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "array", "items": {"type": "object"}},
                "queries": {"type": "array", "items": {"type": "object"}},
                "k1_grid": {"type": "array", "items": {"type": "number"}},
                "b_grid": {"type": "array", "items": {"type": "number"}},
                "top_k": {"type": "integer", "default": 5},
                "use_stopwords": {"type": "boolean", "default": True},
            },
            "required": ["docs", "queries"],
        },
    },
    {
        "name": "compare_stopword_modes",
        "description": "Compare BM25 MRR, NDCG@k, and Recall@k with stopword filtering disabled vs enabled.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "array", "items": {"type": "object"}},
                "queries": {"type": "array", "items": {"type": "object"}},
                "k1": {"type": "number", "default": 1.5},
                "b": {"type": "number", "default": 0.75},
                "top_k": {"type": "integer", "default": 5},
                "custom_stopwords": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["docs", "queries"],
        },
    },
    {
        "name": "inspect_corpus_stats",
        "description": "Compute document-length statistics and high-document-frequency stopword candidates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docs": {"type": "array", "items": {"type": "object"}},
                "df_ratio_threshold": {"type": "number", "default": 0.65},
            },
            "required": ["docs"],
        },
    },
]


def _tokenize(text: str, stopwords: frozenset[str]) -> list[str]:
    low = text.lower()
    latin = re.findall(r"[a-z0-9]+", low)
    cjk = re.findall(r"[\u4e00-\u9fff]", low)
    bigrams = [cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1)]
    tokens = latin + cjk + bigrams
    if stopwords:
        tokens = [t for t in tokens if t not in stopwords]
    return tokens


def _resolve_stopwords(use_stopwords: bool, custom: list[str] | None = None) -> frozenset[str]:
    if not use_stopwords:
        return frozenset()
    if custom:
        return DEFAULT_STOPWORDS | frozenset(str(w).lower() for w in custom)
    return DEFAULT_STOPWORDS


def _normalize_docs(docs: list[dict[str, Any]]) -> list[dict[str, str]]:
    if not isinstance(docs, list) or not docs:
        raise ValueError("docs must be a non-empty list")
    out: list[dict[str, str]] = []
    for idx, raw in enumerate(docs):
        if not isinstance(raw, dict):
            raise ValueError(f"doc at index {idx} must be an object")
        out.append({"id": str(raw.get("id", f"d{idx + 1}")), "text": str(raw.get("text", ""))})
    return out


def _score_bm25_docs(
    q_tokens: list[str],
    doc_ids: list[str],
    doc_tokens: list[list[str]],
    df: Counter[str],
    avgdl: float,
    k1: float,
    b: float,
) -> list[tuple[str, float]]:
    n_docs = len(doc_ids)
    results: list[tuple[str, float]] = []
    for did, toks in zip(doc_ids, doc_tokens):
        tf = Counter(toks)
        dl = len(toks)
        score = 0.0
        for qt in q_tokens:
            freq = tf.get(qt, 0)
            if freq == 0:
                continue
            idf = math.log((n_docs - df[qt] + 0.5) / (df[qt] + 0.5) + 1.0)
            denom = freq + k1 * (1.0 - b + b * (dl / max(1e-9, avgdl)))
            score += idf * ((freq * (k1 + 1.0)) / denom)
        results.append((did, score))
    results.sort(key=lambda pair: (-pair[1], pair[0]))
    return results


def _measure_ranking(ranked_ids: list[str], relevant: set[str], top_k: int) -> tuple[float, float, float]:
    cut = ranked_ids[:top_k]
    if not relevant:
        return 1.0, 1.0, 1.0
    hits = sum(1 for did in cut if did in relevant)
    recall = hits / len(relevant)
    rr = 0.0
    for idx, did in enumerate(cut, start=1):
        if did in relevant:
            rr = 1.0 / idx
            break
    dcg = sum((1.0 / math.log2(idx + 1)) for idx, did in enumerate(cut, start=1) if did in relevant)
    ideal_len = min(top_k, len(relevant))
    idcg = sum((1.0 / math.log2(idx + 1)) for idx in range(1, ideal_len + 1))
    ndcg = (dcg / idcg) if idcg > 0 else 0.0
    return rr, ndcg, recall


def _score_configuration(
    docs: list[dict[str, str]],
    queries: list[dict[str, Any]],
    k1: float,
    b: float,
    top_k: int,
    stopwords: frozenset[str],
) -> dict[str, Any]:
    doc_ids = [d["id"] for d in docs]
    doc_toks = [_tokenize(d["text"], stopwords) for d in docs]
    avgdl = sum(len(t) for t in doc_toks) / max(1, len(doc_toks))
    df: Counter[str] = Counter()
    for tlist in doc_toks:
        for tok in set(tlist):
            df[tok] += 1

    mrrs: list[float] = []
    ndcgs: list[float] = []
    recalls: list[float] = []
    for q in queries:
        q_toks = _tokenize(str(q.get("query", "")), stopwords)
        rel = set(str(r) for r in q.get("relevant_ids", []))
        ranked = _score_bm25_docs(q_toks, doc_ids, doc_toks, df, avgdl, k1, b)
        rr, ndcg, rec = _measure_ranking([pair[0] for pair in ranked], rel, top_k=top_k)
        mrrs.append(rr)
        ndcgs.append(ndcg)
        recalls.append(rec)

    return {
        "k1": round(float(k1), 3),
        "b": round(float(b), 3),
        "mrr": round(statistics.mean(mrrs), 4),
        "ndcg_at_k": round(statistics.mean(ndcgs), 4),
        "recall_at_k": round(statistics.mean(recalls), 4),
    }


def search_bm25(
    query: str,
    docs: list[dict[str, Any]],
    k1: float = 1.5,
    b: float = 0.75,
    top_k: int = 5,
    use_stopwords: bool = True,
    custom_stopwords: list[str] | None = None,
) -> dict[str, Any]:
    """Run BM25 ranking over docs for one query."""
    norm_docs = _normalize_docs(docs)
    sw = _resolve_stopwords(bool(use_stopwords), custom_stopwords)
    doc_ids = [d["id"] for d in norm_docs]
    doc_toks = [_tokenize(d["text"], sw) for d in norm_docs]
    avgdl = sum(len(t) for t in doc_toks) / max(1, len(doc_toks))
    df: Counter[str] = Counter()
    for tlist in doc_toks:
        for tok in set(tlist):
            df[tok] += 1
    ranked = _score_bm25_docs(_tokenize(str(query), sw), doc_ids, doc_toks, df, avgdl, float(k1), float(b))
    cap = max(1, int(top_k))
    return {
        "plugin_id": PLUGIN_ID,
        "k1": float(k1),
        "b": float(b),
        "use_stopwords": bool(use_stopwords),
        "hits": [{"id": did, "score": round(sc, 4)} for did, sc in ranked[:cap]],
    }


def grid_tune_bm25(
    docs: list[dict[str, Any]],
    queries: list[dict[str, Any]],
    k1_grid: list[float] | None = None,
    b_grid: list[float] | None = None,
    top_k: int = 5,
    use_stopwords: bool = True,
) -> dict[str, Any]:
    """Grid-search (k1, b) pairs maximizing NDCG@k, then MRR, then Recall@k."""
    norm_docs = _normalize_docs(docs)
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    ks = [float(x) for x in (k1_grid or [0.8, 1.2, 1.5, 2.0])]
    bs = [float(x) for x in (b_grid or [0.25, 0.5, 0.75, 0.95])]
    sw = _resolve_stopwords(bool(use_stopwords))

    results: list[dict[str, Any]] = []
    for k1 in ks:
        for b in bs:
            results.append(_score_configuration(norm_docs, queries, k1, b, max(1, int(top_k)), sw))
    best = max(results, key=lambda r: (r["ndcg_at_k"], r["mrr"], r["recall_at_k"]))
    return {
        "plugin_id": PLUGIN_ID,
        "top_k": max(1, int(top_k)),
        "grid_size": len(results),
        "best_params": best,
        "grid": results,
    }


def compare_stopword_modes(
    docs: list[dict[str, Any]],
    queries: list[dict[str, Any]],
    k1: float = 1.5,
    b: float = 0.75,
    top_k: int = 5,
    custom_stopwords: list[str] | None = None,
) -> dict[str, Any]:
    """Compare BM25 retrieval metrics with vs without stopword removal."""
    norm_docs = _normalize_docs(docs)
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    without_sw = _score_configuration(norm_docs, queries, float(k1), float(b), max(1, int(top_k)), frozenset())
    with_sw = _score_configuration(
        norm_docs, queries, float(k1), float(b), max(1, int(top_k)), _resolve_stopwords(True, custom_stopwords)
    )
    delta_ndcg = round(with_sw["ndcg_at_k"] - without_sw["ndcg_at_k"], 4)
    return {
        "plugin_id": PLUGIN_ID,
        "without_stopwords": without_sw,
        "with_stopwords": with_sw,
        "ndcg_delta": delta_ndcg,
        "recommended_mode": "with_stopwords" if delta_ndcg >= 0.0 else "without_stopwords",
    }


def inspect_corpus_stats(
    docs: list[dict[str, Any]],
    df_ratio_threshold: float = 0.65,
) -> dict[str, Any]:
    """Report document-length spread and high-DF candidate stopwords."""
    norm_docs = _normalize_docs(docs)
    tokenized = [_tokenize(d["text"], frozenset()) for d in norm_docs]
    lengths = [len(t) for t in tokenized]
    df: Counter[str] = Counter()
    for tlist in tokenized:
        for tok in set(tlist):
            df[tok] += 1
    n_docs = len(norm_docs)
    thresh = max(0.1, min(1.0, float(df_ratio_threshold)))
    candidates = sorted(
        [{"term": term, "doc_freq": cnt, "df_ratio": round(cnt / n_docs, 4)} for term, cnt in df.items() if cnt / n_docs >= thresh],
        key=lambda x: (-x["df_ratio"], x["term"]),
    )
    return {
        "plugin_id": PLUGIN_ID,
        "doc_count": n_docs,
        "avg_doc_tokens": round(statistics.mean(lengths), 2),
        "min_doc_tokens": min(lengths),
        "max_doc_tokens": max(lengths),
        "stopword_candidates": candidates[:20],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "search_bm25":
        return search_bm25(
            query=args["query"],
            docs=args["docs"],
            k1=float(args.get("k1", 1.5)),
            b=float(args.get("b", 0.75)),
            top_k=int(args.get("top_k", 5)),
            use_stopwords=bool(args.get("use_stopwords", True)),
            custom_stopwords=args.get("custom_stopwords"),
        )
    if name == "grid_tune_bm25":
        return grid_tune_bm25(
            docs=args["docs"],
            queries=args["queries"],
            k1_grid=args.get("k1_grid"),
            b_grid=args.get("b_grid"),
            top_k=int(args.get("top_k", 5)),
            use_stopwords=bool(args.get("use_stopwords", True)),
        )
    if name == "compare_stopword_modes":
        return compare_stopword_modes(
            docs=args["docs"],
            queries=args["queries"],
            k1=float(args.get("k1", 1.5)),
            b=float(args.get("b", 0.75)),
            top_k=int(args.get("top_k", 5)),
            custom_stopwords=args.get("custom_stopwords"),
        )
    if name == "inspect_corpus_stats":
        return inspect_corpus_stats(
            docs=args["docs"],
            df_ratio_threshold=float(args.get("df_ratio_threshold", 0.65)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="BM25 k1/b Parameter & Stopword Tuner CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
