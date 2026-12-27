"""Multi-model ensemble voting (majority, Borda, Condorcet), self-consistency clustering, and ECE calibration."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-consensus-vote-eng"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "weighted_majority_vote",
        "description": "Aggregate model votes using optional weights and confidences with agreement entropy metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "votes": {"type": "array", "items": {"type": "object"}, "description": "List of {model, answer, weight, confidence}."},
                "use_confidence": {"type": "boolean", "default": True},
            },
            "required": ["votes"],
        },
    },
    {
        "name": "ranked_choice_consensus",
        "description": "Compute Borda count ranking and pairwise Condorcet winner across ranked ballots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ballots": {"type": "array", "items": {"type": "object"}, "description": "List of {voter, ranking, weight}."},
            },
            "required": ["ballots"],
        },
    },
    {
        "name": "self_consistency_cluster",
        "description": "Cluster free-text model samples by Jaccard overlap and return the highest-support consensus answer.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "samples": {"type": "array", "items": {"type": "string"}},
                "similarity_threshold": {"type": "number", "default": 0.6},
            },
            "required": ["samples"],
        },
    },
    {
        "name": "measure_calibration",
        "description": "Compute Expected Calibration Error (ECE), Brier score, and reliability bins.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "predictions": {"type": "array", "items": {"type": "object"}, "description": "List of {confidence, correct}."},
                "num_bins": {"type": "integer", "default": 5},
            },
            "required": ["predictions"],
        },
    },
]


def _tokenize(text: str) -> set[str]:
    ascii_t = set(re.findall(r"[a-z0-9_]+", text.lower()))
    cjk_t: set[str] = set()
    for run in re.findall(r"[\u4e00-\u9fff]+", text):
        if len(run) == 1:
            cjk_t.add(run)
        else:
            for i in range(len(run) - 1):
                cjk_t.add(run[i : i + 2])
    return ascii_t | cjk_t


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    union = a | b
    return (len(a & b) / len(union)) if union else 0.0


def weighted_majority_vote(votes: list[dict[str, Any]], use_confidence: bool = True) -> dict[str, Any]:
    """Aggregate weighted model votes and compute consensus agreement."""
    if not isinstance(votes, list) or not votes:
        raise ValueError("votes must be a non-empty list")

    totals: dict[str, float] = defaultdict(float)
    raw_counts: dict[str, int] = defaultdict(int)
    supporters: dict[str, list[str]] = defaultdict(list)

    for idx, vote in enumerate(votes):
        model = str(vote.get("model", f"model_{idx + 1}"))
        ans = str(vote["answer"])
        w = max(0.0, float(vote.get("weight", 1.0)))
        conf = max(0.0, min(1.0, float(vote.get("confidence", 1.0)))) if use_confidence else 1.0
        totals[ans] += w * conf
        raw_counts[ans] += 1
        supporters[ans].append(model)

    total_weight = sum(totals.values()) or 1.0
    ranked = sorted(totals.items(), key=lambda item: (-item[1], -raw_counts[item[0]], item[0]))
    winner, win_score = ranked[0]
    shares = {ans: round(score / total_weight, 4) for ans, score in ranked}
    entropy = -sum((s / total_weight) * math.log2(s / total_weight) for _, s in ranked if s > 0)
    margin = round(shares[winner] - (shares[ranked[1][0]] if len(ranked) > 1 else 0.0), 4)

    return {
        "plugin_id": PLUGIN_ID,
        "winner": winner,
        "winner_share": shares[winner],
        "margin": margin,
        "unanimous": len(ranked) == 1,
        "entropy_bits": round(entropy, 4),
        "tally": [
            {"answer": ans, "weighted_score": round(score, 4), "raw_votes": raw_counts[ans], "share": shares[ans], "voters": supporters[ans]}
            for ans, score in ranked
        ],
    }


def ranked_choice_consensus(ballots: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute Borda count scores and Condorcet winner from ranked ballots."""
    if not isinstance(ballots, list) or not ballots:
        raise ValueError("ballots must be a non-empty list")

    candidates_set: set[str] = set()
    parsed = []
    for ballot in ballots:
        ranking = [str(c) for c in ballot.get("ranking", [])]
        if not ranking:
            raise ValueError("each ballot must contain a non-empty 'ranking' list")
        weight = max(0.0, float(ballot.get("weight", 1.0)))
        candidates_set.update(ranking)
        parsed.append((ranking, weight))

    candidates = sorted(candidates_set)
    n_cand = len(candidates)
    borda: dict[str, float] = {c: 0.0 for c in candidates}
    pairwise: dict[tuple[str, str], float] = defaultdict(float)

    for ranking, weight in parsed:
        for pos, cand in enumerate(ranking):
            borda[cand] += weight * max(0, n_cand - 1 - pos)
        seen_pos = {cand: pos for pos, cand in enumerate(ranking)}
        for i, a in enumerate(candidates):
            for b in candidates[i + 1 :]:
                pa = seen_pos.get(a, n_cand + 1)
                pb = seen_pos.get(b, n_cand + 1)
                if pa < pb:
                    pairwise[(a, b)] += weight
                elif pb < pa:
                    pairwise[(b, a)] += weight

    condorcet_winner = None
    for a in candidates:
        if all(pairwise[(a, b)] > pairwise[(b, a)] for b in candidates if b != a):
            condorcet_winner = a
            break

    borda_ranking = [
        {"candidate": c, "borda_score": round(score, 4)}
        for c, score in sorted(borda.items(), key=lambda item: (-item[1], item[0]))
    ]
    return {
        "plugin_id": PLUGIN_ID,
        "ballot_count": len(parsed),
        "borda_winner": borda_ranking[0]["candidate"],
        "condorcet_winner": condorcet_winner,
        "condorcet_cycle_or_tie": condorcet_winner is None,
        "borda_ranking": borda_ranking,
    }


def self_consistency_cluster(samples: list[str], similarity_threshold: float = 0.6) -> dict[str, Any]:
    """Cluster similar free-text samples to find the consensus response."""
    if not isinstance(samples, list) or not samples:
        raise ValueError("samples must be a non-empty list")
    if not (0.0 < similarity_threshold <= 1.0):
        raise ValueError("similarity_threshold must be in (0, 1]")

    tok_sets = [_tokenize(str(s)) for s in samples]
    n = len(samples)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(n):
        for j in range(i + 1, n):
            if _jaccard(tok_sets[i], tok_sets[j]) >= similarity_threshold:
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[rj] = ri

    groups: dict[int, list[int]] = defaultdict(list)
    for idx in range(n):
        groups[find(idx)].append(idx)

    clusters = []
    for members in groups.values():
        rep = str(samples[members[0]])
        clusters.append(
            {
                "representative": rep,
                "size": len(members),
                "support_ratio": round(len(members) / n, 4),
                "member_indices": members,
            }
        )
    clusters.sort(key=lambda c: (-c["size"], c["representative"]))
    return {
        "plugin_id": PLUGIN_ID,
        "sample_count": n,
        "cluster_count": len(clusters),
        "consensus_answer": clusters[0]["representative"],
        "consensus_ratio": clusters[0]["support_ratio"],
        "clusters": clusters,
    }


def measure_calibration(predictions: list[dict[str, Any]], num_bins: int = 5) -> dict[str, Any]:
    """Compute Expected Calibration Error (ECE), Brier score, and reliability bins."""
    if not isinstance(predictions, list) or not predictions:
        raise ValueError("predictions must be a non-empty list")
    if num_bins < 2:
        raise ValueError("num_bins must be at least 2")

    buckets: list[list[tuple[float, float]]] = [[] for _ in range(num_bins)]
    brier_sum = 0.0
    for pred in predictions:
        conf = max(0.0, min(1.0, float(pred["confidence"])))
        corr = 1.0 if bool(pred["correct"]) else 0.0
        brier_sum += (conf - corr) ** 2
        idx = min(num_bins - 1, int(conf * num_bins))
        buckets[idx].append((conf, corr))

    n = len(predictions)
    ece = 0.0
    bins_out = []
    for b_idx, items in enumerate(buckets):
        lo = round(b_idx / num_bins, 2)
        hi = round((b_idx + 1) / num_bins, 2)
        if not items:
            bins_out.append({"range": [lo, hi], "count": 0, "avg_confidence": None, "accuracy": None, "gap": None})
            continue
        avg_conf = sum(c for c, _ in items) / len(items)
        acc = sum(y for _, y in items) / len(items)
        gap = abs(acc - avg_conf)
        ece += (len(items) / n) * gap
        bins_out.append(
            {
                "range": [lo, hi],
                "count": len(items),
                "avg_confidence": round(avg_conf, 4),
                "accuracy": round(acc, 4),
                "gap": round(gap, 4),
            }
        )

    brier = brier_sum / n
    verdict = "well_calibrated" if ece <= 0.05 else ("moderately_calibrated" if ece <= 0.12 else "miscalibrated")
    return {
        "plugin_id": PLUGIN_ID,
        "count": n,
        "ece": round(ece, 4),
        "brier_score": round(brier, 4),
        "verdict": verdict,
        "bins": bins_out,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "weighted_majority_vote":
        return weighted_majority_vote(votes=args["votes"], use_confidence=bool(args.get("use_confidence", True)))
    if name == "ranked_choice_consensus":
        return ranked_choice_consensus(ballots=args["ballots"])
    if name == "self_consistency_cluster":
        return self_consistency_cluster(samples=args["samples"], similarity_threshold=float(args.get("similarity_threshold", 0.6)))
    if name == "measure_calibration":
        return measure_calibration(predictions=args["predictions"], num_bins=int(args.get("num_bins", 5)))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Multi-Model Ensemble Voting & Calibration CLI")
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
