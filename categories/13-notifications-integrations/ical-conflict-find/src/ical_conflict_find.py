"""Multi-Calendar Busy-Slot & Meeting Finder (superai-ical-conflict-find).

Pure Python 3.12 standard-library module for parsing multi-member event
schedules with timezone offsets, detecting overlaps and back-to-back fatigue,
finding ranked meeting slots, and exporting/parsing RFC 5545 ICS blocks.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-ical-conflict-find"
DEFAULT_ORGANIZER = "scheduler@example.test"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_calendar_conflicts",
        "description": "Detect overlapping events and back-to-back meeting fatigue streaks across member calendars.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calendars": {"type": "object"},
                "min_buffer_minutes": {"type": "number", "minimum": 0, "default": 10.0},
                "fatigue_streak_count": {"type": "integer", "minimum": 2, "default": 3},
            },
            "required": ["calendars"],
        },
    },
    {
        "name": "find_meeting_slots",
        "description": "Find and rank shared available meeting slots across multiple calendars respecting buffers and preferred hours.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calendars": {"type": "object"},
                "day_start": {"type": "string"},
                "day_end": {"type": "string"},
                "duration_minutes": {"type": "integer", "minimum": 5, "default": 30},
                "step_minutes": {"type": "integer", "minimum": 5, "default": 15},
                "buffer_minutes": {"type": "integer", "minimum": 0, "default": 5},
                "member_tz_offsets": {"type": "object", "default": {}},
                "work_hours": {"type": "array", "items": {"type": "integer"}, "default": [9, 18]},
                "max_results": {"type": "integer", "minimum": 1, "maximum": 20, "default": 5},
            },
            "required": ["calendars", "day_start", "day_end"],
        },
    },
    {
        "name": "parse_ics_events",
        "description": "Parse RFC 5545 ICS VEVENT blocks into normalized UTC event dictionaries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ics_text": {"type": "string"},
            },
            "required": ["ics_text"],
        },
    },
    {
        "name": "export_ics_invite",
        "description": "Generate a clean RFC 5545 VCALENDAR/VEVENT invite using RFC 2606 example addresses.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "summary": {"type": "string"},
                "start": {"type": "string"},
                "end": {"type": "string"},
                "description": {"type": "string", "default": ""},
                "location": {"type": "string", "default": "https://meet.example.test/room"},
                "organizer": {"type": "string", "default": DEFAULT_ORGANIZER},
                "attendees": {"type": "array", "items": {"type": "string"}, "default": []},
            },
            "required": ["summary", "start", "end"],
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


def _fmt_ics_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _normalize_calendar(member: str, events: Any) -> list[dict[str, Any]]:
    if not isinstance(events, list):
        raise ValueError(f"calendar for {member!r} must be a list of events")
    parsed: list[dict[str, Any]] = []
    for idx, raw in enumerate(events):
        if not isinstance(raw, dict):
            raise ValueError(f"calendars[{member}][{idx}] must be an object")
        start_dt = _parse_iso_utc(raw.get("start", ""), f"calendars[{member}][{idx}].start")
        end_dt = _parse_iso_utc(raw.get("end", ""), f"calendars[{member}][{idx}].end")
        if end_dt <= start_dt:
            raise ValueError(f"calendars[{member}][{idx}] end must be after start")
        parsed.append(
            {
                "title": str(raw.get("title", f"Event-{idx + 1}")).strip() or f"Event-{idx + 1}",
                "start_dt": start_dt,
                "end_dt": end_dt,
                "start": _fmt_utc(start_dt),
                "end": _fmt_utc(end_dt),
            }
        )
    parsed.sort(key=lambda e: (e["start_dt"], e["end_dt"], e["title"]))
    return parsed


def _merge_intervals(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    if not intervals:
        return []
    ordered = sorted(intervals, key=lambda pair: (pair[0], pair[1]))
    merged: list[tuple[datetime, datetime]] = [ordered[0]]
    for start_dt, end_dt in ordered[1:]:
        prev_start, prev_end = merged[-1]
        if start_dt <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end_dt))
        else:
            merged.append((start_dt, end_dt))
    return merged


def detect_calendar_conflicts(
    calendars: dict[str, list[dict[str, Any]]],
    min_buffer_minutes: float = 10.0,
    fatigue_streak_count: int = 3,
) -> dict[str, Any]:
    """Detect overlapping events and back-to-back fatigue streaks per member."""
    if not isinstance(calendars, dict):
        raise ValueError("calendars must be a mapping of member -> events")
    buf_sec = float(min_buffer_minutes) * 60.0
    if buf_sec < 0:
        raise ValueError("min_buffer_minutes must be non-negative")
    streak_min = int(fatigue_streak_count)
    if streak_min < 2:
        raise ValueError("fatigue_streak_count must be >= 2")

    overlaps: list[dict[str, Any]] = []
    fatigue_alerts: list[dict[str, Any]] = []
    member_summaries: dict[str, dict[str, Any]] = {}

    for member, raw_events in calendars.items():
        events = _normalize_calendar(str(member), raw_events)
        member_overlaps = 0
        for i in range(len(events)):
            for j in range(i + 1, len(events)):
                a, b = events[i], events[j]
                if b["start_dt"] >= a["end_dt"]:
                    break
                ov_end = min(a["end_dt"], b["end_dt"])
                ov_min = round((ov_end - b["start_dt"]).total_seconds() / 60.0, 1)
                member_overlaps += 1
                overlaps.append(
                    {
                        "member": member,
                        "event_a": a["title"],
                        "event_b": b["title"],
                        "overlap_start": _fmt_utc(b["start_dt"]),
                        "overlap_end": _fmt_utc(ov_end),
                        "overlap_minutes": ov_min,
                    }
                )

        streak_events: list[dict[str, Any]] = []
        member_streaks = 0
        for ev in events:
            if not streak_events:
                streak_events = [ev]
                continue
            gap_sec = (ev["start_dt"] - streak_events[-1]["end_dt"]).total_seconds()
            if gap_sec <= buf_sec:
                streak_events.append(ev)
            else:
                if len(streak_events) >= streak_min:
                    member_streaks += 1
                    fatigue_alerts.append(
                        {
                            "member": member,
                            "meeting_count": len(streak_events),
                            "start": streak_events[0]["start"],
                            "end": streak_events[-1]["end"],
                            "titles": [e["title"] for e in streak_events],
                        }
                    )
                streak_events = [ev]
        if len(streak_events) >= streak_min:
            member_streaks += 1
            fatigue_alerts.append(
                {
                    "member": member,
                    "meeting_count": len(streak_events),
                    "start": streak_events[0]["start"],
                    "end": streak_events[-1]["end"],
                    "titles": [e["title"] for e in streak_events],
                }
            )

        total_busy_min = round(
            sum((e["end_dt"] - e["start_dt"]).total_seconds() / 60.0 for e in events),
            1,
        )
        member_summaries[str(member)] = {
            "event_count": len(events),
            "busy_minutes": total_busy_min,
            "overlap_count": member_overlaps,
            "fatigue_streak_count": member_streaks,
        }

    return {
        "member_count": len(calendars),
        "total_overlaps": len(overlaps),
        "total_fatigue_streaks": len(fatigue_alerts),
        "overlaps": overlaps,
        "fatigue_alerts": fatigue_alerts,
        "members": member_summaries,
    }


def _score_slot_fairness(
    slot_start: datetime,
    slot_end: datetime,
    member_names: list[str],
    tz_offsets: dict[str, float],
    work_start_hour: int,
    work_end_hour: int,
) -> tuple[float, dict[str, str]]:
    if not member_names:
        return 100.0, {}
    score = 100.0
    local_times: dict[str, str] = {}
    for member in member_names:
        offset_hr = float(tz_offsets.get(member, 0.0))
        delta = timedelta(hours=offset_hr)
        ls = slot_start + delta
        le = slot_end + delta
        local_times[member] = f"{ls.strftime('%H:%M')}-{le.strftime('%H:%M')} (UTC{offset_hr:+.1f})"
        local_start_hr = ls.hour + ls.minute / 60.0
        local_end_hr = le.hour + le.minute / 60.0
        if local_start_hr < work_start_hour or local_end_hr > work_end_hour:
            score -= 25.0
        elif local_start_hr < work_start_hour + 1 or local_end_hr > work_end_hour - 1:
            score -= 8.0
        if 12.0 <= local_start_hr < 13.0:
            score -= 10.0
    return round(max(0.0, score), 1), local_times


def find_meeting_slots(
    calendars: dict[str, list[dict[str, Any]]],
    day_start: str,
    day_end: str,
    duration_minutes: int = 30,
    step_minutes: int = 15,
    buffer_minutes: int = 5,
    member_tz_offsets: dict[str, float] | None = None,
    work_hours: list[int] | None = None,
    max_results: int = 5,
) -> dict[str, Any]:
    """Find and rank shared free meeting slots across multiple calendars."""
    if not isinstance(calendars, dict) or not calendars:
        raise ValueError("calendars must be a non-empty mapping")
    win_start = _parse_iso_utc(day_start, "day_start")
    win_end = _parse_iso_utc(day_end, "day_end")
    if win_end <= win_start:
        raise ValueError("day_end must be after day_start")

    dur = int(duration_minutes)
    step = int(step_minutes)
    buf = int(buffer_minutes)
    limit = int(max_results)
    if dur < 5 or step < 5 or buf < 0 or limit < 1:
        raise ValueError("Invalid duration, step, buffer, or max_results parameter")

    wh = work_hours if work_hours and len(work_hours) == 2 else [9, 18]
    work_start_hr, work_end_hr = int(wh[0]), int(wh[1])
    tz_map = {str(k): float(v) for k, v in (member_tz_offsets or {}).items()}
    member_names = [str(m) for m in calendars.keys()]

    all_busy: list[tuple[datetime, datetime]] = []
    pad = timedelta(minutes=buf)
    for member, raw_events in calendars.items():
        for ev in _normalize_calendar(str(member), raw_events):
            all_busy.append((ev["start_dt"] - pad, ev["end_dt"] + pad))
    merged_busy = _merge_intervals(all_busy)

    candidates: list[dict[str, Any]] = []
    cursor = win_start
    dur_delta = timedelta(minutes=dur)
    step_delta = timedelta(minutes=step)

    while cursor + dur_delta <= win_end:
        slot_end = cursor + dur_delta
        conflict = any(cursor < b_end and slot_end > b_start for b_start, b_end in merged_busy)
        if not conflict:
            fairness, local_map = _score_slot_fairness(
                cursor, slot_end, member_names, tz_map, work_start_hr, work_end_hr
            )
            candidates.append(
                {
                    "start": _fmt_utc(cursor),
                    "end": _fmt_utc(slot_end),
                    "duration_minutes": dur,
                    "fairness_score": fairness,
                    "local_times": local_map,
                }
            )
        cursor += step_delta

    candidates.sort(key=lambda s: (-s["fairness_score"], s["start"]))
    return {
        "search_start": _fmt_utc(win_start),
        "search_end": _fmt_utc(win_end),
        "duration_minutes": dur,
        "total_candidate_slots": len(candidates),
        "recommended_slots": candidates[:limit],
    }


def _parse_ics_dt(raw: str) -> datetime:
    cleaned = raw.strip()
    if cleaned.endswith("Z"):
        return datetime.strptime(cleaned, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    if "T" in cleaned:
        return datetime.strptime(cleaned[:15], "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
    return datetime.strptime(cleaned[:8], "%Y%m%d").replace(tzinfo=timezone.utc)


def parse_ics_events(ics_text: str) -> dict[str, Any]:
    """Parse RFC 5545 ICS VEVENT blocks into normalized UTC event objects."""
    if not isinstance(ics_text, str) or not ics_text.strip():
        raise ValueError("ics_text must be a non-empty string")

    unfolded = re.sub(r"\r?\n[ \t]", "", ics_text)
    events: list[dict[str, Any]] = []
    in_event = False
    current: dict[str, Any] = {}

    for raw_line in unfolded.splitlines():
        line = raw_line.strip()
        if line == "BEGIN:VEVENT":
            in_event = True
            current = {"attendees": []}
            continue
        if line == "END:VEVENT" and in_event:
            if "start" in current and "end" in current:
                events.append(current)
            in_event = False
            current = {}
            continue
        if not in_event or ":" not in line:
            continue
        left, value = line.split(":", 1)
        prop = left.split(";", 1)[0].upper()
        if prop == "SUMMARY":
            current["summary"] = value.strip()
        elif prop == "UID":
            current["uid"] = value.strip()
        elif prop == "DESCRIPTION":
            current["description"] = value.strip()
        elif prop == "LOCATION":
            current["location"] = value.strip()
        elif prop == "DTSTART":
            current["start"] = _fmt_utc(_parse_ics_dt(value))
        elif prop == "DTEND":
            current["end"] = _fmt_utc(_parse_ics_dt(value))
        elif prop == "ATTENDEE":
            current["attendees"].append(value.replace("mailto:", "").replace("MAILTO:", "").strip())

    events.sort(key=lambda e: e["start"])
    return {"event_count": len(events), "events": events}


def export_ics_invite(
    summary: str,
    start: str,
    end: str,
    description: str = "",
    location: str = "https://meet.example.test/room",
    organizer: str = DEFAULT_ORGANIZER,
    attendees: list[str] | None = None,
) -> dict[str, Any]:
    """Render a clean RFC 5545 VCALENDAR/VEVENT invite."""
    clean_summary = str(summary).strip()
    if not clean_summary:
        raise ValueError("summary must be non-empty")
    start_dt = _parse_iso_utc(start, "start")
    end_dt = _parse_iso_utc(end, "end")
    if end_dt <= start_dt:
        raise ValueError("end must be after start")

    uid_hash = hashlib.sha256(f"{clean_summary}|{_fmt_utc(start_dt)}|{_fmt_utc(end_dt)}".encode("utf-8")).hexdigest()[:12]
    uid = f"{uid_hash}@example.test"
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SuperAI//ical-conflict-find//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:REQUEST",
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{_fmt_ics_utc(start_dt)}",
        f"DTSTART:{_fmt_ics_utc(start_dt)}",
        f"DTEND:{_fmt_ics_utc(end_dt)}",
        f"SUMMARY:{clean_summary}",
        f"ORGANIZER:mailto:{organizer.strip() or DEFAULT_ORGANIZER}",
    ]
    if location.strip():
        lines.append(f"LOCATION:{location.strip()}")
    if description.strip():
        lines.append(f"DESCRIPTION:{description.strip()}")
    for att in attendees or []:
        addr = str(att).strip()
        if addr:
            lines.append(f"ATTENDEE:mailto:{addr}")
    lines.extend(["END:VEVENT", "END:VCALENDAR"])
    ics_content = "\r\n".join(lines) + "\r\n"
    return {
        "uid": uid,
        "summary": clean_summary,
        "start": _fmt_utc(start_dt),
        "end": _fmt_utc(end_dt),
        "ics": ics_content,
    }


TOOL_HANDLERS = {
    "detect_calendar_conflicts": detect_calendar_conflicts,
    "find_meeting_slots": find_meeting_slots,
    "parse_ics_events": parse_ics_events,
    "export_ics_invite": export_ics_invite,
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
    parser = argparse.ArgumentParser(description="Multi-Calendar Busy-Slot & Meeting Finder CLI")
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
