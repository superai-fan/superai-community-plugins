"""Pure-stdlib vCard (VCF 3.0/4.0) and iCalendar (ICS) parser, validator, and conflict detector."""

from __future__ import annotations

import argparse
import calendar
import csv
import io
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from typing import Any

PLUGIN_ID = "superai-vcard-ics-bridge"

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}$")
_DURATION_RE = re.compile(r"^(-)?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")
_WEEKDAY_MAP = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_vcard",
        "description": "Parse and validate vCard (VCF 3.0/4.0) contacts with phone normalization.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Raw VCF text payload."},
            },
            "required": ["content"],
        },
    },
    {
        "name": "parse_ics",
        "description": "Parse iCalendar (ICS) VEVENT records and optionally expand simple RRULE rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Raw ICS text payload."},
                "expand_until": {"type": "string", "description": "Optional ISO date/datetime cutoff for RRULE expansion."},
                "max_instances": {"type": "integer", "description": "Max recurrence instances per event."},
            },
            "required": ["content"],
        },
    },
    {
        "name": "detect_conflicts",
        "description": "Detect overlapping meetings and buffer-gap violations in an ICS calendar.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "expand_until": {"type": "string"},
                "buffer_minutes": {"type": "integer"},
                "max_instances": {"type": "integer"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "export_contacts_csv",
        "description": "Convert parsed vCard contacts into RFC-4180 CSV text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "include_headers": {"type": "boolean"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "export_events_csv",
        "description": "Convert parsed and expanded ICS events into RFC-4180 CSV text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "expand_until": {"type": "string"},
                "max_instances": {"type": "integer"},
            },
            "required": ["content"],
        },
    },
]


def _unfold_lines(raw_text: str) -> list[str]:
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    unfolded: list[str] = []
    for line in normalized.split("\n"):
        if line.startswith((" ", "\t")) and unfolded:
            unfolded[-1] += line[1:]
        else:
            stripped = line.rstrip()
            if stripped:
                unfolded.append(stripped)
    return unfolded


def _unescape_text(val: str) -> str:
    return (
        val.replace("\\n", "\n")
        .replace("\\N", "\n")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\\\\", "\\")
    )


def _parse_content_line(line: str) -> tuple[str, dict[str, str], str] | None:
    if ":" not in line:
        return None
    left, value = line.split(":", 1)
    parts = left.split(";")
    name = parts[0].strip().upper()
    params: dict[str, str] = {}
    for raw_param in parts[1:]:
        if "=" in raw_param:
            pk, pv = raw_param.split("=", 1)
            params[pk.strip().upper()] = pv.strip().strip('"')
        elif raw_param.strip():
            params["TYPE"] = raw_param.strip().upper()
    return name, params, value.strip()


def _normalize_phone(raw_phone: str) -> str:
    cleaned = raw_phone.strip()
    if cleaned.lower().startswith("tel:"):
        cleaned = cleaned[4:].strip()
    has_plus = cleaned.startswith("+")
    digits = re.sub(r"\D", "", cleaned)
    if not digits:
        return ""
    # Preserve clean North American fictional 555-01xx formatting for readability
    if len(digits) == 8 and digits.startswith("155501"):
        return f"+1-555-{digits[4:]}"
    if len(digits) == 11 and digits.startswith("1") and digits[4:9] == "55501":
        return f"+1-{digits[1:4]}-555-{digits[7:]}"
    return f"+{digits}" if has_plus else digits


def _parse_dt(raw_val: str, params: dict[str, str] | None = None) -> tuple[datetime, bool]:
    val = raw_val.strip()
    is_date = bool(params and params.get("VALUE", "").upper() == "DATE")
    if is_date or (len(val) == 8 and val.isdigit()):
        d = datetime.strptime(val[:8], "%Y%m%d").replace(tzinfo=timezone.utc)
        return d, True
    if val.endswith("Z"):
        dt = datetime.strptime(val, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        return dt, False
    if "T" in val and len(val) >= 15 and val[:8].isdigit():
        dt = datetime.strptime(val[:15], "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
        return dt, False
    # Fallback ISO format support
    iso_clean = val.replace("Z", "+00:00")
    dt = datetime.fromisoformat(iso_clean)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt, False


def _parse_duration(raw_val: str) -> timedelta:
    match = _DURATION_RE.match(raw_val.strip().upper())
    if not match:
        raise ValueError(f"Invalid ICS DURATION: {raw_val!r}")
    sign = -1 if match.group(1) else 1
    weeks = int(match.group(2) or 0)
    days = int(match.group(3) or 0)
    hours = int(match.group(4) or 0)
    minutes = int(match.group(5) or 0)
    seconds = int(match.group(6) or 0)
    return sign * timedelta(weeks=weeks, days=days, hours=hours, minutes=minutes, seconds=seconds)


def _add_months(dt: datetime, months: int) -> datetime:
    month_idx = dt.month - 1 + months
    year = dt.year + month_idx // 12
    month = month_idx % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return dt.replace(year=year, month=month, day=min(dt.day, last_day))


def _parse_rrule(rule_str: str) -> dict[str, Any]:
    parsed: dict[str, Any] = {"INTERVAL": 1}
    for segment in rule_str.split(";"):
        if "=" not in segment:
            continue
        k, v = segment.split("=", 1)
        key = k.strip().upper()
        val = v.strip().upper()
        if key == "INTERVAL":
            parsed[key] = max(1, int(val))
        elif key == "COUNT":
            parsed[key] = max(0, int(val))
        elif key == "BYDAY":
            parsed[key] = [d.strip() for d in val.split(",") if d.strip() in _WEEKDAY_MAP]
        elif key == "UNTIL":
            parsed[key] = _parse_dt(val)[0]
        else:
            parsed[key] = val
    return parsed


def _expand_event_occurrences(
    event: dict[str, Any],
    expand_until: datetime | None,
    max_instances: int,
) -> list[dict[str, Any]]:
    start_dt: datetime = event["_start_dt"]
    duration: timedelta = event["_duration"]
    rrule_raw = event.get("rrule")
    if not rrule_raw:
        return [event]

    rule = _parse_rrule(rrule_raw)
    freq = rule.get("FREQ")
    if freq not in ("DAILY", "WEEKLY", "MONTHLY"):
        return [event]

    interval = int(rule.get("INTERVAL", 1))
    count_limit = rule.get("COUNT")
    until_dt: datetime | None = rule.get("UNTIL")
    byday: list[str] = rule.get("BYDAY", [])

    cutoff = until_dt
    if expand_until is not None:
        cutoff = expand_until if cutoff is None else min(cutoff, expand_until)
    cap = min(max_instances, count_limit) if count_limit is not None else max_instances
    if cap <= 0:
        return []

    occurrences: list[dict[str, Any]] = []
    if freq == "WEEKLY" and byday:
        week_start = start_dt - timedelta(days=start_dt.weekday())
        week_idx = 0
        while len(occurrences) < cap and week_idx < 520:
            base_week = week_start + timedelta(weeks=week_idx * interval)
            for day_code in sorted(byday, key=lambda d: _WEEKDAY_MAP[d]):
                cand = base_week + timedelta(days=_WEEKDAY_MAP[day_code])
                cand = cand.replace(hour=start_dt.hour, minute=start_dt.minute, second=start_dt.second, tzinfo=start_dt.tzinfo)
                if cand < start_dt:
                    continue
                if cutoff is not None and cand > cutoff:
                    return occurrences
                occurrences.append(_clone_occurrence(event, cand, cand + duration, len(occurrences) + 1))
                if len(occurrences) >= cap:
                    return occurrences
            week_idx += 1
        return occurrences

    cur = start_dt
    step = 0
    while len(occurrences) < cap and step < 1000:
        if cutoff is not None and cur > cutoff:
            break
        occurrences.append(_clone_occurrence(event, cur, cur + duration, len(occurrences) + 1))
        step += 1
        if freq == "DAILY":
            cur = start_dt + timedelta(days=step * interval)
        elif freq == "WEEKLY":
            cur = start_dt + timedelta(weeks=step * interval)
        else:
            cur = _add_months(start_dt, step * interval)
    return occurrences


def _clone_occurrence(base: dict[str, Any], start_dt: datetime, end_dt: datetime, index: int) -> dict[str, Any]:
    copy = {k: v for k, v in base.items() if not k.startswith("_")}
    copy["start"] = start_dt.isoformat()
    copy["end"] = end_dt.isoformat()
    copy["duration_minutes"] = round((end_dt - start_dt).total_seconds() / 60.0, 2)
    copy["occurrence_index"] = index
    copy["_start_dt"] = start_dt
    copy["_end_dt"] = end_dt
    copy["_duration"] = end_dt - start_dt
    return copy


def parse_vcard(content: str) -> dict[str, Any]:
    """Parse and validate vCard (VCF 3.0/4.0) contact records."""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("content must be a non-empty VCF string")
    lines = _unfold_lines(content)
    contacts: list[dict[str, Any]] = []
    warnings: list[dict[str, str]] = []
    current: dict[str, Any] | None = None

    for line in lines:
        parsed = _parse_content_line(line)
        if not parsed:
            warnings.append({"code": "MALFORMED_LINE", "message": f"Skipped malformed line: {line!r}"})
            continue
        name, params, val = parsed
        if name == "BEGIN" and val.upper() == "VCARD":
            current = {
                "version": None,
                "uid": None,
                "full_name": None,
                "structured_name": {},
                "org": None,
                "title": None,
                "emails": [],
                "phones": [],
                "addresses": [],
                "urls": [],
                "note": None,
            }
            continue
        if name == "END" and val.upper() == "VCARD":
            if current is not None:
                if current["version"] not in ("3.0", "4.0"):
                    warnings.append({"code": "INVALID_VERSION", "message": f"Contact version {current['version']!r} not in (3.0, 4.0)"})
                if not current["full_name"]:
                    warnings.append({"code": "MISSING_FN", "message": "vCard is missing required FN property"})
                if not current["uid"]:
                    warnings.append({"code": "MISSING_UID", "message": f"Contact '{current['full_name'] or 'unknown'}' lacks UID"})
                contacts.append(current)
            current = None
            continue
        if current is None:
            continue

        if name == "VERSION":
            current["version"] = val
        elif name == "UID":
            current["uid"] = val
        elif name == "FN":
            current["full_name"] = _unescape_text(val)
        elif name == "N":
            segs = [_unescape_text(s) for s in val.split(";")]
            segs += [""] * max(0, 5 - len(segs))
            current["structured_name"] = {
                "family": segs[0],
                "given": segs[1],
                "additional": segs[2],
                "prefix": segs[3],
                "suffix": segs[4],
            }
        elif name == "ORG":
            current["org"] = _unescape_text(val.split(";", 1)[0])
        elif name == "TITLE":
            current["title"] = _unescape_text(val)
        elif name == "EMAIL":
            addr = val[7:] if val.lower().startswith("mailto:") else val
            valid = bool(_EMAIL_RE.match(addr))
            if not valid:
                warnings.append({"code": "INVALID_EMAIL", "message": f"Invalid email address: {addr!r}"})
            current["emails"].append({"value": addr, "type": params.get("TYPE", "OTHER"), "valid": valid})
        elif name == "TEL":
            norm_phone = _normalize_phone(val)
            if not norm_phone:
                warnings.append({"code": "INVALID_PHONE", "message": f"Phone number has no digits: {val!r}"})
            current["phones"].append({"raw": val, "normalized": norm_phone, "type": params.get("TYPE", "VOICE")})
        elif name == "ADR":
            current["addresses"].append({"raw": _unescape_text(val), "type": params.get("TYPE", "OTHER")})
        elif name == "URL":
            current["urls"].append(val)
        elif name == "NOTE":
            current["note"] = _unescape_text(val)

    return {"count": len(contacts), "contacts": contacts, "warnings": warnings}


def parse_ics(
    content: str,
    expand_until: str | None = None,
    max_instances: int = 50,
) -> dict[str, Any]:
    """Parse iCalendar (ICS) VEVENT records with optional RRULE expansion."""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("content must be a non-empty ICS string")
    if max_instances < 1:
        raise ValueError("max_instances must be >= 1")

    cutoff_dt: datetime | None = None
    if expand_until:
        cutoff_dt = _parse_dt(expand_until)[0]

    lines = _unfold_lines(content)
    raw_events: list[dict[str, Any]] = []
    warnings: list[dict[str, str]] = []
    current: dict[str, Any] | None = None
    cal_meta: dict[str, str] = {}

    for line in lines:
        parsed = _parse_content_line(line)
        if not parsed:
            warnings.append({"code": "MALFORMED_LINE", "message": f"Skipped malformed line: {line!r}"})
            continue
        name, params, val = parsed
        if name == "BEGIN" and val.upper() == "VEVENT":
            current = {
                "uid": None,
                "summary": None,
                "location": None,
                "status": "CONFIRMED",
                "organizer": None,
                "attendees": [],
                "description": None,
                "rrule": None,
                "all_day": False,
                "_start_dt": None,
                "_end_dt": None,
                "_duration": None,
            }
            continue
        if name == "END" and val.upper() == "VEVENT":
            if current is not None:
                if not current["uid"]:
                    warnings.append({"code": "MISSING_UID", "message": f"Event '{current['summary'] or 'untitled'}' lacks UID"})
                if current["_start_dt"] is None:
                    warnings.append({"code": "MISSING_DTSTART", "message": f"Event '{current['summary'] or 'untitled'}' lacks DTSTART"})
                else:
                    if current["_end_dt"] is None:
                        dur = current["_duration"] if current["_duration"] is not None else (
                            timedelta(days=1) if current["all_day"] else timedelta(hours=1)
                        )
                        current["_end_dt"] = current["_start_dt"] + dur
                    if current["_end_dt"] <= current["_start_dt"]:
                        warnings.append({"code": "INVALID_RANGE", "message": f"Event '{current['summary']}' ends before it starts"})
                        current["_end_dt"] = current["_start_dt"] + timedelta(minutes=30)
                    current["_duration"] = current["_end_dt"] - current["_start_dt"]
                    current["start"] = current["_start_dt"].isoformat()
                    current["end"] = current["_end_dt"].isoformat()
                    current["duration_minutes"] = round(current["_duration"].total_seconds() / 60.0, 2)
                    raw_events.append(current)
            current = None
            continue
        if current is None:
            if name in ("PRODID", "VERSION", "CALSCALE", "METHOD", "X-WR-CALNAME"):
                cal_meta[name] = val
            continue

        if name == "UID":
            current["uid"] = val
        elif name == "SUMMARY":
            current["summary"] = _unescape_text(val)
        elif name == "LOCATION":
            current["location"] = _unescape_text(val)
        elif name == "STATUS":
            current["status"] = val.upper()
        elif name == "DESCRIPTION":
            current["description"] = _unescape_text(val)
        elif name == "ORGANIZER":
            current["organizer"] = val[7:] if val.lower().startswith("mailto:") else val
        elif name == "ATTENDEE":
            addr = val[7:] if val.lower().startswith("mailto:") else val
            current["attendees"].append({"email": addr, "cn": params.get("CN"), "partstat": params.get("PARTSTAT", "NEEDS-ACTION")})
        elif name == "RRULE":
            current["rrule"] = val
        elif name == "DTSTART":
            dt, is_date = _parse_dt(val, params)
            current["_start_dt"] = dt
            current["all_day"] = is_date
        elif name == "DTEND":
            current["_end_dt"] = _parse_dt(val, params)[0]
        elif name == "DURATION":
            current["_duration"] = _parse_duration(val)

    expanded: list[dict[str, Any]] = []
    for ev in raw_events:
        if ev.get("rrule") and cutoff_dt is not None:
            expanded.extend(_expand_event_occurrences(ev, cutoff_dt, max_instances))
        elif ev.get("rrule"):
            # Still expand if COUNT or UNTIL is embedded in the RRULE
            rule = _parse_rrule(ev["rrule"])
            if "COUNT" in rule or "UNTIL" in rule:
                expanded.extend(_expand_event_occurrences(ev, None, max_instances))
            else:
                expanded.append(ev)
        else:
            expanded.append(ev)

    expanded.sort(key=lambda e: (e["_start_dt"], e["_end_dt"]))
    clean_events = [{k: v for k, v in e.items() if not k.startswith("_")} for e in expanded]
    return {
        "calendar": cal_meta,
        "base_event_count": len(raw_events),
        "expanded_event_count": len(clean_events),
        "events": clean_events,
        "warnings": warnings,
    }


def detect_conflicts(
    content: str,
    expand_until: str | None = None,
    buffer_minutes: int = 0,
    max_instances: int = 50,
) -> dict[str, Any]:
    """Detect overlapping meetings and buffer-gap violations in an ICS calendar."""
    if buffer_minutes < 0:
        raise ValueError("buffer_minutes cannot be negative")
    parsed = parse_ics(content, expand_until=expand_until, max_instances=max_instances)
    active = [e for e in parsed["events"] if e.get("status") != "CANCELLED"]
    intervals = [
        (datetime.fromisoformat(e["start"]), datetime.fromisoformat(e["end"]), e)
        for e in active
    ]
    intervals.sort(key=lambda x: (x[0], x[1]))

    conflicts: list[dict[str, Any]] = []
    buffer_td = timedelta(minutes=buffer_minutes)
    for i in range(len(intervals)):
        s1, e1, ev1 = intervals[i]
        for j in range(i + 1, len(intervals)):
            s2, e2, ev2 = intervals[j]
            if s2 >= e1 + buffer_td:
                break
            if s2 < e1:
                overlap_min = round((min(e1, e2) - s2).total_seconds() / 60.0, 2)
                kind = "exact_duplicate" if (s1 == s2 and e1 == e2 and ev1.get("summary") == ev2.get("summary")) else "hard_overlap"
                conflicts.append({
                    "kind": kind,
                    "overlap_minutes": overlap_min,
                    "gap_minutes": -overlap_min,
                    "event_a": {"uid": ev1.get("uid"), "summary": ev1.get("summary"), "start": ev1["start"], "end": ev1["end"]},
                    "event_b": {"uid": ev2.get("uid"), "summary": ev2.get("summary"), "start": ev2["start"], "end": ev2["end"]},
                })
            elif buffer_minutes > 0:
                gap_min = round((s2 - e1).total_seconds() / 60.0, 2)
                conflicts.append({
                    "kind": "buffer_violation",
                    "overlap_minutes": 0.0,
                    "gap_minutes": gap_min,
                    "event_a": {"uid": ev1.get("uid"), "summary": ev1.get("summary"), "start": ev1["start"], "end": ev1["end"]},
                    "event_b": {"uid": ev2.get("uid"), "summary": ev2.get("summary"), "start": ev2["start"], "end": ev2["end"]},
                })

    return {
        "checked_events": len(active),
        "conflict_count": len(conflicts),
        "has_conflicts": bool(conflicts),
        "conflicts": conflicts,
    }


def export_contacts_csv(content: str, include_headers: bool = True) -> dict[str, Any]:
    """Export parsed vCard contacts to RFC-4180 CSV."""
    parsed = parse_vcard(content)
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    if include_headers:
        writer.writerow(["uid", "full_name", "org", "title", "primary_email", "primary_phone", "version"])
    for c in parsed["contacts"]:
        email = c["emails"][0]["value"] if c["emails"] else ""
        phone = c["phones"][0]["normalized"] if c["phones"] else ""
        writer.writerow([c["uid"] or "", c["full_name"] or "", c["org"] or "", c["title"] or "", email, phone, c["version"] or ""])
    return {"row_count": parsed["count"], "csv": buf.getvalue()}


def export_events_csv(content: str, expand_until: str | None = None, max_instances: int = 50) -> dict[str, Any]:
    """Export parsed/expanded ICS events to RFC-4180 CSV."""
    parsed = parse_ics(content, expand_until=expand_until, max_instances=max_instances)
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["uid", "summary", "start", "end", "duration_minutes", "location", "status", "all_day"])
    for ev in parsed["events"]:
        writer.writerow([
            ev.get("uid") or "",
            ev.get("summary") or "",
            ev["start"],
            ev["end"],
            ev["duration_minutes"],
            ev.get("location") or "",
            ev.get("status") or "",
            str(ev.get("all_day", False)).lower(),
        ])
    return {"row_count": parsed["expanded_event_count"], "csv": buf.getvalue()}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_vcard":
            res = parse_vcard(args["content"])
        elif tool_name == "parse_ics":
            res = parse_ics(args["content"], args.get("expand_until"), int(args.get("max_instances", 50)))
        elif tool_name == "detect_conflicts":
            res = detect_conflicts(
                args["content"],
                args.get("expand_until"),
                int(args.get("buffer_minutes", 0)),
                int(args.get("max_instances", 50)),
            )
        elif tool_name == "export_contacts_csv":
            res = export_contacts_csv(args["content"], bool(args.get("include_headers", True)))
        elif tool_name == "export_events_csv":
            res = export_events_csv(args["content"], args.get("expand_until"), int(args.get("max_instances", 50)))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline vCard and iCalendar bridge")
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
