"""Multi-Source ICS Feed Merger & Deduper (superai-calendar-ics-merge).

Pure Python 3.12 standard-library module for parsing multiple RFC 5545 ICS
feeds, normalizing UTC/TZID timestamps, deduplicating by UID and SEQUENCE,
expanding simple DAILY/WEEKLY recurrences, and detecting overlapping events.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-calendar-ics-merge"

KNOWN_TZ_OFFSETS: dict[str, float] = {
    "UTC": 0.0,
    "GMT": 0.0,
    "ASIA/SHANGHAI": 8.0,
    "ASIA/TOKYO": 9.0,
    "ASIA/SINGAPORE": 8.0,
    "EUROPE/LONDON": 0.0,
    "EUROPE/BERLIN": 1.0,
    "AMERICA/NEW_YORK": -5.0,
    "AMERICA/CHICAGO": -6.0,
    "AMERICA/LOS_ANGELES": -8.0,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_ics_feed",
        "description": "Parse an RFC 5545 ICS feed into normalized UTC event objects with UID, SEQUENCE, and RRULE metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ics_text": {"type": "string"},
                "source_name": {"type": "string", "default": "default"},
                "tz_offsets": {"type": "object", "default": {}},
            },
            "required": ["ics_text"],
        },
    },
    {
        "name": "merge_ics_feeds",
        "description": "Merge multiple ICS feeds, deduplicate by UID keeping highest SEQUENCE/DTSTAMP, and emit unified ICS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "feeds": {"type": "array", "items": {"type": "object"}},
                "calendar_name": {"type": "string", "default": "Merged Calendar"},
                "tz_offsets": {"type": "object", "default": {}},
            },
            "required": ["feeds"],
        },
    },
    {
        "name": "detect_merged_overlaps",
        "description": "Detect overlapping bookings among a list of normalized calendar events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["events"],
        },
    },
    {
        "name": "expand_simple_recurrences",
        "description": "Expand simple DAILY or WEEKLY RRULE entries into bounded UTC event instances.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "window_end": {"type": "string"},
                "max_instances_per_event": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
            },
            "required": ["events", "window_end"],
        },
    },
]


def _fmt_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _fmt_ics_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _parse_iso_utc(raw: str) -> datetime:
    text = str(raw or "").strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _parse_ics_timestamp(value: str, params: dict[str, str], custom_tz: dict[str, float]) -> datetime:
    val = value.strip()
    if val.endswith("Z"):
        return datetime.strptime(val, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    if "T" in val:
        naive = datetime.strptime(val[:15], "%Y%m%dT%H%M%S")
        tzid = params.get("TZID", "").upper()
        offset_hr = custom_tz.get(tzid, KNOWN_TZ_OFFSETS.get(tzid, 0.0))
        return naive.replace(tzinfo=timezone.utc) - timedelta(hours=offset_hr)
    return datetime.strptime(val[:8], "%Y%m%d").replace(tzinfo=timezone.utc)


def _parse_params(left: str) -> tuple[str, dict[str, str]]:
    parts = left.split(";")
    prop = parts[0].strip().upper()
    params: dict[str, str] = {}
    for seg in parts[1:]:
        if "=" in seg:
            k, v = seg.split("=", 1)
            params[k.strip().upper()] = v.strip()
    return prop, params


def parse_ics_feed(
    ics_text: str,
    source_name: str = "default",
    tz_offsets: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Parse an RFC 5545 ICS feed into normalized UTC event dictionaries."""
    if not isinstance(ics_text, str):
        raise ValueError("ics_text must be a string")
    custom_tz = {str(k).strip().upper(): float(v) for k, v in (tz_offsets or {}).items()}
    unfolded = re.sub(r"\r?\n[ \t]", "", ics_text)

    events: list[dict[str, Any]] = []
    in_event = False
    cur: dict[str, Any] = {}

    for raw_line in unfolded.splitlines():
        line = raw_line.strip()
        if line == "BEGIN:VEVENT":
            in_event = True
            cur = {"source": source_name, "sequence": 0, "rrule": "", "dtstamp": ""}
            continue
        if line == "END:VEVENT" and in_event:
            if "start" in cur and "end" in cur:
                if not cur.get("uid"):
                    seed = f"{cur.get('summary', '')}|{cur['start']}|{cur['end']}"
                    cur["uid"] = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12] + "@example.test"
                if not cur["dtstamp"]:
                    cur["dtstamp"] = cur["start"]
                events.append(cur)
            in_event = False
            cur = {}
            continue
        if not in_event or ":" not in line:
            continue
        left, value = line.split(":", 1)
        prop, params = _parse_params(left)
        if prop == "UID":
            cur["uid"] = value.strip()
        elif prop == "SUMMARY":
            cur["summary"] = value.strip()
        elif prop == "DESCRIPTION":
            cur["description"] = value.strip()
        elif prop == "LOCATION":
            cur["location"] = value.strip()
        elif prop == "SEQUENCE":
            cur["sequence"] = int(value.strip()) if value.strip().isdigit() else 0
        elif prop == "RRULE":
            cur["rrule"] = value.strip().upper()
        elif prop == "DTSTART":
            cur["start"] = _fmt_utc(_parse_ics_timestamp(value, params, custom_tz))
        elif prop == "DTEND":
            cur["end"] = _fmt_utc(_parse_ics_timestamp(value, params, custom_tz))
        elif prop == "DTSTAMP":
            cur["dtstamp"] = _fmt_utc(_parse_ics_timestamp(value, params, custom_tz))

    events.sort(key=lambda e: (e["start"], e["end"], e["uid"]))
    return {"source": source_name, "event_count": len(events), "events": events}


def merge_ics_feeds(
    feeds: list[dict[str, Any]],
    calendar_name: str = "Merged Calendar",
    tz_offsets: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Merge multiple ICS feeds and deduplicate by UID keeping newest SEQUENCE/DTSTAMP."""
    if not isinstance(feeds, list):
        raise ValueError("feeds must be a list")

    by_uid: dict[str, dict[str, Any]] = {}
    input_total = 0
    duplicates_removed = 0

    for idx, feed in enumerate(feeds):
        if not isinstance(feed, dict):
            raise ValueError(f"feeds[{idx}] must be an object")
        name = str(feed.get("name", f"feed-{idx + 1}")).strip()
        text = str(feed.get("ics_text", "")).strip()
        if not text:
            continue
        parsed = parse_ics_feed(text, source_name=name, tz_offsets=tz_offsets)
        input_total += parsed["event_count"]
        for ev in parsed["events"]:
            uid = ev["uid"]
            if uid not in by_uid:
                by_uid[uid] = ev
                continue
            duplicates_removed += 1
            existing = by_uid[uid]
            cand_key = (ev["sequence"], ev["dtstamp"])
            prev_key = (existing["sequence"], existing["dtstamp"])
            if cand_key > prev_key:
                by_uid[uid] = ev

    merged_events = sorted(by_uid.values(), key=lambda e: (e["start"], e["end"], e["uid"]))
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SuperAI//calendar-ics-merge//EN",
        f"X-WR-CALNAME:{str(calendar_name).strip() or 'Merged Calendar'}",
    ]
    for ev in merged_events:
        s_dt = _parse_iso_utc(ev["start"])
        e_dt = _parse_iso_utc(ev["end"])
        d_dt = _parse_iso_utc(ev["dtstamp"])
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{ev['uid']}",
                f"SEQUENCE:{ev['sequence']}",
                f"DTSTAMP:{_fmt_ics_utc(d_dt)}",
                f"DTSTART:{_fmt_ics_utc(s_dt)}",
                f"DTEND:{_fmt_ics_utc(e_dt)}",
                f"SUMMARY:{ev.get('summary', 'Untitled')}",
            ]
        )
        if ev.get("rrule"):
            lines.append(f"RRULE:{ev['rrule']}")
        if ev.get("location"):
            lines.append(f"LOCATION:{ev['location']}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")

    return {
        "feed_count": len(feeds),
        "input_event_count": input_total,
        "merged_event_count": len(merged_events),
        "duplicates_removed": duplicates_removed,
        "events": merged_events,
        "merged_ics": "\r\n".join(lines) + "\r\n",
    }


def detect_merged_overlaps(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect overlapping bookings among normalized calendar events."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")

    parsed: list[tuple[datetime, datetime, dict[str, Any]]] = []
    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"events[{idx}] must be an object")
        s_dt = _parse_iso_utc(ev["start"])
        e_dt = _parse_iso_utc(ev["end"])
        if e_dt <= s_dt:
            raise ValueError(f"events[{idx}] end must be after start")
        parsed.append((s_dt, e_dt, ev))

    parsed.sort(key=lambda row: (row[0], row[1]))
    overlaps: list[dict[str, Any]] = []
    for i in range(len(parsed)):
        sa, ea, eva = parsed[i]
        for j in range(i + 1, len(parsed)):
            sb, eb, evb = parsed[j]
            if sb >= ea:
                break
            ov_end = min(ea, eb)
            ov_min = round((ov_end - sb).total_seconds() / 60.0, 1)
            overlaps.append(
                {
                    "event_a": eva.get("summary", eva.get("uid", f"ev-{i}")),
                    "event_b": evb.get("summary", evb.get("uid", f"ev-{j}")),
                    "overlap_start": _fmt_utc(sb),
                    "overlap_end": _fmt_utc(ov_end),
                    "overlap_minutes": ov_min,
                }
            )

    return {
        "event_count": len(parsed),
        "overlap_count": len(overlaps),
        "overlaps": overlaps,
    }


def expand_simple_recurrences(
    events: list[dict[str, Any]],
    window_end: str,
    max_instances_per_event: int = 20,
) -> dict[str, Any]:
    """Expand simple DAILY/WEEKLY RRULE entries into bounded UTC instances."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    cap = int(max_instances_per_event)
    if cap < 1 or cap > 100:
        raise ValueError("max_instances_per_event must be between 1 and 100")
    win_end = _parse_iso_utc(window_end)

    expanded: list[dict[str, Any]] = []
    for ev in events:
        s_dt = _parse_iso_utc(ev["start"])
        e_dt = _parse_iso_utc(ev["end"])
        duration = e_dt - s_dt
        rrule = str(ev.get("rrule", "")).strip().upper()
        if not rrule:
            expanded.append(dict(ev))
            continue

        rule_map: dict[str, str] = {}
        for part in rrule.split(";"):
            if "=" in part:
                k, v = part.split("=", 1)
                rule_map[k.strip()] = v.strip()
        freq = rule_map.get("FREQ", "")
        if freq not in {"DAILY", "WEEKLY"}:
            expanded.append(dict(ev))
            continue

        interval = max(1, int(rule_map.get("INTERVAL", "1")))
        count_cap = int(rule_map["COUNT"]) if rule_map.get("COUNT", "").isdigit() else cap
        until_dt = win_end
        if "UNTIL" in rule_map:
            until_raw = rule_map["UNTIL"]
            if until_raw.endswith("Z"):
                until_dt = min(until_dt, datetime.strptime(until_raw, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc))
            else:
                until_dt = min(until_dt, datetime.strptime(until_raw[:8], "%Y%m%d").replace(tzinfo=timezone.utc))

        step = timedelta(days=interval) if freq == "DAILY" else timedelta(weeks=interval)
        cur = s_dt
        emitted = 0
        while cur <= until_dt and emitted < min(cap, count_cap):
            expanded.append(
                {
                    **ev,
                    "start": _fmt_utc(cur),
                    "end": _fmt_utc(cur + duration),
                    "instance_index": emitted + 1,
                }
            )
            cur += step
            emitted += 1

    expanded.sort(key=lambda item: (item["start"], item.get("summary", "")))
    return {"instance_count": len(expanded), "events": expanded}


TOOL_HANDLERS = {
    "parse_ics_feed": parse_ics_feed,
    "merge_ics_feeds": merge_ics_feeds,
    "detect_merged_overlaps": detect_merged_overlaps,
    "expand_simple_recurrences": expand_simple_recurrences,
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
    parser = argparse.ArgumentParser(description="Multi-Source ICS Feed Merger & Deduper CLI")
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
