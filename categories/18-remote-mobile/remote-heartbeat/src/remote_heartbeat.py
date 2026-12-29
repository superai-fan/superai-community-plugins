"""Distributed worker heartbeat, phi-accrual liveness, and lease simulator (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-remote-heartbeat"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_failure_detector",
        "description": "Simulate fixed_timeout or phi_accrual failure detection on a heartbeat trace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "timestamps_ms": {"type": "array", "items": {"type": "number"}},
                "detector": {"type": "string", "enum": ["fixed_timeout", "phi_accrual"]},
                "timeout_ms": {"type": "number"},
                "phi_threshold": {"type": "number"},
                "probe_step_ms": {"type": "number"},
                "crash_at_ms": {"type": "number"},
                "observe_end_ms": {"type": "number"},
                "min_std_ms": {"type": "number"},
            },
            "required": ["timestamps_ms"],
        },
    },
    {
        "name": "compare_heartbeat_detectors",
        "description": "Compare fixed-timeout and phi-accrual settings for false positives vs lag.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "timestamps_ms": {"type": "array", "items": {"type": "number"}},
                "crash_at_ms": {"type": "number"},
                "observe_end_ms": {"type": "number"},
                "probe_step_ms": {"type": "number"},
            },
            "required": ["timestamps_ms"],
        },
    },
    {
        "name": "compute_phi_score",
        "description": "Compute Phi-Accrual suspicion value for an elapsed silence gap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "intervals_ms": {"type": "array", "items": {"type": "number"}},
                "elapsed_ms": {"type": "number"},
                "min_std_ms": {"type": "number"},
            },
            "required": ["intervals_ms", "elapsed_ms"],
        },
    },
    {
        "name": "tune_heartbeat_lease",
        "description": "Recommend heartbeat interval, timeout, and lease TTL from jitter stats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expected_interval_ms": {"type": "number"},
                "p99_jitter_ms": {"type": "number"},
                "allowed_missed_beats": {"type": "integer"},
                "clock_skew_ms": {"type": "number"},
            },
            "required": ["expected_interval_ms"],
        },
    },
]


def _phi_from_stats(mean_ms: float, std_ms: float, elapsed_ms: float) -> float:
    if elapsed_ms <= 0:
        return 0.0
    sigma = max(1.0, std_ms)
    z = (elapsed_ms - mean_ms) / (sigma * math.sqrt(2.0))
    # Upper-tail probability P(X >= elapsed) = 0.5 * erfc(z).
    tail = 0.5 * math.erfc(z)
    if tail <= 1e-12:
        return 12.0
    return max(0.0, -math.log10(tail))


def compute_phi_score(
    intervals_ms: list[float],
    elapsed_ms: float,
    min_std_ms: float = 50.0,
) -> dict[str, Any]:
    """Calculate the Phi-Accrual suspicion score for an elapsed gap."""
    if not isinstance(intervals_ms, list) or len(intervals_ms) < 2:
        raise ValueError("intervals_ms must contain at least 2 samples")
    if elapsed_ms < 0 or min_std_ms <= 0:
        raise ValueError("elapsed_ms must be >= 0 and min_std_ms > 0")

    vals = [float(x) for x in intervals_ms]
    mean_v = statistics.fmean(vals)
    std_v = max(min_std_ms, statistics.pstdev(vals))
    phi = _phi_from_stats(mean_v, std_v, float(elapsed_ms))
    state = "down" if phi >= 8.0 else ("suspect" if phi >= 3.0 else "healthy")
    return {
        "plugin_id": PLUGIN_ID,
        "mean_interval_ms": round(mean_v, 2),
        "std_interval_ms": round(std_v, 2),
        "elapsed_ms": round(float(elapsed_ms), 2),
        "phi": round(phi, 3),
        "state": state,
    }


def simulate_failure_detector(
    timestamps_ms: list[float],
    detector: str = "phi_accrual",
    timeout_ms: float = 3000.0,
    phi_threshold: float = 8.0,
    probe_step_ms: float = 250.0,
    crash_at_ms: float | None = None,
    observe_end_ms: float | None = None,
    min_std_ms: float = 50.0,
) -> dict[str, Any]:
    """Simulate a failure detector over a sequence of heartbeat arrival timestamps."""
    if detector not in {"fixed_timeout", "phi_accrual"}:
        raise ValueError("detector must be fixed_timeout or phi_accrual")
    if not isinstance(timestamps_ms, list) or len(timestamps_ms) < 3:
        raise ValueError("timestamps_ms must contain at least 3 arrival times")
    if probe_step_ms <= 0 or timeout_ms <= 0 or phi_threshold <= 0:
        raise ValueError("probe_step_ms, timeout_ms, and phi_threshold must be > 0")

    beats = sorted(float(t) for t in timestamps_ms)
    if crash_at_ms is not None:
        beats = [t for t in beats if t <= crash_at_ms]
    if len(beats) < 2:
        raise ValueError("At least 2 heartbeats required prior to crash_at_ms")

    end_ms = float(observe_end_ms) if observe_end_ms is not None else (
        float(crash_at_ms) + timeout_ms * 2.5 if crash_at_ms is not None else beats[-1] + 500.0
    )

    intervals: list[float] = []
    beat_idx = 1
    last_beat = beats[0]
    cur = beats[0] + probe_step_ms
    in_suspect = False
    false_positives = 0
    detected_crash_at: float | None = None
    max_phi = 0.0

    while cur <= end_ms:
        while beat_idx < len(beats) and beats[beat_idx] <= cur:
            intervals.append(beats[beat_idx] - last_beat)
            last_beat = beats[beat_idx]
            beat_idx += 1
            in_suspect = False

        elapsed = cur - last_beat
        if detector == "fixed_timeout":
            triggered = elapsed >= timeout_ms
            phi_val = 0.0
        else:
            if len(intervals) >= 2:
                mean_v = statistics.fmean(intervals[-20:])
                std_v = max(min_std_ms, statistics.pstdev(intervals[-20:]))
                phi_val = _phi_from_stats(mean_v, std_v, elapsed)
            else:
                phi_val = 0.0
            max_phi = max(max_phi, phi_val)
            triggered = phi_val >= phi_threshold

        if triggered and not in_suspect:
            in_suspect = True
            if crash_at_ms is not None and cur >= crash_at_ms:
                if detected_crash_at is None:
                    detected_crash_at = cur
            else:
                false_positives += 1
        cur += probe_step_ms

    lag_ms = round(detected_crash_at - crash_at_ms, 2) if (crash_at_ms is not None and detected_crash_at is not None) else None
    return {
        "plugin_id": PLUGIN_ID,
        "detector": detector,
        "heartbeats_observed": len(beats),
        "false_positives": false_positives,
        "crash_detected": detected_crash_at is not None if crash_at_ms is not None else False,
        "detection_lag_ms": lag_ms,
        "max_phi": round(max_phi, 3),
    }


def compare_heartbeat_detectors(
    timestamps_ms: list[float],
    crash_at_ms: float | None = None,
    observe_end_ms: float | None = None,
    probe_step_ms: float = 250.0,
) -> dict[str, Any]:
    """Benchmark fixed-timeout and phi-accrual configurations over a trace."""
    configs = [
        {"detector": "fixed_timeout", "timeout_ms": 2000.0},
        {"detector": "fixed_timeout", "timeout_ms": 4000.0},
        {"detector": "phi_accrual", "phi_threshold": 5.0},
        {"detector": "phi_accrual", "phi_threshold": 8.0},
    ]
    rows: list[dict[str, Any]] = []
    for cfg in configs:
        sim = simulate_failure_detector(
            timestamps_ms=timestamps_ms,
            crash_at_ms=crash_at_ms,
            observe_end_ms=observe_end_ms,
            probe_step_ms=probe_step_ms,
            **cfg,
        )
        label = (
            f"fixed:{int(cfg['timeout_ms'])}ms"
            if cfg["detector"] == "fixed_timeout"
            else f"phi:{cfg['phi_threshold']}"
        )
        rows.append({
            "config": label,
            "detector": cfg["detector"],
            "false_positives": sim["false_positives"],
            "crash_detected": sim["crash_detected"],
            "detection_lag_ms": sim["detection_lag_ms"],
        })

    rows.sort(key=lambda r: (r["false_positives"], not r["crash_detected"], r["detection_lag_ms"] or 1e9))
    return {
        "plugin_id": PLUGIN_ID,
        "recommended_config": rows[0]["config"],
        "comparisons": rows,
    }


def tune_heartbeat_lease(
    expected_interval_ms: float,
    p99_jitter_ms: float = 250.0,
    allowed_missed_beats: int = 3,
    clock_skew_ms: float = 100.0,
) -> dict[str, Any]:
    """Recommend timeout and worker lease TTL from expected interval and network jitter."""
    if expected_interval_ms <= 0 or p99_jitter_ms < 0 or allowed_missed_beats < 1 or clock_skew_ms < 0:
        raise ValueError("Invalid lease tuning inputs")

    timeout_ms = int(math.ceil(expected_interval_ms * allowed_missed_beats + p99_jitter_ms * 1.5 + clock_skew_ms))
    lease_ttl_ms = int(math.ceil(timeout_ms * 1.25 + clock_skew_ms))
    return {
        "plugin_id": PLUGIN_ID,
        "heartbeat_interval_ms": int(expected_interval_ms),
        "recommended_timeout_ms": timeout_ms,
        "recommended_lease_ttl_ms": lease_ttl_ms,
        "safe_renew_window_ms": max(100, int(lease_ttl_ms - timeout_ms)),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for remote-heartbeat."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "simulate_failure_detector":
        return simulate_failure_detector(**args)
    if name == "compare_heartbeat_detectors":
        return compare_heartbeat_detectors(**args)
    if name == "compute_phi_score":
        return compute_phi_score(**args)
    if name == "tune_heartbeat_lease":
        return tune_heartbeat_lease(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Distributed worker heartbeat and lease simulator.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
