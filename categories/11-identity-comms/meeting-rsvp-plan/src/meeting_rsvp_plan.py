"""Pure-stdlib multi-attendee meeting availability overlap and RSVP quorum solver."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

PLUGIN_ID = "superai-meeting-rsvp-plan"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "find_available_slots",
        "description": "Find and rank optimal meeting slots across attendees and timezones.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "attendees": {"type": "array", "items": {"type": "object"}},
                "window_start": {"type": "string"},
                "window_end": {"type": "string"},
                "duration_minutes": {"type": "integer"},
                "step_minutes": {"type": "integer"},
                "top_n": {"type": "integer"},
            },
            "required": ["attendees", "window_start", "window_end"],
        },
    },
    {
        "name": "check_rsvp_quorum",
        "description": "Evaluate attendee RSVP responses against required and optional quorum rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "attendees": {"type": "array", "items": {"type": "object"}},
                "require_all_required": {"type": "boolean"},
                "min_optional_ratio": {"type": "number"},
                "min_total_yes": {"type": "integer"},
            },
            "required": ["attendees"],
        },
    },
    {
        "name": "convert_slot_timezones",
        "description": "Convert a UTC/ISO meeting slot into local time views with business-hour flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slot_start": {"type": "string"},
                "slot_end": {"type": "string"},
                "timezones": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["slot_start", "slot_end", "timezones"],
        },
    },
    {
        "name": "merge_busy_intervals",
        "description": "Merge overlapping or adjacent busy time intervals and sum total busy minutes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "intervals": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["intervals"],
        },
    },
    {
        "name": "score_candidate_slots",
        "description": "Score explicit candidate meeting slots by weighted attendance and working hours.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "candidate_slots": {"type": "array", "items": {"type": "object"}},
                "attendees": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["candidate_slots", "attendees"],
        },
    },
]


def _parse_iso(ts: str) -> datetime:
    if not isinstance(ts, str) or not ts.strip():
        raise ValueError(f"Invalid ISO timestamp: {ts!r}")
    dt = datetime.fromisoformat(ts.strip().replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _get_zone(tz_name: str) -> timezone | ZoneInfo:
    clean = (tz_name or "UTC").strip()
    if clean.upper() == "UTC":
        return timezone.utc
    if clean.upper().startswith("UTC") and len(clean) >= 5 and clean[3] in ("+", "-"):
        sign = 1 if clean[3] == "+" else -1
        rest = clean[4:]
        if ":" in rest:
            hh, mm = rest.split(":", 1)
            return timezone(timedelta(hours=sign * int(hh), minutes=sign * int(mm)))
        return timezone(timedelta(hours=sign * int(rest)))
    try:
        return ZoneInfo(clean)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Unknown timezone: {tz_name!r}") from exc


def _parse_hhmm(val: str, default_min: int) -> int:
    if not val:
        return default_min
    parts = str(val).strip().split(":")
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        raise ValueError(f"Invalid HH:MM time: {val!r}")
    return int(parts[0]) * 60 + int(parts[1])


def merge_busy_intervals(intervals: list[dict[str, Any]]) -> dict[str, Any]:
    """Normalize and merge overlapping or contiguous busy time intervals."""
    if not isinstance(intervals, list):
        raise ValueError("intervals must be a list of {start, end} objects")
    parsed: list[tuple[datetime, datetime]] = []
    for item in intervals:
        if not isinstance(item, dict):
            continue
        s = _parse_iso(str(item["start"]))
        e = _parse_iso(str(item["end"]))
        if e <= s:
            raise ValueError(f"Interval end {item['end']!r} must be after start {item['start']!r}")
        parsed.append((s, e))
    parsed.sort(key=lambda x: (x[0], x[1]))

    merged: list[tuple[datetime, datetime]] = []
    for s, e in parsed:
        if not merged or s > merged[-1][1]:
            merged.append((s, e))
        else:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))

    total_minutes = sum((e - s).total_seconds() / 60.0 for s, e in merged)
    return {
        "input_count": len(parsed),
        "merged_count": len(merged),
        "total_busy_minutes": round(total_minutes, 2),
        "merged": [
            {"start": s.strftime("%Y-%m-%dT%H:%M:%SZ"), "end": e.strftime("%Y-%m-%dT%H:%M:%SZ")}
            for s, e in merged
        ],
    }


def _evaluate_slot(slot_s: datetime, slot_e: datetime, attendees: list[dict[str, Any]]) -> dict[str, Any]:
    req_total = opt_total = 0
    req_free = opt_free = 0
    in_hours_count = 0
    busy_names: list[str] = []
    off_hours_names: list[str] = []

    for att in attendees:
        name = str(att.get("name", "attendee"))
        is_req = str(att.get("role", "required")).strip().lower() != "optional"
        if is_req:
            req_total += 1
        else:
            opt_total += 1

        busy_list = att.get("busy", []) or []
        is_busy = False
        for b in busy_list:
            bs = _parse_iso(str(b["start"]))
            be = _parse_iso(str(b["end"]))
            if slot_s < be and slot_e > bs:
                is_busy = True
                break

        if is_busy:
            busy_names.append(name)
        else:
            if is_req:
                req_free += 1
            else:
                opt_free += 1

        tz = _get_zone(str(att.get("timezone", "UTC")))
        ws = _parse_hhmm(str(att.get("work_start", "09:00")), 540)
        we = _parse_hhmm(str(att.get("work_end", "18:00")), 1080)
        ls = slot_s.astimezone(tz)
        le = slot_e.astimezone(tz)
        s_min = ls.hour * 60 + ls.minute
        e_min = le.hour * 60 + le.minute
        if ls.date() == le.date() and s_min >= ws and e_min <= we:
            in_hours_count += 1
        else:
            off_hours_names.append(name)

    max_score = req_total * 10 + opt_total * 3 + len(attendees) * 2
    raw_score = req_free * 10 + opt_free * 3 + in_hours_count * 2
    score_pct = round((raw_score / max(1, max_score)) * 100.0, 1)

    return {
        "start": slot_s.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "end": slot_e.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "score": raw_score,
        "score_pct": score_pct,
        "all_required_free": req_free == req_total,
        "required_free": f"{req_free}/{req_total}",
        "optional_free": f"{opt_free}/{opt_total}",
        "in_working_hours": f"{in_hours_count}/{len(attendees)}",
        "busy_attendees": busy_names,
        "off_hours_attendees": off_hours_names,
    }


def score_candidate_slots(candidate_slots: list[dict[str, Any]], attendees: list[dict[str, Any]]) -> dict[str, Any]:
    """Score and rank explicit candidate meeting slots."""
    if not isinstance(candidate_slots, list) or not isinstance(attendees, list) or not attendees:
        raise ValueError("candidate_slots must be a list and attendees must be a non-empty list")
    scored = []
    for slot in candidate_slots:
        s = _parse_iso(str(slot["start"]))
        e = _parse_iso(str(slot["end"]))
        if e <= s:
            raise ValueError("Candidate slot end must be after start")
        scored.append(_evaluate_slot(s, e, attendees))
    scored.sort(key=lambda x: (-int(x["all_required_free"]), -x["score"], x["start"]))
    return {"slot_count": len(scored), "ranked_slots": scored}


def find_available_slots(
    attendees: list[dict[str, Any]],
    window_start: str,
    window_end: str,
    duration_minutes: int = 30,
    step_minutes: int = 15,
    top_n: int = 5,
) -> dict[str, Any]:
    """Search a time window and return the top-ranked available meeting slots."""
    if not isinstance(attendees, list) or not attendees:
        raise ValueError("attendees must be a non-empty list")
    dur = int(duration_minutes)
    step = int(step_minutes)
    if dur < 5 or step < 5 or int(top_n) < 1:
        raise ValueError("duration_minutes/step_minutes must be >= 5 and top_n >= 1")
    w_start = _parse_iso(window_start)
    w_end = _parse_iso(window_end)
    if w_end <= w_start:
        raise ValueError("window_end must be after window_start")
    if (w_end - w_start) > timedelta(days=14):
        raise ValueError("Search window cannot exceed 14 days")

    dur_td = timedelta(minutes=dur)
    step_td = timedelta(minutes=step)
    candidates: list[dict[str, Any]] = []
    cur = w_start
    while cur + dur_td <= w_end:
        candidates.append(_evaluate_slot(cur, cur + dur_td, attendees))
        cur += step_td

    candidates.sort(key=lambda x: (-int(x["all_required_free"]), -x["score"], x["start"]))
    return {
        "duration_minutes": dur,
        "slots_evaluated": len(candidates),
        "recommended_slots": candidates[:int(top_n)],
    }


def check_rsvp_quorum(
    attendees: list[dict[str, Any]],
    require_all_required: bool = True,
    min_optional_ratio: float = 0.0,
    min_total_yes: int = 1,
) -> dict[str, Any]:
    """Evaluate RSVP status counts against quorum rules."""
    if not isinstance(attendees, list) or not attendees:
        raise ValueError("attendees must be a non-empty list")
    if not (0.0 <= float(min_optional_ratio) <= 1.0):
        raise ValueError("min_optional_ratio must be between 0.0 and 1.0")

    counts = {"accepted": 0, "tentative": 0, "declined": 0, "needs_action": 0}
    req_missing: list[str] = []
    req_total = req_yes = opt_total = opt_yes = 0

    for att in attendees:
        name = str(att.get("name", "attendee"))
        is_req = str(att.get("role", "required")).strip().lower() != "optional"
        status = str(att.get("rsvp", "needs_action")).strip().lower()
        if status not in counts:
            raise ValueError(f"Invalid RSVP status '{status}' for '{name}'")
        counts[status] += 1
        if is_req:
            req_total += 1
            if status == "accepted":
                req_yes += 1
            else:
                req_missing.append(name)
        else:
            opt_total += 1
            if status == "accepted":
                opt_yes += 1

    opt_ratio = (opt_yes / opt_total) if opt_total > 0 else 1.0
    total_yes = counts["accepted"]
    blockers: list[str] = []
    if require_all_required and req_yes < req_total:
        blockers.append(f"Missing required acceptance from: {', '.join(req_missing)}")
    if opt_total > 0 and opt_ratio < float(min_optional_ratio):
        blockers.append(f"Optional acceptance ratio {opt_ratio:.2f} < minimum {min_optional_ratio}")
    if total_yes < int(min_total_yes):
        blockers.append(f"Total accepted {total_yes} < minimum {min_total_yes}")

    return {
        "quorum_met": not blockers,
        "counts": counts,
        "required_accepted": f"{req_yes}/{req_total}",
        "optional_ratio": round(opt_ratio, 3),
        "missing_required": req_missing,
        "blockers": blockers,
    }


def convert_slot_timezones(slot_start: str, slot_end: str, timezones: list[str]) -> dict[str, Any]:
    """Convert a meeting slot into local displays across requested timezones."""
    if not isinstance(timezones, list) or not timezones:
        raise ValueError("timezones must be a non-empty list")
    s_utc = _parse_iso(slot_start)
    e_utc = _parse_iso(slot_end)
    if e_utc <= s_utc:
        raise ValueError("slot_end must be after slot_start")

    views: list[dict[str, Any]] = []
    for tz_name in timezones:
        tz = _get_zone(str(tz_name))
        ls = s_utc.astimezone(tz)
        le = e_utc.astimezone(tz)
        in_biz = ls.date() == le.date() and ls.hour >= 9 and (le.hour < 18 or (le.hour == 18 and le.minute == 0))
        views.append({
            "timezone": str(tz_name),
            "start_local": ls.isoformat(),
            "end_local": le.isoformat(),
            "business_hours": in_biz,
        })
    return {
        "utc_start": s_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "utc_end": e_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "duration_minutes": round((e_utc - s_utc).total_seconds() / 60.0, 2),
        "views": views,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "find_available_slots":
            res = find_available_slots(
                args["attendees"],
                args["window_start"],
                args["window_end"],
                int(args.get("duration_minutes", 30)),
                int(args.get("step_minutes", 15)),
                int(args.get("top_n", 5)),
            )
        elif tool_name == "check_rsvp_quorum":
            res = check_rsvp_quorum(
                args["attendees"],
                bool(args.get("require_all_required", True)),
                float(args.get("min_optional_ratio", 0.0)),
                int(args.get("min_total_yes", 1)),
            )
        elif tool_name == "convert_slot_timezones":
            res = convert_slot_timezones(args["slot_start"], args["slot_end"], args["timezones"])
        elif tool_name == "merge_busy_intervals":
            res = merge_busy_intervals(args["intervals"])
        elif tool_name == "score_candidate_slots":
            res = score_candidate_slots(args["candidate_slots"], args["attendees"])
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-attendee meeting and quorum solver")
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
