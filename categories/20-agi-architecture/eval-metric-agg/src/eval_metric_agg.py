"""Multi-benchmark weighted leaderboard aggregator with min-max, z-score, rank, and bootstrap CI."""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-eval-metric-agg"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "aggregate_leaderboard",
        "description": "Aggregate heterogeneous benchmarks into a weighted leaderboard using minmax, zscore, or rank normalization.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "models": {"type": "array", "items": {"type": "object"}},
                "weights": {"type": "object"},
                "lower_is_better": {"type": "array", "items": {"type": "string"}},
                "method": {"type": "string", "default": "minmax"},
            },
            "required": ["models"],
        },
    },
    {
        "name": "normalize_metric_table",
        "description": "Return per-metric normalized scores across all models before weighting.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "models": {"type": "array", "items": {"type": "object"}},
                "lower_is_better": {"type": "array", "items": {"type": "string"}},
                "method": {"type": "string", "default": "minmax"},
            },
            "required": ["models"],
        },
    },
    {
        "name": "bootstrap_rank_ci",
        "description": "Estimate composite-score confidence intervals and #1 win probabilities via seeded metric bootstrap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "models": {"type": "array", "items": {"type": "object"}},
                "weights": {"type": "object"},
                "lower_is_better": {"type": "array", "items": {"type": "string"}},
                "method": {"type": "string", "default": "minmax"},
                "samples": {"type": "integer", "default": 250},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["models"],
        },
    },
    {
        "name": "analyze_weight_sensitivity",
        "description": "Perturb each metric weight up/down to measure whether the #1 ranked model changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "models": {"type": "array", "items": {"type": "object"}},
                "weights": {"type": "object"},
                "lower_is_better": {"type": "array", "items": {"type": "string"}},
                "method": {"type": "string", "default": "minmax"},
                "perturbation": {"type": "number", "default": 0.25},
            },
            "required": ["models"],
        },
    },
]


def _validate_inputs(
    models: list[dict[str, Any]],
    method: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    if not isinstance(models, list) or len(models) < 2:
        raise ValueError("models must be a list with at least 2 entries")
    norm_method = method.lower()
    if norm_method not in ("minmax", "zscore", "rank"):
        raise ValueError("method must be one of: minmax, zscore, rank")
    cleaned: list[dict[str, Any]] = []
    metric_keys: set[str] = set()
    for idx, raw in enumerate(models):
        if not isinstance(raw, dict) or not isinstance(raw.get("scores"), dict):
            raise ValueError(f"model at index {idx} must have a 'scores' dict")
        scores = {str(k): float(v) for k, v in raw["scores"].items() if v is not None}
        metric_keys.update(scores.keys())
        cleaned.append({"name": str(raw.get("name", f"model-{idx + 1}")), "scores": scores})
    if not metric_keys:
        raise ValueError("no metric scores found across models")
    return cleaned, sorted(metric_keys)


def _normalize_column(
    values: list[float],
    invert: bool,
    method: str,
) -> list[float]:
    directed = [-v if invert else v for v in values]
    n = len(directed)
    if method == "minmax":
        lo = min(directed)
        hi = max(directed)
        if abs(hi - lo) <= 1e-12:
            return [0.5 for _ in directed]
        return [(v - lo) / (hi - lo) for v in directed]
    if method == "zscore":
        mean = statistics.mean(directed)
        std = statistics.pstdev(directed)
        if std <= 1e-12:
            return [0.0 for _ in directed]
        return [(v - mean) / std for v in directed]
    # Average-rank Borda normalized onto [0, 1].
    if n == 1:
        return [1.0]
    order = sorted(range(n), key=lambda i: directed[i])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and abs(directed[order[j + 1]] - directed[order[i]]) <= 1e-12:
            j += 1
        avg_rank = 0.5 * (i + j)
        for k in range(i, j + 1):
            ranks[order[k]] = avg_rank / (n - 1)
        i = j + 1
    return ranks


def _resolve_weights(metrics: list[str], weights: dict[str, Any] | None) -> dict[str, float]:
    raw = {m: max(0.0, float((weights or {}).get(m, 1.0))) for m in metrics}
    total = sum(raw.values())
    if total <= 0.0:
        raise ValueError("weights must sum to a positive number")
    return {m: raw[m] / total for m in metrics}


def normalize_metric_table(
    models: list[dict[str, Any]],
    lower_is_better: list[str] | None = None,
    method: str = "minmax",
) -> dict[str, Any]:
    """Normalize each metric column across models using minmax, zscore, or rank."""
    cleaned, metrics = _validate_inputs(models, method)
    invert_set = {str(k) for k in (lower_is_better or [])}
    norm_matrix: dict[str, dict[str, float | None]] = {m["name"]: {} for m in cleaned}

    for metric in metrics:
        present_idx = [i for i, m in enumerate(cleaned) if metric in m["scores"]]
        present_vals = [cleaned[i]["scores"][metric] for i in present_idx]
        norm_vals = _normalize_column(present_vals, invert=(metric in invert_set), method=method.lower())
        norm_map = {idx: val for idx, val in zip(present_idx, norm_vals)}
        for i, m in enumerate(cleaned):
            val = norm_map.get(i)
            norm_matrix[m["name"]][metric] = round(val, 4) if val is not None else None

    return {
        "plugin_id": PLUGIN_ID,
        "method": method.lower(),
        "metrics": metrics,
        "lower_is_better": sorted(invert_set),
        "normalized_scores": norm_matrix,
    }


def aggregate_leaderboard(
    models: list[dict[str, Any]],
    weights: dict[str, Any] | None = None,
    lower_is_better: list[str] | None = None,
    method: str = "minmax",
) -> dict[str, Any]:
    """Compute weighted composite scores and ranked leaderboard across benchmarks."""
    table = normalize_metric_table(models, lower_is_better=lower_is_better, method=method)
    metrics = table["metrics"]
    w_map = _resolve_weights(metrics, weights)
    norm_scores = table["normalized_scores"]

    ranking: list[dict[str, Any]] = []
    for name, metric_map in norm_scores.items():
        w_sum = 0.0
        weighted_total = 0.0
        covered = 0
        for m in metrics:
            val = metric_map[m]
            if val is not None:
                weighted_total += w_map[m] * val
                w_sum += w_map[m]
                covered += 1
        composite = (weighted_total / w_sum) if w_sum > 0 else 0.0
        ranking.append({
            "name": name,
            "composite_score": round(composite, 4),
            "metric_coverage": f"{covered}/{len(metrics)}",
            "normalized_metrics": metric_map,
        })

    ranking.sort(key=lambda r: (-r["composite_score"], r["name"]))
    for idx, row in enumerate(ranking, start=1):
        row["rank"] = idx

    return {
        "plugin_id": PLUGIN_ID,
        "method": table["method"],
        "weights": {k: round(v, 4) for k, v in w_map.items()},
        "winner": ranking[0]["name"],
        "leaderboard": ranking,
    }


def bootstrap_rank_ci(
    models: list[dict[str, Any]],
    weights: dict[str, Any] | None = None,
    lower_is_better: list[str] | None = None,
    method: str = "minmax",
    samples: int = 250,
    seed: int = 42,
) -> dict[str, Any]:
    """Bootstrap over benchmark metrics to estimate score CIs and #1 win probabilities."""
    table = normalize_metric_table(models, lower_is_better=lower_is_better, method=method)
    metrics = table["metrics"]
    w_map = _resolve_weights(metrics, weights)
    norm_scores = table["normalized_scores"]
    rng = random.Random(int(seed))
    n_iter = max(20, min(2000, int(samples)))

    score_draws: dict[str, list[float]] = {name: [] for name in norm_scores}
    wins: dict[str, int] = {name: 0 for name in norm_scores}
    for _ in range(n_iter):
        picked = [rng.choice(metrics) for _ in range(len(metrics))]
        best_name = ""
        best_val = -1e9
        for name, m_map in norm_scores.items():
            ws = 0.0
            tot = 0.0
            for m in picked:
                val = m_map[m]
                if val is not None:
                    tot += w_map[m] * val
                    ws += w_map[m]
            sc = (tot / ws) if ws > 0 else 0.0
            score_draws[name].append(sc)
            if sc > best_val or (abs(sc - best_val) <= 1e-12 and name < best_name):
                best_val = sc
                best_name = name
        wins[best_name] += 1

    results: list[dict[str, Any]] = []
    for name in sorted(norm_scores):
        ordered = sorted(score_draws[name])
        lo = ordered[int(0.025 * (n_iter - 1))]
        hi = ordered[min(n_iter - 1, int(math.ceil(0.975 * (n_iter - 1))))]
        results.append({
            "name": name,
            "mean_score": round(statistics.mean(ordered), 4),
            "ci_95": [round(lo, 4), round(hi, 4)],
            "win_prob_rank1": round(wins[name] / n_iter, 4),
        })
    results.sort(key=lambda r: (-r["win_prob_rank1"], -r["mean_score"], r["name"]))
    return {
        "plugin_id": PLUGIN_ID,
        "samples": n_iter,
        "seed": int(seed),
        "models": results,
    }


def analyze_weight_sensitivity(
    models: list[dict[str, Any]],
    weights: dict[str, Any] | None = None,
    lower_is_better: list[str] | None = None,
    method: str = "minmax",
    perturbation: float = 0.25,
) -> dict[str, Any]:
    """Check whether the #1 model flips when individual metric weights are perturbed."""
    base = aggregate_leaderboard(models, weights=weights, lower_is_better=lower_is_better, method=method)
    base_winner = base["winner"]
    base_w = dict(base["weights"])
    delta = max(0.05, min(0.8, float(perturbation)))

    flips: list[dict[str, Any]] = []
    for metric in sorted(base_w):
        for direction, factor in (("up", 1.0 + delta), ("down", max(0.05, 1.0 - delta))):
            mod_w = dict(base_w)
            mod_w[metric] = base_w[metric] * factor
            res = aggregate_leaderboard(models, weights=mod_w, lower_is_better=lower_is_better, method=method)
            if res["winner"] != base_winner:
                flips.append({"metric": metric, "direction": direction, "new_winner": res["winner"]})

    return {
        "plugin_id": PLUGIN_ID,
        "base_winner": base_winner,
        "perturbation": delta,
        "flip_count": len(flips),
        "winner_stable": len(flips) == 0,
        "flips": flips,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "aggregate_leaderboard":
        return aggregate_leaderboard(
            models=args["models"],
            weights=args.get("weights"),
            lower_is_better=args.get("lower_is_better"),
            method=str(args.get("method", "minmax")),
        )
    if name == "normalize_metric_table":
        return normalize_metric_table(
            models=args["models"],
            lower_is_better=args.get("lower_is_better"),
            method=str(args.get("method", "minmax")),
        )
    if name == "bootstrap_rank_ci":
        return bootstrap_rank_ci(
            models=args["models"],
            weights=args.get("weights"),
            lower_is_better=args.get("lower_is_better"),
            method=str(args.get("method", "minmax")),
            samples=int(args.get("samples", 250)),
            seed=int(args.get("seed", 42)),
        )
    if name == "analyze_weight_sensitivity":
        return analyze_weight_sensitivity(
            models=args["models"],
            weights=args.get("weights"),
            lower_is_better=args.get("lower_is_better"),
            method=str(args.get("method", "minmax")),
            perturbation=float(args.get("perturbation", 0.25)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Multi-Benchmark Weighted Leaderboard Eng CLI")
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
