"""Pure-stdlib RFC 5545 RRULE recurrence parser, validator, and DST-aware expander."""

from __future__ import annotations

import argparse
import calendar
import json
import re
import sys
from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

PLUGIN_ID = "superai-ics-recurrence-exp"

_VALID_FREQS = ("DAILY", "WEEKLY", "MONTHLY", "YEARLY")
_WEEKDAY_IDX = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
_WEEKDAY_EN = {"MO": "Mon", "TU": "Tue", "WE": "Wed", "TH": "Thu", "FR": "Fri", "SA": "Sat", "SU": "Sun"}
_WEEKDAY_ZH = {"MO": "周一", "TU": "周二", "WE": "周三", "TH": "周四", "FR": "周五", "SA": "周六", "SU": "周日"}
_BYDAY_RE = re.compile(r"^([+-]?\d{1,2})?(MO|TU|WE|TH|FR|SA|SU)$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_rrule",
        "description": "Parse an RFC 5545 RRULE string into structured JSON parameters.",
        "inputSchema": {
            "type": "object",
            "properties": {"rrule_str": {"type": "string"}},
            "required": ["rrule_str"],
        },
    },
    {
        "name": "validate_rrule",
        "description": "Validate an RFC 5545 RRULE for legal bounds, COUNT/UNTIL conflict, and infinite risk.",
        "inputSchema": {
            "type": "object",
            "properties": {"rrule_str": {"type": "string"}},
            "required": ["rrule_str"],
        },
    },
    {
        "name": "expand_rrule",
        "description": "Expand DAILY/WEEKLY/MONTHLY/YEARLY RRULE with EXDATE exclusions and zoneinfo DST.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dtstart": {"type": "string"},
                "rrule_str": {"type": "string"},
                "timezone_name": {"type": "string"},
                "exdates": {"type": "array", "items": {"type": "string"}},
                "range_end": {"type": "string"},
                "max_instances": {"type": "integer"},
            },
            "required": ["dtstart", "rrule_str"],
        },
    },
    {
        "name": "describe_rrule_human",
        "description": "Generate bilingual EN/ZH human-readable description of an RRULE.",
        "inputSchema": {
            "type": "object",
            "properties": {"rrule_str": {"type": "string"}},
            "required": ["rrule_str"],
        },
    },
    {
        "name": "check_exdate_coverage",
        "description": "Check which EXDATE values suppress occurrences vs unmatched orphan dates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dtstart": {"type": "string"},
                "rrule_str": {"type": "string"},
                "exdates": {"type": "array", "items": {"type": "string"}},
                "timezone_name": {"type": "string"},
                "max_instances": {"type": "integer"},
            },
            "required": ["dtstart", "rrule_str", "exdates"],
        },
    },
]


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


def _parse_iso_dt(raw: str, tz: timezone | ZoneInfo) -> datetime:
    text = str(raw or "").strip()
    if not text:
        raise ValueError("Empty datetime string")
    if len(text) == 8 and text.isdigit():
        return datetime.strptime(text, "%Y%m%d").replace(tzinfo=tz)
    if text.endswith("Z") and "T" in text and "-" not in text:
        return datetime.strptime(text, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).astimezone(tz)
    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        return dt.replace(tzinfo=tz)
    return dt.astimezone(tz)


def parse_rrule(rrule_str: str) -> dict[str, Any]:
    """Parse an RFC 5545 RRULE string into structured fields."""
    if not isinstance(rrule_str, str) or not rrule_str.strip():
        raise ValueError("rrule_str must be a non-empty string")
    raw = rrule_str.strip()
    if raw.upper().startswith("RRULE:"):
        raw = raw[6:].strip()

    fields: dict[str, Any] = {}
    for seg in raw.split(";"):
        part = seg.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"Malformed RRULE segment: {part!r}")
        k, v = part.split("=", 1)
        key = k.strip().upper()
        val = v.strip().upper()
        if key in ("INTERVAL", "COUNT"):
            if not val.lstrip("+-").isdigit():
                raise ValueError(f"RRULE {key} must be an integer, got {val!r}")
            fields[key] = int(val)
        elif key == "BYDAY":
            tokens: list[dict[str, Any]] = []
            for tok in [t.strip() for t in val.split(",") if t.strip()]:
                m = _BYDAY_RE.match(tok)
                if not m:
                    raise ValueError(f"Invalid BYDAY token: {tok!r}")
                tokens.append({"raw": tok, "ordinal": int(m.group(1)) if m.group(1) else None, "day": m.group(2)})
            fields[key] = tokens
        elif key in ("BYMONTHDAY", "BYMONTH"):
            fields[key] = [int(x.strip()) for x in val.split(",") if x.strip()]
        else:
            fields[key] = val
    return {"raw": rrule_str.strip(), "fields": fields}


def validate_rrule(rrule_str: str) -> dict[str, Any]:
    """Validate RFC 5545 RRULE syntax, constraints, and infinite-expansion risk."""
    issues: list[dict[str, str]] = []
    try:
        fields = parse_rrule(rrule_str)["fields"]
    except ValueError as exc:
        return {"valid": False, "infinite": False, "issues": [{"severity": "high", "code": "SYNTAX_ERROR", "message": str(exc)}]}

    freq = fields.get("FREQ")
    if freq not in _VALID_FREQS:
        issues.append({"severity": "high", "code": "INVALID_FREQ", "message": f"FREQ must be one of {_VALID_FREQS}, got {freq!r}"})
    if "INTERVAL" in fields and fields["INTERVAL"] < 1:
        issues.append({"severity": "high", "code": "INVALID_INTERVAL", "message": "INTERVAL must be >= 1"})
    if "COUNT" in fields and fields["COUNT"] < 1:
        issues.append({"severity": "high", "code": "INVALID_COUNT", "message": "COUNT must be >= 1"})
    if "COUNT" in fields and "UNTIL" in fields:
        issues.append({"severity": "high", "code": "COUNT_AND_UNTIL_BOTH", "message": "RFC 5545 forbids specifying both COUNT and UNTIL"})
    if "BYMONTHDAY" in fields:
        for d in fields["BYMONTHDAY"]:
            if d == 0 or d < -31 or d > 31:
                issues.append({"severity": "high", "code": "INVALID_BYMONTHDAY", "message": f"BYMONTHDAY out of range: {d}"})
    if "BYMONTH" in fields:
        for m in fields["BYMONTH"]:
            if m < 1 or m > 12:
                issues.append({"severity": "high", "code": "INVALID_BYMONTH", "message": f"BYMONTH out of range: {m}"})

    is_infinite = ("COUNT" not in fields) and ("UNTIL" not in fields)
    if is_infinite:
        issues.append({"severity": "low", "code": "UNBOUNDED_RULE", "message": "Rule has neither COUNT nor UNTIL; bounded expansion required"})

    valid = not any(i["severity"] == "high" for i in issues)
    return {"valid": valid, "infinite": is_infinite, "issues": issues}


def _nth_weekday_in_month(year: int, month: int, day_code: str, ordinal: int | None) -> list[int]:
    target_wd = _WEEKDAY_IDX[day_code]
    last_day = calendar.monthrange(year, month)[1]
    matches = [d for d in range(1, last_day + 1) if date(year, month, d).weekday() == target_wd]
    if ordinal is None:
        return matches
    if ordinal > 0 and ordinal <= len(matches):
        return [matches[ordinal - 1]]
    if ordinal < 0 and abs(ordinal) <= len(matches):
        return [matches[ordinal]]
    return []


def _month_candidate_days(year: int, month: int, fields: dict[str, Any], anchor_day: int) -> list[int]:
    last_day = calendar.monthrange(year, month)[1]
    if "BYMONTHDAY" in fields:
        days: set[int] = set()
        for raw_d in fields["BYMONTHDAY"]:
            d = raw_d if raw_d > 0 else last_day + 1 + raw_d
            if 1 <= d <= last_day:
                days.add(d)
        return sorted(days)
    if "BYDAY" in fields:
        days = set()
        for tok in fields["BYDAY"]:
            days.update(_nth_weekday_in_month(year, month, tok["day"], tok["ordinal"]))
        return sorted(days)
    return [min(anchor_day, last_day)]


def _expand_raw_occurrences(
    dtstart: str,
    rrule_str: str,
    timezone_name: str,
    range_end: str | None,
    max_instances: int,
) -> tuple[list[datetime], dict[str, Any], timezone | ZoneInfo]:
    val = validate_rrule(rrule_str)
    if not val["valid"]:
        raise ValueError(val["issues"][0]["message"])
    if int(max_instances) < 1:
        raise ValueError("max_instances must be >= 1")

    tz = _get_zone(timezone_name)
    start_dt = _parse_iso_dt(dtstart, tz)
    wall_time = time(start_dt.hour, start_dt.minute, start_dt.second)
    fields = parse_rrule(rrule_str)["fields"]
    freq = fields["FREQ"]
    interval = int(fields.get("INTERVAL", 1))
    count_cap = int(fields["COUNT"]) if "COUNT" in fields else None
    until_dt = _parse_iso_dt(fields["UNTIL"], tz) if "UNTIL" in fields else None
    end_dt = _parse_iso_dt(range_end, tz) if range_end else None

    cutoff = until_dt
    if end_dt is not None:
        cutoff = end_dt if cutoff is None else min(cutoff, end_dt)
    limit = min(int(max_instances), count_cap) if count_cap is not None else int(max_instances)

    results: list[datetime] = []

    def _emit(d_obj: date) -> bool:
        cand = datetime.combine(d_obj, wall_time, tzinfo=tz)
        if cand < start_dt:
            return True
        if cutoff is not None and cand > cutoff:
            return False
        results.append(cand)
        return len(results) < limit

    if freq == "DAILY":
        step = 0
        while len(results) < limit and step < 2000:
            if not _emit(start_dt.date() + timedelta(days=step * interval)):
                break
            step += 1
    elif freq == "WEEKLY":
        bydays = [t["day"] for t in fields.get("BYDAY", [])]
        week_anchor = start_dt.date() - timedelta(days=start_dt.weekday())
        step = 0
        while len(results) < limit and step < 520:
            base = week_anchor + timedelta(weeks=step * interval)
            if bydays:
                for code in sorted(set(bydays), key=lambda c: _WEEKDAY_IDX[c]):
                    if not _emit(base + timedelta(days=_WEEKDAY_IDX[code])):
                        return results, fields, tz
            else:
                if not _emit(start_dt.date() + timedelta(weeks=step * interval)):
                    break
            step += 1
    elif freq == "MONTHLY":
        step = 0
        while len(results) < limit and step < 240:
            idx = (start_dt.month - 1) + step * interval
            y = start_dt.year + idx // 12
            m = idx % 12 + 1
            for d in _month_candidate_days(y, m, fields, start_dt.day):
                if not _emit(date(y, m, d)):
                    return results, fields, tz
            step += 1
    else:  # YEARLY
        months = sorted(set(fields.get("BYMONTH", [start_dt.month])))
        step = 0
        while len(results) < limit and step < 100:
            y = start_dt.year + step * interval
            for m in months:
                for d in _month_candidate_days(y, m, fields, start_dt.day):
                    if not _emit(date(y, m, d)):
                        return results, fields, tz
            step += 1
    return results, fields, tz


def expand_rrule(
    dtstart: str,
    rrule_str: str,
    timezone_name: str = "UTC",
    exdates: list[str] | None = None,
    range_end: str | None = None,
    max_instances: int = 50,
) -> dict[str, Any]:
    """Expand an RFC 5545 RRULE with EXDATE exclusions and DST-safe local wall-clock time."""
    raw_occs, _, tz = _expand_raw_occurrences(dtstart, rrule_str, timezone_name, range_end, max_instances)
    ex_keys = {_parse_iso_dt(e, tz).isoformat() for e in (exdates or []) if str(e).strip()}

    kept: list[str] = []
    excluded: list[str] = []
    for dt in raw_occs:
        iso = dt.isoformat()
        if iso in ex_keys:
            excluded.append(iso)
        else:
            kept.append(iso)

    return {
        "timezone": timezone_name,
        "count": len(kept),
        "excluded_count": len(excluded),
        "occurrences": kept,
        "excluded": excluded,
    }


def describe_rrule_human(rrule_str: str) -> dict[str, Any]:
    """Generate concise bilingual EN/ZH human-readable summary of an RRULE."""
    val = validate_rrule(rrule_str)
    if not val["valid"]:
        raise ValueError(val["issues"][0]["message"])
    f = parse_rrule(rrule_str)["fields"]
    freq = f["FREQ"]
    interval = int(f.get("INTERVAL", 1))
    unit_en = {"DAILY": "day", "WEEKLY": "week", "MONTHLY": "month", "YEARLY": "year"}[freq]
    unit_zh = {"DAILY": "天", "WEEKLY": "周", "MONTHLY": "月", "YEARLY": "年"}[freq]
    en = f"Every {unit_en}" if interval == 1 else f"Every {interval} {unit_en}s"
    zh = f"每{unit_zh}" if interval == 1 else f"每 {interval} {unit_zh}"
    if "BYDAY" in f:
        en_days = ", ".join((f"{t['ordinal']} " if t["ordinal"] else "") + _WEEKDAY_EN[t["day"]] for t in f["BYDAY"])
        zh_days = "、".join((f"第{t['ordinal']}个" if t["ordinal"] else "") + _WEEKDAY_ZH[t["day"]] for t in f["BYDAY"])
        en += f" on {en_days}"
        zh += f"（{zh_days}）"
    if "COUNT" in f:
        en += f", {f['COUNT']} times"
        zh += f"，共 {f['COUNT']} 次"
    elif "UNTIL" in f:
        en += f", until {f['UNTIL']}"
        zh += f"，截止 {f['UNTIL']}"
    return {"en": en, "zh": zh, "fields": f}


def check_exdate_coverage(
    dtstart: str,
    rrule_str: str,
    exdates: list[str],
    timezone_name: str = "UTC",
    max_instances: int = 50,
) -> dict[str, Any]:
    """Audit which EXDATE entries suppressed an occurrence vs unmatched orphan dates."""
    raw_occs, _, tz = _expand_raw_occurrences(dtstart, rrule_str, timezone_name, None, max_instances)
    occ_set = {dt.isoformat() for dt in raw_occs}
    matched: list[str] = []
    orphan: list[str] = []
    for raw in exdates or []:
        iso = _parse_iso_dt(raw, tz).isoformat()
        if iso in occ_set:
            matched.append(iso)
        else:
            orphan.append(iso)
    return {
        "matched_exdates": matched,
        "orphan_exdates": orphan,
        "all_exdates_matched": not orphan,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_rrule":
            res = parse_rrule(args["rrule_str"])
        elif tool_name == "validate_rrule":
            res = validate_rrule(args["rrule_str"])
        elif tool_name == "expand_rrule":
            res = expand_rrule(
                args["dtstart"],
                args["rrule_str"],
                str(args.get("timezone_name", "UTC")),
                args.get("exdates"),
                args.get("range_end"),
                int(args.get("max_instances", 50)),
            )
        elif tool_name == "describe_rrule_human":
            res = describe_rrule_human(args["rrule_str"])
        elif tool_name == "check_exdate_coverage":
            res = check_exdate_coverage(
                args["dtstart"],
                args["rrule_str"],
                args["exdates"],
                str(args.get("timezone_name", "UTC")),
                int(args.get("max_instances", 50)),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="RFC 5545 RRULE expander")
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
