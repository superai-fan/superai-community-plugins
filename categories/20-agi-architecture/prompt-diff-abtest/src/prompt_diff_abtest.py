"""Structural prompt template differ and A/B statistical significance analyzer."""

from __future__ import annotations

import argparse
import difflib
import json
import math
import random
import re
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-diff-abtest"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_prompts",
        "description": "Compute unified diff, template variable changes, heading deltas, and token impact between two prompts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt_a": {"type": "string", "description": "Baseline prompt text."},
                "prompt_b": {"type": "string", "description": "Candidate variant prompt text."},
            },
            "required": ["prompt_a", "prompt_b"],
        },
    },
    {
        "name": "analyze_ab_binary",
        "description": "Analyze paired binary pass/fail outcomes using McNemar test, Wilson CIs, and lift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "outcomes_a": {"type": "array", "items": {"type": "boolean"}},
                "outcomes_b": {"type": "array", "items": {"type": "boolean"}},
                "alpha": {"type": "number", "default": 0.05},
            },
            "required": ["outcomes_a", "outcomes_b"],
        },
    },
    {
        "name": "analyze_ab_scores",
        "description": "Compare continuous scores using Welch t-test, Cohen's d, and deterministic paired bootstrap CI.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scores_a": {"type": "array", "items": {"type": "number"}},
                "scores_b": {"type": "array", "items": {"type": "number"}},
                "bootstrap_rounds": {"type": "integer", "default": 1000},
                "alpha": {"type": "number", "default": 0.05},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["scores_a", "scores_b"],
        },
    },
    {
        "name": "estimate_sample_size",
        "description": "Estimate minimum samples per variant for an A/B prompt test given baseline rate and MDE.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_rate": {"type": "number"},
                "mde": {"type": "number", "description": "Absolute minimum detectable effect in (0, 1)."},
                "alpha": {"type": "number", "default": 0.05},
                "power": {"type": "number", "default": 0.8},
            },
            "required": ["baseline_rate", "mde"],
        },
    },
]


def _estimate_tokens(text: str) -> int:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9_]+", text))
    punct = len(re.findall(r"[^\w\s\u4e00-\u9fff]", text))
    return max(0, int(math.ceil(cjk * 1.1 + words * 1.25 + punct * 0.4)))


def _extract_variables(text: str) -> list[str]:
    double_brace = re.findall(r"\{\{\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*\}\}", text)
    single_brace = re.findall(r"(?<!\{)\{\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*\}(?!\})", text)
    return sorted(set(double_brace + single_brace))


def _extract_headings(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if re.match(r"^(?:#{1,6}\s+|<[a-zA-Z_][a-zA-Z0-9_-]*>)", line.strip())]


def _norm_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _two_sided_p_from_z(z: float) -> float:
    return max(0.0, min(1.0, 2.0 * (1.0 - _norm_cdf(abs(z)))))


def _wilson_ci(successes: int, total: int, z: float = 1.96) -> tuple[float, float]:
    if total <= 0:
        return 0.0, 0.0
    p = successes / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    margin = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total)) / denom
    return round(max(0.0, center - margin), 4), round(min(1.0, center + margin), 4)


def _z_for_alpha(alpha: float) -> float:
    if alpha <= 0.01:
        return 2.576
    if alpha <= 0.05:
        return 1.96
    if alpha <= 0.10:
        return 1.645
    return 1.282


def _z_for_power(power: float) -> float:
    if power >= 0.95:
        return 1.645
    if power >= 0.90:
        return 1.282
    if power >= 0.80:
        return 0.842
    return 0.524


def _count_constraint_markers(text: str) -> int:
    return len(re.findall(r"\b(?:must|never|always|do not|only|strictly|require|forbid)\b|必须|禁止|不得|仅限|严格", text, re.IGNORECASE))


def diff_prompts(prompt_a: str, prompt_b: str) -> dict[str, Any]:
    """Compare two prompt templates structurally and via unified line diff."""
    if not isinstance(prompt_a, str) or not isinstance(prompt_b, str):
        raise ValueError("prompt_a and prompt_b must be strings")

    lines_a = prompt_a.splitlines()
    lines_b = prompt_b.splitlines()
    unified = list(difflib.unified_diff(lines_a, lines_b, fromfile="prompt_a", tofile="prompt_b", lineterm=""))
    similarity = round(difflib.SequenceMatcher(None, prompt_a, prompt_b).ratio(), 4)

    vars_a = set(_extract_variables(prompt_a))
    vars_b = set(_extract_variables(prompt_b))
    heads_a = set(_extract_headings(prompt_a))
    heads_b = set(_extract_headings(prompt_b))

    toks_a = _estimate_tokens(prompt_a)
    toks_b = _estimate_tokens(prompt_b)
    cons_a = _count_constraint_markers(prompt_a)
    cons_b = _count_constraint_markers(prompt_b)

    added_lines = sum(1 for ln in unified if ln.startswith("+") and not ln.startswith("+++"))
    removed_lines = sum(1 for ln in unified if ln.startswith("-") and not ln.startswith("---"))

    warnings: list[str] = []
    if vars_a != vars_b:
        warnings.append("Template placeholder variables changed; verify runtime callers supply updated inputs.")
    if toks_b > toks_a * 1.5 and toks_b - toks_a >= 30:
        warnings.append("Variant prompt increases token length by more than 50%.")

    return {
        "plugin_id": PLUGIN_ID,
        "similarity_ratio": similarity,
        "tokens_a": toks_a,
        "tokens_b": toks_b,
        "token_delta": toks_b - toks_a,
        "added_lines": added_lines,
        "removed_lines": removed_lines,
        "variables_added": sorted(vars_b - vars_a),
        "variables_removed": sorted(vars_a - vars_b),
        "variables_shared": sorted(vars_a & vars_b),
        "headings_added": sorted(heads_b - heads_a),
        "headings_removed": sorted(heads_a - heads_b),
        "constraint_markers_delta": cons_b - cons_a,
        "warnings": warnings,
        "unified_diff": "\n".join(unified),
    }


def analyze_ab_binary(
    outcomes_a: list[bool],
    outcomes_b: list[bool],
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Compare paired pass/fail outcomes using McNemar test and Wilson intervals."""
    if not isinstance(outcomes_a, list) or not isinstance(outcomes_b, list):
        raise ValueError("outcomes_a and outcomes_b must be lists")
    if not outcomes_a or len(outcomes_a) != len(outcomes_b):
        raise ValueError("outcomes_a and outcomes_b must be non-empty lists of equal length")
    if not (0.0 < alpha < 0.5):
        raise ValueError("alpha must be between 0 and 0.5")

    n = len(outcomes_a)
    both_pass = 0
    both_fail = 0
    a_only = 0
    b_only = 0
    for a, b in zip(outcomes_a, outcomes_b):
        ba, bb = bool(a), bool(b)
        if ba and bb:
            both_pass += 1
        elif ba and not bb:
            a_only += 1
        elif not ba and bb:
            b_only += 1
        else:
            both_fail += 1

    pass_a = both_pass + a_only
    pass_b = both_pass + b_only
    rate_a = pass_a / n
    rate_b = pass_b / n
    discordant = a_only + b_only

    if discordant > 0:
        chi2 = ((abs(a_only - b_only) - 1.0) ** 2) / discordant if abs(a_only - b_only) >= 1 else 0.0
        z_stat = math.sqrt(chi2)
        p_value = _two_sided_p_from_z(z_stat)
    else:
        chi2 = 0.0
        p_value = 1.0

    significant = p_value < alpha
    winner = "tie"
    if significant:
        winner = "b" if rate_b > rate_a else "a"

    z_ci = _z_for_alpha(alpha)
    return {
        "plugin_id": PLUGIN_ID,
        "sample_size": n,
        "rate_a": round(rate_a, 4),
        "rate_b": round(rate_b, 4),
        "absolute_lift": round(rate_b - rate_a, 4),
        "relative_lift": round((rate_b - rate_a) / rate_a, 4) if rate_a > 0 else None,
        "wilson_ci_a": list(_wilson_ci(pass_a, n, z_ci)),
        "wilson_ci_b": list(_wilson_ci(pass_b, n, z_ci)),
        "contingency": {"both_pass": both_pass, "a_only": a_only, "b_only": b_only, "both_fail": both_fail},
        "mcnemar_chi2": round(chi2, 4),
        "p_value_approx": round(p_value, 4),
        "alpha": alpha,
        "significant": significant,
        "winner": winner,
    }


def analyze_ab_scores(
    scores_a: list[float],
    scores_b: list[float],
    bootstrap_rounds: int = 1000,
    alpha: float = 0.05,
    seed: int = 42,
) -> dict[str, Any]:
    """Compare continuous scores via Welch t-test, Cohen's d, and paired bootstrap CI."""
    if not isinstance(scores_a, list) or not isinstance(scores_b, list) or len(scores_a) < 2 or len(scores_b) < 2:
        raise ValueError("scores_a and scores_b must contain at least 2 numeric values each")
    if bootstrap_rounds < 50:
        raise ValueError("bootstrap_rounds must be at least 50")

    fa = [float(x) for x in scores_a]
    fb = [float(x) for x in scores_b]
    mean_a = statistics.mean(fa)
    mean_b = statistics.mean(fb)
    var_a = statistics.variance(fa)
    var_b = statistics.variance(fb)
    na, nb = len(fa), len(fb)

    se = math.sqrt((var_a / na) + (var_b / nb))
    if se > 0:
        t_stat = (mean_b - mean_a) / se
        p_value = _two_sided_p_from_z(t_stat)
    else:
        t_stat = 0.0
        p_value = 1.0 if mean_a == mean_b else 0.0

    pooled_var = (((na - 1) * var_a) + ((nb - 1) * var_b)) / max(1, na + nb - 2)
    pooled_sd = math.sqrt(max(0.0, pooled_var))
    cohens_d = ((mean_b - mean_a) / pooled_sd) if pooled_sd > 0 else 0.0

    paired_ci: list[float] | None = None
    if na == nb:
        diffs = [b - a for a, b in zip(fa, fb)]
        rng = random.Random(seed)
        boot_means = []
        for _ in range(bootstrap_rounds):
            sample = [diffs[rng.randrange(na)] for _ in range(na)]
            boot_means.append(sum(sample) / na)
        boot_means.sort()
        lo_idx = max(0, int((alpha / 2.0) * bootstrap_rounds))
        hi_idx = min(bootstrap_rounds - 1, int((1.0 - alpha / 2.0) * bootstrap_rounds))
        paired_ci = [round(boot_means[lo_idx], 4), round(boot_means[hi_idx], 4)]

    significant = p_value < alpha
    winner = "tie"
    if significant:
        winner = "b" if mean_b > mean_a else "a"

    return {
        "plugin_id": PLUGIN_ID,
        "count_a": na,
        "count_b": nb,
        "mean_a": round(mean_a, 4),
        "mean_b": round(mean_b, 4),
        "mean_delta": round(mean_b - mean_a, 4),
        "welch_t": round(t_stat, 4),
        "p_value_approx": round(p_value, 4),
        "cohens_d": round(cohens_d, 4),
        "paired_bootstrap_ci": paired_ci,
        "alpha": alpha,
        "significant": significant,
        "winner": winner,
    }


def estimate_sample_size(
    baseline_rate: float,
    mde: float,
    alpha: float = 0.05,
    power: float = 0.8,
) -> dict[str, Any]:
    """Compute required sample size per variant using normal approximation."""
    if not (0.0 < baseline_rate < 1.0):
        raise ValueError("baseline_rate must be in (0, 1)")
    if not (0.0 < mde < 1.0):
        raise ValueError("mde must be in (0, 1)")
    p1 = baseline_rate
    p2 = min(0.999, baseline_rate + mde)
    eff = p2 - p1
    z_alpha = _z_for_alpha(alpha)
    z_beta = _z_for_power(power)
    p_bar = (p1 + p2) / 2.0
    num = (z_alpha * math.sqrt(2.0 * p_bar * (1.0 - p_bar)) + z_beta * math.sqrt(p1 * (1.0 - p1) + p2 * (1.0 - p2))) ** 2
    per_variant = max(1, int(math.ceil(num / (eff * eff))))
    return {
        "plugin_id": PLUGIN_ID,
        "baseline_rate": round(p1, 4),
        "target_rate": round(p2, 4),
        "mde": round(eff, 4),
        "alpha": alpha,
        "power": power,
        "samples_per_variant": per_variant,
        "total_samples": per_variant * 2,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "diff_prompts":
        return diff_prompts(prompt_a=args["prompt_a"], prompt_b=args["prompt_b"])
    if name == "analyze_ab_binary":
        return analyze_ab_binary(
            outcomes_a=args["outcomes_a"],
            outcomes_b=args["outcomes_b"],
            alpha=float(args.get("alpha", 0.05)),
        )
    if name == "analyze_ab_scores":
        return analyze_ab_scores(
            scores_a=args["scores_a"],
            scores_b=args["scores_b"],
            bootstrap_rounds=int(args.get("bootstrap_rounds", 1000)),
            alpha=float(args.get("alpha", 0.05)),
            seed=int(args.get("seed", 42)),
        )
    if name == "estimate_sample_size":
        return estimate_sample_size(
            baseline_rate=float(args["baseline_rate"]),
            mde=float(args["mde"]),
            alpha=float(args.get("alpha", 0.05)),
            power=float(args.get("power", 0.8)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Prompt Variant A/B Diff & Stat Analyzer CLI")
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
