"""Billing Anomaly Threshold & Alert Tuner (superai-cost-alert-tuning).

Pure Python 3.12 stdlib MCP plugin backtesting absolute, percent-jump,
seasonal-baseline, and hybrid billing alert rules to minimize false alarms
while preserving spike recall.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-cost-alert-tuning"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "backtest_alert_rule",
        "description": (
            "Backtest a billing alert rule against a historical spend series and "
            "labeled anomaly indices, returning TP/FP/FN, precision, recall, and F1."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "series": {"type": "array", "items": {"type": "number"}},
                "labeled_anomalies": {"type": "array", "items": {"type": "integer"}},
                "rule_type": {
                    "type": "string",
                    "enum": ["absolute_usd", "percent_jump", "seasonal_baseline", "hybrid_and"],
                    "default": "percent_jump",
                },
                "threshold": {"type": "number", "minimum": 0},
                "min_delta_usd": {"type": "number", "minimum": 0, "default": 0.0},
                "lookback_window": {"type": "integer", "minimum": 1, "default": 7},
                "cooldown_steps": {"type": "integer", "minimum": 0, "default": 0},
            },
            "required": ["series", "labeled_anomalies", "threshold"],
        },
    },
    {
        "name": "sweep_optimal_threshold",
        "description": (
            "Sweep candidate thresholds for a rule family to find the optimal "
            "setting maximizing F1 subject to a minimum recall target."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "series": {"type": "array", "items": {"type": "number"}},
                "labeled_anomalies": {"type": "array", "items": {"type": "integer"}},
                "rule_type": {
                    "type": "string",
                    "enum": ["absolute_usd", "percent_jump", "seasonal_baseline", "hybrid_and"],
                    "default": "percent_jump",
                },
                "candidate_thresholds": {"type": "array", "items": {"type": "number"}},
                "min_recall": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.7},
                "min_delta_usd": {"type": "number", "minimum": 0, "default": 0.0},
            },
            "required": ["series", "labeled_anomalies"],
        },
    },
    {
        "name": "compare_rule_families",
        "description": (
            "Benchmark absolute_usd, percent_jump, seasonal_baseline, and hybrid_and "
            "alert rules on the same historical spend trace."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "series": {"type": "array", "items": {"type": "number"}},
                "labeled_anomalies": {"type": "array", "items": {"type": "integer"}},
                "min_recall": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.7},
            },
            "required": ["series", "labeled_anomalies"],
        },
    },
    {
        "name": "recommend_alert_config",
        "description": (
            "Automatically tune billing alert rules and emit a ready-to-apply "
            "alert configuration JSON with noise-reduction guidance."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "series": {"type": "array", "items": {"type": "number"}},
                "labeled_anomalies": {"type": "array", "items": {"type": "integer"}},
                "min_recall": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.8},
            },
            "required": ["series", "labeled_anomalies"],
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    return out


def backtest_alert_rule(
    series: list[float],
    labeled_anomalies: list[int],
    threshold: float,
    rule_type: str = "percent_jump",
    min_delta_usd: float = 0.0,
    lookback_window: int = 7,
    cooldown_steps: int = 0,
) -> dict[str, Any]:
    """Replay a billing alert rule against historical spend and labeled anomalies."""
    if not isinstance(series, list) or len(series) < 2:
        raise ValueError("'series' must contain at least 2 numeric values.")
    if rule_type not in {"absolute_usd", "percent_jump", "seasonal_baseline", "hybrid_and"}:
        raise ValueError(f"Unsupported rule_type: {rule_type!r}.")
    vals = [_num(v, f"series[{i}]", minimum=0.0) for i, v in enumerate(series)]
    thresh = _num(threshold, "threshold", minimum=0.0)
    min_d = _num(min_delta_usd, "min_delta_usd", minimum=0.0)
    win = max(1, int(lookback_window))
    cooldown = max(0, int(cooldown_steps))
    truth = {int(i) for i in labeled_anomalies if 0 <= int(i) < len(vals)}

    triggered: list[int] = []
    suppressed = 0
    last_alert_idx: int | None = None

    for idx in range(len(vals)):
        cur = vals[idx]
        hit = False
        if rule_type == "absolute_usd":
            hit = cur > thresh
        elif rule_type == "percent_jump":
            if idx > 0:
                prev = vals[idx - 1]
                delta = cur - prev
                pct = (delta / prev * 100.0) if prev > 1e-9 else (100.0 if delta > 0 else 0.0)
                hit = pct >= thresh and delta >= min_d
        elif rule_type == "seasonal_baseline":
            if idx >= 1:
                hist = vals[max(0, idx - win) : idx]
                med = statistics.median(hist)
                delta = cur - med
                pct = (delta / med * 100.0) if med > 1e-9 else (100.0 if delta > 0 else 0.0)
                hit = pct >= thresh and delta >= min_d
        else:  # hybrid_and: percent jump above seasonal median AND minimum USD delta
            if idx >= 1:
                hist = vals[max(0, idx - win) : idx]
                med = statistics.median(hist)
                delta = cur - med
                pct = (delta / med * 100.0) if med > 1e-9 else (100.0 if delta > 0 else 0.0)
                hit = pct >= thresh and delta >= max(min_d, med * 0.25)

        if hit:
            if last_alert_idx is not None and (idx - last_alert_idx) <= cooldown:
                suppressed += 1
            else:
                triggered.append(idx)
                last_alert_idx = idx

    pred = set(triggered)
    tp = len(pred & truth)
    fp = len(pred - truth)
    fn = len(truth - pred)
    precision = (tp / (tp + fp)) if (tp + fp) > 0 else (1.0 if fn == 0 else 0.0)
    recall = (tp / (tp + fn)) if (tp + fn) > 0 else 1.0
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "rule_type": rule_type,
        "threshold": round(thresh, 4),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "suppressed_by_cooldown": suppressed,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "alert_rate_pct": round((len(triggered) / len(vals)) * 100.0, 2),
        "triggered_indices": triggered,
    }


def _default_candidates(series: list[float], rule_type: str) -> list[float]:
    if rule_type == "absolute_usd":
        lo = min(series)
        hi = max(series)
        step = max(1.0, (hi - lo) / 10.0)
        return [round(lo + step * i, 2) for i in range(1, 10)]
    return [15.0, 25.0, 35.0, 50.0, 75.0, 100.0, 150.0, 200.0]


def sweep_optimal_threshold(
    series: list[float],
    labeled_anomalies: list[int],
    rule_type: str = "percent_jump",
    candidate_thresholds: list[float] | None = None,
    min_recall: float = 0.7,
    min_delta_usd: float = 0.0,
) -> dict[str, Any]:
    """Find the threshold maximizing F1 while respecting min_recall."""
    candidates = _default_candidates(series, rule_type) if candidate_thresholds is None else candidate_thresholds
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("'candidate_thresholds' must be non-empty.")

    results: list[dict[str, Any]] = []
    for t in candidates:
        res = backtest_alert_rule(
            series=series,
            labeled_anomalies=labeled_anomalies,
            threshold=float(t),
            rule_type=rule_type,
            min_delta_usd=min_delta_usd,
        )
        results.append(res)

    meeting = [r for r in results if r["recall"] >= min_recall]
    pool = meeting if meeting else results
    pool.sort(key=lambda r: (r["f1"], r["precision"], r["recall"], -r["fp"]), reverse=True)
    best = pool[0]

    return {
        "plugin_id": PLUGIN_ID,
        "rule_type": rule_type,
        "min_recall_target": min_recall,
        "meets_recall_target": bool(meeting),
        "best_threshold": best["threshold"],
        "best_metrics": {
            "precision": best["precision"],
            "recall": best["recall"],
            "f1": best["f1"],
            "tp": best["tp"],
            "fp": best["fp"],
            "fn": best["fn"],
        },
        "sweep": [
            {"threshold": r["threshold"], "precision": r["precision"], "recall": r["recall"], "f1": r["f1"], "fp": r["fp"]}
            for r in results
        ],
    }


def compare_rule_families(
    series: list[float],
    labeled_anomalies: list[int],
    min_recall: float = 0.7,
) -> dict[str, Any]:
    """Compare all four billing alert rule families on the same trace."""
    families = ["absolute_usd", "percent_jump", "seasonal_baseline", "hybrid_and"]
    comparison: list[dict[str, Any]] = []
    for fam in families:
        tuned = sweep_optimal_threshold(series, labeled_anomalies, rule_type=fam, min_recall=min_recall)
        comparison.append(
            {
                "rule_type": fam,
                "best_threshold": tuned["best_threshold"],
                "meets_recall_target": tuned["meets_recall_target"],
                **tuned["best_metrics"],
            }
        )
    comparison.sort(key=lambda r: (r["meets_recall_target"], r["f1"], r["precision"]), reverse=True)
    return {
        "plugin_id": PLUGIN_ID,
        "recommended_family": comparison[0]["rule_type"],
        "comparison": comparison,
    }


def recommend_alert_config(
    series: list[float],
    labeled_anomalies: list[int],
    min_recall: float = 0.8,
) -> dict[str, Any]:
    """Generate a ready-to-apply tuned billing alert configuration."""
    comp = compare_rule_families(series, labeled_anomalies, min_recall=min_recall)
    winner = comp["comparison"][0]
    med = statistics.median(_num(v, "series") for v in series)
    suggested_min_delta = round(max(1.0, med * 0.15), 2)

    notes = [
        f"Selected '{winner['rule_type']}' at threshold {winner['best_threshold']} (F1={winner['f1']}, precision={winner['precision']}, recall={winner['recall']})."
    ]
    if winner["fp"] > 0:
        notes.append(f"Add min_delta_usd={suggested_min_delta} or cooldown_steps=1 to suppress remaining false alarms.")
    else:
        notes.append("Zero false positives observed on the historical sample.")

    return {
        "plugin_id": PLUGIN_ID,
        "alert_config": {
            "rule_type": winner["rule_type"],
            "threshold": winner["best_threshold"],
            "min_delta_usd": suggested_min_delta,
            "lookback_window": 7,
            "cooldown_steps": 1 if winner["fp"] > 0 else 0,
        },
        "expected_metrics": winner,
        "tuning_notes": notes,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "backtest_alert_rule":
        return backtest_alert_rule(
            series=args.get("series", []),
            labeled_anomalies=args.get("labeled_anomalies", []),
            threshold=args.get("threshold", 50.0),
            rule_type=str(args.get("rule_type", "percent_jump")),
            min_delta_usd=float(args.get("min_delta_usd", 0.0)),
            lookback_window=int(args.get("lookback_window", 7)),
            cooldown_steps=int(args.get("cooldown_steps", 0)),
        )
    if name == "sweep_optimal_threshold":
        return sweep_optimal_threshold(
            series=args.get("series", []),
            labeled_anomalies=args.get("labeled_anomalies", []),
            rule_type=str(args.get("rule_type", "percent_jump")),
            candidate_thresholds=args.get("candidate_thresholds"),
            min_recall=float(args.get("min_recall", 0.7)),
            min_delta_usd=float(args.get("min_delta_usd", 0.0)),
        )
    if name == "compare_rule_families":
        return compare_rule_families(
            series=args.get("series", []),
            labeled_anomalies=args.get("labeled_anomalies", []),
            min_recall=float(args.get("min_recall", 0.7)),
        )
    if name == "recommend_alert_config":
        return recommend_alert_config(
            series=args.get("series", []),
            labeled_anomalies=args.get("labeled_anomalies", []),
            min_recall=float(args.get("min_recall", 0.8)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Billing Anomaly Threshold & Alert Tuner CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
