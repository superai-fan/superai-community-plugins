"""Pure-stdlib webhook dead-letter queue bucketizer and selective-replay planner."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-dlq-replay"

RETRYABLE_STATUSES = {408, 425, 429, 500, 502, 503, 504}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "bucket_dlq_events",
        "description": "Group failed webhook events by HTTP status, endpoint, and time window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "window_seconds": {"type": "integer", "minimum": 1},
            },
            "required": ["events"],
        },
    },
    {
        "name": "filter_replay_candidates",
        "description": "Separate replayable transient failures from stale, permanent, or superseded events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "now_ts": {"type": "integer"},
                "max_age_seconds": {"type": "integer", "minimum": 1},
                "superseded_ids": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["events", "now_ts"],
        },
    },
    {
        "name": "plan_causal_replay_batches",
        "description": "Order replayable events by causal key and pack them into throttled batches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "batch_size": {"type": "integer", "minimum": 1},
                "now_ts": {"type": "integer"},
                "max_age_seconds": {"type": "integer", "minimum": 1},
            },
            "required": ["events"],
        },
    },
    {
        "name": "estimate_replay_impact",
        "description": "Estimate replay waves, total wall-clock time, and endpoint peak burst rate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "batches": {"type": "array", "items": {"type": "object"}},
                "rate_limit_per_sec": {"type": "number"},
                "avg_latency_ms": {"type": "number"},
                "concurrency": {"type": "integer", "minimum": 1},
            },
            "required": ["batches"],
        },
    },
    {
        "name": "render_replay_plan_markdown",
        "description": "Render a concise Markdown summary of DLQ buckets and replay batch plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "now_ts": {"type": "integer"},
                "batch_size": {"type": "integer", "minimum": 1},
                "title": {"type": "string"},
            },
            "required": ["events"],
        },
    },
]


def _normalize_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(events, list) or not events:
        raise ValueError("events must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"events[{idx}] must be an object")
        eid = str(ev.get("id", f"E{idx + 1}")).strip()
        if not eid:
            raise ValueError(f"events[{idx}] requires non-empty 'id'")
        out.append({
            "id": eid,
            "endpoint": str(ev.get("endpoint", "default")).strip() or "default",
            "status": int(ev.get("status", 500)),
            "timestamp": int(ev.get("timestamp", 0)),
            "causal_key": str(ev.get("causal_key", eid)).strip() or eid,
            "seq": int(ev.get("seq", idx)),
            "attempts": int(ev.get("attempts", 1)),
        })
    return out


def bucket_dlq_events(events: list[dict[str, Any]], window_seconds: int = 300) -> dict[str, Any]:
    """Group DLQ failures by (endpoint, status, time_window)."""
    win = int(window_seconds)
    if win <= 0:
        raise ValueError("window_seconds must be positive")
    norm = _normalize_events(events)
    grouped: dict[tuple[str, int, int], list[str]] = {}
    for ev in norm:
        w_start = (ev["timestamp"] // win) * win
        key = (ev["endpoint"], ev["status"], w_start)
        grouped.setdefault(key, []).append(ev["id"])

    buckets = [
        {
            "endpoint": ep,
            "status": st,
            "window_start": ws,
            "window_end": ws + win,
            "count": len(ids),
            "retryable": st in RETRYABLE_STATUSES,
            "event_ids": ids,
        }
        for (ep, st, ws), ids in grouped.items()
    ]
    buckets.sort(key=lambda b: (-b["count"], b["endpoint"], b["status"], b["window_start"]))
    return {
        "total_events": len(norm),
        "window_seconds": win,
        "bucket_count": len(buckets),
        "buckets": buckets,
    }


def filter_replay_candidates(
    events: list[dict[str, Any]],
    now_ts: int,
    max_age_seconds: int = 86400,
    superseded_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Separate replayable transient failures from stale, permanent, or superseded records."""
    norm = _normalize_events(events)
    now = int(now_ts)
    max_age = int(max_age_seconds)
    if max_age <= 0:
        raise ValueError("max_age_seconds must be positive")
    sup_set = {str(x).strip() for x in (superseded_ids or []) if str(x).strip()}

    replayable: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    skip_reasons: dict[str, int] = {}

    for ev in norm:
        age = now - ev["timestamp"]
        if ev["id"] in sup_set:
            reason = "superseded"
        elif age > max_age:
            reason = "stale_expired"
        elif ev["status"] not in RETRYABLE_STATUSES:
            reason = "permanent_status"
        else:
            replayable.append(ev)
            continue
        skip_reasons[reason] = skip_reasons.get(reason, 0) + 1
        skipped.append({"id": ev["id"], "status": ev["status"], "reason": reason})

    return {
        "total_events": len(norm),
        "replayable_count": len(replayable),
        "skipped_count": len(skipped),
        "skip_reasons": dict(sorted(skip_reasons.items())),
        "replayable": replayable,
        "skipped": skipped,
    }


def plan_causal_replay_batches(
    events: list[dict[str, Any]],
    batch_size: int = 50,
    now_ts: int | None = None,
    max_age_seconds: int = 86400,
) -> dict[str, Any]:
    """Group replayable events by causal_key order into throttled replay batches."""
    bsize = int(batch_size)
    if bsize <= 0:
        raise ValueError("batch_size must be positive")
    norm = _normalize_events(events)
    ref_now = int(now_ts) if now_ts is not None else max(e["timestamp"] for e in norm)
    filtered = filter_replay_candidates(events, now_ts=ref_now, max_age_seconds=max_age_seconds)
    items = filtered["replayable"]

    # Group by causal key and preserve per-key (timestamp, seq, id) order
    by_key: dict[str, list[dict[str, Any]]] = {}
    for ev in items:
        by_key.setdefault(ev["causal_key"], []).append(ev)
    for key in by_key:
        by_key[key].sort(key=lambda e: (e["timestamp"], e["seq"], e["id"]))

    max_depth = max((len(v) for v in by_key.values()), default=0)
    batches: list[dict[str, Any]] = []
    batch_idx = 1

    # Wave-by-wave guarantees earlier sequence items finish in an earlier batch than later ones
    for depth in range(max_depth):
        wave = [by_key[k][depth] for k in sorted(by_key) if depth < len(by_key[k])]
        for offset in range(0, len(wave), bsize):
            chunk = wave[offset:offset + bsize]
            batches.append({
                "batch_id": f"B{batch_idx:03d}",
                "wave": depth + 1,
                "size": len(chunk),
                "endpoints": sorted({c["endpoint"] for c in chunk}),
                "event_ids": [c["id"] for c in chunk],
            })
            batch_idx += 1

    return {
        "replayable_count": len(items),
        "skipped_count": filtered["skipped_count"],
        "causal_waves": max_depth,
        "batch_count": len(batches),
        "batches": batches,
    }


def estimate_replay_impact(
    batches: list[dict[str, Any]],
    rate_limit_per_sec: float = 20.0,
    avg_latency_ms: float = 120.0,
    concurrency: int = 4,
) -> dict[str, Any]:
    """Estimate wall-clock runtime and throughput for a replay batch plan."""
    if not isinstance(batches, list):
        raise ValueError("batches must be a list")
    if rate_limit_per_sec <= 0 or avg_latency_ms <= 0 or concurrency <= 0:
        raise ValueError("rate_limit_per_sec, avg_latency_ms, and concurrency must be positive")
    total_events = sum(int(b.get("size", len(b.get("event_ids", [])))) for b in batches)
    worker_mps = (float(concurrency) * 1000.0) / float(avg_latency_ms)
    effective_mps = round(min(float(rate_limit_per_sec), worker_mps), 2)
    est_seconds = round(total_events / effective_mps, 2) if total_events > 0 else 0.0
    waves = len({int(b.get("wave", 1)) for b in batches}) if batches else 0
    return {
        "total_events": total_events,
        "batch_count": len(batches),
        "waves": waves,
        "effective_rate_per_sec": effective_mps,
        "estimated_duration_seconds": est_seconds,
        "estimated_minutes": round(est_seconds / 60.0, 2),
        "bottleneck": "rate_limit" if rate_limit_per_sec <= worker_mps else "worker_concurrency",
    }


def render_replay_plan_markdown(
    events: list[dict[str, Any]],
    now_ts: int | None = None,
    batch_size: int = 50,
    title: str = "Webhook DLQ Replay Plan",
) -> dict[str, Any]:
    """Render a concise Markdown summary of DLQ buckets and causal replay batches."""
    bkt = bucket_dlq_events(events)
    plan = plan_causal_replay_batches(events, batch_size=batch_size, now_ts=now_ts)
    impact = estimate_replay_impact(plan["batches"])
    lines = [
        f"# {title}",
        "",
        f"- Total Events: {bkt['total_events']} | Replayable: {plan['replayable_count']} | Skipped: {plan['skipped_count']} | Waves: {plan['causal_waves']}",
        f"- Est Duration: {impact['estimated_duration_seconds']}s @ {impact['effective_rate_per_sec']} evt/s",
        "",
        "## Failure Buckets",
        "| Endpoint | Status | Count | Retryable |",
        "| --- | ---: | ---: | --- |",
    ]
    for b in bkt["buckets"]:
        lines.append(f"| {b['endpoint']} | {b['status']} | {b['count']} | {b['retryable']} |")
    return {"format": "markdown", "content": "\n".join(lines), "batch_count": plan["batch_count"]}


_HANDLERS = {
    "bucket_dlq_events": bucket_dlq_events,
    "filter_replay_candidates": filter_replay_candidates,
    "plan_causal_replay_batches": plan_causal_replay_batches,
    "estimate_replay_impact": estimate_replay_impact,
    "render_replay_plan_markdown": render_replay_plan_markdown,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with structured ok/error envelopes."""
    if name not in _HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        payload = args if args is not None else {}
        if not isinstance(payload, dict):
            raise ValueError("Tool args must be a JSON object")
        result = _HANDLERS[name](**payload)
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (TypeError, ValueError, KeyError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Webhook DLQ bucketizer and replay planner")
    parser.add_argument("--list-tools", action="store_true", help="Print available tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object arguments for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "tool": ns.tool, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(ns.tool, parsed)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
