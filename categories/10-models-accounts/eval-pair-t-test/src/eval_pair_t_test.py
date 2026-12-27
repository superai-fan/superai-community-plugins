"""Pure-stdlib paired LLM benchmark significance tester."""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-eval-pair-t-test"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "paired_t_test",
        "description": "Compute paired t-statistic, p-value, Cohen's d, bootstrap CI, and win verdict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scores_a": {"type": "array", "items": {"type": "number"}},
                "scores_b": {"type": "array", "items": {"type": "number"}},
                "alpha": {"type": "number"},
                "bootstrap_samples": {"type": "integer"},
                "seed": {"type": "integer"},
            },
            "required": ["scores_a", "scores_b"],
        },
    },
    {
        "name": "mcnemar_test",
        "description": "Run exact two-sided McNemar test on paired binary pass/fail outcomes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pass_a": {"type": "array", "items": {"type": "boolean"}},
                "pass_b": {"type": "array", "items": {"type": "boolean"}},
                "alpha": {"type": "number"},
            },
            "required": ["pass_a", "pass_b"],
        },
    },
    {
        "name": "paired_bootstrap_ci",
        "description": "Compute seeded percentile bootstrap CI for paired mean difference (B - A).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scores_a": {"type": "array", "items": {"type": "number"}},
                "scores_b": {"type": "array", "items": {"type": "number"}},
                "confidence": {"type": "number"},
                "bootstrap_samples": {"type": "integer"},
                "seed": {"type": "integer"},
            },
            "required": ["scores_a", "scores_b"],
        },
    },
    {
        "name": "compare_model_suite",
        "description": "Run all-pairs paired t-tests across a {model_id: scores} map with Bonferroni correction.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "models": {"type": "object"},
                "alpha": {"type": "number"},
                "bootstrap_samples": {"type": "integer"},
                "seed": {"type": "integer"},
            },
            "required": ["models"],
        },
    },
]


def _check_paired_lists(a: Any, b: Any, min_len: int = 2) -> tuple[list[float], list[float]]:
    if not isinstance(a, list) or not isinstance(b, list):
        raise ValueError("inputs must be lists")
    if len(a) != len(b) or len(a) < min_len:
        raise ValueError(f"paired lists must have equal length >= {min_len}")
    return [float(x) for x in a], [float(y) for y in b]


def _normal_two_sided_p(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2.0))


def _effect_band(d: float) -> str:
    ad = abs(d)
    if ad >= 0.8:
        return "large"
    if ad >= 0.5:
        return "medium"
    if ad >= 0.2:
        return "small"
    return "negligible"


def paired_bootstrap_ci(
    scores_a: list[float],
    scores_b: list[float],
    confidence: float = 0.95,
    bootstrap_samples: int = 500,
    seed: int = 42,
) -> dict[str, Any]:
    """Compute reproducible percentile bootstrap CI for mean(B - A)."""
    fa, fb = _check_paired_lists(scores_a, scores_b, min_len=2)
    if not (0.5 < confidence < 1.0):
        raise ValueError("confidence must be in (0.5, 1.0)")
    if bootstrap_samples < 50:
        raise ValueError("bootstrap_samples must be >= 50")

    diffs = [y - x for x, y in zip(fa, fb)]
    n = len(diffs)
    rng = random.Random(seed)
    boot_means = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(bootstrap_samples))
    alpha = (1.0 - confidence) / 2.0
    lo_idx = max(0, min(bootstrap_samples - 1, int(math.floor(alpha * bootstrap_samples))))
    hi_idx = max(0, min(bootstrap_samples - 1, int(math.ceil((1.0 - alpha) * bootstrap_samples)) - 1))
    lo, hi = boot_means[lo_idx], boot_means[hi_idx]
    return {
        "n_pairs": n,
        "mean_diff_b_minus_a": round(statistics.mean(diffs), 5),
        "confidence": confidence,
        "ci_low": round(lo, 5),
        "ci_high": round(hi, 5),
        "excludes_zero": lo > 0.0 or hi < 0.0,
        "bootstrap_samples": bootstrap_samples,
    }


def paired_t_test(
    scores_a: list[float],
    scores_b: list[float],
    alpha: float = 0.05,
    bootstrap_samples: int = 400,
    seed: int = 42,
) -> dict[str, Any]:
    """Run paired t-test, Cohen's d, bootstrap CI, and win verdict on continuous scores."""
    fa, fb = _check_paired_lists(scores_a, scores_b, min_len=2)
    if not (0.001 <= alpha <= 0.25):
        raise ValueError("alpha must be in [0.001, 0.25]")

    diffs = [y - x for x, y in zip(fa, fb)]
    n = len(diffs)
    mean_d = statistics.mean(diffs)
    sd_d = statistics.stdev(diffs)

    if math.isclose(sd_d, 0.0):
        t_stat = 0.0 if math.isclose(mean_d, 0.0) else (math.copysign(1e6, mean_d))
        p_val = 1.0 if math.isclose(mean_d, 0.0) else 0.0
        cohens_d = 0.0 if math.isclose(mean_d, 0.0) else math.copysign(9.99, mean_d)
    else:
        se = sd_d / math.sqrt(n)
        t_stat = mean_d / se
        # Apply mild small-sample df adjustment before erfc approximation.
        df = max(1, n - 1)
        z_eff = abs(t_stat) * math.sqrt(df / (df + 1.5))
        p_val = _normal_two_sided_p(z_eff)
        cohens_d = mean_d / sd_d

    ci = paired_bootstrap_ci(fa, fb, confidence=1.0 - alpha, bootstrap_samples=bootstrap_samples, seed=seed)
    significant = p_val < alpha
    if significant and mean_d > 0:
        verdict = "b_wins"
    elif significant and mean_d < 0:
        verdict = "a_wins"
    else:
        verdict = "no_significant_diff"

    return {
        "n_pairs": n,
        "mean_a": round(statistics.mean(fa), 5),
        "mean_b": round(statistics.mean(fb), 5),
        "mean_diff_b_minus_a": round(mean_d, 5),
        "diff_std": round(sd_d, 5),
        "t_statistic": round(t_stat, 4),
        "p_value": round(p_val, 6),
        "alpha": alpha,
        "significant": significant,
        "cohens_d": round(cohens_d, 4),
        "effect_size": _effect_band(cohens_d),
        "bootstrap_ci": [ci["ci_low"], ci["ci_high"]],
        "verdict": verdict,
    }


def mcnemar_test(pass_a: list[bool], pass_b: list[bool], alpha: float = 0.05) -> dict[str, Any]:
    """Run exact two-sided McNemar test on paired binary pass/fail outcomes."""
    if not isinstance(pass_a, list) or not isinstance(pass_b, list):
        raise ValueError("pass_a and pass_b must be lists")
    if len(pass_a) != len(pass_b) or not pass_a:
        raise ValueError("pass_a and pass_b must be non-empty lists of equal length")
    if not (0.001 <= alpha <= 0.25):
        raise ValueError("alpha must be in [0.001, 0.25]")

    both_pass = 0
    both_fail = 0
    a_only = 0
    b_only = 0
    for xa, xb in zip(pass_a, pass_b):
        ba, bb = bool(xa), bool(xb)
        if ba and bb:
            both_pass += 1
        elif not ba and not bb:
            both_fail += 1
        elif ba and not bb:
            a_only += 1
        else:
            b_only += 1

    discordant = a_only + b_only
    if discordant == 0:
        p_val = 1.0
    else:
        k = min(a_only, b_only)
        tail = sum(math.comb(discordant, i) for i in range(k + 1)) * (0.5 ** discordant)
        p_val = min(1.0, 2.0 * tail)

    odds_ratio = round((b_only + 0.5) / (a_only + 0.5), 4)
    n = len(pass_a)
    significant = p_val < alpha
    if significant and b_only > a_only:
        verdict = "b_wins"
    elif significant and a_only > b_only:
        verdict = "a_wins"
    else:
        verdict = "no_significant_diff"

    return {
        "n_pairs": n,
        "pass_rate_a": round((both_pass + a_only) / n, 4),
        "pass_rate_b": round((both_pass + b_only) / n, 4),
        "both_pass": both_pass,
        "both_fail": both_fail,
        "a_only_pass": a_only,
        "b_only_pass": b_only,
        "discordant_pairs": discordant,
        "odds_ratio_b_over_a": odds_ratio,
        "p_value": round(p_val, 6),
        "alpha": alpha,
        "significant": significant,
        "verdict": verdict,
    }


def compare_model_suite(
    models: dict[str, list[float]],
    alpha: float = 0.05,
    bootstrap_samples: int = 300,
    seed: int = 42,
) -> dict[str, Any]:
    """Compare all pairs in a {model_id: scores} map with Bonferroni correction."""
    if not isinstance(models, dict) or len(models) < 2:
        raise ValueError("models must contain at least two model score lists")
    names = sorted(models.keys())
    num_pairs = len(names) * (len(names) - 1) // 2
    adj_alpha = max(0.001, alpha / max(1, num_pairs))
    comparisons: list[dict[str, Any]] = []
    wins: dict[str, int] = {m: 0 for m in names}

    for i, ma in enumerate(names):
        for mb in names[i + 1 :]:
            res = paired_t_test(models[ma], models[mb], alpha=adj_alpha, bootstrap_samples=bootstrap_samples, seed=seed)
            if res["verdict"] == "a_wins":
                wins[ma] += 1
            elif res["verdict"] == "b_wins":
                wins[mb] += 1
            comparisons.append({"model_a": ma, "model_b": mb, **res})

    ranking = sorted(
        [{"model": m, "significant_wins": wins[m], "mean_score": round(statistics.mean([float(x) for x in models[m]]), 5)} for m in names],
        key=lambda item: (-item["significant_wins"], -item["mean_score"], item["model"]),
    )
    return {
        "model_count": len(names),
        "pair_count": num_pairs,
        "alpha": alpha,
        "bonferroni_alpha": round(adj_alpha, 6),
        "ranking": ranking,
        "comparisons": comparisons,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "paired_t_test":
            result = paired_t_test(**args)
        elif tool_name == "mcnemar_test":
            result = mcnemar_test(**args)
        elif tool_name == "paired_bootstrap_ci":
            result = paired_bootstrap_ci(**args)
        elif tool_name == "compare_model_suite":
            result = compare_model_suite(**args)
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Paired LLM benchmark significance tester")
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
