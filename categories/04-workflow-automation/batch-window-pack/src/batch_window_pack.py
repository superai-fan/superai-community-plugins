"""Pure-stdlib streaming micro-batch windowing, packing, and rate-smoothing planner."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-batch-window-pack"

_VALID_WINDOWS = ("tumbling", "sliding", "session")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "assign_windows",
        "description": "Assign timestamped events to tumbling, sliding, or session-gap windows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array"},
                "window_type": {"type": "string", "enum": list(_VALID_WINDOWS)},
                "window_ms": {"type": "number", "minimum": 1},
                "slide_ms": {"type": "number", "minimum": 1},
                "gap_ms": {"type": "number", "minimum": 0},
            },
            "required": ["events", "window_type"],
        },
    },
    {
        "name": "pack_micro_batches",
        "description": "Pack timestamped events by max_count, max_bytes, and max_wait_ms triggers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array"},
                "max_count": {"type": "integer", "minimum": 1},
                "max_bytes": {"type": "integer", "minimum": 1},
                "max_wait_ms": {"type": "number", "minimum": 0},
            },
            "required": ["events"],
        },
    },
    {
        "name": "compute_flush_stats",
        "description": "Compute flush latency percentiles, fill ratios, and overhead reduction.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array"},
                "max_count": {"type": "integer", "minimum": 1},
                "max_bytes": {"type": "integer", "minimum": 1},
                "max_wait_ms": {"type": "number", "minimum": 0},
                "fixed_overhead_bytes": {"type": "integer", "minimum": 0},
            },
            "required": ["events"],
        },
    },
    {
        "name": "simulate_rate_smoothing",
        "description": "Measure peak-rate reduction and buffer high-water mark from micro-batching.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array"},
                "max_count": {"type": "integer", "minimum": 1},
                "max_bytes": {"type": "integer", "minimum": 1},
                "max_wait_ms": {"type": "number", "minimum": 0},
                "bucket_ms": {"type": "number", "minimum": 1},
            },
            "required": ["events"],
        },
    },
    {
        "name": "recommend_batch_config",
        "description": "Recommend micro-batch limits given arrival RPS, avg payload size, and latency SLA.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "arrival_rps": {"type": "number", "minimum": 0.1},
                "avg_bytes": {"type": "number", "minimum": 1},
                "max_latency_ms": {"type": "number", "minimum": 1},
                "overhead_ratio_target": {"type": "number", "minimum": 0.01, "maximum": 0.9},
            },
            "required": ["arrival_rps", "avg_bytes", "max_latency_ms"],
        },
    },
]


def _normalize_events(events: list[Any]) -> list[dict[str, Any]]:
    if not isinstance(events, list) or not events:
        raise ValueError("events must be a non-empty list")
    norm: list[dict[str, Any]] = []
    for idx, item in enumerate(events):
        if isinstance(item, (int, float)) and not isinstance(item, bool):
            norm.append({"id": f"e{idx}", "t_ms": float(item), "bytes": 100})
        elif isinstance(item, dict):
            if "t_ms" not in item:
                raise ValueError(f"event[{idx}] must include 't_ms'")
            sz = int(item.get("bytes", 100))
            if sz < 0:
                raise ValueError(f"event[{idx}]: bytes must be >= 0")
            norm.append({"id": str(item.get("id", f"e{idx}")), "t_ms": float(item["t_ms"]), "bytes": sz})
        else:
            raise ValueError(f"event[{idx}] must be a number (t_ms) or object")
    norm.sort(key=lambda e: (e["t_ms"], e["id"]))
    return norm


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (idx - lo)


def assign_windows(
    events: list[Any],
    window_type: str = "tumbling",
    window_ms: float = 1000.0,
    slide_ms: float = 500.0,
    gap_ms: float = 500.0,
) -> dict[str, Any]:
    """Assign timestamped events into tumbling, sliding, or session-gap windows."""
    if window_type not in _VALID_WINDOWS:
        raise ValueError(f"window_type must be one of {_VALID_WINDOWS}")
    norm = _normalize_events(events)
    windows: list[dict[str, Any]] = []

    if window_type == "tumbling":
        if window_ms <= 0:
            raise ValueError("window_ms must be > 0")
        buckets: dict[int, list[dict[str, Any]]] = {}
        for ev in norm:
            w_idx = math.floor(ev["t_ms"] / window_ms)
            buckets.setdefault(w_idx, []).append(ev)
        for w_idx in sorted(buckets):
            evs = buckets[w_idx]
            w_start = w_idx * window_ms
            windows.append({
                "window_id": f"t_{w_idx}",
                "start_ms": round(w_start, 2),
                "end_ms": round(w_start + window_ms, 2),
                "event_count": len(evs),
                "total_bytes": sum(e["bytes"] for e in evs),
                "event_ids": [e["id"] for e in evs],
            })
    elif window_type == "sliding":
        if window_ms <= 0 or slide_ms <= 0:
            raise ValueError("window_ms and slide_ms must be > 0")
        buckets_s: dict[int, list[dict[str, Any]]] = {}
        for ev in norm:
            t = ev["t_ms"]
            last_start = math.floor(t / slide_ms)
            first_start = math.floor((t - window_ms + 1e-9) / slide_ms) + 1
            for s_idx in range(first_start, last_start + 1):
                w_start = s_idx * slide_ms
                if w_start <= t < w_start + window_ms:
                    buckets_s.setdefault(s_idx, []).append(ev)
        for s_idx in sorted(buckets_s):
            evs = buckets_s[s_idx]
            w_start = s_idx * slide_ms
            windows.append({
                "window_id": f"s_{s_idx}",
                "start_ms": round(w_start, 2),
                "end_ms": round(w_start + window_ms, 2),
                "event_count": len(evs),
                "total_bytes": sum(e["bytes"] for e in evs),
                "event_ids": [e["id"] for e in evs],
            })
    else:
        if gap_ms < 0:
            raise ValueError("gap_ms must be >= 0")
        cur: list[dict[str, Any]] = [norm[0]]
        for ev in norm[1:]:
            if ev["t_ms"] - cur[-1]["t_ms"] > gap_ms:
                windows.append({
                    "window_id": f"sess_{len(windows)}",
                    "start_ms": round(cur[0]["t_ms"], 2),
                    "end_ms": round(cur[-1]["t_ms"], 2),
                    "event_count": len(cur),
                    "total_bytes": sum(e["bytes"] for e in cur),
                    "event_ids": [e["id"] for e in cur],
                })
                cur = [ev]
            else:
                cur.append(ev)
        windows.append({
            "window_id": f"sess_{len(windows)}",
            "start_ms": round(cur[0]["t_ms"], 2),
            "end_ms": round(cur[-1]["t_ms"], 2),
            "event_count": len(cur),
            "total_bytes": sum(e["bytes"] for e in cur),
            "event_ids": [e["id"] for e in cur],
        })

    return {
        "window_type": window_type,
        "event_count": len(norm),
        "window_count": len(windows),
        "max_window_events": max((w["event_count"] for w in windows), default=0),
        "windows": windows,
    }


def pack_micro_batches(
    events: list[Any],
    max_count: int = 10,
    max_bytes: int = 4096,
    max_wait_ms: float = 500.0,
) -> dict[str, Any]:
    """Pack timestamped events into micro-batches by count, byte, and wait limits."""
    if max_count < 1 or max_bytes < 1 or max_wait_ms < 0:
        raise ValueError("max_count/max_bytes must be >= 1 and max_wait_ms >= 0")
    norm = _normalize_events(events)

    batches: list[dict[str, Any]] = []
    cur: list[dict[str, Any]] = []
    cur_bytes = 0

    def flush(flush_t: float, reason: str) -> None:
        nonlocal cur, cur_bytes
        if not cur:
            return
        waits = [round(max(0.0, flush_t - e["t_ms"]), 3) for e in cur]
        batches.append({
            "batch_index": len(batches),
            "flush_at_ms": round(flush_t, 3),
            "trigger": reason,
            "event_count": len(cur),
            "total_bytes": cur_bytes,
            "event_ids": [e["id"] for e in cur],
            "max_wait_ms": max(waits),
            "event_waits_ms": waits,
        })
        cur = []
        cur_bytes = 0

    for ev in norm:
        if cur:
            wait_deadline = cur[0]["t_ms"] + max_wait_ms
            if ev["t_ms"] >= wait_deadline:
                flush(wait_deadline, "max_wait")
            elif cur_bytes + ev["bytes"] > max_bytes:
                flush(ev["t_ms"], "max_bytes")

        cur.append(ev)
        cur_bytes += ev["bytes"]
        if len(cur) >= max_count:
            flush(ev["t_ms"], "max_count")
        elif cur_bytes >= max_bytes:
            flush(ev["t_ms"], "max_bytes")

    if cur:
        flush(cur[-1]["t_ms"], "end_of_stream")

    triggers: dict[str, int] = {}
    for b in batches:
        triggers[b["trigger"]] = triggers.get(b["trigger"], 0) + 1

    return {
        "event_count": len(norm),
        "batch_count": len(batches),
        "compression_ratio": round(len(norm) / len(batches), 3) if batches else 1.0,
        "trigger_counts": triggers,
        "batches": batches,
    }


def compute_flush_stats(
    events: list[Any],
    max_count: int = 10,
    max_bytes: int = 4096,
    max_wait_ms: float = 500.0,
    fixed_overhead_bytes: int = 256,
) -> dict[str, Any]:
    """Compute latency percentiles, fill ratio, and RPC overhead savings."""
    packed = pack_micro_batches(events, max_count=max_count, max_bytes=max_bytes, max_wait_ms=max_wait_ms)
    waits = sorted(w for b in packed["batches"] for w in b["event_waits_ms"])
    total_events = packed["event_count"]
    total_batches = packed["batch_count"]
    payload_bytes = sum(b["total_bytes"] for b in packed["batches"])

    unbatched_bytes = payload_bytes + total_events * fixed_overhead_bytes
    batched_bytes = payload_bytes + total_batches * fixed_overhead_bytes
    saved_pct = ((unbatched_bytes - batched_bytes) / unbatched_bytes * 100.0) if unbatched_bytes > 0 else 0.0
    avg_fill = (total_events / (total_batches * max_count)) if total_batches > 0 else 0.0

    return {
        "event_count": total_events,
        "batch_count": total_batches,
        "avg_batch_size": round(total_events / total_batches, 3) if total_batches else 0.0,
        "avg_fill_ratio": round(avg_fill, 4),
        "wait_p50_ms": round(_percentile(waits, 50), 3),
        "wait_p95_ms": round(_percentile(waits, 95), 3),
        "wait_p99_ms": round(_percentile(waits, 99), 3),
        "wait_max_ms": round(max(waits) if waits else 0.0, 3),
        "rpc_reduction_pct": round((1.0 - total_batches / total_events) * 100.0, 2) if total_events else 0.0,
        "overhead_bytes_saved_pct": round(saved_pct, 2),
    }


def simulate_rate_smoothing(
    events: list[Any],
    max_count: int = 10,
    max_bytes: int = 4096,
    max_wait_ms: float = 500.0,
    bucket_ms: float = 1000.0,
) -> dict[str, Any]:
    """Compare raw arrival burstiness against micro-batch smoothed egress counts."""
    if bucket_ms <= 0:
        raise ValueError("bucket_ms must be > 0")
    norm = _normalize_events(events)
    packed = pack_micro_batches(events, max_count=max_count, max_bytes=max_bytes, max_wait_ms=max_wait_ms)

    in_buckets: dict[int, int] = {}
    for ev in norm:
        b = math.floor(ev["t_ms"] / bucket_ms)
        in_buckets[b] = in_buckets.get(b, 0) + 1
    out_buckets: dict[int, int] = {}
    for bat in packed["batches"]:
        b = math.floor(bat["flush_at_ms"] / bucket_ms)
        out_buckets[b] = out_buckets.get(b, 0) + 1

    peak_in = max(in_buckets.values()) if in_buckets else 0
    peak_out = max(out_buckets.values()) if out_buckets else 0
    reduction = (1.0 - (peak_out / peak_in)) * 100.0 if peak_in > 0 else 0.0
    high_water = max((bat["event_count"] for bat in packed["batches"]), default=0)

    return {
        "bucket_ms": bucket_ms,
        "peak_arrival_per_bucket": peak_in,
        "peak_flush_ops_per_bucket": peak_out,
        "peak_ops_reduction_pct": round(reduction, 2),
        "buffer_high_water_events": high_water,
        "batch_count": packed["batch_count"],
    }


def recommend_batch_config(
    arrival_rps: float,
    avg_bytes: float,
    max_latency_ms: float,
    overhead_ratio_target: float = 0.15,
) -> dict[str, Any]:
    """Recommend micro-batch limits given traffic rate, payload size, and latency SLA."""
    if arrival_rps <= 0 or avg_bytes <= 0 or max_latency_ms <= 0:
        raise ValueError("arrival_rps, avg_bytes, and max_latency_ms must be > 0")
    max_wait = round(max_latency_ms * 0.8, 1)
    expected_in_window = max(1, math.ceil(arrival_rps * (max_wait / 1000.0)))
    overhead_floor = max(1, math.ceil(256.0 / (avg_bytes * overhead_ratio_target)))
    rec_count = min(max(expected_in_window, overhead_floor), 1000)
    rec_bytes = max(int(avg_bytes), int(math.ceil(rec_count * avg_bytes * 1.25)))
    return {
        "recommended_max_count": rec_count,
        "recommended_max_bytes": rec_bytes,
        "recommended_max_wait_ms": max_wait,
        "expected_events_per_window": expected_in_window,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "assign_windows":
            result = assign_windows(
                events=args["events"],
                window_type=str(args.get("window_type", "tumbling")),
                window_ms=float(args.get("window_ms", 1000.0)),
                slide_ms=float(args.get("slide_ms", 500.0)),
                gap_ms=float(args.get("gap_ms", 500.0)),
            )
        elif tool_name == "pack_micro_batches":
            result = pack_micro_batches(
                events=args["events"],
                max_count=int(args.get("max_count", 10)),
                max_bytes=int(args.get("max_bytes", 4096)),
                max_wait_ms=float(args.get("max_wait_ms", 500.0)),
            )
        elif tool_name == "compute_flush_stats":
            result = compute_flush_stats(
                events=args["events"],
                max_count=int(args.get("max_count", 10)),
                max_bytes=int(args.get("max_bytes", 4096)),
                max_wait_ms=float(args.get("max_wait_ms", 500.0)),
                fixed_overhead_bytes=int(args.get("fixed_overhead_bytes", 256)),
            )
        elif tool_name == "simulate_rate_smoothing":
            result = simulate_rate_smoothing(
                events=args["events"],
                max_count=int(args.get("max_count", 10)),
                max_bytes=int(args.get("max_bytes", 4096)),
                max_wait_ms=float(args.get("max_wait_ms", 500.0)),
                bucket_ms=float(args.get("bucket_ms", 1000.0)),
            )
        elif tool_name == "recommend_batch_config":
            result = recommend_batch_config(
                arrival_rps=float(args["arrival_rps"]),
                avg_bytes=float(args["avg_bytes"]),
                max_latency_ms=float(args["max_latency_ms"]),
                overhead_ratio_target=float(args.get("overhead_ratio_target", 0.15)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Streaming micro-batch windowing planner")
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
