"""Notification Batching & Quiet-Hour Optimizer (superai-digest-schedule-op).

Pure Python 3.12 standard-library optimizer batching notifications into
timezone-aware digest windows with quiet-hour protection, critical bypass
rules, daily volume-cap simulations, and cadence recommendations.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import sys
from typing import Any

PLUGIN_ID = "superai-digest-schedule-op"
URGENCY_RANK: dict[str, int] = {"critical": 4, "high": 3, "normal": 2, "low": 1}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "schedule_digest_batches",
        "description": "Route notifications to immediate delivery (critical bypass) or local digest windows honoring timezone and quiet hours.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notifications": {"type": "array", "items": {"type": "object"}},
                "user_prefs": {"type": "object", "default": {}},
                "default_quiet_hours": {"type": "array", "items": {"type": "integer"}, "default": [22, 8]},
                "default_digest_hours": {"type": "array", "items": {"type": "integer"}, "default": [9, 17]},
                "bypass_urgencies": {"type": "array", "items": {"type": "string"}, "default": ["critical"]},
            },
            "required": ["notifications"],
        },
    },
    {
        "name": "simulate_volume_caps",
        "description": "Simulate per-user daily notification delivery caps, preserving higher urgency messages and deferring overflow.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notifications": {"type": "array", "items": {"type": "object"}},
                "daily_cap": {"type": "integer", "minimum": 1, "default": 10},
                "critical_exempt": {"type": "boolean", "default": True},
            },
            "required": ["notifications"],
        },
    },
    {
        "name": "evaluate_quiet_hour_coverage",
        "description": "Measure quiet-hour arrival counts, suppressed interruptions, and critical bypasses across users.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notifications": {"type": "array", "items": {"type": "object"}},
                "user_prefs": {"type": "object", "default": {}},
                "default_quiet_hours": {"type": "array", "items": {"type": "integer"}, "default": [22, 8]},
                "bypass_urgencies": {"type": "array", "items": {"type": "string"}, "default": ["critical"]},
            },
            "required": ["notifications"],
        },
    },
    {
        "name": "recommend_digest_cadence",
        "description": "Recommend an optimal notification digest cadence from arrival volume and quiet-hour interruption ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notifications": {"type": "array", "items": {"type": "object"}},
                "user_prefs": {"type": "object", "default": {}},
                "default_quiet_hours": {"type": "array", "items": {"type": "integer"}, "default": [22, 8]},
            },
            "required": ["notifications"],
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


def _validate_hours_pair(pair: list[int] | None, fallback: list[int], name: str) -> tuple[int, int]:
    vals = pair if pair is not None else fallback
    if len(vals) != 2:
        raise ValueError(f"{name} must be a 2-element [start_hour, end_hour] list")
    s, e = int(vals[0]), int(vals[1])
    if not (0 <= s <= 23 and 0 <= e <= 23):
        raise ValueError(f"{name} values must be in 0..23")
    return s, e


def _is_quiet(hour: int, q_start: int, q_end: int) -> bool:
    if q_start == q_end:
        return False
    if q_start < q_end:
        return q_start <= hour < q_end
    return hour >= q_start or hour < q_end


def _next_digest_utc(local_dt: datetime, tz_offset_hr: float, digest_hours: list[int]) -> datetime:
    hours = sorted({int(h) for h in digest_hours if 0 <= int(h) <= 23}) or [9]
    candidates: list[datetime] = []
    for day_shift in (0, 1):
        base_day = (local_dt + timedelta(days=day_shift)).date()
        for hr in hours:
            cand = datetime(base_day.year, base_day.month, base_day.day, hr, 0, 0, tzinfo=timezone.utc)
            if cand > local_dt:
                candidates.append(cand)
    chosen_local = min(candidates)
    return chosen_local - timedelta(hours=tz_offset_hr)


def _normalize_notifications(raw_list: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(raw_list, list):
        raise ValueError("notifications must be a list")
    items: list[dict[str, Any]] = []
    for idx, raw in enumerate(raw_list):
        if not isinstance(raw, dict):
            raise ValueError(f"notifications[{idx}] must be an object")
        nid = str(raw.get("id", f"ntf-{idx + 1}")).strip()
        user = str(raw.get("user", "default")).strip() or "default"
        dt = _parse_iso_utc(raw.get("timestamp", ""), f"notifications[{idx}].timestamp")
        urgency = str(raw.get("urgency", "normal")).strip().lower()
        if urgency not in URGENCY_RANK:
            urgency = "normal"
        items.append(
            {
                "id": nid,
                "user": user,
                "dt": dt,
                "timestamp": _fmt_utc(dt),
                "urgency": urgency,
                "title": str(raw.get("title", nid)).strip(),
                "channel": str(raw.get("channel", "inbox")).strip() or "inbox",
            }
        )
    items.sort(key=lambda item: (item["dt"], -URGENCY_RANK[item["urgency"]], item["id"]))
    return items


def _prefs_for_user(
    user: str,
    user_prefs: dict[str, Any] | None,
    default_quiet: tuple[int, int],
    default_digest: list[int],
) -> tuple[float, tuple[int, int], list[int]]:
    raw = (user_prefs or {}).get(user, {}) if isinstance(user_prefs, dict) else {}
    tz_off = float(raw.get("tz_offset_hours", 0.0))
    qh = _validate_hours_pair(raw.get("quiet_hours"), list(default_quiet), f"user_prefs[{user}].quiet_hours")
    dh = raw.get("digest_hours", default_digest)
    digest_list = [int(h) for h in dh] if isinstance(dh, list) and dh else list(default_digest)
    return tz_off, qh, digest_list


def schedule_digest_batches(
    notifications: list[dict[str, Any]],
    user_prefs: dict[str, Any] | None = None,
    default_quiet_hours: list[int] | None = None,
    default_digest_hours: list[int] | None = None,
    bypass_urgencies: list[str] | None = None,
) -> dict[str, Any]:
    """Schedule notifications as immediate sends or timezone-aware digest batches."""
    def_quiet = _validate_hours_pair(default_quiet_hours, [22, 8], "default_quiet_hours")
    def_digest = [int(h) for h in (default_digest_hours or [9, 17])]
    bypass = {str(u).strip().lower() for u in (bypass_urgencies if bypass_urgencies is not None else ["critical"])}

    items = _normalize_notifications(notifications)
    immediate: list[dict[str, Any]] = []
    batches: dict[tuple[str, str], dict[str, Any]] = {}

    for item in items:
        tz_off, qh, dh = _prefs_for_user(item["user"], user_prefs, def_quiet, def_digest)
        local_dt = item["dt"] + timedelta(hours=tz_off)
        quiet_hit = _is_quiet(local_dt.hour, qh[0], qh[1])

        if item["urgency"] in bypass:
            immediate.append(
                {
                    "id": item["id"],
                    "user": item["user"],
                    "urgency": item["urgency"],
                    "deliver_at": item["timestamp"],
                    "reason": "urgency_bypass_quiet" if quiet_hit else "urgency_immediate",
                    "title": item["title"],
                }
            )
            continue

        send_utc = _next_digest_utc(local_dt, tz_off, dh)
        send_key = (item["user"], _fmt_utc(send_utc))
        bucket = batches.setdefault(
            send_key,
            {
                "user": item["user"],
                "deliver_at": _fmt_utc(send_utc),
                "tz_offset_hours": tz_off,
                "item_count": 0,
                "quiet_deferred_count": 0,
                "items": [],
            },
        )
        bucket["item_count"] += 1
        if quiet_hit:
            bucket["quiet_deferred_count"] += 1
        bucket["items"].append({"id": item["id"], "urgency": item["urgency"], "title": item["title"]})

    batch_list = sorted(batches.values(), key=lambda b: (b["deliver_at"], b["user"]))
    total_events = len(items)
    total_deliveries = len(immediate) + len(batch_list)
    reduction_pct = round(((total_events - total_deliveries) / total_events * 100.0) if total_events else 0.0, 2)

    return {
        "input_notification_count": total_events,
        "immediate_count": len(immediate),
        "digest_batch_count": len(batch_list),
        "total_delivery_events": total_deliveries,
        "interruption_reduction_pct": reduction_pct,
        "immediate": immediate,
        "batches": batch_list,
    }


def simulate_volume_caps(
    notifications: list[dict[str, Any]],
    daily_cap: int = 10,
    critical_exempt: bool = True,
) -> dict[str, Any]:
    """Simulate per-user daily notification caps preserving critical urgency."""
    cap = int(daily_cap)
    if cap < 1:
        raise ValueError("daily_cap must be >= 1")

    items = _normalize_notifications(notifications)
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for item in items:
        day_key = (item["user"], item["dt"].strftime("%Y-%m-%d"))
        grouped.setdefault(day_key, []).append(item)

    delivered = 0
    capped_deferred = 0
    critical_bypassed = 0
    per_user_days: list[dict[str, Any]] = []

    for (user, day), bucket in sorted(grouped.items()):
        bucket.sort(key=lambda r: (-URGENCY_RANK[r["urgency"]], r["dt"]))
        sent_ids: list[str] = []
        deferred_ids: list[str] = []
        counted = 0
        for ntf in bucket:
            if critical_exempt and ntf["urgency"] == "critical":
                sent_ids.append(ntf["id"])
                delivered += 1
                critical_bypassed += 1
            elif counted < cap:
                sent_ids.append(ntf["id"])
                delivered += 1
                counted += 1
            else:
                deferred_ids.append(ntf["id"])
                capped_deferred += 1
        per_user_days.append(
            {
                "user": user,
                "date": day,
                "total": len(bucket),
                "sent_count": len(sent_ids),
                "deferred_count": len(deferred_ids),
                "sent_ids": sent_ids,
                "deferred_ids": deferred_ids,
            }
        )

    return {
        "daily_cap": cap,
        "critical_exempt": bool(critical_exempt),
        "total_notifications": len(items),
        "delivered_count": delivered,
        "deferred_count": capped_deferred,
        "critical_exempt_count": critical_bypassed,
        "user_days": per_user_days,
    }


def evaluate_quiet_hour_coverage(
    notifications: list[dict[str, Any]],
    user_prefs: dict[str, Any] | None = None,
    default_quiet_hours: list[int] | None = None,
    bypass_urgencies: list[str] | None = None,
) -> dict[str, Any]:
    """Measure quiet-hour arrivals, suppressed interruptions, and critical bypasses."""
    def_quiet = _validate_hours_pair(default_quiet_hours, [22, 8], "default_quiet_hours")
    bypass = {str(u).strip().lower() for u in (bypass_urgencies if bypass_urgencies is not None else ["critical"])}
    items = _normalize_notifications(notifications)

    quiet_total = 0
    suppressed = 0
    bypassed = 0
    by_user: dict[str, dict[str, int]] = {}

    for item in items:
        tz_off, qh, _dh = _prefs_for_user(item["user"], user_prefs, def_quiet, [9])
        local_dt = item["dt"] + timedelta(hours=tz_off)
        quiet_hit = _is_quiet(local_dt.hour, qh[0], qh[1])
        u_row = by_user.setdefault(item["user"], {"total": 0, "quiet_arrivals": 0, "suppressed": 0, "bypassed": 0})
        u_row["total"] += 1
        if quiet_hit:
            quiet_total += 1
            u_row["quiet_arrivals"] += 1
            if item["urgency"] in bypass:
                bypassed += 1
                u_row["bypassed"] += 1
            else:
                suppressed += 1
                u_row["suppressed"] += 1

    total = len(items)
    return {
        "total_notifications": total,
        "quiet_hour_arrivals": quiet_total,
        "quiet_hour_arrival_pct": round((quiet_total / total * 100.0) if total else 0.0, 2),
        "quiet_suppressed_count": suppressed,
        "quiet_bypassed_count": bypassed,
        "users": by_user,
    }


def recommend_digest_cadence(
    notifications: list[dict[str, Any]],
    user_prefs: dict[str, Any] | None = None,
    default_quiet_hours: list[int] | None = None,
) -> dict[str, Any]:
    """Recommend an optimal digest cadence from notification volume and quiet ratio."""
    items = _normalize_notifications(notifications)
    coverage = evaluate_quiet_hour_coverage(notifications, user_prefs=user_prefs, default_quiet_hours=default_quiet_hours)
    users = max(1, len({i["user"] for i in items}))
    days = max(1, len({i["dt"].strftime("%Y-%m-%d") for i in items}))
    avg_per_user_day = round(len(items) / (users * days), 2)

    if avg_per_user_day >= 20:
        cadence = "twice_daily"
        digest_hours = [9, 16]
        rationale = "high daily notification volume benefits from morning and late-afternoon digests"
    elif avg_per_user_day >= 6 or coverage["quiet_hour_arrival_pct"] >= 30.0:
        cadence = "daily_morning"
        digest_hours = [9]
        rationale = "moderate volume or heavy quiet-hour arrivals suit a single morning digest"
    else:
        cadence = "weekly_or_ondemand"
        digest_hours = [10]
        rationale = "low volume creates minimal fatigue; immediate or light morning batching works"

    return {
        "avg_notifications_per_user_day": avg_per_user_day,
        "quiet_hour_arrival_pct": coverage["quiet_hour_arrival_pct"],
        "recommended_cadence": cadence,
        "recommended_digest_hours": digest_hours,
        "rationale": rationale,
    }


TOOL_HANDLERS = {
    "schedule_digest_batches": schedule_digest_batches,
    "simulate_volume_caps": simulate_volume_caps,
    "evaluate_quiet_hour_coverage": evaluate_quiet_hour_coverage,
    "recommend_digest_cadence": recommend_digest_cadence,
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
    parser = argparse.ArgumentParser(description="Notification Batching & Quiet-Hour Optimizer CLI")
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
