"""Offline LLM A/B experiment power-analysis and sample-size planner."""

from __future__ import annotations

import argparse
import json
import math
from statistics import NormalDist
import sys
from typing import Any

PLUGIN_ID = "superai-prompt-ab-design"
_NORM = NormalDist()

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_sample_size",
        "description": "Estimate required sample size for paired or unpaired proportion/continuous LLM evals.",
        "inputSchema": {
            "type": "object",
            "required": ["mde"],
            "properties": {
                "metric_type": {"type": "string", "default": "proportion"},
                "baseline_rate": {"type": "number", "default": 0.5},
                "std_dev": {"type": "number", "default": 1.0},
                "mde": {"type": "number"},
                "alpha": {"type": "number", "default": 0.05},
                "power": {"type": "number", "default": 0.8},
                "paired": {"type": "boolean", "default": False},
                "correlation": {"type": "number", "default": 0.0},
                "two_sided": {"type": "boolean", "default": True},
                "num_variants": {"type": "integer", "default": 1},
            },
        },
    },
    {
        "name": "calc_mde",
        "description": "Compute minimum detectable effect (MDE) for a fixed sample size, alpha, and power.",
        "inputSchema": {
            "type": "object",
            "required": ["sample_size"],
            "properties": {
                "sample_size": {"type": "integer"},
                "metric_type": {"type": "string", "default": "proportion"},
                "baseline_rate": {"type": "number", "default": 0.5},
                "std_dev": {"type": "number", "default": 1.0},
                "alpha": {"type": "number", "default": 0.05},
                "power": {"type": "number", "default": 0.8},
                "paired": {"type": "boolean", "default": False},
                "correlation": {"type": "number", "default": 0.0},
                "two_sided": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "adjust_multiple_hypotheses",
        "description": "Apply Bonferroni, Holm-Bonferroni, or Benjamini-Hochberg FDR p-value adjustment.",
        "inputSchema": {
            "type": "object",
            "required": ["p_values"],
            "properties": {
                "p_values": {"type": "array", "items": {"type": "number"}},
                "labels": {"type": "array", "items": {"type": "string"}},
                "method": {"type": "string", "default": "holm"},
                "alpha": {"type": "number", "default": 0.05},
            },
        },
    },
    {
        "name": "plan_sequential_bounds",
        "description": "Compute O'Brien-Fleming or Pocock-style sequential stopping bounds across K looks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "num_looks": {"type": "integer", "default": 4},
                "alpha": {"type": "number", "default": 0.05},
                "spending": {"type": "string", "default": "obrien_fleming"},
                "total_samples": {"type": "integer"},
            },
        },
    },
]


def _z_scores(alpha: float, power: float, two_sided: bool) -> tuple[float, float]:
    if not (0.0 < alpha < 1.0):
        raise ValueError("'alpha' must be within (0, 1).")
    if not (0.0 < power < 1.0):
        raise ValueError("'power' must be within (0, 1).")
    tail = (alpha / 2.0) if two_sided else alpha
    z_alpha = _NORM.inv_cdf(1.0 - tail)
    z_beta = _NORM.inv_cdf(power)
    return z_alpha, z_beta


def _tool_estimate_sample_size(args: dict[str, Any]) -> dict[str, Any]:
    metric_type = str(args.get("metric_type", "proportion")).strip().lower()
    if metric_type not in ("proportion", "continuous"):
        raise ValueError("'metric_type' must be 'proportion' or 'continuous'.")
    mde = abs(float(args["mde"]))
    if mde <= 0:
        raise ValueError("'mde' must be non-zero.")
    alpha = float(args.get("alpha", 0.05))
    power = float(args.get("power", 0.8))
    paired = bool(args.get("paired", False))
    corr = float(args.get("correlation", 0.0))
    if not (-0.99 <= corr <= 0.99):
        raise ValueError("'correlation' must be within [-0.99, 0.99].")
    two_sided = bool(args.get("two_sided", True))
    num_variants = max(1, int(args.get("num_variants", 1)))
    adj_alpha = alpha / num_variants
    z_alpha, z_beta = _z_scores(adj_alpha, power, two_sided)

    if metric_type == "proportion":
        p1 = float(args.get("baseline_rate", 0.5))
        if not (0.0 < p1 < 1.0):
            raise ValueError("'baseline_rate' must be within (0, 1).")
        p2 = p1 + mde
        if not (0.0 < p2 < 1.0):
            p2 = p1 - mde
            if not (0.0 < p2 < 1.0):
                raise ValueError("'baseline_rate +/- mde' must remain inside (0, 1).")
        var_term = p1 * (1.0 - p1) + p2 * (1.0 - p2)
    else:
        sd = float(args.get("std_dev", 1.0))
        if sd <= 0:
            raise ValueError("'std_dev' must be > 0.")
        var_term = 2.0 * sd * sd

    if paired:
        var_term *= max(0.02, 1.0 - corr)
    n_per_arm = int(math.ceil((((z_alpha + z_beta) ** 2) * var_term) / (mde * mde)))
    total_evals = n_per_arm * (1 + num_variants)
    return {
        "metric_type": metric_type,
        "paired": paired,
        "mde": round(mde, 5),
        "nominal_alpha": alpha,
        "adjusted_alpha": round(adj_alpha, 6),
        "power": power,
        "z_alpha": round(z_alpha, 4),
        "z_beta": round(z_beta, 4),
        "required_per_arm": n_per_arm,
        "total_samples_all_arms": total_evals,
        "num_variants": num_variants,
    }


def _tool_calc_mde(args: dict[str, Any]) -> dict[str, Any]:
    n = int(args["sample_size"])
    if n < 2:
        raise ValueError("'sample_size' must be >= 2.")
    metric_type = str(args.get("metric_type", "proportion")).strip().lower()
    if metric_type not in ("proportion", "continuous"):
        raise ValueError("'metric_type' must be 'proportion' or 'continuous'.")
    alpha = float(args.get("alpha", 0.05))
    power = float(args.get("power", 0.8))
    paired = bool(args.get("paired", False))
    corr = float(args.get("correlation", 0.0))
    two_sided = bool(args.get("two_sided", True))
    z_alpha, z_beta = _z_scores(alpha, power, two_sided)

    if metric_type == "proportion":
        p1 = float(args.get("baseline_rate", 0.5))
        if not (0.0 < p1 < 1.0):
            raise ValueError("'baseline_rate' must be within (0, 1).")
        base_var = 2.0 * p1 * (1.0 - p1)
    else:
        sd = float(args.get("std_dev", 1.0))
        if sd <= 0:
            raise ValueError("'std_dev' must be > 0.")
        base_var = 2.0 * sd * sd

    if paired:
        base_var *= max(0.02, 1.0 - corr)
    mde = (z_alpha + z_beta) * math.sqrt(base_var / n)
    rel_pct = (mde / float(args.get("baseline_rate", 0.5)) * 100.0) if metric_type == "proportion" else None
    return {
        "sample_size": n,
        "metric_type": metric_type,
        "paired": paired,
        "alpha": alpha,
        "power": power,
        "mde_absolute": round(mde, 5),
        "mde_relative_pct": round(rel_pct, 2) if rel_pct is not None else None,
    }


def _tool_adjust_multiple_hypotheses(args: dict[str, Any]) -> dict[str, Any]:
    raw_p = args.get("p_values")
    if not isinstance(raw_p, list) or not raw_p:
        raise ValueError("'p_values' must be a non-empty array of probabilities.")
    pvals = [float(p) for p in raw_p]
    if any(not (0.0 <= p <= 1.0) for p in pvals):
        raise ValueError("All p_values must be within [0, 1].")
    method = str(args.get("method", "holm")).strip().lower()
    if method not in ("bonferroni", "holm", "bh_fdr"):
        raise ValueError("'method' must be 'bonferroni', 'holm', or 'bh_fdr'.")
    alpha = float(args.get("alpha", 0.05))
    if not (0.0 < alpha < 1.0):
        raise ValueError("'alpha' must be within (0, 1).")

    m = len(pvals)
    labels = args.get("labels") or [f"H{i + 1}" for i in range(m)]
    if len(labels) != m:
        raise ValueError("'labels' length must match 'p_values' length.")

    adjusted = [0.0] * m
    if method == "bonferroni":
        adjusted = [min(1.0, p * m) for p in pvals]
    elif method == "holm":
        order = sorted(range(m), key=lambda i: pvals[i])
        running_max = 0.0
        for rank, idx in enumerate(order):
            val = min(1.0, (m - rank) * pvals[idx])
            running_max = max(running_max, val)
            adjusted[idx] = running_max
    else:
        order = sorted(range(m), key=lambda i: pvals[i], reverse=True)
        running_min = 1.0
        for rev_pos, idx in enumerate(order):
            rank = m - rev_pos
            val = min(1.0, (m / rank) * pvals[idx])
            running_min = min(running_min, val)
            adjusted[idx] = running_min

    results = [
        {
            "label": str(labels[i]),
            "raw_p": round(pvals[i], 6),
            "adjusted_p": round(adjusted[i], 6),
            "reject_null": adjusted[i] <= alpha,
        }
        for i in range(m)
    ]
    return {
        "method": method,
        "alpha": alpha,
        "hypothesis_count": m,
        "significant_count": sum(1 for r in results if r["reject_null"]),
        "adjusted_p_values": [r["adjusted_p"] for r in results],
        "results": results,
    }


def _tool_plan_sequential_bounds(args: dict[str, Any]) -> dict[str, Any]:
    looks = int(args.get("num_looks", 4))
    alpha = float(args.get("alpha", 0.05))
    spending = str(args.get("spending", "obrien_fleming")).strip().lower()
    total_samples = args.get("total_samples")
    if looks < 1 or looks > 20:
        raise ValueError("'num_looks' must be within [1, 20].")
    if not (0.0 < alpha < 1.0):
        raise ValueError("'alpha' must be within (0, 1).")
    if spending not in ("obrien_fleming", "pocock"):
        raise ValueError("'spending' must be 'obrien_fleming' or 'pocock'.")

    z_final = _NORM.inv_cdf(1.0 - alpha / 2.0)
    bounds: list[dict[str, Any]] = []
    prev_spent = 0.0
    for k in range(1, looks + 1):
        frac = k / looks
        if spending == "obrien_fleming":
            # Lan-DeMets approximation to O'Brien-Fleming spending function
            cum_spent = 2.0 * (1.0 - _NORM.cdf(z_final / math.sqrt(frac)))
        else:
            cum_spent = alpha * math.log(1.0 + (math.e - 1.0) * frac)
        cum_spent = min(alpha, max(prev_spent, cum_spent))
        inc = max(1e-9, cum_spent - prev_spent)
        prev_spent = cum_spent
        z_crit = _NORM.inv_cdf(1.0 - inc / 2.0)
        entry: dict[str, Any] = {
            "look": k,
            "info_fraction": round(frac, 4),
            "incremental_alpha": round(inc, 6),
            "cumulative_alpha": round(cum_spent, 6),
            "z_critical_two_sided": round(z_crit, 4),
            "p_critical_two_sided": round(inc, 6),
        }
        if total_samples is not None:
            entry["cumulative_samples"] = int(round(int(total_samples) * frac))
        bounds.append(entry)

    return {
        "spending": spending,
        "num_looks": looks,
        "overall_alpha": alpha,
        "bounds": bounds,
    }


_DISPATCH = {
    "estimate_sample_size": _tool_estimate_sample_size,
    "calc_mde": _tool_calc_mde,
    "adjust_multiple_hypotheses": _tool_adjust_multiple_hypotheses,
    "plan_sequential_bounds": _tool_plan_sequential_bounds,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description="Prompt A/B Power Designer CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
