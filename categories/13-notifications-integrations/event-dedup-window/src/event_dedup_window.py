"""Idempotent Event Stream & Outbox Simulator (superai-event-dedup-window).

Pure Python 3.12 standard-library simulator covering sliding-window
deduplication, out-of-order watermark lateness, transactional outbox relay
polling, lag telemetry, and safe ordered DLQ replay batch planning.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import random
import sys
from typing import Any

PLUGIN_ID = "superai-event-dedup-window"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_dedup_stream",
        "description": "Simulate at-least-once event delivery through a sliding dedup window and out-of-order watermark.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "dedup_window_seconds": {"type": "number", "exclusiveMinimum": 0, "default": 600.0},
                "allowed_lateness_seconds": {"type": "number", "minimum": 0, "default": 120.0},
            },
            "required": ["events"],
        },
    },
    {
        "name": "simulate_outbox_relay",
        "description": "Simulate a transactional outbox relay poller with deterministic failure injection, retries, and DLQ overflow.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pending_events": {"type": "integer", "minimum": 0, "default": 40},
                "batch_size": {"type": "integer", "minimum": 1, "default": 10},
                "max_polls": {"type": "integer", "minimum": 1, "default": 10},
                "failure_rate_pct": {"type": "number", "minimum": 0, "maximum": 100, "default": 10.0},
                "max_retries": {"type": "integer", "minimum": 1, "default": 3},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "evaluate_watermark_lag",
        "description": "Analyze event-time vs arrival-time lag percentiles and recommend allowed_lateness_seconds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "target_capture_pct": {"type": "number", "exclusiveMinimum": 0, "maximum": 100, "default": 95.0},
            },
            "required": ["events"],
        },
    },
    {
        "name": "plan_dlq_replay",
        "description": "Filter poison records and organize dead-letter queue events into ordered, rate-capped replay batches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dlq_events": {"type": "array", "items": {"type": "object"}},
                "batch_size": {"type": "integer", "minimum": 1, "default": 10},
                "max_attempts": {"type": "integer", "minimum": 1, "default": 5},
            },
            "required": ["dlq_events"],
        },
    },
]


def _parse_iso_utc(raw: str, field_name: str = "timestamp") -> datetime:
    text = str(raw or "").strip()
    if not text:
        raise ValueError(f"{field_name} must be a non-empty ISO-8601 string")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 {field_name}: {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = (len(sorted_vals) - 1) * pct
    low = int(pos)
    high = min(low + 1, len(sorted_vals) - 1)
    frac = pos - low
    return round(sorted_vals[low] + (sorted_vals[high] - sorted_vals[low]) * frac, 2)


def simulate_dedup_stream(
    events: list[dict[str, Any]],
    dedup_window_seconds: float = 600.0,
    allowed_lateness_seconds: float = 120.0,
) -> dict[str, Any]:
    """Process an event stream through a sliding dedup window and watermark."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    dedup_win = float(dedup_window_seconds)
    lateness = float(allowed_lateness_seconds)
    if dedup_win <= 0 or lateness < 0:
        raise ValueError("dedup_window_seconds must be positive and allowed_lateness_seconds non-negative")

    watermark: datetime | None = None
    seen_window: dict[str, datetime] = {}
    ever_seen: set[str] = set()
    counts = {
        "processed": 0,
        "duplicate_dropped": 0,
        "late_to_dlq": 0,
        "reprocessed_after_eviction": 0,
    }
    peak_window_keys = 0
    decisions: list[dict[str, Any]] = []

    for idx, raw in enumerate(events):
        if not isinstance(raw, dict):
            raise ValueError(f"events[{idx}] must be an object")
        ev_id = str(raw.get("event_id", "")).strip()
        if not ev_id:
            raise ValueError(f"events[{idx}].event_id must be non-empty")
        ev_dt = _parse_iso_utc(raw.get("event_time", raw.get("timestamp", "")), f"events[{idx}].event_time")
        arr_raw = raw.get("arrival_time", raw.get("event_time", raw.get("timestamp", "")))
        arr_dt = _parse_iso_utc(arr_raw, f"events[{idx}].arrival_time")

        expired = [k for k, ts in seen_window.items() if (arr_dt - ts).total_seconds() > dedup_win]
        for k in expired:
            del seen_window[k]

        if watermark is not None and (watermark - ev_dt).total_seconds() > lateness:
            outcome = "late_to_dlq"
        elif ev_id in seen_window:
            outcome = "duplicate_dropped"
        else:
            if ev_id in ever_seen:
                outcome = "reprocessed_after_eviction"
            else:
                outcome = "processed"
            seen_window[ev_id] = arr_dt
            ever_seen.add(ev_id)
            if watermark is None or ev_dt > watermark:
                watermark = ev_dt

        counts[outcome] += 1
        if len(seen_window) > peak_window_keys:
            peak_window_keys = len(seen_window)

        decisions.append(
            {
                "event_id": ev_id,
                "event_time": ev_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "arrival_time": arr_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "outcome": outcome,
            }
        )

    return {
        "total_events": len(events),
        "dedup_window_seconds": dedup_win,
        "allowed_lateness_seconds": lateness,
        "watermark": watermark.strftime("%Y-%m-%dT%H:%M:%SZ") if watermark else None,
        "peak_window_keys": peak_window_keys,
        "summary": counts,
        "decisions": decisions,
    }


def simulate_outbox_relay(
    pending_events: int = 40,
    batch_size: int = 10,
    max_polls: int = 10,
    failure_rate_pct: float = 10.0,
    max_retries: int = 3,
    seed: int = 42,
) -> dict[str, Any]:
    """Simulate transactional outbox relay polling with retries and DLQ overflow."""
    total = int(pending_events)
    bsz = int(batch_size)
    polls = int(max_polls)
    fail_p = float(failure_rate_pct) / 100.0
    retries_cap = int(max_retries)

    if total < 0 or bsz < 1 or polls < 1 or retries_cap < 1:
        raise ValueError("pending_events>=0 and batch_size/max_polls/max_retries>=1 required")
    if fail_p < 0.0 or fail_p > 1.0:
        raise ValueError("failure_rate_pct must be between 0 and 100")

    rng = random.Random(int(seed))
    queue: list[dict[str, int]] = [{"id": i, "attempts": 0} for i in range(1, total + 1)]
    published = 0
    dlq_count = 0
    retry_events = 0
    poll_trace: list[dict[str, int]] = []

    for poll_idx in range(1, polls + 1):
        if not queue:
            break
        batch = queue[:bsz]
        queue = queue[bsz:]
        poll_pub = 0
        poll_retry = 0
        poll_dlq = 0
        requeue: list[dict[str, int]] = []
        for item in batch:
            item["attempts"] += 1
            if rng.random() < fail_p:
                if item["attempts"] >= retries_cap:
                    dlq_count += 1
                    poll_dlq += 1
                else:
                    retry_events += 1
                    poll_retry += 1
                    requeue.append(item)
            else:
                published += 1
                poll_pub += 1
        queue.extend(requeue)
        poll_trace.append(
            {
                "poll": poll_idx,
                "published": poll_pub,
                "retried": poll_retry,
                "dlq": poll_dlq,
                "remaining": len(queue),
            }
        )

    return {
        "seed": int(seed),
        "initial_pending": total,
        "polls_executed": len(poll_trace),
        "published_count": published,
        "dlq_count": dlq_count,
        "remaining_backlog": len(queue),
        "total_retries": retry_events,
        "drained": len(queue) == 0,
        "poll_trace": poll_trace,
    }


def evaluate_watermark_lag(
    events: list[dict[str, Any]],
    target_capture_pct: float = 95.0,
) -> dict[str, Any]:
    """Compute event-time lag percentiles and recommend allowed_lateness_seconds."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    cap_pct = float(target_capture_pct)
    if cap_pct <= 0.0 or cap_pct > 100.0:
        raise ValueError("target_capture_pct must be in (0, 100]")

    lags: list[float] = []
    out_of_order = 0
    max_ev_dt: datetime | None = None

    for idx, raw in enumerate(events):
        if not isinstance(raw, dict):
            raise ValueError(f"events[{idx}] must be an object")
        ev_dt = _parse_iso_utc(raw.get("event_time", ""), f"events[{idx}].event_time")
        arr_dt = _parse_iso_utc(raw.get("arrival_time", ""), f"events[{idx}].arrival_time")
        lag = max(0.0, (arr_dt - ev_dt).total_seconds())
        lags.append(round(lag, 2))
        if max_ev_dt is not None and ev_dt < max_ev_dt:
            out_of_order += 1
        elif max_ev_dt is None or ev_dt > max_ev_dt:
            max_ev_dt = ev_dt

    lags.sort()
    rec_lateness = _percentile(lags, cap_pct / 100.0)
    return {
        "event_count": len(events),
        "out_of_order_count": out_of_order,
        "out_of_order_pct": round((out_of_order / len(events) * 100.0) if events else 0.0, 2),
        "p50_lag_seconds": _percentile(lags, 0.50),
        "p95_lag_seconds": _percentile(lags, 0.95),
        "max_lag_seconds": max(lags) if lags else 0.0,
        "target_capture_pct": cap_pct,
        "recommended_allowed_lateness_seconds": rec_lateness,
    }


def plan_dlq_replay(
    dlq_events: list[dict[str, Any]],
    batch_size: int = 10,
    max_attempts: int = 5,
) -> dict[str, Any]:
    """Filter poison records and build ordered replay batches from DLQ events."""
    if not isinstance(dlq_events, list):
        raise ValueError("dlq_events must be a list")
    bsz = int(batch_size)
    cap = int(max_attempts)
    if bsz < 1 or cap < 1:
        raise ValueError("batch_size and max_attempts must be >= 1")

    eligible: list[tuple[datetime, dict[str, Any]]] = []
    quarantined: list[dict[str, Any]] = []

    for idx, raw in enumerate(dlq_events):
        if not isinstance(raw, dict):
            raise ValueError(f"dlq_events[{idx}] must be an object")
        ev_id = str(raw.get("event_id", f"dlq-{idx + 1}")).strip()
        error_code = str(raw.get("error_code", "transient")).strip().lower()
        attempts = int(raw.get("attempts", 1))
        ts_dt = _parse_iso_utc(raw.get("event_time", "2026-06-25T00:00:00Z"), f"dlq_events[{idx}].event_time")
        is_poison = error_code in {"schema_invalid", "poison", "malformed", "bad_payload"}

        if is_poison or attempts >= cap:
            quarantined.append(
                {
                    "event_id": ev_id,
                    "reason": "poison_payload" if is_poison else "max_attempts_exceeded",
                    "error_code": error_code,
                    "attempts": attempts,
                }
            )
        else:
            eligible.append(
                (
                    ts_dt,
                    {
                        "event_id": ev_id,
                        "event_time": ts_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "error_code": error_code,
                        "attempts": attempts,
                    },
                )
            )

    eligible.sort(key=lambda pair: (pair[0], pair[1]["event_id"]))
    batches: list[list[dict[str, Any]]] = []
    ordered_records = [item for _, item in eligible]
    for offset in range(0, len(ordered_records), bsz):
        batches.append(ordered_records[offset : offset + bsz])

    return {
        "total_dlq_events": len(dlq_events),
        "eligible_for_replay": len(ordered_records),
        "quarantined_count": len(quarantined),
        "batch_count": len(batches),
        "batch_size": bsz,
        "quarantined": quarantined,
        "batches": batches,
    }


TOOL_HANDLERS = {
    "simulate_dedup_stream": simulate_dedup_stream,
    "simulate_outbox_relay": simulate_outbox_relay,
    "evaluate_watermark_lag": evaluate_watermark_lag,
    "plan_dlq_replay": plan_dlq_replay,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Idempotent Event Stream & Outbox Simulator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
