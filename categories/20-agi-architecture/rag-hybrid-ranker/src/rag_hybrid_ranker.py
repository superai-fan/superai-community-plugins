"""Reciprocal Rank Fusion (RRF), weighted min-max/z-score fusion, MMR reranking, and NDCG@k lab."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import math
import re
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-rag-hybrid-ranker"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "fuse_rankings",
        "description": "Fuse multiple ranked retrieval lists using RRF, weighted min-max, or weighted z-score normalization.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "lists": {"type": "object", "description": "Mapping of {retriever_name: [{id, score, text}]}."},
                "method": {"type": "string", "enum": ["rrf", "minmax", "zscore"], "default": "rrf"},
                "weights": {"type": "object"},
                "rrf_k": {"type": "integer", "default": 60},
                "top_k": {"type": "integer", "default": 10},
            },
            "required": ["lists"],
        },
    },
    {
        "name": "mmr_rerank",
        "description": "Rerank candidate documents using Maximal Marginal Relevance (MMR) to balance score and diversity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "candidates": {"type": "array", "items": {"type": "object"}, "description": "List of {id, score, text}."},
                "top_k": {"type": "integer", "default": 5},
                "lambda_param": {"type": "number", "default": 0.7},
            },
            "required": ["candidates"],
        },
    },
    {
        "name": "measure_ranking_metrics",
        "description": "Compute NDCG@k, MRR, and recall@k against graded relevance judgments.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ranked_ids": {"type": "array", "items": {"type": "string"}},
                "relevance": {"type": "object", "description": "Mapping of {doc_id: grade_float}."},
                "k": {"type": "integer", "default": 5},
            },
            "required": ["ranked_ids", "relevance"],
        },
    },
    {
        "name": "compare_fusion_methods",
        "description": "Compare RRF, min-max, and z-score fusion methods over labeled queries by mean NDCG@k and MRR.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "queries": {"type": "array", "items": {"type": "object"}, "description": "List of {lists, relevance}."},
                "k": {"type": "integer", "default": 5},
                "rrf_k": {"type": "integer", "default": 60},
            },
            "required": ["queries"],
        },
    },
]


def _tokenize(text: str) -> list[str]:
    ascii_t = re.findall(r"[a-z0-9_]+", text.lower())
    cjk_t: list[str] = []
    for run in re.findall(r"[\u4e00-\u9fff]+", text):
        if len(run) == 1:
            cjk_t.append(run)
        else:
            for i in range(len(run) - 1):
                cjk_t.append(run[i : i + 2])
    return ascii_t + cjk_t


def _cosine(vec_a: dict[str, float], vec_b: dict[str, float]) -> float:
    if not vec_a or not vec_b:
        return 0.0
    dot = sum(val * vec_b[k] for k, val in vec_a.items() if k in vec_b)
    na = math.sqrt(sum(v * v for v in vec_a.values()))
    nb = math.sqrt(sum(v * v for v in vec_b.values()))
    return (dot / (na * nb)) if (na > 0 and nb > 0) else 0.0


def fuse_rankings(
    lists: dict[str, list[dict[str, Any]]],
    method: str = "rrf",
    weights: dict[str, float] | None = None,
    rrf_k: int = 60,
    top_k: int = 10,
) -> dict[str, Any]:
    """Fuse multiple ranked candidate lists using RRF, min-max, or z-score fusion."""
    if not isinstance(lists, dict) or not lists:
        raise ValueError("lists must be a non-empty object")
    if method not in {"rrf", "minmax", "zscore"}:
        raise ValueError(f"unsupported fusion method: '{method}'")
    if rrf_k < 1:
        raise ValueError("rrf_k must be positive")

    w_map = {str(name): max(0.0, float((weights or {}).get(name, 1.0))) for name in lists}
    fused_scores: dict[str, float] = defaultdict(float)
    sources: dict[str, dict[str, Any]] = defaultdict(dict)
    texts: dict[str, str] = {}

    for rname, items in lists.items():
        if not items:
            continue
        w = w_map[rname]
        ordered = sorted(items, key=lambda d: -float(d.get("score", 0.0)))
        scores = [float(d.get("score", 0.0)) for d in ordered]
        lo, hi = min(scores), max(scores)
        mean_s = statistics.mean(scores)
        stdev_s = statistics.pstdev(scores) if len(scores) > 1 else 0.0

        for rank, item in enumerate(ordered, start=1):
            did = str(item["id"])
            raw_s = float(item.get("score", 0.0))
            if "text" in item and did not in texts:
                texts[did] = str(item["text"])
            if method == "rrf":
                contrib = w * (1.0 / (rrf_k + rank))
            elif method == "minmax":
                norm_s = (raw_s - lo) / (hi - lo) if hi > lo else 1.0
                contrib = w * norm_s
            else:
                z = (raw_s - mean_s) / stdev_s if stdev_s > 0 else 0.0
                contrib = w * z
            fused_scores[did] += contrib
            sources[did][rname] = {"rank": rank, "raw_score": raw_s, "contribution": round(contrib, 6)}

    ranked = sorted(fused_scores.items(), key=lambda pair: (-pair[1], pair[0]))[: max(1, top_k)]
    out = []
    for rank, (did, score) in enumerate(ranked, start=1):
        row: dict[str, Any] = {"rank": rank, "id": did, "fused_score": round(score, 6), "sources": sources[did]}
        if did in texts:
            row["text"] = texts[did]
        out.append(row)

    return {"plugin_id": PLUGIN_ID, "method": method, "retriever_count": len(lists), "results": out}


def mmr_rerank(candidates: list[dict[str, Any]], top_k: int = 5, lambda_param: float = 0.7) -> dict[str, Any]:
    """Rerank candidates using MMR over TF-IDF cosine diversity."""
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("candidates must be a non-empty list")
    if not (0.0 <= lambda_param <= 1.0):
        raise ValueError("lambda_param must be in [0, 1]")

    docs_tokens = [_tokenize(str(c.get("text", c.get("id", "")))) for c in candidates]
    n_docs = len(docs_tokens)
    df: Counter[str] = Counter()
    for toks in docs_tokens:
        for t in set(toks):
            df[t] += 1
    idf = {t: math.log((n_docs + 1.0) / (f + 1.0)) + 1.0 for t, f in df.items()}
    vecs = [{t: (cnt / max(1, len(toks))) * idf[t] for t, cnt in Counter(toks).items()} for toks in docs_tokens]

    raw_scores = [float(c.get("score", c.get("fused_score", 0.0))) for c in candidates]
    lo, hi = min(raw_scores), max(raw_scores)
    if lo >= 0.0 and hi > 0.0:
        rel_norm = [s / hi for s in raw_scores]
    elif hi > lo:
        rel_norm = [(s - lo) / (hi - lo) for s in raw_scores]
    else:
        rel_norm = [1.0 for _ in raw_scores]

    remaining = set(range(n_docs))
    chosen: list[int] = []
    while len(chosen) < min(top_k, n_docs) and remaining:
        best_i = None
        best_val = -1e9
        for i in sorted(remaining):
            max_sim = max((_cosine(vecs[i], vecs[j]) for j in chosen), default=0.0)
            mmr = lambda_param * rel_norm[i] - (1.0 - lambda_param) * max_sim
            if mmr > best_val:
                best_val = mmr
                best_i = i
        if best_i is None:
            break
        chosen.append(best_i)
        remaining.discard(best_i)

    results = [
        {"rank": r, "id": str(candidates[i]["id"]), "score": raw_scores[i], "text": candidates[i].get("text", "")}
        for r, i in enumerate(chosen, start=1)
    ]
    return {"plugin_id": PLUGIN_ID, "lambda_param": lambda_param, "results": results}


def measure_ranking_metrics(ranked_ids: list[str], relevance: dict[str, float], k: int = 5) -> dict[str, Any]:
    """Compute NDCG@k, MRR, and recall@k for a single ranked document list."""
    if not isinstance(ranked_ids, list) or not isinstance(relevance, dict):
        raise ValueError("ranked_ids must be a list and relevance an object")
    if k < 1:
        raise ValueError("k must be at least 1")

    top_ids = [str(d) for d in ranked_ids[:k]]
    dcg = sum(((2.0 ** float(relevance.get(did, 0.0)) - 1.0) / math.log2(idx + 2)) for idx, did in enumerate(top_ids))
    ideal_grades = sorted((float(g) for g in relevance.values() if float(g) > 0), reverse=True)[:k]
    idcg = sum(((2.0 ** g - 1.0) / math.log2(idx + 2)) for idx, g in enumerate(ideal_grades))
    ndcg = (dcg / idcg) if idcg > 0 else 0.0

    rel_positive = {str(d) for d, g in relevance.items() if float(g) > 0}
    first_hit = next((idx + 1 for idx, did in enumerate(ranked_ids) if str(did) in rel_positive), None)
    mrr = (1.0 / first_hit) if first_hit is not None else 0.0
    hits = len(set(top_ids) & rel_positive)
    recall = (hits / len(rel_positive)) if rel_positive else 1.0

    return {
        "plugin_id": PLUGIN_ID,
        "k": k,
        f"ndcg@{k}": round(ndcg, 4),
        "mrr": round(mrr, 4),
        f"recall@{k}": round(recall, 4),
    }


def compare_fusion_methods(queries: list[dict[str, Any]], k: int = 5, rrf_k: int = 60) -> dict[str, Any]:
    """Compare RRF, minmax, and zscore fusion methods across labeled queries."""
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    rows = []
    for method in ("rrf", "minmax", "zscore"):
        ndcgs = []
        mrrs = []
        recalls = []
        for q in queries:
            fused = fuse_rankings(q["lists"], method=method, rrf_k=rrf_k, top_k=k)
            rids = [item["id"] for item in fused["results"]]
            m = measure_ranking_metrics(rids, q["relevance"], k=k)
            ndcgs.append(m[f"ndcg@{k}"])
            mrrs.append(m["mrr"])
            recalls.append(m[f"recall@{k}"])
        rows.append(
            {
                "method": method,
                f"mean_ndcg@{k}": round(statistics.mean(ndcgs), 4),
                "mean_mrr": round(statistics.mean(mrrs), 4),
                f"mean_recall@{k}": round(statistics.mean(recalls), 4),
            }
        )
    rows.sort(key=lambda r: (-r[f"mean_ndcg@{k}"], -r["mean_mrr"], r["method"]))
    return {"plugin_id": PLUGIN_ID, "recommended": rows[0]["method"], "comparison": rows}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "fuse_rankings":
        return fuse_rankings(
            lists=args["lists"],
            method=str(args.get("method", "rrf")),
            weights=args.get("weights"),
            rrf_k=int(args.get("rrf_k", 60)),
            top_k=int(args.get("top_k", 10)),
        )
    if name == "mmr_rerank":
        return mmr_rerank(
            candidates=args["candidates"],
            top_k=int(args.get("top_k", 5)),
            lambda_param=float(args.get("lambda_param", 0.7)),
        )
    if name == "measure_ranking_metrics":
        return measure_ranking_metrics(ranked_ids=args["ranked_ids"], relevance=args["relevance"], k=int(args.get("k", 5)))
    if name == "compare_fusion_methods":
        return compare_fusion_methods(queries=args["queries"], k=int(args.get("k", 5)), rrf_k=int(args.get("rrf_k", 60)))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="BM25 + Dense Score RRF Hybrid Fusion Lab CLI")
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
