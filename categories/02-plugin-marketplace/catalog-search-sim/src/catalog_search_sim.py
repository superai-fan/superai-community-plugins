"""Pure-stdlib marketplace bilingual search relevance evaluator (Hit@K, MRR, NDCG)."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-catalog-search-sim"

_LATIN_RE = re.compile(r"[a-z0-9][a-z0-9_-]*")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")

_DEFAULT_WEIGHTS: dict[str, float] = {
    "slug": 5.0,
    "tag": 3.0,
    "name": 2.0,
    "summary": 1.0,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "run_search_benchmark",
        "description": "Execute queries over a plugin catalog and return top-K ranked hits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "queries": {"type": "array", "items": {"type": "string"}},
                "top_k": {"type": "integer"},
                "weights": {"type": "object"},
            },
            "required": ["catalog", "queries"],
        },
    },
    {
        "name": "compute_ir_metrics",
        "description": "Compute Hit@1, Hit@K, MRR, NDCG@K, and zero-result rate on labeled queries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "labeled_queries": {"type": "array", "items": {"type": "object"}},
                "top_k": {"type": "integer"},
                "weights": {"type": "object"},
            },
            "required": ["catalog", "labeled_queries"],
        },
    },
    {
        "name": "find_zero_result_queries",
        "description": "Identify zero-result or low-score queries and extract missing terms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "queries": {"type": "array", "items": {"type": "string"}},
                "min_score": {"type": "number"},
                "weights": {"type": "object"},
            },
            "required": ["catalog", "queries"],
        },
    },
    {
        "name": "suggest_tag_boosts",
        "description": "Suggest EN/ZH intent_tags additions for missed or low-ranked expected plugins.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "array", "items": {"type": "object"}},
                "labeled_queries": {"type": "array", "items": {"type": "object"}},
                "top_k": {"type": "integer"},
            },
            "required": ["catalog", "labeled_queries"],
        },
    },
    {
        "name": "compare_search_configs",
        "description": "A/B compare baseline vs candidate catalog or scoring weights.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_catalog": {"type": "array", "items": {"type": "object"}},
                "candidate_catalog": {"type": "array", "items": {"type": "object"}},
                "labeled_queries": {"type": "array", "items": {"type": "object"}},
                "baseline_weights": {"type": "object"},
                "candidate_weights": {"type": "object"},
                "top_k": {"type": "integer"},
            },
            "required": ["baseline_catalog", "candidate_catalog", "labeled_queries"],
        },
    },
]


def _tokenize(text: str) -> set[str]:
    low = text.lower()
    out: set[str] = set()
    for tok in _LATIN_RE.findall(low):
        if len(tok) >= 2:
            out.add(tok)
            for part in re.split(r"[-_]", tok):
                if len(part) >= 2:
                    out.add(part)
    for chunk in _CJK_RE.findall(low):
        if len(chunk) == 1:
            out.add(chunk)
        else:
            for i in range(len(chunk) - 1):
                out.add(chunk[i : i + 2])
    return out


def _pid(entry: dict[str, Any]) -> str:
    return str(entry.get("id") or entry.get("slug") or "unknown")


def _score_doc(query: str, entry: dict[str, Any], weights: dict[str, float]) -> float:
    q_low = query.strip().lower()
    if not q_low:
        return 0.0
    q_toks = _tokenize(q_low)
    slug = str(entry.get("slug", "")).lower()
    tags = [str(t).strip().lower() for t in (entry.get("intent_tags") or []) if str(t).strip()]
    name_txt = f"{entry.get('name_en', '')} {entry.get('name_zh', '')}"
    sum_txt = f"{entry.get('summary_en', '')} {entry.get('summary_zh', '')}"

    score = 0.0
    if slug and (q_low == slug or q_low == _pid(entry).lower()):
        score += weights["slug"] * 2.0
    elif slug and q_toks:
        score += len(q_toks & _tokenize(slug)) * weights["slug"]

    for tag in tags:
        if q_low == tag:
            score += weights["tag"] * 2.0
        elif tag in q_low or q_low in tag:
            score += weights["tag"]
        else:
            overlap = len(q_toks & _tokenize(tag))
            if overlap:
                score += overlap * (weights["tag"] * 0.6)

    if q_toks:
        score += len(q_toks & _tokenize(name_txt)) * weights["name"]
        score += len(q_toks & _tokenize(sum_txt)) * weights["summary"]
    return round(score, 4)


def _merge_weights(custom: dict[str, Any] | None) -> dict[str, float]:
    w = dict(_DEFAULT_WEIGHTS)
    if custom:
        for k in _DEFAULT_WEIGHTS:
            if k in custom:
                w[k] = max(0.0, float(custom[k]))
    return w


def run_search_benchmark(
    catalog: list[dict[str, Any]],
    queries: list[str],
    top_k: int = 5,
    weights: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute queries over catalog and return top-K hits."""
    if not isinstance(catalog, list) or not isinstance(queries, list):
        raise ValueError("catalog and queries must be lists")
    w = _merge_weights(weights)
    k = max(1, int(top_k))
    results: list[dict[str, Any]] = []

    for q in queries:
        q_str = str(q)
        scored = [
            {"id": _pid(e), "score": _score_doc(q_str, e, w)}
            for e in catalog
        ]
        hits = [item for item in scored if item["score"] > 0.0]
        hits.sort(key=lambda item: (-item["score"], item["id"]))
        results.append({"query": q_str, "hit_count": len(hits), "top_hits": hits[:k]})

    return {"top_k": k, "query_count": len(queries), "results": results}


def compute_ir_metrics(
    catalog: list[dict[str, Any]],
    labeled_queries: list[dict[str, Any]],
    top_k: int = 5,
    weights: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute Hit@1, Hit@K, MRR, NDCG@K, and zero-result rate."""
    if not isinstance(catalog, list) or not isinstance(labeled_queries, list) or not labeled_queries:
        raise ValueError("catalog must be a list and labeled_queries must be a non-empty list")
    k = max(1, int(top_k))
    queries = [str(item["query"]) for item in labeled_queries]
    bench = run_search_benchmark(catalog, queries, top_k=max(k, len(catalog)), weights=weights)

    hit1 = 0
    hitk = 0
    zero_res = 0
    rr_sum = 0.0
    ndcg_sum = 0.0
    details: list[dict[str, Any]] = []

    for item, run in zip(labeled_queries, bench["results"]):
        expected = {str(x) for x in (item.get("expected_ids") or [])}
        ranked = [h["id"] for h in run["top_hits"]]
        if not ranked:
            zero_res += 1
        top_k_ids = ranked[:k]
        if ranked and ranked[0] in expected:
            hit1 += 1
        if any(pid in expected for pid in top_k_ids):
            hitk += 1

        rr = 0.0
        for idx, pid in enumerate(ranked, start=1):
            if pid in expected:
                rr = 1.0 / idx
                break
        rr_sum += rr

        dcg = 0.0
        for idx, pid in enumerate(top_k_ids, start=1):
            if pid in expected:
                dcg += 1.0 / math.log2(idx + 1)
        ideal_n = min(k, len(expected))
        idcg = sum(1.0 / math.log2(i + 1) for i in range(1, ideal_n + 1)) if ideal_n > 0 else 0.0
        ndcg = (dcg / idcg) if idcg > 0 else 0.0
        ndcg_sum += ndcg

        details.append({
            "query": run["query"],
            "expected": sorted(expected),
            "top_hits": top_k_ids,
            "rr": round(rr, 4),
            "ndcg": round(ndcg, 4),
        })

    n = len(labeled_queries)
    return {
        "query_count": n,
        "top_k": k,
        "hit_at_1": round(hit1 / n, 4),
        "hit_at_k": round(hitk / n, 4),
        "mrr": round(rr_sum / n, 4),
        "ndcg_at_k": round(ndcg_sum / n, 4),
        "zero_result_rate": round(zero_res / n, 4),
        "details": details,
    }


def find_zero_result_queries(
    catalog: list[dict[str, Any]],
    queries: list[str],
    min_score: float = 0.5,
    weights: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Identify queries with no or weak hits and report unmatched terms."""
    bench = run_search_benchmark(catalog, queries, top_k=1, weights=weights)
    missed: list[dict[str, Any]] = []
    missing_terms: dict[str, int] = {}

    for run in bench["results"]:
        top_score = run["top_hits"][0]["score"] if run["top_hits"] else 0.0
        if top_score < float(min_score):
            missed.append({"query": run["query"], "top_score": top_score})
            for tok in _tokenize(run["query"]):
                missing_terms[tok] = missing_terms.get(tok, 0) + 1

    top_terms = sorted(missing_terms.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
    return {
        "query_count": len(queries),
        "missed_count": len(missed),
        "missed": missed,
        "top_missing_terms": [{"term": t, "count": c} for t, c in top_terms],
    }


def suggest_tag_boosts(
    catalog: list[dict[str, Any]],
    labeled_queries: list[dict[str, Any]],
    top_k: int = 3,
) -> dict[str, Any]:
    """Suggest intent_tags additions for plugins missed or ranked below top-1."""
    metrics = compute_ir_metrics(catalog, labeled_queries, top_k=top_k)
    by_id = {_pid(e): e for e in catalog}
    boosts: dict[str, list[str]] = {}

    for det in metrics["details"]:
        if det["rr"] == 1.0:
            continue
        q_str = det["query"].strip()
        for pid in det["expected"]:
            entry = by_id.get(pid)
            if not entry:
                continue
            existing = {str(t).strip().lower() for t in (entry.get("intent_tags") or [])}
            cand = q_str.lower()[:40]
            if cand and cand not in existing:
                bucket = boosts.setdefault(pid, [])
                if cand not in bucket:
                    bucket.append(cand)

    return {
        "affected_plugins": len(boosts),
        "baseline_mrr": metrics["mrr"],
        "suggestions": boosts,
    }


def compare_search_configs(
    baseline_catalog: list[dict[str, Any]],
    candidate_catalog: list[dict[str, Any]],
    labeled_queries: list[dict[str, Any]],
    baseline_weights: dict[str, Any] | None = None,
    candidate_weights: dict[str, Any] | None = None,
    top_k: int = 5,
) -> dict[str, Any]:
    """Compare baseline vs candidate catalog/weights metrics."""
    base = compute_ir_metrics(baseline_catalog, labeled_queries, top_k=top_k, weights=baseline_weights)
    cand = compute_ir_metrics(candidate_catalog, labeled_queries, top_k=top_k, weights=candidate_weights)
    return {
        "baseline": {
            "hit_at_1": base["hit_at_1"],
            "hit_at_k": base["hit_at_k"],
            "mrr": base["mrr"],
            "ndcg_at_k": base["ndcg_at_k"],
            "zero_result_rate": base["zero_result_rate"],
        },
        "candidate": {
            "hit_at_1": cand["hit_at_1"],
            "hit_at_k": cand["hit_at_k"],
            "mrr": cand["mrr"],
            "ndcg_at_k": cand["ndcg_at_k"],
            "zero_result_rate": cand["zero_result_rate"],
        },
        "delta": {
            "hit_at_1": round(cand["hit_at_1"] - base["hit_at_1"], 4),
            "hit_at_k": round(cand["hit_at_k"] - base["hit_at_k"], 4),
            "mrr": round(cand["mrr"] - base["mrr"], 4),
            "ndcg_at_k": round(cand["ndcg_at_k"] - base["ndcg_at_k"], 4),
            "zero_result_rate": round(cand["zero_result_rate"] - base["zero_result_rate"], 4),
        },
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "run_search_benchmark":
            res = run_search_benchmark(
                args["catalog"],
                args["queries"],
                top_k=int(args.get("top_k", 5)),
                weights=args.get("weights"),
            )
        elif tool_name == "compute_ir_metrics":
            res = compute_ir_metrics(
                args["catalog"],
                args["labeled_queries"],
                top_k=int(args.get("top_k", 5)),
                weights=args.get("weights"),
            )
        elif tool_name == "find_zero_result_queries":
            res = find_zero_result_queries(
                args["catalog"],
                args["queries"],
                min_score=float(args.get("min_score", 0.5)),
                weights=args.get("weights"),
            )
        elif tool_name == "suggest_tag_boosts":
            res = suggest_tag_boosts(
                args["catalog"],
                args["labeled_queries"],
                top_k=int(args.get("top_k", 3)),
            )
        elif tool_name == "compare_search_configs":
            res = compare_search_configs(
                args["baseline_catalog"],
                args["candidate_catalog"],
                args["labeled_queries"],
                baseline_weights=args.get("baseline_weights"),
                candidate_weights=args.get("candidate_weights"),
                top_k=int(args.get("top_k", 5)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Marketplace bilingual search relevance evaluator")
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
