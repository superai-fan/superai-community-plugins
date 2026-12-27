"""Five-field cron parser, bilingual explainer, next-N calculator, and timezone/ISO-8601 converter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

PLUGIN_ID = "superai-cron-time-toolkit"

_MONTH_NAMES = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}
_DOW_NAMES = {
    "SUN": 0, "MON": 1, "TUE": 2, "WED": 3, "THU": 4, "FRI": 5, "SAT": 6,
}
_DOW_EN = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
_DOW_ZH = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"]

# Fallback fixed offsets when host OS lacks IANA tzdata package
_FALLBACK_OFFSETS: dict[str, int] = {
    "UTC": 0,
    "GMT": 0,
    "Z": 0,
    "ASIA/SHANGHAI": 8,
    "ASIA/CHONGQING": 8,
    "ASIA/HONG_KONG": 8,
    "ASIA/TAIPEI": 8,
    "ASIA/SINGAPORE": 8,
    "ASIA/TOKYO": 9,
    "ASIA/SEOUL": 9,
    "ASIA/KOLKATA": 5,
    "EUROPE/LONDON": 0,
    "EUROPE/PARIS": 1,
    "EUROPE/BERLIN": 1,
    "AMERICA/NEW_YORK": -5,
    "AMERICA/CHICAGO": -6,
    "AMERICA/DENVER": -7,
    "AMERICA/LOS_ANGELES": -8,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_cron",
        "description": "Parse a 5-field cron expression into expanded fields and bilingual explanations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string", "description": "Five-field cron expression (m h dom mon dow)."},
            },
            "required": ["expression"],
        },
    },
    {
        "name": "next_runs",
        "description": "Compute the next N trigger timestamps for a 5-field cron expression.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string", "description": "Five-field cron expression."},
                "count": {"type": "integer", "default": 5, "description": "Number of runs to return (1..50)."},
                "start_time": {"type": "string", "description": "Optional ISO-8601 anchor timestamp."},
                "tz": {"type": "string", "default": "UTC", "description": "Timezone (IANA name, UTC, or +HH:MM)."},
            },
            "required": ["expression"],
        },
    },
    {
        "name": "convert_timezone",
        "description": "Convert an ISO-8601 timestamp into another timezone with UTC and epoch output.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "timestamp": {"type": "string", "description": "ISO-8601 timestamp string."},
                "to_tz": {"type": "string", "description": "Target timezone (IANA name, UTC, or +HH:MM)."},
                "from_tz": {"type": "string", "default": "UTC", "description": "Source timezone if input is naive."},
            },
            "required": ["timestamp", "to_tz"],
        },
    },
]


def _resolve_tz(name: str) -> tuple[tzinfo, str]:
    raw = name.strip()
    if not raw:
        return timezone.utc, "UTC"
    upper = raw.upper()
    if upper in ("UTC", "GMT", "Z"):
        return timezone.utc, "UTC"
    m = re.fullmatch(r"([+-])(\d{2}):?(\d{2})", raw)
    if m:
        sign = 1 if m.group(1) == "+" else -1
        hours, mins = int(m.group(2)), int(m.group(3))
        if hours > 23 or mins > 59:
            raise ValueError(f"Invalid UTC offset: {raw!r}")
        return timezone(timedelta(hours=sign * hours, minutes=sign * mins)), f"{m.group(1)}{hours:02d}:{mins:02d}"
    try:
        return ZoneInfo(raw), raw
    except (ZoneInfoNotFoundError, KeyError, ValueError):
        if upper in _FALLBACK_OFFSETS:
            hrs = _FALLBACK_OFFSETS[upper]
            if upper == "ASIA/KOLKATA":
                return timezone(timedelta(hours=5, minutes=30)), f"{raw} (fixed +05:30)"
            return timezone(timedelta(hours=hrs)), f"{raw} (fixed {hrs:+03d}:00)"
        raise ValueError(f"Unknown timezone: {name!r}")


def _parse_iso(ts: str, default_tz: tzinfo) -> datetime:
    cleaned = ts.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 timestamp: {ts!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=default_tz)
    return dt


def _parse_value(token: str, min_v: int, max_v: int, aliases: dict[str, int] | None, allow_seven: bool) -> int:
    up = token.upper()
    if aliases and up in aliases:
        return aliases[up]
    if not re.fullmatch(r"\d+", token):
        raise ValueError(f"Invalid cron value: {token!r}")
    val = int(token)
    if allow_seven and val == 7:
        return 7
    if not (min_v <= val <= max_v):
        raise ValueError(f"Cron value {val} out of range [{min_v}, {max_v}].")
    return val


def _parse_field(
    raw: str,
    min_v: int,
    max_v: int,
    aliases: dict[str, int] | None = None,
    is_dow: bool = False,
) -> list[int]:
    values: set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if not part:
            raise ValueError(f"Empty segment in cron field: {raw!r}")
        step = 1
        base = part
        if "/" in part:
            base, step_str = part.split("/", 1)
            if not re.fullmatch(r"\d+", step_str) or int(step_str) < 1:
                raise ValueError(f"Invalid step in cron field: {part!r}")
            step = int(step_str)
        if base == "*":
            start, end = min_v, max_v
        elif "-" in base:
            s_tok, e_tok = base.split("-", 1)
            start = _parse_value(s_tok, min_v, max_v, aliases, is_dow)
            end = _parse_value(e_tok, min_v, max_v, aliases, is_dow)
            if start > end:
                raise ValueError(f"Range start > end in cron field: {part!r}")
        else:
            start = _parse_value(base, min_v, max_v, aliases, is_dow)
            end = max_v if "/" in part else start
        for v in range(start, end + 1, step):
            values.add(0 if (is_dow and v == 7) else v)
    return sorted(values)


def _explain_field_en(raw: str, unit: str, is_dow: bool = False) -> str:
    if raw == "*":
        return f"every {unit}"
    if raw.startswith("*/"):
        return f"every {raw[2:]} {unit}s"
    if is_dow:
        vals = _parse_field(raw, 0, 6, _DOW_NAMES, is_dow=True)
        return "on " + ", ".join(_DOW_EN[v] for v in vals)
    return f"at {unit} {raw}"


def _explain_field_zh(raw: str, unit: str, is_dow: bool = False) -> str:
    if raw == "*":
        return f"每{unit}"
    if raw.startswith("*/"):
        return f"每隔 {raw[2:]} {unit}"
    if is_dow:
        vals = _parse_field(raw, 0, 6, _DOW_NAMES, is_dow=True)
        return "在 " + "、".join(_DOW_ZH[v] for v in vals)
    return f"{unit}为 {raw}"


def parse_cron(expression: str) -> dict[str, Any]:
    """Parse a 5-field cron expression and produce bilingual descriptions."""
    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("'expression' must be a non-empty string.")
    tokens = expression.strip().split()
    if len(tokens) != 5:
        raise ValueError(f"Expected 5 cron fields (min hour dom mon dow), got {len(tokens)}.")
    m_raw, h_raw, dom_raw, mon_raw, dow_raw = tokens
    minutes = _parse_field(m_raw, 0, 59)
    hours = _parse_field(h_raw, 0, 23)
    doms = _parse_field(dom_raw, 1, 31)
    months = _parse_field(mon_raw, 1, 12, _MONTH_NAMES)
    dows = _parse_field(dow_raw, 0, 6, _DOW_NAMES, is_dow=True)

    summary_en = (
        f"Runs {_explain_field_en(m_raw, 'minute')}, "
        f"{_explain_field_en(h_raw, 'hour')}, "
        f"{_explain_field_en(dom_raw, 'day')}, "
        f"{_explain_field_en(mon_raw, 'month')}, "
        f"{_explain_field_en(dow_raw, 'weekday', is_dow=True)}."
    )
    summary_zh = (
        f"执行规则：{_explain_field_zh(mon_raw, '月')}，"
        f"{_explain_field_zh(dom_raw, '日')}，"
        f"{_explain_field_zh(dow_raw, '星期', is_dow=True)}，"
        f"{_explain_field_zh(h_raw, '小时')}，"
        f"{_explain_field_zh(m_raw, '分钟')}。"
    )
    return {
        "expression": " ".join(tokens),
        "fields": {
            "minute": minutes,
            "hour": hours,
            "day_of_month": doms,
            "month": months,
            "day_of_week": dows,
        },
        "wildcards": {
            "dom_any": dom_raw == "*",
            "dow_any": dow_raw == "*",
        },
        "summary_en": summary_en,
        "summary_zh": summary_zh,
    }


def _cron_dow(dt: datetime) -> int:
    # Python weekday(): Mon=0..Sun=6; Cron: Sun=0..Sat=6
    return (dt.weekday() + 1) % 7


def next_runs(
    expression: str,
    count: int = 5,
    start_time: str | None = None,
    tz: str = "UTC",
) -> dict[str, Any]:
    """Compute the next N matching execution timestamps."""
    if not (1 <= count <= 50):
        raise ValueError("'count' must be between 1 and 50.")
    parsed = parse_cron(expression)
    tz_obj, tz_label = _resolve_tz(tz)
    anchor = _parse_iso(start_time, tz_obj).astimezone(tz_obj) if start_time else datetime.now(tz_obj)

    fields = parsed["fields"]
    m_set = set(fields["minute"])
    h_set = set(fields["hour"])
    dom_set = set(fields["day_of_month"])
    mon_set = set(fields["month"])
    dow_set = set(fields["day_of_week"])
    dom_any = parsed["wildcards"]["dom_any"]
    dow_any = parsed["wildcards"]["dow_any"]

    cursor = anchor.replace(second=0, microsecond=0) + timedelta(minutes=1)
    limit = cursor + timedelta(days=366 * 4)
    runs: list[str] = []

    while len(runs) < count and cursor <= limit:
        if cursor.month not in mon_set:
            # Advance to first day of next month
            if cursor.month == 12:
                cursor = cursor.replace(year=cursor.year + 1, month=1, day=1, hour=0, minute=0)
            else:
                cursor = cursor.replace(month=cursor.month + 1, day=1, hour=0, minute=0)
            continue
        dom_match = cursor.day in dom_set
        dow_match = _cron_dow(cursor) in dow_set
        day_ok = (dom_match and dow_match) if (dom_any or dow_any) else (dom_match or dow_match)
        if not day_ok:
            cursor = (cursor + timedelta(days=1)).replace(hour=0, minute=0)
            continue
        if cursor.hour not in h_set:
            cursor = (cursor + timedelta(hours=1)).replace(minute=0)
            continue
        if cursor.minute not in m_set:
            cursor += timedelta(minutes=1)
            continue
        runs.append(cursor.isoformat())
        cursor += timedelta(minutes=1)

    return {
        "expression": parsed["expression"],
        "timezone": tz_label,
        "start_time": anchor.isoformat(),
        "runs": runs,
        "count": len(runs),
        "summary_en": parsed["summary_en"],
        "summary_zh": parsed["summary_zh"],
    }


def convert_timezone(timestamp: str, to_tz: str, from_tz: str = "UTC") -> dict[str, Any]:
    """Convert an ISO-8601 timestamp to a target timezone."""
    src_tz, _ = _resolve_tz(from_tz)
    dst_tz, dst_label = _resolve_tz(to_tz)
    dt = _parse_iso(timestamp, src_tz)
    converted = dt.astimezone(dst_tz)
    utc_dt = dt.astimezone(timezone.utc)
    return {
        "input": timestamp,
        "source_iso": dt.isoformat(),
        "target_timezone": dst_label,
        "target_iso": converted.isoformat(),
        "utc_iso": utc_dt.isoformat(),
        "unix_epoch": int(utc_dt.timestamp()),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Dispatch MCP tool invocation."""
    try:
        if tool_name == "parse_cron":
            return {"ok": True, "result": parse_cron(str(arguments.get("expression", "")))}
        if tool_name == "next_runs":
            return {
                "ok": True,
                "result": next_runs(
                    expression=str(arguments.get("expression", "")),
                    count=int(arguments.get("count", 5)),
                    start_time=arguments.get("start_time"),
                    tz=str(arguments.get("tz", "UTC")),
                ),
            }
        if tool_name == "convert_timezone":
            return {
                "ok": True,
                "result": convert_timezone(
                    timestamp=str(arguments.get("timestamp", "")),
                    to_tz=str(arguments.get("to_tz", "")),
                    from_tz=str(arguments.get("from_tz", "UTC")),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Cron Time Toolkit CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        payload = json.loads(args.args)
        if not isinstance(payload, dict):
            raise ValueError("--args must be a JSON object.")
    except (json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1
    response = handle_tool(args.tool, payload)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
