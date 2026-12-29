"""Dead-Letter Webhook Replay & Batch Planner (superai-webhook-replay-log).

Pure Python 3.12 standard-library module for filtering and deduplicating failed
webhook logs, planning ordered rate-capped replay batches, auditing idempotency
TTL safety, and generating SHA-256 checksummed replay manifests.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-replay-log"
PERMANENT_ERROR_CODES = frozenset({400, 401, 403, 404, 410, 422})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "filter_failed_events",
        "description": "Filter failed webhook event logs by status code/event_type/time and deduplicate by idempotency key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "status_codes": {"type": "array", "items": {"type": "integer"}, "default": []},
                "event_types": {"type": "array", "items": {"type": "string"}, "default": []},
                "exclude_permanent": {"type": "boolean", "default": True},
                "since": {"type": "string", "default": ""},
            },
            "required": ["events"],
        },
    },
    {
        "name": "plan_replay_batches",
        "description": "Organize eligible webhook events into rate-capped replay batches preserving ordering_key FIFO order.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "replay_start": {"type": "string"},
                "batch_size": {"type": "integer", "minimum": 1, "default": 10},
                "interval_seconds": {"type": "number", "exclusiveMinimum": 0, "default": 30.0},
            },
            "required": ["events", "replay_start"],
        },
    },
    {
        "name": "audit_idempotency_safety",
        "description": "Evaluate whether queued replay events remain inside the target receiver idempotency TTL window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "replay_start": {"type": "string"},
                "idempotency_ttl_seconds": {"type": "number", "exclusiveMinimum": 0, "default": 86400.0},
            },
            "required": ["events", "replay_start"],
        },
    },
    {
        "name": "build_replay_manifest",
        "description": "Build a complete, SHA-256 checksummed webhook replay plan manifest combining filtering, batching, and TTL safety checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "replay_start": {"type": "string"},
                "batch_size": {"type": "integer", "minimum": 1, "default": 10},
                "interval_seconds": {"type": "number", "exclusiveMinimum": 0, "default": 30.0},
                "idempotency_ttl_seconds": {"type": "number", "exclusiveMinimum": 0, "default": 86400.0},
                "exclude_permanent": {"type": "boolean", "default": True},
            },
            "required": ["events", "replay_start"],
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


def _fmt_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def filter_failed_events(
    events: list[dict[str, Any]],
    status_codes: list[int] | None = None,
    event_types: list[str] | None = None,
    exclude_permanent: bool = True,
    since: str = "",
) -> dict[str, Any]:
    """Filter failed webhook logs and deduplicate by idempotency key."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")

    allowed_codes = {int(c) for c in (status_codes or [])}
    allowed_types = {str(t).strip().lower() for t in (event_types or []) if str(t).strip()}
    since_dt = _parse_iso_utc(since, "since") if since and str(since).strip() else None

    by_key: dict[str, tuple[datetime, dict[str, Any]]] = {}
    excluded_permanent = 0
    excluded_filter = 0
    duplicates_removed = 0

    for idx, raw in enumerate(events):
        if not isinstance(raw, dict):
            raise ValueError(f"events[{idx}] must be an object")
        ev_id = str(raw.get("event_id", f"evt-{idx + 1}")).strip()
        code = int(raw.get("status_code", 503))
        ev_type = str(raw.get("event_type", "generic")).strip() or "generic"
        dt = _parse_iso_utc(raw.get("timestamp", ""), f"events[{idx}].timestamp")
        idem = str(raw.get("idempotency_key", ev_id)).strip() or ev_id
        order_key = str(raw.get("ordering_key", "default")).strip() or "default"

        if exclude_permanent and code in PERMANENT_ERROR_CODES:
            excluded_permanent += 1
            continue
        if allowed_codes and code not in allowed_codes:
            excluded_filter += 1
            continue
        if allowed_types and ev_type.lower() not in allowed_types:
            excluded_filter += 1
            continue
        if since_dt is not None and dt < since_dt:
            excluded_filter += 1
            continue

        record = {
            "event_id": ev_id,
            "idempotency_key": idem,
            "ordering_key": order_key,
            "event_type": ev_type,
            "status_code": code,
            "timestamp": _fmt_utc(dt),
        }
        if idem in by_key:
            duplicates_removed += 1
            if dt >= by_key[idem][0]:
                by_key[idem] = (dt, record)
        else:
            by_key[idem] = (dt, record)

    ordered = [pair[1] for pair in sorted(by_key.values(), key=lambda p: (p[0], p[1]["ordering_key"], p[1]["event_id"]))]
    return {
        "input_count": len(events),
        "eligible_count": len(ordered),
        "duplicates_removed": duplicates_removed,
        "excluded_permanent": excluded_permanent,
        "excluded_by_filter": excluded_filter,
        "events": ordered,
    }


def plan_replay_batches(
    events: list[dict[str, Any]],
    replay_start: str,
    batch_size: int = 10,
    interval_seconds: float = 30.0,
) -> dict[str, Any]:
    """Group events into rate-capped FIFO-ordered batches."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    bsz = int(batch_size)
    interval = float(interval_seconds)
    if bsz < 1 or interval <= 0:
        raise ValueError("batch_size must be >= 1 and interval_seconds positive")
    start_dt = _parse_iso_utc(replay_start, "replay_start")

    ordered = sorted(events, key=lambda e: (_parse_iso_utc(e["timestamp"]), str(e.get("ordering_key", "default")), str(e.get("event_id", ""))))
    batches: list[dict[str, Any]] = []
    last_batch_by_key: dict[str, int] = {}

    for ev in ordered:
        ok = str(ev.get("ordering_key", "default")).strip() or "default"
        min_idx = last_batch_by_key.get(ok, 0)
        placed = False
        for b_idx in range(min_idx, len(batches)):
            if len(batches[b_idx]["events"]) < bsz:
                batches[b_idx]["events"].append(ev)
                last_batch_by_key[ok] = b_idx
                placed = True
                break
        if not placed:
            new_idx = len(batches)
            sched_dt = start_dt + timedelta(seconds=new_idx * interval)
            batches.append(
                {
                    "batch_number": new_idx + 1,
                    "scheduled_at": _fmt_utc(sched_dt),
                    "events": [ev],
                }
            )
            last_batch_by_key[ok] = new_idx

    for b in batches:
        b["event_count"] = len(b["events"])

    est_duration = round((len(batches) - 1) * interval, 1) if len(batches) > 1 else 0.0
    return {
        "total_events": len(ordered),
        "batch_size": bsz,
        "interval_seconds": interval,
        "batch_count": len(batches),
        "estimated_duration_seconds": est_duration,
        "batches": batches,
    }


def audit_idempotency_safety(
    events: list[dict[str, Any]],
    replay_start: str,
    idempotency_ttl_seconds: float = 86400.0,
) -> dict[str, Any]:
    """Audit whether replay events fall inside receiver idempotency TTL."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    ttl = float(idempotency_ttl_seconds)
    if ttl <= 0:
        raise ValueError("idempotency_ttl_seconds must be positive")
    start_dt = _parse_iso_utc(replay_start, "replay_start")

    safe_ids: list[str] = []
    at_risk: list[dict[str, Any]] = []
    for idx, ev in enumerate(events):
        ev_id = str(ev.get("event_id", f"evt-{idx + 1}")).strip()
        ev_dt = _parse_iso_utc(ev.get("timestamp", ""), f"events[{idx}].timestamp")
        age_sec = (start_dt - ev_dt).total_seconds()
        if age_sec <= ttl:
            safe_ids.append(ev_id)
        else:
            at_risk.append({"event_id": ev_id, "age_seconds": round(age_sec, 1), "ttl_seconds": ttl})

    return {
        "ttl_seconds": ttl,
        "total_events": len(events),
        "safe_count": len(safe_ids),
        "expired_risk_count": len(at_risk),
        "all_safe": len(at_risk) == 0,
        "expired_risk_events": at_risk,
    }


def build_replay_manifest(
    events: list[dict[str, Any]],
    replay_start: str,
    batch_size: int = 10,
    interval_seconds: float = 30.0,
    idempotency_ttl_seconds: float = 86400.0,
    exclude_permanent: bool = True,
) -> dict[str, Any]:
    """Generate a SHA-256 checksummed webhook replay plan manifest."""
    filtered = filter_failed_events(events, exclude_permanent=exclude_permanent)
    batched = plan_replay_batches(
        filtered["events"],
        replay_start=replay_start,
        batch_size=batch_size,
        interval_seconds=interval_seconds,
    )
    safety = audit_idempotency_safety(
        filtered["events"],
        replay_start=replay_start,
        idempotency_ttl_seconds=idempotency_ttl_seconds,
    )

    body = {
        "replay_start": replay_start,
        "eligible_events": filtered["eligible_count"],
        "batch_count": batched["batch_count"],
        "batches": batched["batches"],
        "idempotency_all_safe": safety["all_safe"],
    }
    checksum = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    return {
        "manifest_sha256": checksum,
        "filtering": {
            "input_count": filtered["input_count"],
            "eligible_count": filtered["eligible_count"],
            "duplicates_removed": filtered["duplicates_removed"],
            "excluded_permanent": filtered["excluded_permanent"],
        },
        "idempotency_audit": safety,
        "plan": batched,
    }


TOOL_HANDLERS = {
    "filter_failed_events": filter_failed_events,
    "plan_replay_batches": plan_replay_batches,
    "audit_idempotency_safety": audit_idempotency_safety,
    "build_replay_manifest": build_replay_manifest,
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
    parser = argparse.ArgumentParser(description="Dead-Letter Webhook Replay & Batch Planner CLI")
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
