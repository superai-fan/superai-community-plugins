"""Pure-stdlib streaming temporal interval join and watermark simulator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-event-window-join"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "join_streams",
        "description": "Execute inner or left temporal interval join with watermark lag.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "left_events": {"type": "array", "items": {"type": "object"}},
                "right_events": {"type": "array", "items": {"type": "object"}},
                "join_type": {"type": "string", "enum": ["inner", "left"]},
                "lower_ms": {"type": "number"},
                "upper_ms": {"type": "number"},
                "watermark_lag_ms": {"type": "number", "minimum": 0},
            },
            "required": ["left_events", "right_events"],
        },
    },
    {
        "name": "detect_late_events",
        "description": "Detect out-of-order late events in arrival order and recommend watermark lag.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "watermark_lag_ms": {"type": "number", "minimum": 0},
            },
            "required": ["events"],
        },
    },
    {
        "name": "estimate_state_memory",
        "description": "Estimate peak buffered state entries and memory MB for a temporal interval join.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "left_rps": {"type": "number", "minimum": 0.1},
                "right_rps": {"type": "number", "minimum": 0.1},
                "window_span_ms": {"type": "number", "minimum": 1},
                "watermark_lag_ms": {"type": "number", "minimum": 0},
                "avg_event_bytes": {"type": "integer", "minimum": 1},
            },
            "required": ["left_rps", "right_rps", "window_span_ms"],
        },
    },
    {
        "name": "sweep_watermark_tradeoff",
        "description": "Compare late-event drop rate vs state memory across candidate watermark lags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "lags_ms": {"type": "array", "items": {"type": "number"}},
                "avg_event_bytes": {"type": "integer", "minimum": 1},
            },
            "required": ["events"],
        },
    },
    {
        "name": "audit_join_config",
        "description": "Audit temporal join config for state blowup, watermark gaps, and bound sanity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "config": {"type": "object"},
            },
            "required": ["config"],
        },
    },
]


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = (len(sorted_vals) - 1) * (pct / 100.0)
    lo, hi = math.floor(pos), math.ceil(pos)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def detect_late_events(events: list[dict[str, Any]], watermark_lag_ms: float = 500.0) -> dict[str, Any]:
    """Detect out-of-order late events in arrival sequence against rolling watermark."""
    if not isinstance(events, list) or not events:
        raise ValueError("events must be a non-empty list")
    if watermark_lag_ms < 0:
        raise ValueError("watermark_lag_ms must be >= 0")

    max_seen = float("-inf")
    lateness_vals: list[float] = []
    dropped_ids: list[str] = []

    for idx, ev in enumerate(events):
        t = float(ev["t_ms"])
        eid = str(ev.get("id") or f"e_{idx + 1}")
        watermark = max_seen - watermark_lag_ms if max_seen > float("-inf") else float("-inf")
        if t < watermark:
            dropped_ids.append(eid)
        lateness = max(0.0, max_seen - t) if max_seen > float("-inf") else 0.0
        lateness_vals.append(lateness)
        max_seen = max(max_seen, t)

    lateness_vals.sort()
    p99_late = _percentile(lateness_vals, 99)
    total = len(events)
    return {
        "total_events": total,
        "watermark_lag_ms": watermark_lag_ms,
        "late_dropped_count": len(dropped_ids),
        "drop_rate": round(len(dropped_ids) / total, 4),
        "max_lateness_ms": round(max(lateness_vals), 2),
        "p99_lateness_ms": round(p99_late, 2),
        "recommended_lag_ms": round(p99_late * 1.1, 2),
        "dropped_ids": dropped_ids,
    }


def join_streams(
    left_events: list[dict[str, Any]],
    right_events: list[dict[str, Any]],
    join_type: str = "inner",
    lower_ms: float = 0.0,
    upper_ms: float = 1000.0,
    watermark_lag_ms: float = 500.0,
) -> dict[str, Any]:
    """Simulate a keyed temporal interval join with watermark eviction."""
    if join_type not in ("inner", "left"):
        raise ValueError("join_type must be 'inner' or 'left'")
    if upper_ms < lower_ms:
        raise ValueError("upper_ms must be >= lower_ms")
    if watermark_lag_ms < 0:
        raise ValueError("watermark_lag_ms must be >= 0")

    # Merge streams by arrival index (or arrival_ms if supplied) to simulate watermark progression.
    tagged = []
    for i, ev in enumerate(left_events):
        tagged.append((float(ev.get("arrival_ms", ev["t_ms"])), 0, i, "L", ev))
    for i, ev in enumerate(right_events):
        tagged.append((float(ev.get("arrival_ms", ev["t_ms"])), 1, i, "R", ev))
    tagged.sort(key=lambda x: (x[0], x[1], x[2]))

    left_buf: dict[str, list[dict[str, Any]]] = {}
    right_buf: dict[str, list[dict[str, Any]]] = {}
    matched_left: set[str] = set()
    matches: list[dict[str, Any]] = []
    late_drops = 0
    max_t = float("-inf")
    peak_state = 0
    window_span = upper_ms - lower_ms

    for _, _, idx, side, ev in tagged:
        t = float(ev["t_ms"])
        key = str(ev.get("key", ""))
        eid = str(ev.get("id") or f"{side}_{idx + 1}")
        watermark = max_t - watermark_lag_ms if max_t > float("-inf") else float("-inf")
        if t < watermark:
            late_drops += 1
            continue
        max_t = max(max_t, t)
        ev_rec = {"id": eid, "key": key, "t_ms": t}

        if side == "L":
            left_buf.setdefault(key, []).append(ev_rec)
            for r in right_buf.get(key, []):
                if t + lower_ms <= r["t_ms"] <= t + upper_ms:
                    matched_left.add(eid)
                    matches.append({"key": key, "left_id": eid, "right_id": r["id"], "delta_ms": round(r["t_ms"] - t, 2)})
        else:
            right_buf.setdefault(key, []).append(ev_rec)
            for l in left_buf.get(key, []):
                if l["t_ms"] + lower_ms <= t <= l["t_ms"] + upper_ms:
                    matched_left.add(l["id"])
                    matches.append({"key": key, "left_id": l["id"], "right_id": eid, "delta_ms": round(t - l["t_ms"], 2)})

        # Evict expired entries behind watermark - window_span.
        cutoff = (max_t - watermark_lag_ms) - max(abs(lower_ms), abs(upper_ms), window_span)
        for k in list(left_buf.keys()):
            left_buf[k] = [e for e in left_buf[k] if e["t_ms"] >= cutoff]
            if not left_buf[k]:
                left_buf.pop(k, None)
        for k in list(right_buf.keys()):
            right_buf[k] = [e for e in right_buf[k] if e["t_ms"] >= cutoff]
            if not right_buf[k]:
                right_buf.pop(k, None)

        state_sz = sum(len(v) for v in left_buf.values()) + sum(len(v) for v in right_buf.values())
        peak_state = max(peak_state, state_sz)

    unmatched_left: list[str] = []
    if join_type == "left":
        for i, ev in enumerate(left_events):
            eid = str(ev.get("id") or f"L_{i + 1}")
            if eid not in matched_left:
                unmatched_left.append(eid)

    return {
        "join_type": join_type,
        "left_count": len(left_events),
        "right_count": len(right_events),
        "matched_count": len(matches),
        "unmatched_left_count": len(unmatched_left),
        "late_dropped_count": late_drops,
        "peak_state_entries": peak_state,
        "matches": matches,
        "unmatched_left_ids": unmatched_left,
    }


def estimate_state_memory(
    left_rps: float,
    right_rps: float,
    window_span_ms: float,
    watermark_lag_ms: float = 1000.0,
    avg_event_bytes: int = 512,
) -> dict[str, Any]:
    """Estimate peak buffered entries and RAM MB for a temporal interval join."""
    if left_rps <= 0 or right_rps <= 0 or window_span_ms <= 0 or avg_event_bytes < 1:
        raise ValueError("invalid rates, window span, or event bytes")
    retention_sec = (window_span_ms + watermark_lag_ms) / 1000.0
    left_entries = math.ceil(left_rps * retention_sec)
    right_entries = math.ceil(right_rps * retention_sec)
    total_entries = left_entries + right_entries
    total_mb = (total_entries * avg_event_bytes) / (1024.0 * 1024.0)
    return {
        "retention_sec": round(retention_sec, 3),
        "left_buffered_entries": left_entries,
        "right_buffered_entries": right_entries,
        "total_buffered_entries": total_entries,
        "estimated_memory_mb": round(total_mb, 3),
    }


def sweep_watermark_tradeoff(
    events: list[dict[str, Any]],
    lags_ms: list[float] | None = None,
    avg_event_bytes: int = 512,
) -> dict[str, Any]:
    """Compare late-event drop rate vs memory overhead across watermark lags."""
    candidates = lags_ms if lags_ms else [0.0, 100.0, 500.0, 1000.0, 5000.0]
    rows = []
    for lag in candidates:
        det = detect_late_events(events, watermark_lag_ms=float(lag))
        rows.append({
            "watermark_lag_ms": float(lag),
            "late_dropped_count": det["late_dropped_count"],
            "drop_rate": det["drop_rate"],
            "est_extra_kb_per_100rps": round((100.0 * (float(lag) / 1000.0) * avg_event_bytes) / 1024.0, 2),
        })
    return {"event_count": len(events), "tradeoffs": rows}


def audit_join_config(config: dict[str, Any]) -> dict[str, Any]:
    """Audit temporal interval join config for state blowup and watermark risks."""
    if not isinstance(config, dict):
        raise ValueError("config must be an object")
    findings: list[dict[str, str]] = []
    score = 100

    def add(severity: str, code: str, message: str) -> None:
        nonlocal score
        score = max(0, score - (25 if severity == "high" else 12 if severity == "medium" else 5))
        findings.append({"severity": severity, "code": code, "message": message})

    span_ms = config.get("window_span_ms")
    if span_ms is None or float(span_ms) <= 0:
        add("high", "unbounded_window", "Specify a bounded window_span_ms to prevent infinite state growth.")
    elif float(span_ms) > 3_600_000:
        add("medium", "wide_window", "Window span > 1 hour requires large state storage.")
    lag_ms = config.get("watermark_lag_ms")
    if lag_ms is None:
        add("high", "missing_watermark", "Configure watermark_lag_ms to evict expired join state.")
    elif float(lag_ms) == 0:
        add("low", "zero_watermark_strict", "watermark_lag_ms=0 drops any out-of-order events.")
    if not config.get("join_key"):
        add("medium", "missing_join_key", "Explicitly specify join_key for partitioned state routing.")

    verdict = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")
    return {"score": score, "verdict": verdict, "finding_count": len(findings), "findings": findings}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "join_streams":
            result = join_streams(
                args["left_events"],
                args["right_events"],
                str(args.get("join_type", "inner")),
                float(args.get("lower_ms", 0.0)),
                float(args.get("upper_ms", 1000.0)),
                float(args.get("watermark_lag_ms", 500.0)),
            )
        elif tool_name == "detect_late_events":
            result = detect_late_events(args["events"], float(args.get("watermark_lag_ms", 500.0)))
        elif tool_name == "estimate_state_memory":
            result = estimate_state_memory(
                float(args["left_rps"]),
                float(args["right_rps"]),
                float(args["window_span_ms"]),
                float(args.get("watermark_lag_ms", 1000.0)),
                int(args.get("avg_event_bytes", 512)),
            )
        elif tool_name == "sweep_watermark_tradeoff":
            result = sweep_watermark_tradeoff(args["events"], args.get("lags_ms"), int(args.get("avg_event_bytes", 512)))
        elif tool_name == "audit_join_config":
            result = audit_join_config(args["config"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Streaming temporal interval join simulator")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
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
