"""LLM-as-a-Judge position bias, verbosity bias, human calibration, and score drift analyzer."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-eval-rubric-calib"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "measure_position_bias",
        "description": "Compute A/B swap consistency rate and first- vs second-position bias for an LLM judge.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pairs": {"type": "array", "items": {"type": "object"}, "description": "List of {id, orig, swapped} with 'a', 'b', or 'tie'."},
            },
            "required": ["pairs"],
        },
    },
    {
        "name": "measure_verbosity_bias",
        "description": "Compute correlation between candidate length delta and judge preference.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "comparisons": {"type": "array", "items": {"type": "object"}, "description": "List of {len_a, len_b, winner, human_winner}."},
            },
            "required": ["comparisons"],
        },
    },
    {
        "name": "calibrate_against_human",
        "description": "Calibrate judge numeric scores against human golden scores (MAE, RMSE, Pearson r, linear fit).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "judge_scores": {"type": "array", "items": {"type": "number"}},
                "human_scores": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["judge_scores", "human_scores"],
        },
    },
    {
        "name": "detect_score_drift",
        "description": "Detect mean score shift and rank correlation drift between two judge versions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_scores": {"type": "array", "items": {"type": "number"}},
                "candidate_scores": {"type": "array", "items": {"type": "number"}},
                "max_mean_shift": {"type": "number", "default": 0.25},
            },
            "required": ["baseline_scores", "candidate_scores"],
        },
    },
]


def _pearson(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    mx = statistics.mean(xs)
    my = statistics.mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    return (num / (dx * dy)) if (dx > 0 and dy > 0) else 0.0


def measure_position_bias(pairs: list[dict[str, Any]]) -> dict[str, Any]:
    """Quantify A/B swap consistency and position preference bias."""
    if not isinstance(pairs, list) or not pairs:
        raise ValueError("pairs must be a non-empty list")

    consistent = 0
    first_slot_bias = 0
    second_slot_bias = 0
    inconsistent_ids = []

    for idx, p in enumerate(pairs):
        pid = str(p.get("id", f"p_{idx + 1}"))
        orig = str(p["orig"]).lower()
        swapped = str(p["swapped"]).lower()
        # If winner is 'a' in orig (slot 1) and 'b' in swapped (also slot 1 -> original A moved to slot 2):
        # Consistent swap flips 'a' <-> 'b' and keeps 'tie' as 'tie'.
        if (orig == "a" and swapped == "b") or (orig == "b" and swapped == "a") or (orig == "tie" and swapped == "tie"):
            consistent += 1
        else:
            inconsistent_ids.append(pid)
            if orig == "a" and swapped == "a":
                first_slot_bias += 1
            elif orig == "b" and swapped == "b":
                second_slot_bias += 1

    n = len(pairs)
    consistency_rate = round(consistent / n, 4)
    net_bias = round((first_slot_bias - second_slot_bias) / n, 4)
    severity = "low" if consistency_rate >= 0.85 else ("medium" if consistency_rate >= 0.65 else "high")

    return {
        "plugin_id": PLUGIN_ID,
        "pair_count": n,
        "consistent_count": consistent,
        "consistency_rate": consistency_rate,
        "first_slot_bias_count": first_slot_bias,
        "second_slot_bias_count": second_slot_bias,
        "net_position_bias": net_bias,
        "bias_severity": severity,
        "inconsistent_ids": inconsistent_ids,
    }


def measure_verbosity_bias(comparisons: list[dict[str, Any]]) -> dict[str, Any]:
    """Measure whether longer outputs systematically receive higher judge preference."""
    if not isinstance(comparisons, list) or not comparisons:
        raise ValueError("comparisons must be a non-empty list")

    len_deltas = []
    outcomes = []
    longer_wins = 0
    shorter_wins = 0
    human_disagree_favored_longer = 0

    for comp in comparisons:
        la = float(comp["len_a"])
        lb = float(comp["len_b"])
        winner = str(comp["winner"]).lower()
        len_deltas.append(la - lb)
        outcomes.append(1.0 if winner == "a" else (-1.0 if winner == "b" else 0.0))

        if (la > lb and winner == "a") or (lb > la and winner == "b"):
            longer_wins += 1
            if comp.get("human_winner") and str(comp["human_winner"]).lower() != winner:
                human_disagree_favored_longer += 1
        elif (la < lb and winner == "a") or (lb < la and winner == "b"):
            shorter_wins += 1

    corr = round(_pearson(len_deltas, outcomes), 4)
    decisive = max(1, longer_wins + shorter_wins)
    longer_win_rate = round(longer_wins / decisive, 4)
    flagged = abs(corr) >= 0.35 or longer_win_rate >= 0.7

    return {
        "plugin_id": PLUGIN_ID,
        "comparison_count": len(comparisons),
        "length_preference_correlation": corr,
        "longer_wins": longer_wins,
        "shorter_wins": shorter_wins,
        "longer_win_rate": longer_win_rate,
        "human_disagreements_favoring_longer": human_disagree_favored_longer,
        "verbosity_bias_detected": flagged,
    }


def calibrate_against_human(judge_scores: list[float], human_scores: list[float]) -> dict[str, Any]:
    """Compute calibration metrics and linear rescaling parameters against human labels."""
    if not isinstance(judge_scores, list) or not isinstance(human_scores, list):
        raise ValueError("judge_scores and human_scores must be lists")
    if len(judge_scores) < 2 or len(judge_scores) != len(human_scores):
        raise ValueError("judge_scores and human_scores must be equal-length lists of at least 2 items")

    js = [float(x) for x in judge_scores]
    hs = [float(x) for x in human_scores]
    n = len(js)
    diffs = [j - h for j, h in zip(js, hs)]
    mae = sum(abs(d) for d in diffs) / n
    rmse = math.sqrt(sum(d * d for d in diffs) / n)
    mean_bias = sum(diffs) / n
    r_val = _pearson(js, hs)

    mj = statistics.mean(js)
    mh = statistics.mean(hs)
    var_j = sum((j - mj) ** 2 for j in js)
    slope = (sum((j - mj) * (h - mh) for j, h in zip(js, hs)) / var_j) if var_j > 0 else 1.0
    intercept = mh - slope * mj

    return {
        "plugin_id": PLUGIN_ID,
        "count": n,
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "mean_bias": round(mean_bias, 4),
        "pearson_r": round(r_val, 4),
        "bias_direction": "lenient" if mean_bias > 0.1 else ("harsh" if mean_bias < -0.1 else "balanced"),
        "calibration_fit": {"slope": round(slope, 4), "intercept": round(intercept, 4)},
    }


def detect_score_drift(
    baseline_scores: list[float],
    candidate_scores: list[float],
    max_mean_shift: float = 0.25,
) -> dict[str, Any]:
    """Compare two judge score runs on the same items for mean shift and correlation drift."""
    if not isinstance(baseline_scores, list) or not isinstance(candidate_scores, list):
        raise ValueError("score inputs must be lists")
    if len(baseline_scores) < 2 or len(baseline_scores) != len(candidate_scores):
        raise ValueError("baseline_scores and candidate_scores must have equal length >= 2")

    bs = [float(x) for x in baseline_scores]
    cs = [float(x) for x in candidate_scores]
    mean_b = statistics.mean(bs)
    mean_c = statistics.mean(cs)
    shift = mean_c - mean_b
    corr = _pearson(bs, cs)
    drifted = abs(shift) > max_mean_shift or corr < 0.75

    return {
        "plugin_id": PLUGIN_ID,
        "count": len(bs),
        "baseline_mean": round(mean_b, 4),
        "candidate_mean": round(mean_c, 4),
        "mean_shift": round(shift, 4),
        "pearson_r": round(corr, 4),
        "drift_detected": drifted,
        "verdict": "recalibrate" if drifted else "stable",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "measure_position_bias":
        return measure_position_bias(pairs=args["pairs"])
    if name == "measure_verbosity_bias":
        return measure_verbosity_bias(comparisons=args["comparisons"])
    if name == "calibrate_against_human":
        return calibrate_against_human(judge_scores=args["judge_scores"], human_scores=args["human_scores"])
    if name == "detect_score_drift":
        return detect_score_drift(
            baseline_scores=args["baseline_scores"],
            candidate_scores=args["candidate_scores"],
            max_mean_shift=float(args.get("max_mean_shift", 0.25)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="LLM-as-a-Judge Rubric & Bias Calibrator CLI")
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
