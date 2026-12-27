"""Deterministic paired bootstrap CI, sign-flip permutation test, and Cohen's d for LLM comparisons."""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-eval-bootstrap-ci"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "paired_bootstrap_ci",
        "description": "Compute seeded paired bootstrap confidence interval for mean(B) - mean(A).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scores_a": {"type": "array", "items": {"type": "number"}},
                "scores_b": {"type": "array", "items": {"type": "number"}},
                "samples": {"type": "integer", "default": 1000},
                "confidence": {"type": "number", "default": 0.95},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["scores_a", "scores_b"],
        },
    },
    {
        "name": "permutation_significance",
        "description": "Run a seeded paired sign-flip permutation test over (scores_b - scores_a).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scores_a": {"type": "array", "items": {"type": "number"}},
                "scores_b": {"type": "array", "items": {"type": "number"}},
                "permutations": {"type": "integer", "default": 1000},
                "two_sided": {"type": "boolean", "default": True},
                "alpha": {"type": "number", "default": 0.05},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["scores_a", "scores_b"],
        },
    },
    {
        "name": "compute_effect_size",
        "description": "Compute paired Cohen's d effect size and win/tie/loss summary between two vectors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scores_a": {"type": "array", "items": {"type": "number"}},
                "scores_b": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["scores_a", "scores_b"],
        },
    },
    {
        "name": "compare_score_vectors",
        "description": "Generate a combined paired bootstrap, permutation, and effect-size report with verdict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scores_a": {"type": "array", "items": {"type": "number"}},
                "scores_b": {"type": "array", "items": {"type": "number"}},
                "alpha": {"type": "number", "default": 0.05},
                "samples": {"type": "integer", "default": 1000},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["scores_a", "scores_b"],
        },
    },
]


def _validate_pair(scores_a: list[float], scores_b: list[float]) -> tuple[list[float], list[float], list[float]]:
    if not isinstance(scores_a, list) or not isinstance(scores_b, list) or len(scores_a) < 2:
        raise ValueError("scores_a and scores_b must be lists with at least 2 entries")
    if len(scores_a) != len(scores_b):
        raise ValueError("scores_a and scores_b must have identical length")
    a = [float(x) for x in scores_a]
    b = [float(x) for x in scores_b]
    diffs = [vb - va for va, vb in zip(a, b)]
    return a, b, diffs


def _effect_band(d_abs: float) -> str:
    if d_abs >= 0.8:
        return "large"
    if d_abs >= 0.5:
        return "medium"
    if d_abs >= 0.2:
        return "small"
    return "negligible"


def paired_bootstrap_ci(
    scores_a: list[float],
    scores_b: list[float],
    samples: int = 1000,
    confidence: float = 0.95,
    seed: int = 42,
) -> dict[str, Any]:
    """Estimate bootstrap confidence interval for mean paired difference (B - A)."""
    a, b, diffs = _validate_pair(scores_a, scores_b)
    conf = max(0.5, min(0.999, float(confidence)))
    n = len(diffs)
    n_iter = max(100, min(10000, int(samples)))
    rng = random.Random(int(seed))

    boot_means: list[float] = []
    for _ in range(n_iter):
        total = 0.0
        for _ in range(n):
            total += diffs[rng.randrange(n)]
        boot_means.append(total / n)
    boot_means.sort()

    tail = (1.0 - conf) / 2.0
    lo_idx = max(0, int(tail * (n_iter - 1)))
    hi_idx = min(n_iter - 1, int(math.ceil((1.0 - tail) * (n_iter - 1))))
    obs_mean = sum(diffs) / n
    ci_lo = boot_means[lo_idx]
    ci_hi = boot_means[hi_idx]
    prob_b_better = sum(1 for m in boot_means if m > 0.0) / n_iter

    return {
        "plugin_id": PLUGIN_ID,
        "item_count": n,
        "samples": n_iter,
        "seed": int(seed),
        "confidence": conf,
        "mean_a": round(statistics.mean(a), 4),
        "mean_b": round(statistics.mean(b), 4),
        "mean_diff_b_minus_a": round(obs_mean, 4),
        "ci_low": round(ci_lo, 4),
        "ci_high": round(ci_hi, 4),
        "excludes_zero": (ci_lo > 0.0) or (ci_hi < 0.0),
        "prob_b_greater_a": round(prob_b_better, 4),
    }


def permutation_significance(
    scores_a: list[float],
    scores_b: list[float],
    permutations: int = 1000,
    two_sided: bool = True,
    alpha: float = 0.05,
    seed: int = 42,
) -> dict[str, Any]:
    """Run paired sign-flip permutation test computing Monte Carlo p-value."""
    _, _, diffs = _validate_pair(scores_a, scores_b)
    n = len(diffs)
    n_perm = max(100, min(10000, int(permutations)))
    rng = random.Random(int(seed))
    obs = sum(diffs) / n
    obs_abs = abs(obs)

    extreme = 0
    for _ in range(n_perm):
        s = 0.0
        for d in diffs:
            s += d if rng.random() >= 0.5 else -d
        perm_mean = s / n
        if two_sided:
            if abs(perm_mean) >= obs_abs - 1e-12:
                extreme += 1
        else:
            if perm_mean >= obs - 1e-12:
                extreme += 1

    # Add-one smoothing avoids zero p-values under finite permutations.
    p_val = (extreme + 1) / (n_perm + 1)
    sig = p_val < float(alpha)
    return {
        "plugin_id": PLUGIN_ID,
        "item_count": n,
        "permutations": n_perm,
        "seed": int(seed),
        "two_sided": bool(two_sided),
        "alpha": float(alpha),
        "observed_diff": round(obs, 4),
        "p_value": round(p_val, 5),
        "significant": sig,
    }


def compute_effect_size(
    scores_a: list[float],
    scores_b: list[float],
) -> dict[str, Any]:
    """Compute paired Cohen's d and win/tie/loss counts."""
    _, _, diffs = _validate_pair(scores_a, scores_b)
    n = len(diffs)
    mean_d = sum(diffs) / n
    sd = statistics.stdev(diffs) if n >= 2 else 0.0
    if sd <= 1e-12:
        cohens_d = 0.0 if abs(mean_d) <= 1e-12 else (99.0 if mean_d > 0 else -99.0)
    else:
        cohens_d = mean_d / sd
    wins_b = sum(1 for d in diffs if d > 1e-12)
    wins_a = sum(1 for d in diffs if d < -1e-12)
    ties = n - wins_b - wins_a
    return {
        "plugin_id": PLUGIN_ID,
        "item_count": n,
        "mean_diff": round(mean_d, 4),
        "std_diff": round(sd, 4),
        "cohens_d": round(cohens_d, 4),
        "effect_band": _effect_band(abs(cohens_d)),
        "b_wins": wins_b,
        "a_wins": wins_a,
        "ties": ties,
        "b_win_rate": round(wins_b / n, 4),
    }


def compare_score_vectors(
    scores_a: list[float],
    scores_b: list[float],
    alpha: float = 0.05,
    samples: int = 1000,
    seed: int = 42,
) -> dict[str, Any]:
    """Produce a full paired statistical comparison report with verdict."""
    boot = paired_bootstrap_ci(scores_a, scores_b, samples=samples, confidence=1.0 - float(alpha), seed=seed)
    perm = permutation_significance(scores_a, scores_b, permutations=samples, alpha=alpha, seed=seed)
    eff = compute_effect_size(scores_a, scores_b)

    if perm["significant"] and boot["excludes_zero"]:
        verdict = "model_b_wins" if boot["mean_diff_b_minus_a"] > 0 else "model_a_wins"
    else:
        verdict = "no_significant_difference"
    return {
        "plugin_id": PLUGIN_ID,
        "verdict": verdict,
        "bootstrap": boot,
        "permutation": perm,
        "effect_size": eff,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "paired_bootstrap_ci":
        return paired_bootstrap_ci(
            scores_a=args["scores_a"],
            scores_b=args["scores_b"],
            samples=int(args.get("samples", 1000)),
            confidence=float(args.get("confidence", 0.95)),
            seed=int(args.get("seed", 42)),
        )
    if name == "permutation_significance":
        return permutation_significance(
            scores_a=args["scores_a"],
            scores_b=args["scores_b"],
            permutations=int(args.get("permutations", 1000)),
            two_sided=bool(args.get("two_sided", True)),
            alpha=float(args.get("alpha", 0.05)),
            seed=int(args.get("seed", 42)),
        )
    if name == "compute_effect_size":
        return compute_effect_size(scores_a=args["scores_a"], scores_b=args["scores_b"])
    if name == "compare_score_vectors":
        return compare_score_vectors(
            scores_a=args["scores_a"],
            scores_b=args["scores_b"],
            alpha=float(args.get("alpha", 0.05)),
            samples=int(args.get("samples", 1000)),
            seed=int(args.get("seed", 42)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Paired Bootstrap & Permutation Eval Lab CLI")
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
