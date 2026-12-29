"""Business-Hours & Holiday SLA Clock Engine (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
from datetime import date, datetime, time, timedelta, timezone
import json
import sys
from typing import Any

PLUGIN_ID = "superai-sla-window-calc"

DEFAULT_SCHEDULE: dict[str, Any] = {
    "utc_offset_hours": 0.0,
    "work_start": "09:00",
    "work_end": "17:00",
    "workdays": [0, 1, 2, 3, 4],
    "holidays": [],
}


def _parse_utc(ts: str) -> datetime:
    text = str(ts).strip()
    if not text:
        raise ValueError("Timestamp cannot be empty.")
    norm = text[:-1] + "+00:00" if text.endswith("Z") else text
    dt = datetime.fromisoformat(norm)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_hhmm(value: str) -> time:
    parts = str(value).strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid HH:MM time string: {value}")
    hour, minute = int(parts[0]), int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"Time out of range: {value}")
    return time(hour=hour, minute=minute)


def _normalize_schedule(schedule: dict[str, Any] | None) -> dict[str, Any]:
    raw = {**DEFAULT_SCHEDULE, **(schedule or {})}
    offset_hours = float(raw["utc_offset_hours"])
    if not (-14.0 <= offset_hours <= 14.0):
        raise ValueError("utc_offset_hours must be between -14 and 14.")
    start_t = _parse_hhmm(raw["work_start"])
    end_t = _parse_hhmm(raw["work_end"])
    if (end_t.hour, end_t.minute) <= (start_t.hour, start_t.minute):
        raise ValueError("work_end must be later than work_start.")
    workdays = sorted({int(d) for d in raw["workdays"]})
    if not workdays or any(d < 0 or d > 6 for d in workdays):
        raise ValueError("workdays must be a non-empty list of ints in 0..6 (Mon=0).")
    holidays: set[date] = set()
    for item in raw.get("holidays", []):
        holidays.add(date.fromisoformat(str(item).strip()))
    tz = timezone(timedelta(hours=offset_hours))
    daily_minutes = (end_t.hour * 60 + end_t.minute) - (start_t.hour * 60 + start_t.minute)
    return {
        "tz": tz,
        "utc_offset_hours": offset_hours,
        "work_start": start_t,
        "work_end": end_t,
        "workdays": set(workdays),
        "holidays": holidays,
        "daily_minutes": daily_minutes,
    }


def _subtract_pauses(
    interval: tuple[datetime, datetime],
    pauses: list[tuple[datetime, datetime]],
) -> list[tuple[datetime, datetime]]:
    segments = [interval]
    for p_start, p_end in sorted(pauses):
        next_segments: list[tuple[datetime, datetime]] = []
        for s_start, s_end in segments:
            if p_end <= s_start or p_start >= s_end:
                next_segments.append((s_start, s_end))
                continue
            if p_start > s_start:
                next_segments.append((s_start, p_start))
            if p_end < s_end:
                next_segments.append((p_end, s_end))
        segments = next_segments
        if not segments:
            break
    return segments


def _parse_pauses(pauses: list[dict[str, str]] | None) -> list[tuple[datetime, datetime]]:
    parsed: list[tuple[datetime, datetime]] = []
    for idx, entry in enumerate(pauses or []):
        if not isinstance(entry, dict):
            raise ValueError(f"Pause entry {idx} must be an object.")
        p_start = _parse_utc(entry["start"])
        p_end = _parse_utc(entry["end"])
        if p_end < p_start:
            raise ValueError(f"Pause entry {idx} end precedes start.")
        if p_end > p_start:
            parsed.append((p_start, p_end))
    return parsed


def _iter_business_windows(
    start_utc: datetime,
    end_utc: datetime,
    cfg: dict[str, Any],
) -> list[tuple[datetime, datetime]]:
    tz = cfg["tz"]
    local_start = start_utc.astimezone(tz)
    local_end = end_utc.astimezone(tz)
    cur_date = local_start.date()
    last_date = local_end.date()
    windows: list[tuple[datetime, datetime]] = []

    while cur_date <= last_date:
        if cur_date.weekday() in cfg["workdays"] and cur_date not in cfg["holidays"]:
            win_start = datetime.combine(cur_date, cfg["work_start"], tzinfo=tz).astimezone(timezone.utc)
            win_end = datetime.combine(cur_date, cfg["work_end"], tzinfo=tz).astimezone(timezone.utc)
            clamped_start = max(win_start, start_utc)
            clamped_end = min(win_end, end_utc)
            if clamped_end > clamped_start:
                windows.append((clamped_start, clamped_end))
        cur_date += timedelta(days=1)
    return windows


def compute_business_elapsed(
    start: str,
    end: str,
    schedule: dict[str, Any] | None = None,
    pauses: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Compute elapsed business minutes between start and end excluding holidays and pauses."""
    start_utc = _parse_utc(start)
    end_utc = _parse_utc(end)
    if end_utc < start_utc:
        raise ValueError("end timestamp must be >= start timestamp.")
    cfg = _normalize_schedule(schedule)
    pause_intervals = _parse_pauses(pauses)

    raw_windows = _iter_business_windows(start_utc, end_utc, cfg)
    gross_seconds = sum((w[1] - w[0]).total_seconds() for w in raw_windows)
    net_seconds = 0.0
    for win in raw_windows:
        for seg in _subtract_pauses(win, pause_intervals):
            net_seconds += (seg[1] - seg[0]).total_seconds()

    paused_minutes = round((gross_seconds - net_seconds) / 60.0, 2)
    elapsed_minutes = round(net_seconds / 60.0, 2)
    calendar_minutes = round((end_utc - start_utc).total_seconds() / 60.0, 2)
    return {
        "start_utc": _format_utc(start_utc),
        "end_utc": _format_utc(end_utc),
        "calendar_minutes": calendar_minutes,
        "gross_business_minutes": round(gross_seconds / 60.0, 2),
        "paused_business_minutes": paused_minutes,
        "elapsed_business_minutes": elapsed_minutes,
        "elapsed_business_hours": round(elapsed_minutes / 60.0, 3),
        "workday_windows_crossed": len(raw_windows),
    }


def project_sla_deadline(
    start: str,
    target_minutes: float,
    schedule: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Project the UTC deadline timestamp when target business minutes expire."""
    if target_minutes < 0:
        raise ValueError("target_minutes must be non-negative.")
    start_utc = _parse_utc(start)
    cfg = _normalize_schedule(schedule)
    tz = cfg["tz"]

    remaining_seconds = float(target_minutes) * 60.0
    if remaining_seconds == 0:
        return {
            "start_utc": _format_utc(start_utc),
            "target_minutes": target_minutes,
            "deadline_utc": _format_utc(start_utc),
            "deadline_local": start_utc.astimezone(tz).isoformat(),
            "days_spanned": 0,
        }

    cur_date = start_utc.astimezone(tz).date()
    start_date = cur_date
    max_search_days = 3650
    for _ in range(max_search_days):
        if cur_date.weekday() in cfg["workdays"] and cur_date not in cfg["holidays"]:
            win_start = datetime.combine(cur_date, cfg["work_start"], tzinfo=tz).astimezone(timezone.utc)
            win_end = datetime.combine(cur_date, cfg["work_end"], tzinfo=tz).astimezone(timezone.utc)
            eff_start = max(win_start, start_utc)
            if win_end > eff_start:
                avail = (win_end - eff_start).total_seconds()
                if remaining_seconds <= avail:
                    deadline = eff_start + timedelta(seconds=remaining_seconds)
                    return {
                        "start_utc": _format_utc(start_utc),
                        "target_minutes": target_minutes,
                        "deadline_utc": _format_utc(deadline),
                        "deadline_local": deadline.astimezone(tz).isoformat(),
                        "days_spanned": (cur_date - start_date).days,
                    }
                remaining_seconds -= avail
        cur_date += timedelta(days=1)
    raise ValueError("Unable to project deadline within 10 years for given schedule.")


def evaluate_ticket_sla(
    ticket_id: str,
    created_at: str,
    evaluated_at: str,
    target_minutes: float,
    priority: str = "p2",
    schedule: dict[str, Any] | None = None,
    pauses: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Evaluate a single ticket's SLA utilization, status, and remaining buffer."""
    if not str(ticket_id).strip():
        raise ValueError("ticket_id cannot be empty.")
    if target_minutes <= 0:
        raise ValueError("target_minutes must be positive.")
    elapsed = compute_business_elapsed(created_at, evaluated_at, schedule=schedule, pauses=pauses)
    used_min = elapsed["elapsed_business_minutes"]
    utilization_pct = round((used_min / target_minutes) * 100.0, 2)
    remaining_min = round(target_minutes - used_min, 2)
    breached = used_min > target_minutes
    if breached:
        status = "breached"
    elif utilization_pct >= 80.0:
        status = "at_risk"
    else:
        status = "on_track"
    deadline_info = project_sla_deadline(created_at, target_minutes, schedule=schedule)
    return {
        "ticket_id": ticket_id,
        "priority": priority.lower(),
        "status": status,
        "breached": breached,
        "target_minutes": target_minutes,
        "elapsed_business_minutes": used_min,
        "paused_business_minutes": elapsed["paused_business_minutes"],
        "remaining_business_minutes": remaining_min,
        "utilization_pct": utilization_pct,
        "base_deadline_utc": deadline_info["deadline_utc"],
    }


def summarize_sla_batch(
    tickets: list[dict[str, Any]],
    schedule: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Summarize SLA compliance across a batch of tickets."""
    if not isinstance(tickets, list) or not tickets:
        raise ValueError("tickets must be a non-empty list.")
    results: list[dict[str, Any]] = []
    by_priority: dict[str, dict[str, int]] = {}
    for entry in tickets:
        res = evaluate_ticket_sla(
            ticket_id=str(entry["ticket_id"]),
            created_at=str(entry["created_at"]),
            evaluated_at=str(entry["evaluated_at"]),
            target_minutes=float(entry["target_minutes"]),
            priority=str(entry.get("priority", "p2")),
            schedule=entry.get("schedule", schedule),
            pauses=entry.get("pauses"),
        )
        results.append(res)
        bucket = by_priority.setdefault(res["priority"], {"total": 0, "breached": 0, "at_risk": 0, "on_track": 0})
        bucket["total"] += 1
        bucket[res["status"]] += 1

    breached_count = sum(1 for r in results if r["breached"])
    at_risk_count = sum(1 for r in results if r["status"] == "at_risk")
    compliance_pct = round(((len(results) - breached_count) / len(results)) * 100.0, 2)
    return {
        "total_tickets": len(results),
        "breached_count": breached_count,
        "at_risk_count": at_risk_count,
        "compliance_pct": compliance_pct,
        "by_priority": by_priority,
        "tickets": results,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_business_elapsed",
        "description": "Calculate elapsed business minutes between two UTC/ISO timestamps excluding weekends, holidays, and pauses.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start": {"type": "string"},
                "end": {"type": "string"},
                "schedule": {"type": "object"},
                "pauses": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["start", "end"],
        },
    },
    {
        "name": "project_sla_deadline",
        "description": "Project the UTC deadline timestamp when a business-hours SLA target expires.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start": {"type": "string"},
                "target_minutes": {"type": "number"},
                "schedule": {"type": "object"},
            },
            "required": ["start", "target_minutes"],
        },
    },
    {
        "name": "evaluate_ticket_sla",
        "description": "Evaluate a single ticket's business-hours SLA utilization, breach status, and remaining buffer.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticket_id": {"type": "string"},
                "created_at": {"type": "string"},
                "evaluated_at": {"type": "string"},
                "target_minutes": {"type": "number"},
                "priority": {"type": "string", "default": "p2"},
                "schedule": {"type": "object"},
                "pauses": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["ticket_id", "created_at", "evaluated_at", "target_minutes"],
        },
    },
    {
        "name": "summarize_sla_batch",
        "description": "Aggregate SLA compliance KPIs and priority breakdowns across a list of tickets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tickets": {"type": "array", "items": {"type": "object"}},
                "schedule": {"type": "object"},
            },
            "required": ["tickets"],
        },
    },
]

TOOL_HANDLERS = {
    "compute_business_elapsed": compute_business_elapsed,
    "project_sla_deadline": project_sla_deadline,
    "evaluate_ticket_sla": evaluate_ticket_sla,
    "summarize_sla_batch": summarize_sla_batch,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": f"Unknown tool: {name}"}
    try:
        result = TOOL_HANDLERS[name](**(arguments or {}))
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Business-Hours & Holiday SLA Clock Engine CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    output = handle_tool_call(args.tool, parsed_args)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
