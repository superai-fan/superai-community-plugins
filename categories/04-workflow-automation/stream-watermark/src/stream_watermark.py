"""Pure-stdlib stream-processing watermark and allowed-lateness simulator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-stream-watermark"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "sim_tumbling_windows",
        "description": "Simulate event-time tumbling windows with bounded-out-of-orderness watermarks.",
        "input_schema": {
            "type": "object",
            "required": ["window_sec", "events"],
            "properties": {
                "window_sec": {"type": "number"},
                "out_of_order_sec": {"type": "number"},
                "allowed_lateness_sec": {"type": "number"},
                "events": {"type": "array"},
            },
        },
    },
    {
        "name": "sweep_allowed_lateness",
        "description": "Sweep allowed_lateness_sec values to compare late drops vs retained windows.",
        "input_schema": {
            "type": "object",
            "required": ["window_sec", "events", "lateness_candidates_sec"],
            "properties": {
                "window_sec": {"type": "number"},
                "out_of_order_sec": {"type": "number"},
                "events": {"type": "array"},
                "lateness_candidates_sec": {"type": "array"},
            },
        },
    },
    {
        "name": "analyze_time_skew",
        "description": "Measure event-time vs processing-time skew distribution and lag metrics.",
        "input_schema": {
            "type": "object",
            "required": ["events"],
            "properties": {
                "events": {"type": "array"},
            },
        },
    },
    {
        "name": "sim_session_windows",
        "description": "Partition event stream into per-key session windows using an inactivity gap.",
        "input_schema": {
            "type": "object",
            "required": ["gap_sec", "events"],
            "properties": {
                "gap_sec": {"type": "number"},
                "events": {"type": "array"},
            },
        },
    },
    {
        "name": "audit_watermark_policy",
        "description": "Audit watermark bounds, allowed lateness, and side-output hygiene.",
        "input_schema": {
            "type": "object",
            "required": ["policy"],
            "properties": {
                "policy": {"type": "object"},
            },
        },
    },
]


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = int(math.floor(rank))
    high = int(math.ceil(rank))
    return ordered[low] + (ordered[high] - ordered[low]) * (rank - low)


def _norm_events(raw_events: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_events, list) or not raw_events:
        raise ValueError("events must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(raw_events):
        if not isinstance(raw, dict) or "event_ts" not in raw:
            raise ValueError(f"events[{idx}] requires event_ts")
        ev_ts = float(raw["event_ts"])
        proc_ts = float(raw.get("proc_ts", ev_ts))
        out.append({"event_ts": ev_ts, "proc_ts": proc_ts, "key": str(raw.get("key", "_all"))})
    return out


def sim_tumbling_windows(args: dict[str, Any]) -> dict[str, Any]:
    """Simulate tumbling windows with bounded-out-of-orderness watermarks."""
    win_sec = float(args.get("window_sec", 0.0))
    if win_sec <= 0.0:
        raise ValueError("window_sec must be > 0")
    ooo_sec = max(0.0, float(args.get("out_of_order_sec", 0.0)))
    lateness_sec = max(0.0, float(args.get("allowed_lateness_sec", 0.0)))
    events = _norm_events(args.get("events"))

    max_event_ts = float("-inf")
    watermark = float("-inf")
    active_windows: dict[int, dict[str, Any]] = {}
    on_time = 0
    late_accepted = 0
    late_dropped = 0
    peak_open = 0
    emitted_count = 0
    trigger_latencies: list[float] = []

    for ev in events:
        ev_ts = ev["event_ts"]
        proc_ts = ev["proc_ts"]
        win_start = int(math.floor(ev_ts / win_sec)) * win_sec
        win_end = win_start + win_sec
        win_idx = int(math.floor(ev_ts / win_sec))

        if watermark > win_end + lateness_sec:
            late_dropped += 1
        else:
            entry = active_windows.setdefault(win_idx, {"start": win_start, "end": win_end, "count": 0, "fired": False})
            entry["count"] += 1
            if entry["fired"]:
                late_accepted += 1
            else:
                on_time += 1

        max_event_ts = max(max_event_ts, ev_ts)
        watermark = max(watermark, max_event_ts - ooo_sec)

        to_purge: list[int] = []
        for k, entry in active_windows.items():
            if not entry["fired"] and watermark >= entry["end"]:
                entry["fired"] = True
                emitted_count += 1
                trigger_latencies.append(max(0.0, proc_ts - entry["end"]))
            if watermark > entry["end"] + lateness_sec:
                to_purge.append(k)
        for k in to_purge:
            del active_windows[k]
        peak_open = max(peak_open, len(active_windows))

    # Flush remaining unfired windows at end-of-stream.
    for entry in active_windows.values():
        if not entry["fired"]:
            emitted_count += 1

    total = len(events)
    return {
        "window_sec": win_sec,
        "out_of_order_sec": ooo_sec,
        "allowed_lateness_sec": lateness_sec,
        "total_events": total,
        "on_time_count": on_time,
        "late_accepted_count": late_accepted,
        "late_dropped_count": late_dropped,
        "drop_rate": round(late_dropped / total, 4),
        "windows_emitted": emitted_count,
        "peak_open_windows": peak_open,
        "avg_trigger_latency_sec": round(sum(trigger_latencies) / len(trigger_latencies), 2) if trigger_latencies else 0.0,
        "final_watermark": round(watermark, 2),
    }


def sweep_allowed_lateness(args: dict[str, Any]) -> dict[str, Any]:
    """Compare late-drop rate and peak retained windows across lateness values."""
    cands = args.get("lateness_candidates_sec")
    if not isinstance(cands, list) or not cands:
        raise ValueError("lateness_candidates_sec must be a non-empty list")
    curve: list[dict[str, Any]] = []
    for raw_l in sorted({max(0.0, float(x)) for x in cands}):
        res = sim_tumbling_windows(
            {
                "window_sec": args.get("window_sec"),
                "out_of_order_sec": args.get("out_of_order_sec", 0.0),
                "allowed_lateness_sec": raw_l,
                "events": args.get("events"),
            }
        )
        curve.append(
            {
                "allowed_lateness_sec": raw_l,
                "late_dropped_count": res["late_dropped_count"],
                "drop_rate": res["drop_rate"],
                "peak_open_windows": res["peak_open_windows"],
            }
        )
    return {"curve": curve}


def analyze_time_skew(args: dict[str, Any]) -> dict[str, Any]:
    """Compute event-time vs processing-time skew quantiles."""
    events = _norm_events(args.get("events"))
    skews = [ev["proc_ts"] - ev["event_ts"] for ev in events]
    negative_skew = sum(1 for s in skews if s < 0.0)
    return {
        "sample_count": len(skews),
        "min_skew_sec": round(min(skews), 2),
        "p50_skew_sec": round(_percentile(skews, 50.0), 2),
        "p95_skew_sec": round(_percentile(skews, 95.0), 2),
        "max_skew_sec": round(max(skews), 2),
        "future_event_count": negative_skew,
    }


def sim_session_windows(args: dict[str, Any]) -> dict[str, Any]:
    """Group events per key into session windows separated by gap_sec."""
    gap_sec = float(args.get("gap_sec", 0.0))
    if gap_sec <= 0.0:
        raise ValueError("gap_sec must be > 0")
    events = _norm_events(args.get("events"))
    by_key: dict[str, list[float]] = {}
    for ev in events:
        by_key.setdefault(ev["key"], []).append(ev["event_ts"])

    sessions: list[dict[str, Any]] = []
    for key, ts_list in sorted(by_key.items()):
        ts_list.sort()
        start = ts_list[0]
        end = ts_list[0]
        count = 1
        for ts in ts_list[1:]:
            if ts - end <= gap_sec:
                end = ts
                count += 1
            else:
                sessions.append({"key": key, "start": start, "end": end, "event_count": count, "duration_sec": round(end - start, 2)})
                start = end = ts
                count = 1
        sessions.append({"key": key, "start": start, "end": end, "event_count": count, "duration_sec": round(end - start, 2)})

    return {
        "gap_sec": gap_sec,
        "session_count": len(sessions),
        "max_session_events": max((s["event_count"] for s in sessions), default=0),
        "sessions": sessions,
    }


def audit_watermark_policy(args: dict[str, Any]) -> dict[str, Any]:
    """Audit watermark/lateness configuration for data-loss and memory risks."""
    pol = args.get("policy")
    if not isinstance(pol, dict):
        raise ValueError("policy must be an object")
    findings: list[dict[str, str]] = []
    score = 100

    ooo = float(pol.get("out_of_order_sec", 0.0))
    lateness = float(pol.get("allowed_lateness_sec", 0.0))
    if ooo == 0.0:
        findings.append({"severity": "medium", "issue": "zero_out_of_orderness", "detail": "strict monotonic watermark drops minor reorder jitter"})
        score -= 16
    if not pol.get("late_side_output", False) and lateness == 0.0:
        findings.append({"severity": "high", "issue": "silent_late_drops", "detail": "no allowed_lateness or side output for late records"})
        score -= 28
    if lateness > 86400.0:
        findings.append({"severity": "medium", "issue": "excessive_state_retention", "detail": "allowed_lateness > 24h inflates window state"})
        score -= 15
    if not pol.get("idle_source_timeout_sec"):
        findings.append({"severity": "low", "issue": "no_idle_source_timeout", "detail": "idle partition can stall global watermark indefinitely"})
        score -= 10

    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {"score": score, "grade": grade, "finding_count": len(findings), "findings": findings}


_DISPATCH = {
    "sim_tumbling_windows": sim_tumbling_windows,
    "sweep_allowed_lateness": sweep_allowed_lateness,
    "analyze_time_skew": analyze_time_skew,
    "sim_session_windows": sim_session_windows,
    "audit_watermark_policy": audit_watermark_policy,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with uniform response envelope."""
    handler = _DISPATCH.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments or {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description=PLUGIN_ID)
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
