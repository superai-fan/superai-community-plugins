"""Retrieval top-K and similarity threshold tuner with precision/recall/F1 curves and token-waste metrics."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-rag-rerank-eval"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "sweep_thresholds",
        "description": "Sweep similarity score thresholds over labeled retrieval logs reporting precision, recall, F1, and wasted tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "logs": {"type": "array", "items": {"type": "object"}},
                "thresholds": {"type": "array", "items": {"type": "number"}},
                "top_k": {"type": "integer"},
            },
            "required": ["logs"],
        },
    },
    {
        "name": "sweep_topk",
        "description": "Sweep top-K cutoffs over labeled retrieval logs to measure recall@k, precision@k, and token waste.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "logs": {"type": "array", "items": {"type": "object"}},
                "k_values": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["logs"],
        },
    },
    {
        "name": "find_optimal_cutoff",
        "description": "Find the best (top_k, threshold) pair maximizing F1 under recall and token-budget constraints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "logs": {"type": "array", "items": {"type": "object"}},
                "min_recall": {"type": "number", "default": 0.7},
                "max_tokens_per_query": {"type": "integer"},
            },
            "required": ["logs"],
        },
    },
    {
        "name": "measure_score_separation",
        "description": "Measure separation gap and pairwise AUC between relevant and irrelevant retrieval scores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "logs": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["logs"],
        },
    },
]


def _quantile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 4)
    idx = q * (len(sorted_vals) - 1)
    lo = int(idx)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = idx - lo
    return round(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac, 4)


def _distribution_summary(scores: list[float]) -> dict[str, float]:
    ordered = sorted(scores)
    return {
        "min": round(ordered[0], 4),
        "p25": _quantile(ordered, 0.25),
        "median": _quantile(ordered, 0.5),
        "p75": _quantile(ordered, 0.75),
        "max": round(ordered[-1], 4),
        "mean": round(statistics.mean(ordered), 4),
    }


def _score_point(logs: list[dict[str, Any]], top_k: int | None, threshold: float) -> dict[str, Any]:
    precs = []
    recs = []
    f1s = []
    mrrs = []
    wasted_tokens = 0
    kept_tokens = 0
    for entry in logs:
        hits = sorted(entry.get("hits", []), key=lambda h: -float(h.get("score", 0.0)))
        total_rel = int(entry.get("total_relevant", sum(1 for h in hits if h.get("relevant"))))
        filtered = [h for h in hits if float(h.get("score", 0.0)) >= threshold]
        if top_k is not None:
            filtered = filtered[:top_k]

        tp = sum(1 for h in filtered if h.get("relevant"))
        kept = len(filtered)
        wasted_tokens += sum(int(h.get("tokens", 100)) for h in filtered if not h.get("relevant"))
        kept_tokens += sum(int(h.get("tokens", 100)) for h in filtered)

        first_rr = 0.0
        for rank_idx, item in enumerate(filtered, start=1):
            if item.get("relevant"):
                first_rr = 1.0 / rank_idx
                break
        mrrs.append(first_rr)

        prec = (tp / kept) if kept > 0 else (1.0 if total_rel == 0 else 0.0)
        rec = (tp / total_rel) if total_rel > 0 else 1.0
        f1 = ((2 * prec * rec) / (prec + rec)) if (prec + rec) > 0 else 0.0
        precs.append(prec)
        recs.append(rec)
        f1s.append(f1)

    n = max(1, len(logs))
    return {
        "top_k": top_k,
        "threshold": round(threshold, 4),
        "precision": round(statistics.mean(precs), 4),
        "recall": round(statistics.mean(recs), 4),
        "f1": round(statistics.mean(f1s), 4),
        "mrr": round(statistics.mean(mrrs), 4),
        "avg_tokens_per_query": round(kept_tokens / n, 2),
        "avg_wasted_tokens": round(wasted_tokens / n, 2),
        "waste_ratio": round(wasted_tokens / kept_tokens, 4) if kept_tokens > 0 else 0.0,
    }


def sweep_thresholds(
    logs: list[dict[str, Any]],
    thresholds: list[float] | None = None,
    top_k: int | None = None,
) -> dict[str, Any]:
    """Sweep similarity score thresholds over retrieval logs."""
    if not isinstance(logs, list) or not logs:
        raise ValueError("logs must be a non-empty list")
    grid = [float(t) for t in (thresholds or [0.1, 0.25, 0.4, 0.55, 0.7, 0.85])]
    curve = [_score_point(logs, top_k=top_k, threshold=t) for t in sorted(grid)]
    best = max(curve, key=lambda p: (p["f1"], p["recall"], -p["avg_wasted_tokens"]))
    return {"plugin_id": PLUGIN_ID, "query_count": len(logs), "best_point": best, "curve": curve}


def sweep_topk(logs: list[dict[str, Any]], k_values: list[int] | None = None) -> dict[str, Any]:
    """Sweep top-K cutoffs over retrieval logs."""
    if not isinstance(logs, list) or not logs:
        raise ValueError("logs must be a non-empty list")
    ks = sorted({int(k) for k in (k_values or [1, 2, 3, 5, 8]) if int(k) >= 1})
    curve = [_score_point(logs, top_k=k, threshold=-1e9) for k in ks]
    best = max(curve, key=lambda p: (p["f1"], p["recall"], -p["avg_wasted_tokens"]))
    return {"plugin_id": PLUGIN_ID, "query_count": len(logs), "best_k": best["top_k"], "curve": curve}


def find_optimal_cutoff(
    logs: list[dict[str, Any]],
    min_recall: float = 0.7,
    max_tokens_per_query: int | None = None,
) -> dict[str, Any]:
    """Search a (top_k, threshold) grid maximizing F1 under constraints."""
    if not isinstance(logs, list) or not logs:
        raise ValueError("logs must be a non-empty list")
    max_hits = max((len(entry.get("hits", [])) for entry in logs), default=1)
    k_grid = sorted({k for k in (1, 2, 3, 5, 8, max_hits) if 1 <= k <= max(1, max_hits)})
    t_grid = [0.0, 0.2, 0.35, 0.5, 0.65, 0.8]

    all_points = []
    feasible = []
    for k in k_grid:
        for t in t_grid:
            pt = _score_point(logs, top_k=k, threshold=t)
            all_points.append(pt)
            ok_rec = pt["recall"] >= min_recall
            ok_tok = (max_tokens_per_query is None) or (pt["avg_tokens_per_query"] <= max_tokens_per_query)
            if ok_rec and ok_tok:
                feasible.append(pt)

    pool = feasible if feasible else all_points
    best = max(pool, key=lambda p: (p["f1"], p["precision"], -p["avg_wasted_tokens"]))
    return {
        "plugin_id": PLUGIN_ID,
        "constraints_met": len(feasible) > 0,
        "recommended": best,
        "feasible_count": len(feasible),
        "total_grid_points": len(all_points),
    }


def measure_score_separation(logs: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute score distribution separation and pairwise ROC-AUC."""
    if not isinstance(logs, list) or not logs:
        raise ValueError("logs must be a non-empty list")
    pos_scores: list[float] = []
    neg_scores: list[float] = []
    for entry in logs:
        for h in entry.get("hits", []):
            s = float(h.get("score", 0.0))
            if h.get("relevant"):
                pos_scores.append(s)
            else:
                neg_scores.append(s)

    if not pos_scores or not neg_scores:
        return {"plugin_id": PLUGIN_ID, "positive_count": len(pos_scores), "negative_count": len(neg_scores), "auc": None, "mean_gap": None}

    wins = 0.0
    for p in pos_scores:
        for n in neg_scores:
            if p > n:
                wins += 1.0
            elif p == n:
                wins += 0.5
    auc = wins / (len(pos_scores) * len(neg_scores))
    pos_mean = statistics.mean(pos_scores)
    neg_mean = statistics.mean(neg_scores)
    pos_dist = _distribution_summary(pos_scores)
    neg_dist = _distribution_summary(neg_scores)
    midpoint = round((pos_dist["p25"] + neg_dist["p75"]) / 2.0, 4)
    return {
        "plugin_id": PLUGIN_ID,
        "positive_count": len(pos_scores),
        "negative_count": len(neg_scores),
        "positive_mean": round(pos_mean, 4),
        "negative_mean": round(neg_mean, 4),
        "mean_gap": round(pos_mean - neg_mean, 4),
        "positive_dist": pos_dist,
        "negative_dist": neg_dist,
        "suggested_threshold_midpoint": midpoint,
        "auc": round(auc, 4),
        "quality_band": "strong" if auc >= 0.85 else ("moderate" if auc >= 0.7 else "weak"),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "sweep_thresholds":
        return sweep_thresholds(logs=args["logs"], thresholds=args.get("thresholds"), top_k=args.get("top_k"))
    if name == "sweep_topk":
        return sweep_topk(logs=args["logs"], k_values=args.get("k_values"))
    if name == "find_optimal_cutoff":
        return find_optimal_cutoff(
            logs=args["logs"],
            min_recall=float(args.get("min_recall", 0.7)),
            max_tokens_per_query=int(args["max_tokens_per_query"]) if args.get("max_tokens_per_query") is not None else None,
        )
    if name == "measure_score_separation":
        return measure_score_separation(logs=args["logs"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Retrieval Top-K Cutoff & Threshold Tuner CLI")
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
