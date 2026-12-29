"""Idempotent Usage Metering & Rollup Engine (superai-usage-meter-agg).

Pure Python 3.12 stdlib MCP plugin aggregating metered billing events using
sum, max, unique_count, and last reducers with idempotency deduplication,
late-arrival watermarks, and hourly/daily rollups.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-usage-meter-agg"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "aggregate_meter_events",
        "description": (
            "Deduplicate metered billing events by idempotency key and aggregate "
            "using sum, max, unique_count, or last per customer/metric/window."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "aggregation": {
                    "type": "string",
                    "enum": ["sum", "max", "unique_count", "last"],
                    "default": "sum",
                },
                "granularity": {"type": "string", "enum": ["hour", "day"], "default": "hour"},
                "watermark_timestamp": {"type": "string"},
                "allowed_lateness_hours": {"type": "number", "minimum": 0, "default": 24.0},
            },
            "required": ["events"],
        },
    },
    {
        "name": "detect_duplicate_and_late",
        "description": (
            "Audit raw metering events for duplicate idempotency keys, missing "
            "required fields, and late-arriving records past the watermark."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "watermark_timestamp": {"type": "string"},
                "allowed_lateness_hours": {"type": "number", "minimum": 0, "default": 24.0},
            },
            "required": ["events"],
        },
    },
    {
        "name": "rollup_period_summary",
        "description": (
            "Roll aggregated meter windows into customer-level billable totals "
            "by metric."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "buckets": {"type": "array", "items": {"type": "object"}},
                "mode": {"type": "string", "enum": ["sum", "max"], "default": "sum"},
            },
            "required": ["buckets"],
        },
    },
    {
        "name": "close_billing_window",
        "description": (
            "Finalize a billing period from raw events and produce a seal-ready "
            "summary with deterministic SHA-256 checksum."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "period_id": {"type": "string"},
                "events": {"type": "array", "items": {"type": "object"}},
                "aggregation": {
                    "type": "string",
                    "enum": ["sum", "max", "unique_count", "last"],
                    "default": "sum",
                },
                "watermark_timestamp": {"type": "string"},
                "allowed_lateness_hours": {"type": "number", "minimum": 0, "default": 24.0},
            },
            "required": ["period_id", "events"],
        },
    },
]


def _num(val: Any, name: str) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    return out


def _parse_ts(raw: Any) -> dt.datetime:
    text = str(raw).strip().replace("Z", "+00:00")
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO timestamp: {raw!r}") from exc
    if parsed.tzinfo is not None:
        return parsed.astimezone(dt.timezone.utc).replace(tzinfo=None)
    return parsed


def _bucket_key(ts: dt.datetime, granularity: str) -> str:
    if granularity == "hour":
        return ts.strftime("%Y-%m-%dT%H:00:00Z")
    return ts.strftime("%Y-%m-%d")


def detect_duplicate_and_late(
    events: list[dict[str, Any]],
    watermark_timestamp: str | None = None,
    allowed_lateness_hours: float = 24.0,
) -> dict[str, Any]:
    """Scan raw metering events for duplicates, schema errors, and lateness."""
    if not isinstance(events, list) or not events:
        raise ValueError("'events' must be a non-empty list.")
    lateness_delta = dt.timedelta(hours=max(0.0, _num(allowed_lateness_hours, "allowed_lateness_hours")))
    cutoff: dt.datetime | None = None
    if watermark_timestamp:
        cutoff = _parse_ts(watermark_timestamp) - lateness_delta

    seen_keys: set[str] = set()
    duplicates: list[str] = []
    late_ids: list[str] = []
    invalid_indices: list[int] = []

    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            invalid_indices.append(idx)
            continue
        if not ev.get("customer_id") or not ev.get("metric") or not ev.get("timestamp"):
            invalid_indices.append(idx)
            continue
        ts = _parse_ts(ev["timestamp"])
        idem = str(ev.get("idempotency_key") or "").strip()
        if idem:
            if idem in seen_keys:
                duplicates.append(idem)
                continue
            seen_keys.add(idem)
        if cutoff is not None and ts < cutoff:
            late_ids.append(idem or f"idx_{idx}")

    return {
        "plugin_id": PLUGIN_ID,
        "events_scanned": len(events),
        "duplicate_count": len(duplicates),
        "late_count": len(late_ids),
        "invalid_count": len(invalid_indices),
        "duplicate_keys": duplicates,
        "late_event_ids": late_ids,
        "invalid_indices": invalid_indices,
    }


def aggregate_meter_events(
    events: list[dict[str, Any]],
    aggregation: str = "sum",
    granularity: str = "hour",
    watermark_timestamp: str | None = None,
    allowed_lateness_hours: float = 24.0,
) -> dict[str, Any]:
    """Aggregate deduplicated metering events across time windows."""
    if not isinstance(events, list) or not events:
        raise ValueError("'events' must be a non-empty list.")
    if aggregation not in {"sum", "max", "unique_count", "last"}:
        raise ValueError(f"Unsupported aggregation: {aggregation!r}.")
    if granularity not in {"hour", "day"}:
        raise ValueError(f"Unsupported granularity: {granularity!r}.")
    lateness_delta = dt.timedelta(hours=max(0.0, _num(allowed_lateness_hours, "allowed_lateness_hours")))
    cutoff = (_parse_ts(watermark_timestamp) - lateness_delta) if watermark_timestamp else None

    seen_keys: set[str] = set()
    dup_dropped = 0
    late_dropped = 0
    accepted = 0

    groups: dict[tuple[str, str, str], dict[str, Any]] = {}
    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"events[{idx}] must be an object.")
        cid = str(ev.get("customer_id", "")).strip()
        metric = str(ev.get("metric", "")).strip()
        if not cid or not metric or "timestamp" not in ev:
            raise ValueError(f"events[{idx}] missing customer_id, metric, or timestamp.")
        ts = _parse_ts(ev["timestamp"])
        idem = str(ev.get("idempotency_key") or "").strip()
        if idem:
            if idem in seen_keys:
                dup_dropped += 1
                continue
            seen_keys.add(idem)
        if cutoff is not None and ts < cutoff:
            late_dropped += 1
            continue

        accepted += 1
        win = _bucket_key(ts, granularity)
        key = (cid, metric, win)
        slot = groups.setdefault(
            key,
            {"sum": 0.0, "max": None, "unique": set(), "last_ts": None, "last_val": 0.0, "count": 0},
        )
        slot["count"] += 1
        if aggregation == "unique_count":
            slot["unique"].add(str(ev.get("distinct_id", ev.get("value", ""))))
        else:
            val = _num(ev.get("value", 0.0), f"events[{idx}].value")
            slot["sum"] += val
            slot["max"] = val if slot["max"] is None else max(slot["max"], val)
            if slot["last_ts"] is None or ts >= slot["last_ts"]:
                slot["last_ts"] = ts
                slot["last_val"] = val

    buckets: list[dict[str, Any]] = []
    for (cid, metric, win), slot in sorted(groups.items()):
        if aggregation == "sum":
            agg_val = slot["sum"]
        elif aggregation == "max":
            agg_val = slot["max"] if slot["max"] is not None else 0.0
        elif aggregation == "unique_count":
            agg_val = float(len(slot["unique"]))
        else:
            agg_val = slot["last_val"]
        buckets.append(
            {
                "customer_id": cid,
                "metric": metric,
                "window": win,
                "value": round(agg_val, 4),
                "event_count": slot["count"],
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "aggregation": aggregation,
        "granularity": granularity,
        "events_received": len(events),
        "events_accepted": accepted,
        "duplicates_dropped": dup_dropped,
        "late_dropped": late_dropped,
        "bucket_count": len(buckets),
        "buckets": buckets,
    }


def rollup_period_summary(
    buckets: list[dict[str, Any]],
    mode: str = "sum",
) -> dict[str, Any]:
    """Roll window buckets up to customer/metric totals."""
    if not isinstance(buckets, list) or not buckets:
        raise ValueError("'buckets' must be a non-empty list.")
    if mode not in {"sum", "max"}:
        raise ValueError(f"Unsupported rollup mode: {mode!r}.")

    totals: dict[tuple[str, str], float] = {}
    for b in buckets:
        cid = str(b["customer_id"])
        metric = str(b["metric"])
        val = _num(b.get("value", 0.0), "value")
        key = (cid, metric)
        if mode == "sum":
            totals[key] = totals.get(key, 0.0) + val
        else:
            totals[key] = val if key not in totals else max(totals[key], val)

    summary = [
        {"customer_id": cid, "metric": metric, "total_value": round(val, 4)}
        for (cid, metric), val in sorted(totals.items())
    ]
    return {"plugin_id": PLUGIN_ID, "mode": mode, "row_count": len(summary), "summary": summary}


def close_billing_window(
    period_id: str,
    events: list[dict[str, Any]],
    aggregation: str = "sum",
    watermark_timestamp: str | None = None,
    allowed_lateness_hours: float = 24.0,
) -> dict[str, Any]:
    """Produce a sealed period digest with deterministic SHA-256 checksum."""
    agg = aggregate_meter_events(
        events=events,
        aggregation=aggregation,
        granularity="day",
        watermark_timestamp=watermark_timestamp,
        allowed_lateness_hours=allowed_lateness_hours,
    )
    rolled = rollup_period_summary(agg["buckets"], mode="max" if aggregation == "max" else "sum") if agg["buckets"] else {"summary": []}
    canonical = json.dumps({"period_id": period_id, "summary": rolled["summary"]}, sort_keys=True, separators=(",", ":"))
    checksum = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return {
        "plugin_id": PLUGIN_ID,
        "period_id": str(period_id),
        "sealed": True,
        "events_accepted": agg["events_accepted"],
        "duplicates_dropped": agg["duplicates_dropped"],
        "late_dropped": agg["late_dropped"],
        "checksum_sha256": checksum,
        "summary": rolled["summary"],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "aggregate_meter_events":
        return aggregate_meter_events(
            events=args.get("events", []),
            aggregation=str(args.get("aggregation", "sum")),
            granularity=str(args.get("granularity", "hour")),
            watermark_timestamp=args.get("watermark_timestamp"),
            allowed_lateness_hours=float(args.get("allowed_lateness_hours", 24.0)),
        )
    if name == "detect_duplicate_and_late":
        return detect_duplicate_and_late(
            events=args.get("events", []),
            watermark_timestamp=args.get("watermark_timestamp"),
            allowed_lateness_hours=float(args.get("allowed_lateness_hours", 24.0)),
        )
    if name == "rollup_period_summary":
        return rollup_period_summary(buckets=args.get("buckets", []), mode=str(args.get("mode", "sum")))
    if name == "close_billing_window":
        return close_billing_window(
            period_id=str(args.get("period_id", "period")),
            events=args.get("events", []),
            aggregation=str(args.get("aggregation", "sum")),
            watermark_timestamp=args.get("watermark_timestamp"),
            allowed_lateness_hours=float(args.get("allowed_lateness_hours", 24.0)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Idempotent Usage Metering & Rollup Engine CLI")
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
