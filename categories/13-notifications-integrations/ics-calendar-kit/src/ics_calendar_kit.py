#!/usr/bin/env python3
"""ICS Calendar Kit - RFC 5545 generator, parser, RRULE expander, conflict detector."""

from __future__ import annotations

import argparse
import calendar
import datetime as dt
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-ics-calendar-kit"

WEEKDAY_MAP = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_ics",
        "description": "Generate RFC 5545 compliant iCalendar (.ics) content from structured events.",
        "inputSchema": {
            "type": "object",
            "required": ["events"],
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "calendar_name": {"type": "string"},
                "prod_id": {"type": "string"},
            },
        },
    },
    {
        "name": "parse_ics",
        "description": "Parse RFC 5545 iCalendar (.ics) text into structured event dictionaries.",
        "inputSchema": {
            "type": "object",
            "required": ["ics_text"],
            "properties": {
                "ics_text": {"type": "string"},
            },
        },
    },
    {
        "name": "expand_agenda",
        "description": "Expand RRULE recurrences within a window, detect overlaps, and export a timezone-aware agenda.",
        "inputSchema": {
            "type": "object",
            "required": ["window_start", "window_end"],
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "ics_text": {"type": "string"},
                "window_start": {"type": "string"},
                "window_end": {"type": "string"},
                "utc_offset_minutes": {"type": "integer"},
                "max_occurrences_per_event": {"type": "integer", "minimum": 1, "maximum": 500},
            },
        },
    },
]


def _escape_text(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace(";", "\\;")
        .replace(",", "\\,")
    )


def _unescape_text(value: str) -> str:
    out: list[str] = []
    idx = 0
    while idx < len(value):
        ch = value[idx]
        if ch == "\\" and idx + 1 < len(value):
            nxt = value[idx + 1]
            if nxt in ("n", "N"):
                out.append("\n")
            elif nxt in ("\\", ";", ","):
                out.append(nxt)
            else:
                out.append(nxt)
            idx += 2
        else:
            out.append(ch)
            idx += 1
    return "".join(out)


def _fold_line(line: str, limit: int = 75) -> str:
    raw = line.encode("utf-8")
    if len(raw) <= limit:
        return line
    chunks: list[str] = []
    current = ""
    current_bytes = 0
    max_len = limit
    for ch in line:
        ch_bytes = len(ch.encode("utf-8"))
        if current and current_bytes + ch_bytes > max_len:
            chunks.append(current)
            current = ch
            current_bytes = ch_bytes
            max_len = limit - 1
        else:
            current += ch
            current_bytes += ch_bytes
    if current:
        chunks.append(current)
    return "\r\n ".join(chunks)


def _unfold_lines(text: str) -> list[str]:
    raw_lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    unfolded: list[str] = []
    for line in raw_lines:
        if (line.startswith(" ") or line.startswith("\t")) and unfolded:
            unfolded[-1] += line[1:]
        else:
            unfolded.append(line)
    return unfolded


def _parse_dt(value: str) -> dt.datetime:
    s = value.strip()
    if len(s) == 8 and s.isdigit():
        return dt.datetime.strptime(s, "%Y%m%d").replace(tzinfo=dt.timezone.utc)
    if len(s) == 15 and s[8] == "T":
        return dt.datetime.strptime(s, "%Y%m%dT%H%M%S").replace(tzinfo=dt.timezone.utc)
    if len(s) == 16 and s[8] == "T" and s.endswith("Z"):
        return dt.datetime.strptime(s, "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc)
    iso = s[:-1] + "+00:00" if s.endswith("Z") else s
    parsed = dt.datetime.fromisoformat(iso)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=dt.timezone.utc)
    return parsed


def _format_ics_utc(value: dt.datetime) -> str:
    return value.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _parse_rrule(rrule: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for part in rrule.strip().split(";"):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        result[k.strip().upper()] = v.strip().upper()
    return result


def _add_months(base: dt.datetime, months: int) -> dt.datetime:
    month_index = base.month - 1 + months
    year = base.year + month_index // 12
    month = month_index % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return base.replace(year=year, month=month, day=min(base.day, last_day))


def _make_uid(summary: str, start: dt.datetime) -> str:
    digest = hashlib.sha256(f"{summary}|{start.isoformat()}".encode("utf-8")).hexdigest()[:12]
    return f"{digest}@superai.fan"


def generate_ics(arguments: dict[str, Any]) -> dict[str, Any]:
    events = arguments.get("events")
    if not isinstance(events, list):
        raise ValueError("events must be a list")

    cal_name = str(arguments.get("calendar_name", "SuperAI Schedule")).strip()
    prod_id = str(arguments.get("prod_id", "-//SuperAI//ICS Calendar Kit//EN")).strip()
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{prod_id}",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{_escape_text(cal_name)}",
    ]

    for ev in events:
        if not isinstance(ev, dict):
            raise ValueError("each event must be an object")
        summary = str(ev.get("summary", "")).strip()
        if not summary:
            raise ValueError("event.summary is required")
        start_raw = ev.get("start")
        end_raw = ev.get("end")
        if not start_raw:
            raise ValueError("event.start is required")
        start_dt = _parse_dt(str(start_raw))
        end_dt = _parse_dt(str(end_raw)) if end_raw else start_dt + dt.timedelta(hours=1)
        if end_dt < start_dt:
            raise ValueError(f"event '{summary}' ends before it starts")

        uid = str(ev.get("uid") or _make_uid(summary, start_dt))
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{_format_ics_utc(start_dt)}",
            f"DTSTART:{_format_ics_utc(start_dt)}",
            f"DTEND:{_format_ics_utc(end_dt)}",
            f"SUMMARY:{_escape_text(summary)}",
        ])
        if ev.get("description"):
            lines.append(f"DESCRIPTION:{_escape_text(str(ev['description']))}")
        if ev.get("location"):
            lines.append(f"LOCATION:{_escape_text(str(ev['location']))}")
        if ev.get("status"):
            lines.append(f"STATUS:{str(ev['status']).strip().upper()}")
        if ev.get("rrule"):
            lines.append(f"RRULE:{str(ev['rrule']).strip().upper()}")
        lines.append("END:VEVENT")

    lines.append("END:VCALENDAR")
    ics_text = "\r\n".join(_fold_line(line) for line in lines) + "\r\n"
    return {"event_count": len(events), "ics_text": ics_text}


def parse_ics(arguments: dict[str, Any]) -> dict[str, Any]:
    ics_text = arguments.get("ics_text")
    if not isinstance(ics_text, str) or "BEGIN:VCALENDAR" not in ics_text:
        raise ValueError("ics_text must be a valid iCalendar string containing BEGIN:VCALENDAR")

    events: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    calendar_name = ""

    for line in _unfold_lines(ics_text):
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.upper() == "BEGIN:VEVENT":
            current = {}
            continue
        if stripped.upper() == "END:VEVENT":
            if current is not None:
                events.append(current)
                current = None
            continue
        if ":" not in stripped:
            continue
        prop_part, value = stripped.split(":", 1)
        prop_name = prop_part.split(";", 1)[0].strip().upper()
        if current is None:
            if prop_name == "X-WR-CALNAME":
                calendar_name = _unescape_text(value)
            continue

        if prop_name == "UID":
            current["uid"] = value.strip()
        elif prop_name == "SUMMARY":
            current["summary"] = _unescape_text(value)
        elif prop_name == "DESCRIPTION":
            current["description"] = _unescape_text(value)
        elif prop_name == "LOCATION":
            current["location"] = _unescape_text(value)
        elif prop_name == "STATUS":
            current["status"] = value.strip().upper()
        elif prop_name == "RRULE":
            current["rrule"] = value.strip().upper()
        elif prop_name == "DTSTART":
            current["start"] = _parse_dt(value).isoformat()
        elif prop_name == "DTEND":
            current["end"] = _parse_dt(value).isoformat()

    return {"calendar_name": calendar_name, "event_count": len(events), "events": events}


def _expand_event(
    event: dict[str, Any],
    win_start: dt.datetime,
    win_end: dt.datetime,
    max_occ: int,
) -> list[tuple[dt.datetime, dt.datetime, dict[str, Any]]]:
    start = _parse_dt(str(event["start"]))
    end = _parse_dt(str(event["end"])) if event.get("end") else start + dt.timedelta(hours=1)
    duration = end - start
    rrule_raw = event.get("rrule")

    if not rrule_raw:
        if start < win_end and end > win_start:
            return [(start, end, event)]
        return []

    rule = _parse_rrule(str(rrule_raw))
    freq = rule.get("FREQ", "")
    if freq not in ("DAILY", "WEEKLY", "MONTHLY"):
        raise ValueError(f"Unsupported RRULE FREQ: {freq!r}")

    interval = max(1, int(rule.get("INTERVAL", "1")))
    count_limit = int(rule["COUNT"]) if "COUNT" in rule else None
    until_dt = _parse_dt(rule["UNTIL"]) if "UNTIL" in rule else None
    byday = [WEEKDAY_MAP[d] for d in rule.get("BYDAY", "").split(",") if d in WEEKDAY_MAP]

    occurrences: list[tuple[dt.datetime, dt.datetime, dict[str, Any]]] = []
    emitted_total = 0

    def _try_emit(occ_start: dt.datetime) -> bool:
        nonlocal emitted_total
        if until_dt is not None and occ_start > until_dt:
            return False
        if count_limit is not None and emitted_total >= count_limit:
            return False
        if len(occurrences) >= max_occ:
            return False
        emitted_total += 1
        occ_end = occ_start + duration
        if occ_start < win_end and occ_end > win_start:
            occurrences.append((occ_start, occ_end, event))
        return True

    step = 0
    while step < 1000:
        if freq == "DAILY":
            candidate = start + dt.timedelta(days=step * interval)
            if candidate >= win_end or not _try_emit(candidate):
                break
        elif freq == "WEEKLY":
            if byday:
                week_base = (start - dt.timedelta(days=start.weekday())) + dt.timedelta(weeks=step * interval)
                stop = False
                for wd in sorted(byday):
                    candidate = week_base + dt.timedelta(days=wd)
                    candidate = candidate.replace(hour=start.hour, minute=start.minute, second=start.second, microsecond=start.microsecond)
                    if candidate < start:
                        continue
                    if candidate >= win_end:
                        stop = True
                        break
                    if not _try_emit(candidate):
                        stop = True
                        break
                if stop:
                    break
            else:
                candidate = start + dt.timedelta(weeks=step * interval)
                if candidate >= win_end or not _try_emit(candidate):
                    break
        else:
            candidate = _add_months(start, step * interval)
            if candidate >= win_end or not _try_emit(candidate):
                break
        step += 1

    return occurrences


def expand_agenda(arguments: dict[str, Any]) -> dict[str, Any]:
    win_start = _parse_dt(str(arguments.get("window_start", "")))
    win_end = _parse_dt(str(arguments.get("window_end", "")))
    if win_end <= win_start:
        raise ValueError("window_end must be after window_start")

    offset_minutes = int(arguments.get("utc_offset_minutes", 0))
    target_tz = dt.timezone(dt.timedelta(minutes=offset_minutes))
    max_occ = int(arguments.get("max_occurrences_per_event", 100))

    events: list[dict[str, Any]] = []
    if arguments.get("ics_text"):
        events.extend(parse_ics({"ics_text": arguments["ics_text"]})["events"])
    if arguments.get("events"):
        if not isinstance(arguments["events"], list):
            raise ValueError("events must be a list")
        events.extend(arguments["events"])

    expanded: list[tuple[dt.datetime, dt.datetime, dict[str, Any]]] = []
    for ev in events:
        if not isinstance(ev, dict) or not ev.get("start"):
            raise ValueError("each event must include start")
        expanded.extend(_expand_event(ev, win_start, win_end, max_occ))

    expanded.sort(key=lambda item: (item[0], item[1], str(item[2].get("summary", ""))))

    agenda: list[dict[str, Any]] = []
    for occ_start, occ_end, ev in expanded:
        agenda.append({
            "summary": str(ev.get("summary", "")),
            "uid": str(ev.get("uid", "")),
            "start": occ_start.astimezone(target_tz).isoformat(),
            "end": occ_end.astimezone(target_tz).isoformat(),
            "location": str(ev.get("location", "")),
            "recurring": bool(ev.get("rrule")),
        })

    conflicts: list[dict[str, Any]] = []
    for i in range(len(expanded)):
        s1, e1, ev1 = expanded[i]
        for j in range(i + 1, len(expanded)):
            s2, e2, ev2 = expanded[j]
            if s2 >= e1:
                break
            overlap_minutes = int((min(e1, e2) - s2).total_seconds() // 60)
            if overlap_minutes > 0:
                conflicts.append({
                    "event_a": str(ev1.get("summary", "")),
                    "event_b": str(ev2.get("summary", "")),
                    "overlap_start": s2.astimezone(target_tz).isoformat(),
                    "overlap_end": min(e1, e2).astimezone(target_tz).isoformat(),
                    "overlap_minutes": overlap_minutes,
                })

    lines = [f"# Agenda ({win_start.astimezone(target_tz).date()} to {win_end.astimezone(target_tz).date()})"]
    for item in agenda:
        lines.append(f"- {item['start']} ~ {item['end']} | {item['summary']}")

    return {
        "utc_offset_minutes": offset_minutes,
        "occurrence_count": len(agenda),
        "conflict_count": len(conflicts),
        "agenda": agenda,
        "conflicts": conflicts,
        "markdown": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(arguments, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "generate_ics":
            return {"ok": True, "result": generate_ics(arguments)}
        if tool_name == "parse_ics":
            return {"ok": True, "result": parse_ics(arguments)}
        if tool_name == "expand_agenda":
            return {"ok": True, "result": expand_agenda(arguments)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI ICS Calendar Kit CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    result = handle_tool(args.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
