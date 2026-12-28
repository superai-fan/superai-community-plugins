"""Pairwise arena rating engine: online Elo, iterative Bradley-Terry MLE, bootstrap CIs, and upset logs."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
import random
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-eval-pairwise-elo"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_online_elo",
        "description": "Compute sequential online Elo ratings from pairwise match outcomes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matches": {"type": "array", "items": {"type": "object"}},
                "initial_rating": {"type": "number", "default": 1200.0},
                "k_factor": {"type": "number", "default": 32.0},
            },
            "required": ["matches"],
        },
    },
    {
        "name": "fit_bradley_terry",
        "description": "Fit order-independent Bradley-Terry ratings on the Elo scale using iterative MM updates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matches": {"type": "array", "items": {"type": "object"}},
                "center_rating": {"type": "number", "default": 1200.0},
                "max_iter": {"type": "integer", "default": 200},
                "prior_strength": {"type": "number", "default": 0.25},
            },
            "required": ["matches"],
        },
    },
    {
        "name": "bootstrap_bt_ci",
        "description": "Estimate 95% confidence intervals for Bradley-Terry ratings via seeded match resampling.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matches": {"type": "array", "items": {"type": "object"}},
                "samples": {"type": "integer", "default": 120},
                "seed": {"type": "integer", "default": 42},
                "center_rating": {"type": "number", "default": 1200.0},
            },
            "required": ["matches"],
        },
    },
    {
        "name": "detect_match_upsets",
        "description": "Identify upset matches where the lower-rated side defeated a heavily favored opponent.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matches": {"type": "array", "items": {"type": "object"}},
                "min_expected_prob": {"type": "number", "default": 0.65},
            },
            "required": ["matches"],
        },
    },
]


def _normalize_matches(matches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(matches, list) or not matches:
        raise ValueError("matches must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(matches):
        if not isinstance(raw, dict):
            raise ValueError(f"match at index {idx} must be an object")
        ma = str(raw.get("model_a", "")).strip()
        mb = str(raw.get("model_b", "")).strip()
        if not ma or not mb or ma == mb:
            raise ValueError(f"match {idx} must specify distinct model_a and model_b")
        winner = str(raw.get("winner", "")).strip().lower()
        if winner in ("a", "model_a", ma.lower()):
            score_a = 1.0
        elif winner in ("b", "model_b", mb.lower()):
            score_a = 0.0
        elif winner in ("tie", "draw", "both_bad"):
            score_a = 0.5
        else:
            raise ValueError(f"invalid winner '{winner}' in match {idx}")
        out.append({"id": str(raw.get("id", f"m-{idx + 1}")), "model_a": ma, "model_b": mb, "score_a": score_a})
    return out


def _expected_score(ra: float, rb: float) -> float:
    return 1.0 / (1.0 + math.pow(10.0, (rb - ra) / 400.0))


def compute_online_elo(
    matches: list[dict[str, Any]],
    initial_rating: float = 1200.0,
    k_factor: float = 32.0,
) -> dict[str, Any]:
    """Replay matches sequentially and return updated Elo ratings plus W/L/T counts."""
    norm = _normalize_matches(matches)
    ratings: dict[str, float] = {}
    wins: Counter[str] = Counter()
    losses: Counter[str] = Counter()
    ties: Counter[str] = Counter()
    k = max(1.0, float(k_factor))

    for m in norm:
        a, b, sa = m["model_a"], m["model_b"], m["score_a"]
        ra = ratings.get(a, float(initial_rating))
        rb = ratings.get(b, float(initial_rating))
        ea = _expected_score(ra, rb)
        eb = 1.0 - ea
        sb = 1.0 - sa
        ratings[a] = ra + k * (sa - ea)
        ratings[b] = rb + k * (sb - eb)
        if sa == 1.0:
            wins[a] += 1
            losses[b] += 1
        elif sa == 0.0:
            wins[b] += 1
            losses[a] += 1
        else:
            ties[a] += 1
            ties[b] += 1

    board = sorted(
        [
            {
                "model": name,
                "elo": round(val, 2),
                "wins": wins[name],
                "losses": losses[name],
                "ties": ties[name],
                "games": wins[name] + losses[name] + ties[name],
            }
            for name, val in ratings.items()
        ],
        key=lambda r: (-r["elo"], r["model"]),
    )
    for idx, row in enumerate(board, start=1):
        row["rank"] = idx
    return {
        "plugin_id": PLUGIN_ID,
        "match_count": len(norm),
        "k_factor": k,
        "winner": board[0]["model"],
        "leaderboard": board,
    }


def _solve_bt_ratings(
    norm: list[dict[str, Any]],
    center_rating: float,
    max_iter: int,
    prior_strength: float,
) -> dict[str, float]:
    models = sorted({m["model_a"] for m in norm} | {m["model_b"] for m in norm})
    wins: dict[str, float] = {m: float(prior_strength) for m in models}
    pair_games: dict[tuple[str, str], float] = {}

    for m in norm:
        a, b, sa = m["model_a"], m["model_b"], m["score_a"]
        wins[a] += sa
        wins[b] += 1.0 - sa
        key = (a, b) if a < b else (b, a)
        pair_games[key] = pair_games.get(key, 0.0) + 1.0

    # Small virtual tie prior keeps the comparison graph connected.
    strengths: dict[str, float] = {m: 1.0 for m in models}
    prior = max(0.01, float(prior_strength))
    for _ in range(max(10, int(max_iter))):
        updated: dict[str, float] = {}
        max_delta = 0.0
        for mi in models:
            denom = 0.0
            for mj in models:
                if mi == mj:
                    continue
                key = (mi, mj) if mi < mj else (mj, mi)
                n_ij = pair_games.get(key, 0.0)
                if n_ij > 0.0:
                    denom += n_ij / (strengths[mi] + strengths[mj])
            denom += (2.0 * prior) / (strengths[mi] + 1.0)
            new_s = wins[mi] / max(1e-12, denom)
            updated[mi] = new_s
            max_delta = max(max_delta, abs(math.log(max(1e-12, new_s) / max(1e-12, strengths[mi]))))
        geo_mean = math.exp(sum(math.log(max(1e-12, v)) for v in updated.values()) / len(models))
        strengths = {m: v / geo_mean for m, v in updated.items()}
        if max_delta < 1e-6:
            break

    scale = 400.0 / math.log(10.0)
    return {m: float(center_rating) + scale * math.log(max(1e-12, strengths[m])) for m in models}


def fit_bradley_terry(
    matches: list[dict[str, Any]],
    center_rating: float = 1200.0,
    max_iter: int = 200,
    prior_strength: float = 0.25,
) -> dict[str, Any]:
    """Fit order-independent Bradley-Terry ratings mapped onto the Elo scale."""
    norm = _normalize_matches(matches)
    ratings = _solve_bt_ratings(norm, center_rating, max_iter, prior_strength)
    board = sorted(
        [{"model": name, "rating": round(val, 2)} for name, val in ratings.items()],
        key=lambda r: (-r["rating"], r["model"]),
    )
    for idx, row in enumerate(board, start=1):
        row["rank"] = idx
    return {
        "plugin_id": PLUGIN_ID,
        "match_count": len(norm),
        "center_rating": float(center_rating),
        "winner": board[0]["model"],
        "leaderboard": board,
    }


def bootstrap_bt_ci(
    matches: list[dict[str, Any]],
    samples: int = 120,
    seed: int = 42,
    center_rating: float = 1200.0,
) -> dict[str, Any]:
    """Estimate 95% confidence bands for Bradley-Terry ratings via seeded resampling."""
    norm = _normalize_matches(matches)
    rng = random.Random(int(seed))
    n_iter = max(20, min(500, int(samples)))
    models = sorted({m["model_a"] for m in norm} | {m["model_b"] for m in norm})
    draws: dict[str, list[float]] = {m: [] for m in models}
    for _ in range(n_iter):
        sample = [rng.choice(norm) for _ in range(len(norm))]
        r = _solve_bt_ratings(sample, center_rating=center_rating, max_iter=80, prior_strength=0.25)
        for m in models:
            draws[m].append(r[m])

    summary = []
    for m in models:
        ordered = sorted(draws[m])
        lo = ordered[int(0.025 * (n_iter - 1))]
        hi = ordered[min(n_iter - 1, int(math.ceil(0.975 * (n_iter - 1))))]
        summary.append({
            "model": m,
            "mean_rating": round(statistics.mean(ordered), 2),
            "ci_95": [round(lo, 2), round(hi, 2)],
            "spread": round(hi - lo, 2),
        })
    summary.sort(key=lambda r: (-r["mean_rating"], r["model"]))
    return {
        "plugin_id": PLUGIN_ID,
        "samples": n_iter,
        "seed": int(seed),
        "models": summary,
    }


def detect_match_upsets(
    matches: list[dict[str, Any]],
    min_expected_prob: float = 0.65,
) -> dict[str, Any]:
    """Find matches where a favored model lost to a lower-rated opponent."""
    norm = _normalize_matches(matches)
    ratings = _solve_bt_ratings(norm, center_rating=1200.0, max_iter=200, prior_strength=0.25)
    thresh = max(0.5, min(0.99, float(min_expected_prob)))
    upsets: list[dict[str, Any]] = []

    for m in norm:
        if m["score_a"] == 0.5:
            continue
        a, b = m["model_a"], m["model_b"]
        pa = _expected_score(ratings[a], ratings[b])
        if m["score_a"] == 0.0 and pa >= thresh:
            upsets.append({
                "id": m["id"],
                "favorite": a,
                "underdog": b,
                "favorite_win_prob": round(pa, 4),
            })
        elif m["score_a"] == 1.0 and (1.0 - pa) >= thresh:
            upsets.append({
                "id": m["id"],
                "favorite": b,
                "underdog": a,
                "favorite_win_prob": round(1.0 - pa, 4),
            })

    upsets.sort(key=lambda u: (-u["favorite_win_prob"], u["id"]))
    return {
        "plugin_id": PLUGIN_ID,
        "match_count": len(norm),
        "min_expected_prob": thresh,
        "upset_count": len(upsets),
        "upsets": upsets,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "compute_online_elo":
        return compute_online_elo(
            matches=args["matches"],
            initial_rating=float(args.get("initial_rating", 1200.0)),
            k_factor=float(args.get("k_factor", 32.0)),
        )
    if name == "fit_bradley_terry":
        return fit_bradley_terry(
            matches=args["matches"],
            center_rating=float(args.get("center_rating", 1200.0)),
            max_iter=int(args.get("max_iter", 200)),
            prior_strength=float(args.get("prior_strength", 0.25)),
        )
    if name == "bootstrap_bt_ci":
        return bootstrap_bt_ci(
            matches=args["matches"],
            samples=int(args.get("samples", 120)),
            seed=int(args.get("seed", 42)),
            center_rating=float(args.get("center_rating", 1200.0)),
        )
    if name == "detect_match_upsets":
        return detect_match_upsets(
            matches=args["matches"],
            min_expected_prob=float(args.get("min_expected_prob", 0.65)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Pairwise Arena Elo & Bradley-Terry Lab CLI")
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
