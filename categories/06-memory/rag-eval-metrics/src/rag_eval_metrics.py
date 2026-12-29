"""Pure-stdlib RAG retrieval and lexical grounding evaluation metrics suite."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-rag-eval-metrics"

_STOPWORDS: frozenset[str] = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "is",
    "it", "of", "on", "or", "that", "the", "to", "was", "were", "with", "this",
})
_SEG_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+|[A-Za-z0-9_]+")
_SENT_RE = re.compile(r"(?<=[.!?。！？])\s+|\n+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_retrieval",
        "description": "Compute Precision@K, Recall@K, HitRate@K, MRR, NDCG@K, and MAP for retrieval predictions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "queries": {"type": "array", "items": {"type": "object"}},
                "k": {"type": "integer"},
            },
            "required": ["queries"],
        },
    },
    {
        "name": "score_faithfulness",
        "description": "Compute lexical grounding/faithfulness score of an answer against retrieved contexts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "answer": {"type": "string"},
                "contexts": {"type": "array", "items": {"type": "string"}},
                "support_threshold": {"type": "number"},
            },
            "required": ["answer", "contexts"],
        },
    },
    {
        "name": "compare_runs",
        "description": "Compare baseline vs candidate retrieval runs with metric deltas and win/tie/loss counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "array", "items": {"type": "object"}},
                "candidate": {"type": "array", "items": {"type": "object"}},
                "k": {"type": "integer"},
                "primary_metric": {
                    "type": "string",
                    "enum": ["ndcg_at_k", "mrr", "recall_at_k", "precision_at_k", "map"],
                },
            },
            "required": ["baseline", "candidate"],
        },
    },
    {
        "name": "multi_k_report",
        "description": "Evaluate retrieval metrics across multiple K cutoff values.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "queries": {"type": "array", "items": {"type": "object"}},
                "ks": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["queries"],
        },
    },
    {
        "name": "diagnose_failures",
        "description": "List queries that missed relevant items within K or ranked the first hit below a target rank.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "queries": {"type": "array", "items": {"type": "object"}},
                "k": {"type": "integer"},
                "min_recall": {"type": "number"},
            },
            "required": ["queries"],
        },
    },
]


def _tokenize(text: str) -> list[str]:
    """Tokenize EN words (minus stopwords) and CJK bigrams for grounding checks."""
    out: list[str] = []
    for seg in _SEG_RE.findall(str(text or "")):
        if "\u3400" <= seg[0] <= "\u9fff":
            if len(seg) == 1:
                out.append(seg)
            else:
                for i in range(len(seg) - 1):
                    out.append(seg[i : i + 2])
        else:
            w = seg.lower()
            if w not in _STOPWORDS:
                out.append(w)
    return out


def _normalize_rel_map(raw: Any, qid: str) -> dict[str, float]:
    """Convert relevant doc ID list or graded relevance mapping into {doc_id: grade}."""
    if isinstance(raw, list):
        rel = {str(item): 1.0 for item in raw if str(item)}
    elif isinstance(raw, dict):
        rel = {str(doc): float(grade) for doc, grade in raw.items() if float(grade) > 0.0}
    else:
        raise ValueError(f"Query {qid} 'relevant' must be a list or graded object")
    if not rel:
        raise ValueError(f"Query {qid} requires non-empty relevant document IDs")
    return rel


def _normalize_queries(queries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate and normalize query prediction entries."""
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(queries):
        if not isinstance(raw, dict):
            raise ValueError(f"Query entry {idx} must be an object")
        qid = str(raw.get("query_id", raw.get("id", f"q-{idx + 1}"))).strip()
        if qid in seen:
            raise ValueError(f"Duplicate query_id: {qid}")
        seen.add(qid)
        ret_raw = raw.get("retrieved", raw.get("ranked_ids", []))
        if not isinstance(ret_raw, list):
            raise ValueError(f"Query {qid} 'retrieved' must be a list")
        retrieved: list[str] = []
        used: set[str] = set()
        for doc in ret_raw:
            did = str(doc)
            if did not in used:
                used.add(did)
                retrieved.append(did)
        rel_map = _normalize_rel_map(raw.get("relevant", raw.get("relevant_ids")), qid)
        out.append({"query_id": qid, "retrieved": retrieved, "relevant": rel_map})
    return out


def _score_single_query(entry: dict[str, Any], k: int) -> dict[str, Any]:
    """Compute ranking metrics for one normalized query entry."""
    retrieved = entry["retrieved"]
    rel_map = entry["relevant"]
    top_k = retrieved[:k]
    hits_in_k = [d for d in top_k if d in rel_map]
    precision = len(hits_in_k) / k
    recall = len(hits_in_k) / len(rel_map)
    hit_rate = 1.0 if hits_in_k else 0.0

    first_rank: int | None = None
    rr = 0.0
    ap_sum = 0.0
    seen_hits = 0
    for rank, did in enumerate(retrieved, start=1):
        if did in rel_map:
            seen_hits += 1
            if first_rank is None:
                first_rank = rank
                rr = 1.0 / rank
            ap_sum += seen_hits / rank
    ap = ap_sum / len(rel_map)

    dcg = 0.0
    for rank, did in enumerate(top_k, start=1):
        gain = rel_map.get(did, 0.0)
        if gain > 0.0:
            dcg += ((2.0 ** gain) - 1.0) / math.log2(rank + 1)
    ideal_grades = sorted(rel_map.values(), reverse=True)[:k]
    idcg = sum(((2.0 ** g) - 1.0) / math.log2(r + 1) for r, g in enumerate(ideal_grades, start=1))
    ndcg = (dcg / idcg) if idcg > 0.0 else 0.0

    return {
        "query_id": entry["query_id"],
        "first_hit_rank": first_rank,
        "hits_at_k": len(hits_in_k),
        "relevant_count": len(rel_map),
        "precision_at_k": round(precision, 5),
        "recall_at_k": round(recall, 5),
        "hit_rate_at_k": hit_rate,
        "reciprocal_rank": round(rr, 5),
        "average_precision": round(ap, 5),
        "ndcg_at_k": round(ndcg, 5),
    }


def score_retrieval(queries: list[dict[str, Any]], k: int = 5) -> dict[str, Any]:
    """Compute aggregated and per-query RAG retrieval metrics at cutoff K."""
    if k <= 0:
        raise ValueError("k must be a positive integer")
    normed = _normalize_queries(queries)
    rows = [_score_single_query(q, k) for q in normed]
    n = len(rows)
    return {
        "k": k,
        "num_queries": n,
        "precision_at_k": round(sum(r["precision_at_k"] for r in rows) / n, 5),
        "recall_at_k": round(sum(r["recall_at_k"] for r in rows) / n, 5),
        "hit_rate_at_k": round(sum(r["hit_rate_at_k"] for r in rows) / n, 5),
        "mrr": round(sum(r["reciprocal_rank"] for r in rows) / n, 5),
        "map": round(sum(r["average_precision"] for r in rows) / n, 5),
        "ndcg_at_k": round(sum(r["ndcg_at_k"] for r in rows) / n, 5),
        "per_query": rows,
    }


def score_faithfulness(
    answer: str,
    contexts: list[str],
    support_threshold: float = 0.55,
) -> dict[str, Any]:
    """Evaluate lexical grounding of answer sentences against retrieved context passages."""
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError("answer must be a non-empty string")
    if not isinstance(contexts, list) or not contexts:
        raise ValueError("contexts must be a non-empty list of strings")
    if not (0.1 <= support_threshold <= 1.0):
        raise ValueError("support_threshold must be within [0.1, 1.0]")

    ctx_tokens: Counter[str] = Counter()
    for ctx in contexts:
        ctx_tokens.update(_tokenize(str(ctx)))
    ctx_set = set(ctx_tokens.keys())

    ans_tokens = _tokenize(answer)
    if not ans_tokens:
        return {
            "faithfulness_score": 0.0,
            "token_precision": 0.0,
            "unique_overlap_f1": 0.0,
            "supported_claims": 0,
            "total_claims": 0,
            "unsupported_claims": [],
            "claims": [],
        }
    ans_set = set(ans_tokens)
    grounded_count = sum(1 for tok in ans_tokens if tok in ctx_set)
    token_precision = grounded_count / len(ans_tokens)
    inter = len(ans_set.intersection(ctx_set))
    p_u = (inter / len(ans_set)) if ans_set else 0.0
    r_u = (inter / len(ctx_set)) if ctx_set else 0.0
    f1_u = ((2.0 * p_u * r_u) / (p_u + r_u)) if (p_u + r_u) > 0.0 else 0.0

    raw_claims = [s.strip() for s in _SENT_RE.split(answer) if s.strip()]
    claims: list[dict[str, Any]] = []
    unsupported: list[str] = []
    for claim in raw_claims:
        ctoks = _tokenize(claim)
        if not ctoks:
            continue
        supported_toks = [t for t in ctoks if t in ctx_set]
        ratio = len(supported_toks) / len(ctoks)
        is_supported = ratio >= support_threshold
        missing = sorted({t for t in ctoks if t not in ctx_set})
        if not is_supported:
            unsupported.append(claim)
        claims.append({
            "claim": claim,
            "support_ratio": round(ratio, 4),
            "supported": is_supported,
            "missing_tokens": missing[:10],
        })

    claim_ratio = (sum(1 for c in claims if c["supported"]) / len(claims)) if claims else 0.0
    faithfulness = 0.60 * token_precision + 0.40 * claim_ratio
    return {
        "support_threshold": support_threshold,
        "faithfulness_score": round(faithfulness, 4),
        "token_precision": round(token_precision, 4),
        "unique_overlap_f1": round(f1_u, 4),
        "supported_claims": sum(1 for c in claims if c["supported"]),
        "total_claims": len(claims),
        "unsupported_claims": unsupported,
        "claims": claims,
    }


def compare_runs(
    baseline: list[dict[str, Any]],
    candidate: list[dict[str, Any]],
    k: int = 5,
    primary_metric: str = "ndcg_at_k",
) -> dict[str, Any]:
    """Compare baseline and candidate retrieval runs with deltas and win/tie/loss summary."""
    metric_map = {
        "ndcg_at_k": "ndcg_at_k",
        "mrr": "reciprocal_rank",
        "recall_at_k": "recall_at_k",
        "precision_at_k": "precision_at_k",
        "map": "average_precision",
    }
    if primary_metric not in metric_map:
        raise ValueError(f"primary_metric must be one of {sorted(metric_map)}")
    b_res = score_retrieval(baseline, k=k)
    c_res = score_retrieval(candidate, k=k)
    b_by_id = {r["query_id"]: r for r in b_res["per_query"]}
    c_by_id = {r["query_id"]: r for r in c_res["per_query"]}
    common = sorted(set(b_by_id).intersection(c_by_id))
    if not common:
        raise ValueError("baseline and candidate runs share no common query_id values")

    key = metric_map[primary_metric]
    wins = ties = losses = 0
    deltas_q: list[dict[str, Any]] = []
    for qid in common:
        bv = b_by_id[qid][key]
        cv = c_by_id[qid][key]
        diff = round(cv - bv, 5)
        if diff > 1e-9:
            wins += 1
        elif diff < -1e-9:
            losses += 1
        else:
            ties += 1
        deltas_q.append({"query_id": qid, "baseline": bv, "candidate": cv, "delta": diff})

    deltas_q.sort(key=lambda d: (d["delta"], d["query_id"]))
    agg_keys = ("precision_at_k", "recall_at_k", "hit_rate_at_k", "mrr", "map", "ndcg_at_k")
    metric_deltas = {mk: round(c_res[mk] - b_res[mk], 5) for mk in agg_keys}
    return {
        "k": k,
        "primary_metric": primary_metric,
        "common_queries": len(common),
        "baseline_summary": {mk: b_res[mk] for mk in agg_keys},
        "candidate_summary": {mk: c_res[mk] for mk in agg_keys},
        "metric_deltas": metric_deltas,
        "wins": wins,
        "ties": ties,
        "losses": losses,
        "win_rate": round(wins / len(common), 4),
        "regressions": [d for d in deltas_q if d["delta"] < 0][:10],
        "improvements": [d for d in reversed(deltas_q) if d["delta"] > 0][:10],
    }


def multi_k_report(
    queries: list[dict[str, Any]],
    ks: list[int] | None = None,
) -> dict[str, Any]:
    """Evaluate retrieval metrics across multiple K cutoffs."""
    cutoffs = sorted({int(x) for x in (ks or [1, 3, 5, 10]) if int(x) > 0})
    if not cutoffs:
        raise ValueError("ks must contain at least one positive integer")
    curve = []
    for k in cutoffs:
        res = score_retrieval(queries, k=k)
        curve.append({
            "k": k,
            "precision_at_k": res["precision_at_k"],
            "recall_at_k": res["recall_at_k"],
            "hit_rate_at_k": res["hit_rate_at_k"],
            "ndcg_at_k": res["ndcg_at_k"],
            "mrr": res["mrr"],
            "map": res["map"],
        })
    return {"num_queries": len(queries), "cutoffs": cutoffs, "curve": curve}


def diagnose_failures(
    queries: list[dict[str, Any]],
    k: int = 5,
    min_recall: float = 1.0,
) -> dict[str, Any]:
    """Identify queries falling below recall threshold or missing within K."""
    res = score_retrieval(queries, k=k)
    failures = [
        r for r in res["per_query"]
        if r["recall_at_k"] < min_recall or r["first_hit_rank"] is None or r["first_hit_rank"] > k
    ]
    failures.sort(key=lambda r: (r["recall_at_k"], r["reciprocal_rank"], r["query_id"]))
    return {
        "k": k,
        "min_recall": min_recall,
        "total_queries": res["num_queries"],
        "failure_count": len(failures),
        "failure_rate": round(len(failures) / res["num_queries"], 4),
        "failures": failures,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "score_retrieval":
            result = score_retrieval(args["queries"], k=int(args.get("k", 5)))
        elif tool_name == "score_faithfulness":
            result = score_faithfulness(
                args["answer"],
                args["contexts"],
                support_threshold=float(args.get("support_threshold", 0.55)),
            )
        elif tool_name == "compare_runs":
            result = compare_runs(
                args["baseline"],
                args["candidate"],
                k=int(args.get("k", 5)),
                primary_metric=str(args.get("primary_metric", "ndcg_at_k")),
            )
        elif tool_name == "multi_k_report":
            result = multi_k_report(args["queries"], ks=args.get("ks"))
        elif tool_name == "diagnose_failures":
            result = diagnose_failures(
                args["queries"],
                k=int(args.get("k", 5)),
                min_recall=float(args.get("min_recall", 1.0)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="RAG retrieval and grounding metrics suite")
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
