"""Pure-stdlib benchmark score time-series drift and change-point detector."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-eval-drift-monitor"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_drift",
        "description": "Run CUSUM, Page-Hinkley, and rolling z-shift drift detection on an eval score series.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scores": {"type": "array", "items": {"type": "number"}},
                "baseline_count": {"type": "integer"},
                "direction": {"type": "string", "enum": ["drop", "rise", "both"]},
                "window": {"type": "integer"},
                "z_threshold": {"type": "number"},
            },
            "required": ["scores"],
        },
    },
    {
        "name": "cusum_test",
        "description": "Compute CUSUM upper/lower statistics and change-point alarms on a numeric series.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scores": {"type": "array", "items": {"type": "number"}},
                "baseline_count": {"type": "integer"},
                "slack_k": {"type": "number"},
                "threshold_h": {"type": "number"},
            },
            "required": ["scores"],
        },
    },
    {
        "name": "page_hinkley_test",
        "description": "Run Page-Hinkley sequential change-point detection for gradual eval drift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scores": {"type": "array", "items": {"type": "number"}},
                "delta": {"type": "number"},
                "threshold": {"type": "number"},
                "direction": {"type": "string", "enum": ["drop", "rise"]},
            },
            "required": ["scores"],
        },
    },
    {
        "name": "slice_regression_audit",
        "description": "Compare baseline vs candidate eval scores grouped by tag slice and emit rollback verdict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "array", "items": {"type": "object"}},
                "candidate": {"type": "array", "items": {"type": "object"}},
                "drop_warn": {"type": "number"},
                "drop_rollback": {"type": "number"},
            },
            "required": ["baseline", "candidate"],
        },
    },
]


def _validate_scores(scores: list[Any], min_len: int = 3) -> list[float]:
    if not isinstance(scores, list) or len(scores) < min_len:
        raise ValueError(f"scores must be a list of at least {min_len} numbers")
    return [float(x) for x in scores]


def _baseline_stats(vals: list[float], baseline_count: int) -> tuple[float, float]:
    base = vals[:baseline_count]
    mu = statistics.mean(base)
    if len(base) >= 2:
        sd = statistics.stdev(base)
    else:
        sd = 0.0
    # Guard zero-variance baselines with a tiny floor relative to mean magnitude.
    sd_floor = max(1e-4, abs(mu) * 0.01)
    return mu, max(sd, sd_floor)


def cusum_test(
    scores: list[float],
    baseline_count: int | None = None,
    slack_k: float = 0.5,
    threshold_h: float = 4.0,
) -> dict[str, Any]:
    """Compute standardized two-sided CUSUM control statistics."""
    vals = _validate_scores(scores, min_len=3)
    if slack_k < 0 or threshold_h <= 0:
        raise ValueError("slack_k must be >= 0 and threshold_h > 0")
    bcount = baseline_count if baseline_count is not None else max(2, len(vals) // 3)
    if bcount < 2 or bcount >= len(vals):
        raise ValueError("baseline_count must be between 2 and len(scores) - 1")

    mu, sigma = _baseline_stats(vals, bcount)
    s_pos = 0.0
    s_neg = 0.0
    pos_series: list[float] = []
    neg_series: list[float] = []
    drop_alarm: int | None = None
    rise_alarm: int | None = None

    for idx, x in enumerate(vals):
        z = (x - mu) / sigma
        s_pos = max(0.0, s_pos + z - slack_k)
        s_neg = max(0.0, s_neg - z - slack_k)
        pos_series.append(round(s_pos, 3))
        neg_series.append(round(s_neg, 3))
        if idx >= bcount:
            if s_neg > threshold_h and drop_alarm is None:
                drop_alarm = idx
            if s_pos > threshold_h and rise_alarm is None:
                rise_alarm = idx

    return {
        "baseline_count": bcount,
        "baseline_mean": round(mu, 4),
        "baseline_std": round(sigma, 4),
        "drop_alarm_index": drop_alarm,
        "rise_alarm_index": rise_alarm,
        "drift_detected": drop_alarm is not None or rise_alarm is not None,
        "max_s_pos": max(pos_series),
        "max_s_neg": max(neg_series),
        "s_pos": pos_series,
        "s_neg": neg_series,
    }


def page_hinkley_test(
    scores: list[float],
    delta: float = 0.005,
    threshold: float = 0.15,
    direction: str = "drop",
) -> dict[str, Any]:
    """Run sequential Page-Hinkley drift detection."""
    vals = _validate_scores(scores, min_len=3)
    if delta < 0 or threshold <= 0:
        raise ValueError("delta must be >= 0 and threshold > 0")
    if direction not in ("drop", "rise"):
        raise ValueError("direction must be 'drop' or 'rise'")

    running_mean = vals[0]
    cum_sum = 0.0
    extreme = 0.0
    alarm_index: int | None = None
    max_stat = 0.0

    for idx in range(1, len(vals)):
        x = vals[idx]
        running_mean = running_mean + (x - running_mean) / (idx + 1)
        if direction == "drop":
            cum_sum += (running_mean - x - delta)
        else:
            cum_sum += (x - running_mean - delta)
        extreme = min(extreme, cum_sum)
        stat = cum_sum - extreme
        if stat > max_stat:
            max_stat = stat
        if stat > threshold and alarm_index is None:
            alarm_index = idx

    return {
        "direction": direction,
        "delta": delta,
        "threshold": threshold,
        "max_statistic": round(max_stat, 4),
        "alarm_index": alarm_index,
        "drift_detected": alarm_index is not None,
    }


def _rolling_z_shifts(vals: list[float], window: int, z_threshold: float, direction: str) -> list[dict[str, Any]]:
    shifts: list[dict[str, Any]] = []
    if len(vals) < window * 2:
        return shifts
    for idx in range(window, len(vals) - window + 1):
        ref = vals[idx - window : idx]
        cur = vals[idx : idx + window]
        mu_ref, sd_ref = _baseline_stats(ref, len(ref))
        mu_cur = statistics.mean(cur)
        z = (mu_cur - mu_ref) / (sd_ref / math.sqrt(window))
        flagged = (
            (direction == "drop" and z <= -z_threshold)
            or (direction == "rise" and z >= z_threshold)
            or (direction == "both" and abs(z) >= z_threshold)
        )
        if flagged:
            shifts.append({
                "start_index": idx,
                "ref_mean": round(mu_ref, 4),
                "cur_mean": round(mu_cur, 4),
                "z_score": round(z, 3),
                "delta": round(mu_cur - mu_ref, 4),
            })
    return shifts


def detect_drift(
    scores: list[float],
    baseline_count: int | None = None,
    direction: str = "drop",
    window: int = 3,
    z_threshold: float = 2.5,
) -> dict[str, Any]:
    """Run CUSUM, Page-Hinkley, and rolling z-shift tests together and emit a verdict."""
    vals = _validate_scores(scores, min_len=4)
    if direction not in ("drop", "rise", "both"):
        raise ValueError("direction must be 'drop', 'rise', or 'both'")
    if window < 2:
        raise ValueError("window must be >= 2")

    cusum = cusum_test(vals, baseline_count=baseline_count)
    ph_dir = "rise" if direction == "rise" else "drop"
    ph = page_hinkley_test(vals, direction=ph_dir)
    z_shifts = _rolling_z_shifts(vals, window=window, z_threshold=z_threshold, direction=direction)

    signals = 0
    if (direction in ("drop", "both") and cusum["drop_alarm_index"] is not None) or (
        direction in ("rise", "both") and cusum["rise_alarm_index"] is not None
    ):
        signals += 1
    if ph["drift_detected"]:
        signals += 1
    if z_shifts:
        signals += 1

    if signals >= 2:
        verdict = "rollback" if direction == "drop" else "drift_confirmed"
    elif signals == 1:
        verdict = "investigate"
    else:
        verdict = "stable"

    return {
        "sample_count": len(vals),
        "direction": direction,
        "signals_triggered": signals,
        "verdict": verdict,
        "cusum": cusum,
        "page_hinkley": ph,
        "rolling_z_shifts": z_shifts,
    }


def slice_regression_audit(
    baseline: list[dict[str, Any]],
    candidate: list[dict[str, Any]],
    drop_warn: float = 0.03,
    drop_rollback: float = 0.08,
) -> dict[str, Any]:
    """Compare baseline vs candidate eval scores grouped by tag slices."""
    if not isinstance(baseline, list) or not isinstance(candidate, list):
        raise ValueError("baseline and candidate must be lists")
    if drop_warn < 0 or drop_rollback <= drop_warn:
        raise ValueError("require 0 <= drop_warn < drop_rollback")

    def _group(items: list[dict[str, Any]]) -> dict[str, list[float]]:
        buckets: dict[str, list[float]] = {}
        for item in items:
            if not isinstance(item, dict) or "score" not in item:
                continue
            sc = float(item["score"])
            tags = item.get("tags", ["all"])
            if not isinstance(tags, list) or not tags:
                tags = ["all"]
            for t in tags:
                buckets.setdefault(str(t), []).append(sc)
        return buckets

    b_map = _group(baseline)
    c_map = _group(candidate)
    all_tags = sorted(set(b_map.keys()) | set(c_map.keys()))
    slices: list[dict[str, Any]] = []
    regressed: list[str] = []
    warned: list[str] = []

    for tag in all_tags:
        b_vals = b_map.get(tag, [])
        c_vals = c_map.get(tag, [])
        if not b_vals or not c_vals:
            continue
        b_mean = statistics.mean(b_vals)
        c_mean = statistics.mean(c_vals)
        delta = c_mean - b_mean
        if delta <= -drop_rollback:
            status = "rollback"
            regressed.append(tag)
        elif delta <= -drop_warn:
            status = "warn"
            warned.append(tag)
        else:
            status = "ok"
        slices.append({
            "tag": tag,
            "baseline_mean": round(b_mean, 4),
            "candidate_mean": round(c_mean, 4),
            "delta": round(delta, 4),
            "baseline_n": len(b_vals),
            "candidate_n": len(c_vals),
            "status": status,
        })

    verdict = "rollback" if regressed else ("investigate" if warned else "keep")
    slices.sort(key=lambda item: item["delta"])
    return {
        "verdict": verdict,
        "slice_count": len(slices),
        "rollback_slices": regressed,
        "warning_slices": warned,
        "slices": slices,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "detect_drift":
            result = detect_drift(
                scores=args["scores"],
                baseline_count=args.get("baseline_count"),
                direction=str(args.get("direction", "drop")),
                window=int(args.get("window", 3)),
                z_threshold=float(args.get("z_threshold", 2.5)),
            )
        elif tool_name == "cusum_test":
            result = cusum_test(
                scores=args["scores"],
                baseline_count=args.get("baseline_count"),
                slack_k=float(args.get("slack_k", 0.5)),
                threshold_h=float(args.get("threshold_h", 4.0)),
            )
        elif tool_name == "page_hinkley_test":
            result = page_hinkley_test(
                scores=args["scores"],
                delta=float(args.get("delta", 0.005)),
                threshold=float(args.get("threshold", 0.15)),
                direction=str(args.get("direction", "drop")),
            )
        elif tool_name == "slice_regression_audit":
            result = slice_regression_audit(
                baseline=args["baseline"],
                candidate=args["candidate"],
                drop_warn=float(args.get("drop_warn", 0.03)),
                drop_rollback=float(args.get("drop_rollback", 0.08)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Eval benchmark drift & change-point detector")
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
