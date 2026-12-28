"""Statistical power, sample-size, MDE, and paired McNemar lab for LLM A/B prompt experiments."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-ab-power"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calc_sample_size",
        "description": "Compute required per-variant sample size for a two-proportion A/B prompt test.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_rate": {"type": "number"},
                "target_rate": {"type": "number"},
                "alpha": {"type": "number", "default": 0.05},
                "power": {"type": "number", "default": 0.8},
                "two_sided": {"type": "boolean", "default": True},
            },
            "required": ["baseline_rate", "target_rate"],
        },
    },
    {
        "name": "calc_mde",
        "description": "Compute minimum detectable effect (absolute and relative) for a fixed per-variant sample size.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_rate": {"type": "number"},
                "n_per_variant": {"type": "integer"},
                "alpha": {"type": "number", "default": 0.05},
                "power": {"type": "number", "default": 0.8},
                "two_sided": {"type": "boolean", "default": True},
            },
            "required": ["baseline_rate", "n_per_variant"],
        },
    },
    {
        "name": "calc_power",
        "description": "Calculate achieved statistical power for a given baseline, target rate, and sample size.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_rate": {"type": "number"},
                "target_rate": {"type": "number"},
                "n_per_variant": {"type": "integer"},
                "alpha": {"type": "number", "default": 0.05},
                "two_sided": {"type": "boolean", "default": True},
            },
            "required": ["baseline_rate", "target_rate", "n_per_variant"],
        },
    },
    {
        "name": "compare_paired_results",
        "description": "Run paired McNemar significance check and difference CI from discordant outcome counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "both_pass": {"type": "integer", "default": 0},
                "both_fail": {"type": "integer", "default": 0},
                "a_only_pass": {"type": "integer"},
                "b_only_pass": {"type": "integer"},
                "alpha": {"type": "number", "default": 0.05},
            },
            "required": ["a_only_pass", "b_only_pass"],
        },
    },
]


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _norm_ppf(p: float) -> float:
    # Acklam rational approximation accurate to ~1e-9 on (0, 1).
    if not (0.0 < p < 1.0):
        raise ValueError("probability must lie strictly between 0 and 1")
    a = [-3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02, 1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00]
    b = [-5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02, 6.680131188771972e01, -1.328068155288572e01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00, -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00, 3.754408661907416e00]
    p_low = 0.02425
    p_high = 1.0 - p_low
    if p < p_low:
        q = math.sqrt(-2.0 * math.log(p))
        num = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
        den = ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
        return num / den
    if p <= p_high:
        q = p - 0.5
        r = q * q
        num = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q
        den = (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)
        return num / den
    q = math.sqrt(-2.0 * math.log(1.0 - p))
    num = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
    den = ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    return -(num / den)


def _validate_rate(val: float, name: str) -> float:
    r = float(val)
    if not (0.0 < r < 1.0):
        raise ValueError(f"{name} must be strictly between 0 and 1")
    return r


def calc_sample_size(
    baseline_rate: float,
    target_rate: float,
    alpha: float = 0.05,
    power: float = 0.8,
    two_sided: bool = True,
) -> dict[str, Any]:
    """Calculate per-variant sample size for a two-proportion z-test."""
    p1 = _validate_rate(baseline_rate, "baseline_rate")
    p2 = _validate_rate(target_rate, "target_rate")
    a = _validate_rate(alpha, "alpha")
    pw = _validate_rate(power, "power")
    delta = abs(p2 - p1)
    if delta < 1e-6:
        raise ValueError("baseline_rate and target_rate must differ")

    z_alpha = _norm_ppf(1.0 - a / (2.0 if two_sided else 1.0))
    z_beta = _norm_ppf(pw)
    p_bar = 0.5 * (p1 + p2)
    term1 = z_alpha * math.sqrt(2.0 * p_bar * (1.0 - p_bar))
    term2 = z_beta * math.sqrt(p1 * (1.0 - p1) + p2 * (1.0 - p2))
    n_exact = ((term1 + term2) / delta) ** 2
    n_per = int(math.ceil(n_exact))
    return {
        "plugin_id": PLUGIN_ID,
        "baseline_rate": p1,
        "target_rate": p2,
        "absolute_delta": round(p2 - p1, 4),
        "relative_delta_pct": round(((p2 - p1) / p1) * 100.0, 2),
        "alpha": a,
        "power": pw,
        "two_sided": bool(two_sided),
        "n_per_variant": n_per,
        "total_samples": n_per * 2,
    }


def calc_power(
    baseline_rate: float,
    target_rate: float,
    n_per_variant: int,
    alpha: float = 0.05,
    two_sided: bool = True,
) -> dict[str, Any]:
    """Compute achieved statistical power for a fixed per-variant sample size."""
    p1 = _validate_rate(baseline_rate, "baseline_rate")
    p2 = _validate_rate(target_rate, "target_rate")
    a = _validate_rate(alpha, "alpha")
    n = int(n_per_variant)
    if n < 2:
        raise ValueError("n_per_variant must be >= 2")
    delta = abs(p2 - p1)
    p_bar = 0.5 * (p1 + p2)
    se0 = math.sqrt(2.0 * p_bar * (1.0 - p_bar) / n)
    se1 = math.sqrt((p1 * (1.0 - p1) + p2 * (1.0 - p2)) / n)
    z_alpha = _norm_ppf(1.0 - a / (2.0 if two_sided else 1.0))

    if se1 <= 0.0:
        achieved = 1.0 if delta > 0 else a
    else:
        upper = (delta - z_alpha * se0) / se1
        achieved = _norm_cdf(upper)
        if two_sided:
            lower = (-delta - z_alpha * se0) / se1
            achieved += _norm_cdf(lower)

    return {
        "plugin_id": PLUGIN_ID,
        "baseline_rate": p1,
        "target_rate": p2,
        "n_per_variant": n,
        "alpha": a,
        "two_sided": bool(two_sided),
        "achieved_power": round(min(1.0, max(0.0, achieved)), 4),
        "underpowered": achieved < 0.8,
    }


def calc_mde(
    baseline_rate: float,
    n_per_variant: int,
    alpha: float = 0.05,
    power: float = 0.8,
    two_sided: bool = True,
) -> dict[str, Any]:
    """Solve for minimum detectable positive lift given fixed sample size via bisection."""
    p1 = _validate_rate(baseline_rate, "baseline_rate")
    a = _validate_rate(alpha, "alpha")
    pw = _validate_rate(power, "power")
    n = int(n_per_variant)
    if n < 2:
        raise ValueError("n_per_variant must be >= 2")

    lo = 1e-4
    hi = min(1.0 - p1 - 1e-4, 0.99)
    if hi <= lo:
        raise ValueError("baseline_rate is too close to 1.0 for positive lift MDE")
    if calc_power(p1, p1 + hi, n, alpha=a, two_sided=two_sided)["achieved_power"] < pw:
        return {
            "plugin_id": PLUGIN_ID,
            "baseline_rate": p1,
            "n_per_variant": n,
            "alpha": a,
            "power": pw,
            "reachable": False,
            "mde_absolute": None,
            "mde_relative_pct": None,
        }

    for _ in range(40):
        mid = 0.5 * (lo + hi)
        if calc_power(p1, p1 + mid, n, alpha=a, two_sided=two_sided)["achieved_power"] >= pw:
            hi = mid
        else:
            lo = mid

    return {
        "plugin_id": PLUGIN_ID,
        "baseline_rate": p1,
        "n_per_variant": n,
        "alpha": a,
        "power": pw,
        "reachable": True,
        "mde_absolute": round(hi, 4),
        "mde_relative_pct": round((hi / p1) * 100.0, 2),
        "detectable_target_rate": round(p1 + hi, 4),
    }


def compare_paired_results(
    a_only_pass: int,
    b_only_pass: int,
    both_pass: int = 0,
    both_fail: int = 0,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Compute paired McNemar chi-square statistic, p-value, and difference CI."""
    b = int(a_only_pass)
    c = int(b_only_pass)
    bp = int(both_pass)
    bf = int(both_fail)
    if min(b, c, bp, bf) < 0:
        raise ValueError("counts must be non-negative integers")
    a = _validate_rate(alpha, "alpha")
    total = bp + bf + b + c
    if total <= 0:
        raise ValueError("total paired observations must be positive")

    disc = b + c
    if disc == 0:
        chi2 = 0.0
        p_val = 1.0
    else:
        # Continuity-corrected McNemar chi-square (df=1) using erfc identity.
        num = max(0.0, abs(c - b) - 1.0)
        chi2 = (num * num) / disc
        p_val = math.erfc(math.sqrt(chi2 / 2.0))

    diff = (c - b) / total
    se = math.sqrt(max(0.0, (b + c) / total - diff * diff) / total)
    z = _norm_ppf(1.0 - a / 2.0)
    ci_low = max(-1.0, diff - z * se)
    ci_high = min(1.0, diff + z * se)
    return {
        "plugin_id": PLUGIN_ID,
        "total_items": total,
        "discordant_items": disc,
        "rate_a": round((bp + b) / total, 4),
        "rate_b": round((bp + c) / total, 4),
        "rate_diff_b_minus_a": round(diff, 4),
        "diff_ci": [round(ci_low, 4), round(ci_high, 4)],
        "mcnemar_chi2": round(chi2, 4),
        "p_value": round(p_val, 6),
        "significant": p_val < a,
        "winner": ("variant_b" if c > b else "variant_a") if p_val < a else "inconclusive",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "calc_sample_size":
        return calc_sample_size(
            baseline_rate=float(args["baseline_rate"]),
            target_rate=float(args["target_rate"]),
            alpha=float(args.get("alpha", 0.05)),
            power=float(args.get("power", 0.8)),
            two_sided=bool(args.get("two_sided", True)),
        )
    if name == "calc_mde":
        return calc_mde(
            baseline_rate=float(args["baseline_rate"]),
            n_per_variant=int(args["n_per_variant"]),
            alpha=float(args.get("alpha", 0.05)),
            power=float(args.get("power", 0.8)),
            two_sided=bool(args.get("two_sided", True)),
        )
    if name == "calc_power":
        return calc_power(
            baseline_rate=float(args["baseline_rate"]),
            target_rate=float(args["target_rate"]),
            n_per_variant=int(args["n_per_variant"]),
            alpha=float(args.get("alpha", 0.05)),
            two_sided=bool(args.get("two_sided", True)),
        )
    if name == "compare_paired_results":
        return compare_paired_results(
            a_only_pass=int(args["a_only_pass"]),
            b_only_pass=int(args["b_only_pass"]),
            both_pass=int(args.get("both_pass", 0)),
            both_fail=int(args.get("both_fail", 0)),
            alpha=float(args.get("alpha", 0.05)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Eval Sample-Size & Statistical Power Lab CLI")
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
