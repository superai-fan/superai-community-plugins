"""Pure-stdlib offline RAG passage reranker with BM25, phrase boost, coverage, and MMR."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-rag-chunk-rerank"

_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "rerank_chunks",
        "description": "Rerank candidate RAG chunks via BM25, phrase boost, coverage, position bias, and MMR.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "chunks": {"type": "array", "items": {"type": "object"}},
                "top_k": {"type": "integer"},
                "lambda_mmr": {"type": "number"},
                "weights": {"type": "object"},
            },
            "required": ["query", "chunks"],
        },
    },
    {
        "name": "reciprocal_rank_fusion",
        "description": "Merge multiple ranked lists of chunk IDs using Reciprocal Rank Fusion (RRF).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rankings": {"type": "array", "items": {"type": "array"}},
                "k": {"type": "integer"},
                "top_k": {"type": "integer"},
            },
            "required": ["rankings"],
        },
    },
    {
        "name": "explain_pair",
        "description": "Explain scoring differences between two chunks for a given query.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "chunk_a": {"type": "object"},
                "chunk_b": {"type": "object"},
            },
            "required": ["query", "chunk_a", "chunk_b"],
        },
    },
    {
        "name": "evaluate_ranking",
        "description": "Compute Hit@K, MRR, and NDCG@K against a set of relevant chunk IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ranked_ids": {"type": "array", "items": {"type": "string"}},
                "relevant_ids": {"type": "array", "items": {"type": "string"}},
                "k": {"type": "integer"},
            },
            "required": ["ranked_ids", "relevant_ids"],
        },
    },
]

_DEFAULT_WEIGHTS: dict[str, float] = {
    "bm25": 0.45,
    "phrase": 0.20,
    "coverage": 0.20,
    "position": 0.05,
    "prior": 0.10,
}


def _tokenize(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN_RE.findall(text)]


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    union = a | b
    return (len(a & b) / len(union)) if union else 0.0


def _score_signals(query: str, chunks: list[dict[str, Any]], weights: dict[str, float] | None = None) -> list[dict[str, Any]]:
    w = dict(_DEFAULT_WEIGHTS)
    if isinstance(weights, dict):
        for key in w:
            if key in weights:
                val = float(weights[key])
                if val < 0:
                    raise ValueError(f"weight '{key}' must be >= 0")
                w[key] = val
    w_sum = sum(w.values())
    if w_sum <= 0:
        raise ValueError("at least one weight must be > 0")
    w = {k: v / w_sum for k, v in w.items()}

    q_clean = re.sub(r"\s+", " ", query.strip().lower())
    q_terms = _tokenize(query)
    q_set = set(q_terms)
    docs: list[dict[str, Any]] = []
    for idx, ch in enumerate(chunks):
        if not isinstance(ch, dict):
            raise ValueError(f"chunk[{idx}] must be an object")
        text = str(ch.get("text", ""))
        terms = _tokenize(text)
        docs.append({
            "id": str(ch.get("id", f"c-{idx}")),
            "text": text,
            "text_norm": re.sub(r"\s+", " ", text.strip().lower()),
            "orig_rank": idx,
            "terms": terms,
            "term_set": set(terms),
            "prior": float(ch.get("score", 0.0)),
            "doc_pos": int(ch.get("position", idx)),
        })

    n = len(docs)
    avg_dl = (sum(len(d["terms"]) for d in docs) / n) if n else 1.0
    df: Counter[str] = Counter()
    for d in docs:
        for term in d["term_set"]:
            df[term] += 1

    k1, b = 1.5, 0.75
    raw_bm25: list[float] = []
    for d in docs:
        tf = Counter(d["terms"])
        dl = len(d["terms"])
        sc = 0.0
        for qt in q_terms:
            freq = tf.get(qt, 0)
            if freq == 0:
                continue
            idf = math.log(1.0 + (n - df.get(qt, 0) + 0.5) / (df.get(qt, 0) + 0.5))
            sc += idf * (freq * (k1 + 1.0) / (freq + k1 * (1.0 - b + b * dl / (avg_dl or 1.0))))
        raw_bm25.append(sc)

    max_bm25 = max(raw_bm25) if raw_bm25 else 0.0
    priors = [d["prior"] for d in docs]
    min_p, max_p = (min(priors), max(priors)) if priors else (0.0, 0.0)
    max_pos = max((d["doc_pos"] for d in docs), default=0)

    scored: list[dict[str, Any]] = []
    for d, bval in zip(docs, raw_bm25):
        b_norm = (bval / max_bm25) if max_bm25 > 0 else 0.0
        phrase = 1.0 if (q_clean and q_clean in d["text_norm"]) else 0.0
        coverage = (len(q_set & d["term_set"]) / len(q_set)) if q_set else 0.0
        position = 1.0 - (d["doc_pos"] / (max_pos + 1)) if max_pos > 0 else 1.0
        prior_norm = ((d["prior"] - min_p) / (max_p - min_p)) if max_p > min_p else (1.0 if d["prior"] > 0 else 0.0)
        rel = (
            w["bm25"] * b_norm
            + w["phrase"] * phrase
            + w["coverage"] * coverage
            + w["position"] * position
            + w["prior"] * prior_norm
        )
        scored.append({
            "id": d["id"],
            "text": d["text"],
            "orig_rank": d["orig_rank"],
            "term_set": d["term_set"],
            "relevance": rel,
            "breakdown": {
                "bm25": round(b_norm, 4),
                "phrase": round(phrase, 4),
                "coverage": round(coverage, 4),
                "position": round(position, 4),
                "prior": round(prior_norm, 4),
            },
        })
    return scored


def rerank_chunks(
    query: str,
    chunks: list[dict[str, Any]],
    top_k: int | None = None,
    lambda_mmr: float = 0.75,
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Rerank candidate RAG chunks with multi-signal scoring and MMR diversity."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    if not isinstance(chunks, list) or not chunks:
        raise ValueError("chunks must be a non-empty list")
    if not (0.0 <= lambda_mmr <= 1.0):
        raise ValueError("lambda_mmr must be in [0.0, 1.0]")

    scored = _score_signals(query, chunks, weights=weights)
    limit = len(scored) if top_k is None else max(1, min(len(scored), int(top_k)))
    remaining = list(range(len(scored)))
    ranked: list[dict[str, Any]] = []
    selected_sets: list[set[str]] = []

    while remaining and len(ranked) < limit:
        best_i: int | None = None
        best_mmr = -1e9
        best_pen = 0.0
        for idx in remaining:
            item = scored[idx]
            max_sim = max((_jaccard(item["term_set"], s) for s in selected_sets), default=0.0)
            mmr = lambda_mmr * item["relevance"] - (1.0 - lambda_mmr) * max_sim
            if mmr > best_mmr + 1e-9 or (abs(mmr - best_mmr) <= 1e-9 and best_i is not None and item["orig_rank"] < scored[best_i]["orig_rank"]):
                best_mmr = mmr
                best_i = idx
                best_pen = max_sim
        assert best_i is not None
        remaining.remove(best_i)
        chosen = scored[best_i]
        selected_sets.append(chosen["term_set"])
        new_rank = len(ranked)
        ranked.append({
            "rank": new_rank + 1,
            "id": chosen["id"],
            "score": round(best_mmr, 4),
            "relevance": round(chosen["relevance"], 4),
            "redundancy_penalty": round(best_pen, 4),
            "orig_rank": chosen["orig_rank"] + 1,
            "rank_delta": chosen["orig_rank"] - new_rank,
            "breakdown": chosen["breakdown"],
        })

    return {
        "query": query,
        "input_count": len(chunks),
        "returned_count": len(ranked),
        "lambda_mmr": lambda_mmr,
        "ranked": ranked,
    }


def reciprocal_rank_fusion(
    rankings: list[list[str]],
    k: int = 60,
    top_k: int | None = None,
) -> dict[str, Any]:
    """Fuse multiple ranked ID lists using Reciprocal Rank Fusion (RRF)."""
    if not isinstance(rankings, list) or not rankings:
        raise ValueError("rankings must be a non-empty list of ID lists")
    if k < 1:
        raise ValueError("k must be >= 1")
    scores: dict[str, float] = {}
    appearances: Counter[str] = Counter()

    for rlist in rankings:
        if not isinstance(rlist, list):
            raise ValueError("each ranking must be a list of IDs")
        seen_in_list: set[str] = set()
        for rank_idx, doc_id in enumerate(rlist, start=1):
            did = str(doc_id)
            if did in seen_in_list:
                continue
            seen_in_list.add(did)
            scores[did] = scores.get(did, 0.0) + (1.0 / (k + rank_idx))
            appearances[did] += 1

    fused = [
        {"id": did, "rrf_score": round(sc, 6), "list_hits": appearances[did]}
        for did, sc in scores.items()
    ]
    fused.sort(key=lambda item: (-item["rrf_score"], -item["list_hits"], item["id"]))
    if top_k is not None:
        fused = fused[: max(1, int(top_k))]
    return {"k": k, "list_count": len(rankings), "fused": fused}


def explain_pair(query: str, chunk_a: dict[str, Any], chunk_b: dict[str, Any]) -> dict[str, Any]:
    """Compare two chunks against a query and explain relative advantages."""
    scored = _score_signals(query, [chunk_a, chunk_b])
    a, b = scored[0], scored[1]
    winner = a["id"] if a["relevance"] >= b["relevance"] else b["id"]
    deltas = {k: round(a["breakdown"][k] - b["breakdown"][k], 4) for k in a["breakdown"]}
    return {
        "query": query,
        "winner": winner,
        "margin": round(abs(a["relevance"] - b["relevance"]), 4),
        "chunk_a": {"id": a["id"], "relevance": round(a["relevance"], 4), "breakdown": a["breakdown"]},
        "chunk_b": {"id": b["id"], "relevance": round(b["relevance"], 4), "breakdown": b["breakdown"]},
        "advantage_a_minus_b": deltas,
    }


def evaluate_ranking(ranked_ids: list[str], relevant_ids: list[str], k: int = 5) -> dict[str, Any]:
    """Compute Hit@K, MRR, and NDCG@K metrics."""
    if not isinstance(ranked_ids, list) or not isinstance(relevant_ids, list):
        raise ValueError("ranked_ids and relevant_ids must be lists")
    if k < 1:
        raise ValueError("k must be >= 1")
    rel_set = {str(x) for x in relevant_ids}
    top = [str(x) for x in ranked_ids[:k]]

    hit = any(d in rel_set for d in top)
    rr = 0.0
    for idx, d in enumerate(top, start=1):
        if d in rel_set:
            rr = 1.0 / idx
            break
    dcg = sum((1.0 / math.log2(idx + 1)) for idx, d in enumerate(top, start=1) if d in rel_set)
    ideal_hits = min(k, len(rel_set))
    idcg = sum((1.0 / math.log2(idx + 1)) for idx in range(1, ideal_hits + 1))
    ndcg = (dcg / idcg) if idcg > 0 else 0.0

    return {
        "k": k,
        "hit_at_k": 1.0 if hit else 0.0,
        "mrr": round(rr, 4),
        "ndcg_at_k": round(ndcg, 4),
        "relevant_found": sum(1 for d in top if d in rel_set),
        "relevant_total": len(rel_set),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "rerank_chunks":
            result = rerank_chunks(
                query=args["query"],
                chunks=args["chunks"],
                top_k=args.get("top_k"),
                lambda_mmr=float(args.get("lambda_mmr", 0.75)),
                weights=args.get("weights"),
            )
        elif tool_name == "reciprocal_rank_fusion":
            result = reciprocal_rank_fusion(
                rankings=args["rankings"],
                k=int(args.get("k", 60)),
                top_k=args.get("top_k"),
            )
        elif tool_name == "explain_pair":
            result = explain_pair(args["query"], args["chunk_a"], args["chunk_b"])
        elif tool_name == "evaluate_ranking":
            result = evaluate_ranking(
                ranked_ids=args["ranked_ids"],
                relevant_ids=args["relevant_ids"],
                k=int(args.get("k", 5)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline RAG chunk reranker")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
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
