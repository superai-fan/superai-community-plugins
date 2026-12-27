"""RFC 5545 RRULE Recurrence Expander Lab (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import calendar
from datetime import datetime, timedelta, timezone
import json
import sys
from typing import Any

PLUGIN_ID = "superai-ics-rrule-expand"

VALID_FREQS = ("DAILY", "WEEKLY", "MONTHLY", "YEARLY")
WEEKDAY_MAP = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
WEEKDAY_ZH = {"MO": "周一", "TU": "周二", "WE": "周三", "TH": "周四", "FR": "周五", "SA": "周六", "SU": "周日"}
FREQ_ZH = {"DAILY": "天", "WEEKLY": "周", "MONTHLY": "月", "YEARLY": "年"}


def _parse_utc(value: str) -> datetime:
    text = str(value).strip()
    if not text:
        raise ValueError("Timestamp cannot be empty.")
    if len(text) == 16 and text.endswith("Z") and "T" in text:
        dt = datetime.strptime(text, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        return dt
    if len(text) == 8 and text.isdigit():
        return datetime.strptime(text, "%Y%m%d").replace(tzinfo=timezone.utc)
    norm = text[:-1] + "+00:00" if text.endswith("Z") else text
    dt = datetime.fromisoformat(norm)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_rrule(rrule: str) -> dict[str, Any]:
    """Parse and validate an RFC 5545 RRULE string."""
    text = str(rrule).strip()
    if text.upper().startswith("RRULE:"):
        text = text[6:]
    if not text:
        raise ValueError("RRULE string cannot be empty.")

    parts: dict[str, str] = {}
    for token in text.split(";"):
        token = token.strip()
        if not token:
            continue
        if "=" not in token:
            raise ValueError(f"Malformed RRULE token: {token}")
        k, v = token.split("=", 1)
        parts[k.strip().upper()] = v.strip().upper()

    freq = parts.get("FREQ", "")
    if freq not in VALID_FREQS:
        raise ValueError(f"Unsupported or missing FREQ '{freq}'; expected one of {VALID_FREQS}.")
    interval = int(parts.get("INTERVAL", "1"))
    if interval < 1:
        raise ValueError("INTERVAL must be >= 1.")

    count = int(parts["COUNT"]) if "COUNT" in parts else None
    if count is not None and count < 1:
        raise ValueError("COUNT must be >= 1.")

    until = _format_utc(_parse_utc(parts["UNTIL"])) if "UNTIL" in parts else None
    if count is not None and until is not None:
        raise ValueError("RFC 5545 forbids specifying both COUNT and UNTIL in the same RRULE.")

    byday: list[str] = []
    if "BYDAY" in parts:
        for item in parts["BYDAY"].split(","):
            code = item.strip().upper()
            if code not in WEEKDAY_MAP:
                raise ValueError(f"Unsupported BYDAY code '{code}'.")
            if code not in byday:
                byday.append(code)

    bymonthday: list[int] = []
    if "BYMONTHDAY" in parts:
        for item in parts["BYMONTHDAY"].split(","):
            day_num = int(item.strip())
            if day_num < 1 or day_num > 31:
                raise ValueError(f"BYMONTHDAY value out of range: {day_num}")
            if day_num not in bymonthday:
                bymonthday.append(day_num)

    return {
        "freq": freq,
        "interval": interval,
        "count": count,
        "until": until,
        "byday": byday,
        "bymonthday": sorted(bymonthday),
        "raw": text,
    }


def _candidate_dates(start_dt: datetime, parsed: dict[str, Any], hard_limit: int) -> list[datetime]:
    freq = parsed["freq"]
    interval = parsed["interval"]
    byday_nums = [WEEKDAY_MAP[d] for d in parsed["byday"]]
    bymonthday = parsed["bymonthday"]
    results: list[datetime] = []
    seen: set[datetime] = set()

    def _emit(dt: datetime) -> None:
        if dt >= start_dt and dt not in seen:
            seen.add(dt)
            results.append(dt)

    if freq == "DAILY":
        cursor = start_dt
        for _ in range(hard_limit):
            if not byday_nums or cursor.weekday() in byday_nums:
                _emit(cursor)
                if len(results) >= hard_limit:
                    break
            cursor += timedelta(days=interval)
    elif freq == "WEEKLY":
        target_days = sorted(byday_nums) if byday_nums else [start_dt.weekday()]
        week_start = start_dt - timedelta(days=start_dt.weekday())
        for step in range(hard_limit * 2):
            base = week_start + timedelta(weeks=step * interval)
            for wd in target_days:
                cand = base + timedelta(days=wd)
                _emit(cand)
                if len(results) >= hard_limit:
                    return sorted(results)
    elif freq == "MONTHLY":
        days = bymonthday if bymonthday else [start_dt.day]
        y, m = start_dt.year, start_dt.month
        for _ in range(hard_limit * 2):
            max_day = calendar.monthrange(y, m)[1]
            for d in days:
                if d <= max_day:
                    cand = start_dt.replace(year=y, month=m, day=d)
                    _emit(cand)
                    if len(results) >= hard_limit:
                        return sorted(results)
            m += interval
            while m > 12:
                m -= 12
                y += 1
    else:  # YEARLY
        for step in range(hard_limit * 2):
            y = start_dt.year + step * interval
            max_day = calendar.monthrange(y, start_dt.month)[1]
            if start_dt.day <= max_day:
                _emit(start_dt.replace(year=y))
                if len(results) >= hard_limit:
                    break

    return sorted(results)


def expand_rrule(
    dtstart: str,
    rrule: str,
    window_start: str | None = None,
    window_end: str | None = None,
    exdates: list[str] | None = None,
    max_occurrences: int = 50,
) -> dict[str, Any]:
    """Expand an RFC 5545 RRULE into UTC occurrence timestamps."""
    if max_occurrences < 1 or max_occurrences > 500:
        raise ValueError("max_occurrences must be between 1 and 500.")
    start_dt = _parse_utc(dtstart)
    parsed = parse_rrule(rrule)
    win_start = _parse_utc(window_start) if window_start else None
    win_end = _parse_utc(window_end) if window_end else None
    if win_start and win_end and win_end < win_start:
        raise ValueError("window_end must be >= window_start.")
    until_dt = _parse_utc(parsed["until"]) if parsed["until"] else None
    excluded = {_parse_utc(d) for d in (exdates or [])}

    raw_limit = max(max_occurrences * 3, parsed["count"] or 0, 120)
    raw_limit = min(raw_limit, 1000)
    candidates = _candidate_dates(start_dt, parsed, raw_limit)

    accepted: list[str] = []
    skipped_exdates = 0
    total_generated = 0
    for cand in candidates:
        if until_dt and cand > until_dt:
            break
        if parsed["count"] is not None and total_generated >= parsed["count"]:
            break
        total_generated += 1
        if cand in excluded:
            skipped_exdates += 1
            continue
        if win_start and cand < win_start:
            continue
        if win_end and cand > win_end:
            break
        accepted.append(_format_utc(cand))
        if len(accepted) >= max_occurrences:
            break

    return {
        "dtstart_utc": _format_utc(start_dt),
        "rule": parsed,
        "occurrence_count": len(accepted),
        "skipped_exdates": skipped_exdates,
        "occurrences": accepted,
    }


def detect_series_conflicts(
    series_list: list[dict[str, Any]],
    window_start: str,
    window_end: str,
    max_occurrences_per_series: int = 100,
) -> dict[str, Any]:
    """Expand multiple recurring event series and detect time-interval overlaps."""
    if not isinstance(series_list, list) or len(series_list) < 2:
        raise ValueError("series_list must contain at least 2 event series.")
    intervals: list[dict[str, Any]] = []
    for idx, entry in enumerate(series_list):
        sid = str(entry.get("id", f"series-{idx + 1}")).strip()
        duration_min = int(entry.get("duration_minutes", 30))
        if duration_min <= 0:
            raise ValueError(f"Series '{sid}' duration_minutes must be positive.")
        exp = expand_rrule(
            dtstart=str(entry["dtstart"]),
            rrule=str(entry["rrule"]),
            window_start=window_start,
            window_end=window_end,
            exdates=entry.get("exdates"),
            max_occurrences=max_occurrences_per_series,
        )
        for ts in exp["occurrences"]:
            s_dt = _parse_utc(ts)
            e_dt = s_dt + timedelta(minutes=duration_min)
            intervals.append({"series_id": sid, "start": s_dt, "end": e_dt})

    intervals.sort(key=lambda item: (item["start"], item["end"], item["series_id"]))
    conflicts: list[dict[str, Any]] = []
    for i in range(len(intervals)):
        a = intervals[i]
        for j in range(i + 1, len(intervals)):
            b = intervals[j]
            if b["start"] >= a["end"]:
                break
            if a["series_id"] == b["series_id"]:
                continue
            overlap_min = int((min(a["end"], b["end"]) - b["start"]).total_seconds() // 60)
            conflicts.append(
                {
                    "series_a": a["series_id"],
                    "series_b": b["series_id"],
                    "overlap_start_utc": _format_utc(b["start"]),
                    "overlap_minutes": overlap_min,
                }
            )

    return {
        "series_count": len(series_list),
        "has_conflicts": len(conflicts) > 0,
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
    }


def describe_rrule_bilingual(rrule: str) -> dict[str, Any]:
    """Generate concise English and Chinese summaries for an RRULE."""
    p = parse_rrule(rrule)
    freq = p["freq"]
    interval = p["interval"]
    en_parts = [f"Every {interval} {freq.lower()[:-2] if freq != 'DAILY' else 'day'}(s)" if interval > 1 else freq.capitalize()]
    if freq == "DAILY" and interval == 1:
        en_parts = ["Daily"]
    zh_base = f"每{interval if interval > 1 else ''}{FREQ_ZH[freq]}"
    if p["byday"]:
        en_parts.append("on " + ", ".join(p["byday"]))
        zh_base += "的" + "、".join(WEEKDAY_ZH[d] for d in p["byday"])
    if p["bymonthday"]:
        en_parts.append("on day(s) " + ", ".join(str(d) for d in p["bymonthday"]))
        zh_base += "第" + "、".join(str(d) for d in p["bymonthday"]) + "日"
    if p["count"] is not None:
        en_parts.append(f"for {p['count']} occurrence(s)")
        zh_base += f"，共{p['count']}次"
    if p["until"] is not None:
        en_parts.append(f"until {p['until']}")
        zh_base += f"，截至{p['until']}"

    return {
        "rule": p,
        "summary_en": " ".join(en_parts),
        "summary_zh": zh_base,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_rrule",
        "description": "Parse and validate an RFC 5545 RRULE expression into structured attributes.",
        "inputSchema": {
            "type": "object",
            "properties": {"rrule": {"type": "string"}},
            "required": ["rrule"],
        },
    },
    {
        "name": "expand_rrule",
        "description": "Expand an RFC 5545 RRULE from dtstart with optional EXDATE exclusions and window clamping.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dtstart": {"type": "string"},
                "rrule": {"type": "string"},
                "window_start": {"type": "string"},
                "window_end": {"type": "string"},
                "exdates": {"type": "array", "items": {"type": "string"}},
                "max_occurrences": {"type": "integer", "default": 50},
            },
            "required": ["dtstart", "rrule"],
        },
    },
    {
        "name": "detect_series_conflicts",
        "description": "Expand multiple recurring series over a window and flag overlapping occurrences.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "series_list": {"type": "array", "items": {"type": "object"}},
                "window_start": {"type": "string"},
                "window_end": {"type": "string"},
                "max_occurrences_per_series": {"type": "integer", "default": 100},
            },
            "required": ["series_list", "window_start", "window_end"],
        },
    },
    {
        "name": "describe_rrule_bilingual",
        "description": "Generate English and Chinese human-readable summaries for an RFC 5545 RRULE.",
        "inputSchema": {
            "type": "object",
            "properties": {"rrule": {"type": "string"}},
            "required": ["rrule"],
        },
    },
]

TOOL_HANDLERS = {
    "parse_rrule": parse_rrule,
    "expand_rrule": expand_rrule,
    "detect_series_conflicts": detect_series_conflicts,
    "describe_rrule_bilingual": describe_rrule_bilingual,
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
    parser = argparse.ArgumentParser(description="RFC 5545 RRULE Recurrence Expander Lab CLI")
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
