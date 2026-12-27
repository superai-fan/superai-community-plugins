"""Pure-stdlib ISO-8601 duration, business-day SLA, and multi-timezone planner."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

PLUGIN_ID = "superai-duration-tz-calc"

_ISO_DUR_RE = re.compile(
    r"^(?P<sign>[+-])?P"
    r"(?:(?P<years>\d+(?:\.\d+)?)Y)?"
    r"(?:(?P<months>\d+(?:\.\d+)?)M)?"
    r"(?:(?P<weeks>\d+(?:\.\d+)?)W)?"
    r"(?:(?P<days>\d+(?:\.\d+)?)D)?"
    r"(?:T(?:(?P<hours>\d+(?:\.\d+)?)H)?"
    r"(?:(?P<minutes>\d+(?:\.\d+)?)M)?"
    r"(?:(?P<seconds>\d+(?:\.\d+)?)S)?)?$"
)

_HUMAN_TOKEN_RE = re.compile(
    r"(?P<val>\d+(?:\.\d+)?)\s*(?P<unit>years?|yrs?|y|months?|mos?|weeks?|wks?|w|days?|d|hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)\b",
    re.IGNORECASE,
)

_FIXED_OFFSET_RE = re.compile(r"^(?:UTC|GMT)?\s*([+-])(\d{1,2})(?::?(\d{2}))?$", re.IGNORECASE)

_SECONDS_PER_DAY = 86400.0
_SECONDS_PER_MONTH = 30.436875 * _SECONDS_PER_DAY
_SECONDS_PER_YEAR = 365.2425 * _SECONDS_PER_DAY

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_iso_duration",
        "description": "Parse an ISO-8601 or human duration string into components and normalized ISO form.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "duration": {"type": "string"},
            },
            "required": ["duration"],
        },
    },
    {
        "name": "duration_math",
        "description": "Add, subtract, compare, or scale durations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "operation": {"type": "string", "enum": ["add", "subtract", "compare", "scale"]},
                "durations": {"type": "array", "items": {"type": "string"}},
                "factor": {"type": "number"},
            },
            "required": ["operation", "durations"],
        },
    },
    {
        "name": "add_business_days",
        "description": "Add/subtract working days or count working days between two ISO dates with holidays.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start_date": {"type": "string"},
                "days": {"type": "integer"},
                "end_date": {"type": "string"},
                "holidays": {"type": "array", "items": {"type": "string"}},
                "weekend_days": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["start_date"],
        },
    },
    {
        "name": "convert_timezone",
        "description": "Convert an ISO-8601 timestamp across one or more target timezones.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "timestamp": {"type": "string"},
                "source_tz": {"type": "string"},
                "target_tzs": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["timestamp", "target_tzs"],
        },
    },
    {
        "name": "find_meeting_overlap",
        "description": "Find overlapping working-hour meeting slots across multiple global timezones.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "date": {"type": "string"},
                "timezones": {"type": "array", "items": {"type": "string"}},
                "work_start": {"type": "integer"},
                "work_end": {"type": "integer"},
                "duration_minutes": {"type": "integer"},
                "step_minutes": {"type": "integer"},
                "display_tz": {"type": "string"},
            },
            "required": ["date", "timezones"],
        },
    },
]


def _resolve_tz(name: str) -> tzinfo:
    cleaned = name.strip()
    if cleaned.upper() in ("UTC", "Z", "GMT"):
        return timezone.utc
    m = _FIXED_OFFSET_RE.match(cleaned)
    if m:
        sign = 1 if m.group(1) == "+" else -1
        hrs = int(m.group(2))
        mins = int(m.group(3) or "0")
        if hrs > 23 or mins > 59:
            raise ValueError(f"Invalid UTC offset: {name!r}")
        return timezone(timedelta(hours=hrs, minutes=mins) * sign)
    try:
        return ZoneInfo(cleaned)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"Unknown timezone: {name!r}") from exc


def _format_duration_iso(total_seconds: float) -> str:
    sign = "-" if total_seconds < 0 else ""
    rem = abs(total_seconds)
    days = int(rem // 86400)
    rem -= days * 86400
    hours = int(rem // 3600)
    rem -= hours * 3600
    minutes = int(rem // 60)
    rem -= minutes * 60
    seconds = round(rem, 3)
    if abs(seconds - round(seconds)) < 1e-6:
        sec_str = str(int(round(seconds)))
    else:
        sec_str = f"{seconds:g}"

    date_part = f"{days}D" if days else ""
    time_parts = []
    if hours:
        time_parts.append(f"{hours}H")
    if minutes:
        time_parts.append(f"{minutes}M")
    if seconds or (not date_part and not time_parts):
        time_parts.append(f"{sec_str}S")
    time_part = ("T" + "".join(time_parts)) if time_parts else ""
    return f"{sign}P{date_part}{time_part}"


def _format_duration_human(total_seconds: float) -> str:
    sign = "-" if total_seconds < 0 else ""
    rem = int(round(abs(total_seconds)))
    if rem == 0:
        return "0s"
    parts: list[str] = []
    for unit, secs in (("d", 86400), ("h", 3600), ("m", 60), ("s", 1)):
        qty, rem = divmod(rem, secs)
        if qty:
            parts.append(f"{qty}{unit}")
    return sign + " ".join(parts)


def _to_seconds(text: str) -> tuple[float, dict[str, float], bool]:
    raw = text.strip()
    if not raw:
        raise ValueError("Duration string must be non-empty")
    m = _ISO_DUR_RE.match(raw)
    if m and any(m.group(k) is not None for k in ("years", "months", "weeks", "days", "hours", "minutes", "seconds")):
        sign = -1.0 if m.group("sign") == "-" else 1.0
        comp = {k: float(m.group(k) or 0.0) for k in ("years", "months", "weeks", "days", "hours", "minutes", "seconds")}
        total = sign * (
            comp["years"] * _SECONDS_PER_YEAR
            + comp["months"] * _SECONDS_PER_MONTH
            + comp["weeks"] * 7 * _SECONDS_PER_DAY
            + comp["days"] * _SECONDS_PER_DAY
            + comp["hours"] * 3600.0
            + comp["minutes"] * 60.0
            + comp["seconds"]
        )
        approx = comp["years"] > 0 or comp["months"] > 0
        return total, comp, approx

    # Human relative duration parsing
    sign = -1.0 if raw.startswith("-") else 1.0
    body = raw.lstrip("+-").strip()
    matches = list(_HUMAN_TOKEN_RE.finditer(body))
    if not matches:
        raise ValueError(f"Invalid duration string: {text!r}")
    comp = {k: 0.0 for k in ("years", "months", "weeks", "days", "hours", "minutes", "seconds")}
    for hit in matches:
        val = float(hit.group("val"))
        unit = hit.group("unit").lower()
        if unit.startswith(("y",)):
            comp["years"] += val
        elif unit.startswith(("mo",)):
            comp["months"] += val
        elif unit.startswith(("w",)):
            comp["weeks"] += val
        elif unit.startswith(("d",)):
            comp["days"] += val
        elif unit.startswith(("h",)):
            comp["hours"] += val
        elif unit.startswith(("mi",)) or unit == "m":
            comp["minutes"] += val
        else:
            comp["seconds"] += val
    total = sign * (
        comp["years"] * _SECONDS_PER_YEAR
        + comp["months"] * _SECONDS_PER_MONTH
        + comp["weeks"] * 7 * _SECONDS_PER_DAY
        + comp["days"] * _SECONDS_PER_DAY
        + comp["hours"] * 3600.0
        + comp["minutes"] * 60.0
        + comp["seconds"]
    )
    approx = comp["years"] > 0 or comp["months"] > 0
    return total, comp, approx


def parse_iso_duration(duration: str) -> dict[str, Any]:
    """Parse an ISO-8601 or human duration string."""
    total, comp, approx = _to_seconds(duration)
    return {
        "input": duration,
        "negative": total < 0,
        "approximate": approx,
        "components": comp,
        "total_seconds": round(total, 3),
        "total_minutes": round(total / 60.0, 4),
        "total_hours": round(total / 3600.0, 4),
        "total_days": round(total / 86400.0, 4),
        "normalized_iso": _format_duration_iso(total),
        "human": _format_duration_human(total),
    }


def duration_math(operation: str, durations: list[str], factor: float = 1.0) -> dict[str, Any]:
    """Perform add, subtract, compare, or scale arithmetic on durations."""
    if not isinstance(durations, list) or not durations:
        raise ValueError("durations must be a non-empty list of strings")
    secs_list = [_to_seconds(str(d))[0] for d in durations]
    if operation == "add":
        total = sum(secs_list)
        return {
            "operation": operation,
            "total_seconds": round(total, 3),
            "iso": _format_duration_iso(total),
            "human": _format_duration_human(total),
        }
    if operation == "subtract":
        if len(secs_list) < 2:
            raise ValueError("subtract requires at least 2 durations")
        total = secs_list[0] - sum(secs_list[1:])
        return {
            "operation": operation,
            "total_seconds": round(total, 3),
            "iso": _format_duration_iso(total),
            "human": _format_duration_human(total),
        }
    if operation == "scale":
        total = secs_list[0] * float(factor)
        return {
            "operation": operation,
            "factor": float(factor),
            "total_seconds": round(total, 3),
            "iso": _format_duration_iso(total),
            "human": _format_duration_human(total),
        }
    if operation == "compare":
        if len(secs_list) != 2:
            raise ValueError("compare requires exactly 2 durations")
        a, b = secs_list
        rel = "equal" if abs(a - b) < 1e-6 else ("greater" if a > b else "less")
        diff = a - b
        return {
            "operation": operation,
            "relation": rel,
            "difference_seconds": round(diff, 3),
            "difference_iso": _format_duration_iso(diff),
            "difference_human": _format_duration_human(diff),
        }
    raise ValueError(f"Unsupported operation: {operation!r}")


def _parse_iso_date(text: str) -> date:
    try:
        return date.fromisoformat(text.strip()[:10])
    except ValueError as exc:
        raise ValueError(f"Invalid ISO date: {text!r}") from exc


def add_business_days(
    start_date: str,
    days: int | None = None,
    end_date: str | None = None,
    holidays: list[str] | None = None,
    weekend_days: list[int] | None = None,
) -> dict[str, Any]:
    """Compute business-day offsets or count working days between two ISO dates."""
    start = _parse_iso_date(start_date)
    weekend = set(weekend_days if weekend_days is not None else [5, 6])  # Mon=0 .. Sun=6
    if any(d < 0 or d > 6 for d in weekend):
        raise ValueError("weekend_days entries must be in 0..6 (Mon=0, Sun=6)")
    holiday_set = {_parse_iso_date(h) for h in (holidays or [])}

    def is_workday(d: date) -> bool:
        return d.weekday() not in weekend and d not in holiday_set

    if end_date is not None:
        end = _parse_iso_date(end_date)
        step = 1 if end >= start else -1
        cur = start
        count = 0
        skipped_weekends = 0
        skipped_holidays = 0
        while cur != end:
            cur += timedelta(days=step)
            if cur.weekday() in weekend:
                skipped_weekends += 1
            elif cur in holiday_set:
                skipped_holidays += 1
            else:
                count += step
        return {
            "mode": "count",
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "business_days": count,
            "calendar_days": (end - start).days,
            "skipped_weekends": skipped_weekends,
            "skipped_holidays": skipped_holidays,
        }

    offset = int(days if days is not None else 0)
    if offset == 0:
        return {
            "mode": "offset",
            "start_date": start.isoformat(),
            "offset_days": 0,
            "result_date": start.isoformat(),
            "is_business_day": is_workday(start),
            "weekday": start.strftime("%A"),
        }
    step = 1 if offset > 0 else -1
    remaining = abs(offset)
    cur = start
    skipped_weekends = 0
    skipped_holidays = 0
    while remaining > 0:
        cur += timedelta(days=step)
        if cur.weekday() in weekend:
            skipped_weekends += 1
        elif cur in holiday_set:
            skipped_holidays += 1
        else:
            remaining -= 1
    return {
        "mode": "offset",
        "start_date": start.isoformat(),
        "offset_days": offset,
        "result_date": cur.isoformat(),
        "weekday": cur.strftime("%A"),
        "skipped_weekends": skipped_weekends,
        "skipped_holidays": skipped_holidays,
    }


def _parse_timestamp(ts: str, source_tz: str | None) -> datetime:
    raw = ts.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 timestamp: {ts!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_resolve_tz(source_tz or "UTC"))
    return dt


def convert_timezone(timestamp: str, target_tzs: list[str], source_tz: str | None = None) -> dict[str, Any]:
    """Convert an ISO-8601 timestamp into multiple target timezones."""
    if not isinstance(target_tzs, list) or not target_tzs:
        raise ValueError("target_tzs must be a non-empty list of timezone names")
    base = _parse_timestamp(timestamp, source_tz)
    conversions: list[dict[str, Any]] = []
    for tz_name in target_tzs:
        tz = _resolve_tz(str(tz_name))
        local = base.astimezone(tz)
        dst = local.dst()
        offset = local.utcoffset() or timedelta(0)
        total_min = int(offset.total_seconds() // 60)
        sign = "+" if total_min >= 0 else "-"
        hh, mm = divmod(abs(total_min), 60)
        conversions.append({
            "timezone": tz_name,
            "iso": local.isoformat(),
            "date": local.date().isoformat(),
            "time": local.strftime("%H:%M:%S"),
            "utc_offset": f"{sign}{hh:02d}:{mm:02d}",
            "is_dst": bool(dst and dst.total_seconds() != 0),
        })
    return {
        "source_iso": base.isoformat(),
        "utc_iso": base.astimezone(timezone.utc).isoformat(),
        "conversions": conversions,
    }


def find_meeting_overlap(
    date_str: str,
    timezones: list[str],
    work_start: int = 9,
    work_end: int = 18,
    duration_minutes: int = 60,
    step_minutes: int = 30,
    display_tz: str = "UTC",
) -> dict[str, Any]:
    """Find overlapping working-hour meeting slots across multiple timezones."""
    if not isinstance(timezones, list) or not timezones:
        raise ValueError("timezones must be a non-empty list")
    if not (0 <= work_start < work_end <= 24):
        raise ValueError("work_start and work_end must satisfy 0 <= work_start < work_end <= 24")
    if duration_minutes < 15 or duration_minutes > 480:
        raise ValueError("duration_minutes must be between 15 and 480")
    if step_minutes < 15 or step_minutes > 120:
        raise ValueError("step_minutes must be between 15 and 120")

    target_date = _parse_iso_date(date_str)
    zones = [(name, _resolve_tz(name)) for name in timezones]
    out_tz = _resolve_tz(display_tz)
    anchor_utc = datetime.combine(target_date, time(0, 0), tzinfo=timezone.utc)
    dur = timedelta(minutes=duration_minutes)
    slots: list[dict[str, Any]] = []

    for minute in range(0, 24 * 60, step_minutes):
        slot_start = anchor_utc + timedelta(minutes=minute)
        slot_end = slot_start + dur
        local_times: dict[str, str] = {}
        all_ok = True
        for tz_name, tz in zones:
            ls = slot_start.astimezone(tz)
            le = slot_end.astimezone(tz)
            start_hr = ls.hour + ls.minute / 60.0
            end_hr = le.hour + le.minute / 60.0
            if ls.date() != le.date() and not (le.hour == 0 and le.minute == 0 and work_end == 24):
                all_ok = False
                break
            if le.date() > ls.date():
                end_hr += 24.0
            if start_hr < work_start or end_hr > work_end:
                all_ok = False
                break
            local_times[tz_name] = f"{ls.strftime('%H:%M')}-{le.strftime('%H:%M')}"
        if all_ok:
            ds = slot_start.astimezone(out_tz)
            de = slot_end.astimezone(out_tz)
            slots.append({
                "utc_start": slot_start.isoformat(),
                "utc_end": slot_end.isoformat(),
                "display_window": f"{ds.strftime('%Y-%m-%d %H:%M')}-{de.strftime('%H:%M')} ({display_tz})",
                "local_times": local_times,
            })

    return {
        "date": target_date.isoformat(),
        "timezones": timezones,
        "work_hours": f"{work_start:02d}:00-{work_end:02d}:00",
        "duration_minutes": duration_minutes,
        "slot_count": len(slots),
        "has_overlap": len(slots) > 0,
        "slots": slots,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_iso_duration":
            res = parse_iso_duration(duration=args["duration"])
        elif tool_name == "duration_math":
            res = duration_math(
                operation=str(args["operation"]),
                durations=args["durations"],
                factor=float(args.get("factor", 1.0)),
            )
        elif tool_name == "add_business_days":
            res = add_business_days(
                start_date=args["start_date"],
                days=args.get("days"),
                end_date=args.get("end_date"),
                holidays=args.get("holidays"),
                weekend_days=args.get("weekend_days"),
            )
        elif tool_name == "convert_timezone":
            res = convert_timezone(
                timestamp=args["timestamp"],
                target_tzs=args["target_tzs"],
                source_tz=args.get("source_tz"),
            )
        elif tool_name == "find_meeting_overlap":
            res = find_meeting_overlap(
                date_str=args["date"],
                timezones=args["timezones"],
                work_start=int(args.get("work_start", 9)),
                work_end=int(args.get("work_end", 18)),
                duration_minutes=int(args.get("duration_minutes", 60)),
                step_minutes=int(args.get("step_minutes", 30)),
                display_tz=str(args.get("display_tz", "UTC")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="ISO-8601 duration & timezone planner")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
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
