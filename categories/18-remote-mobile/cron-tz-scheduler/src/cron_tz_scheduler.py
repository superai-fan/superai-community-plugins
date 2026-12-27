"""Global Timezone Cron & Window Planner - stdlib only.

Evaluates 5-field cron expressions across IANA timezones via zoneinfo,
detects DST spring-forward skips and fall-back ambiguous double-run hazards,
and ranks optimal global low-traffic maintenance windows.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

PLUGIN_ID = "superai-cron-tz-scheduler"

_MONTH_NAMES = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}
_DOW_NAMES = {
    "SUN": 0, "MON": 1, "TUE": 2, "WED": 3, "THU": 4, "FRI": 5, "SAT": 6,
}

_FIELD_SPECS: tuple[tuple[str, int, int, dict[str, int] | None], ...] = (
    ("minute", 0, 59, None),
    ("hour", 0, 23, None),
    ("dom", 1, 31, None),
    ("month", 1, 12, _MONTH_NAMES),
    ("dow", 0, 6, _DOW_NAMES),
)

_MACROS: dict[str, str] = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "explain_cron_expression",
        "description": "Parse and validate a 5-field cron expression (or standard macro) returning expanded field sets and summary text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string", "description": "5-field cron expression or macro such as @daily."},
            },
            "required": ["expression"],
        },
    },
    {
        "name": "next_cron_runs",
        "description": "Compute upcoming cron fire times in an IANA timezone and project them into optional display timezones.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string", "description": "5-field cron expression."},
                "timezone": {"type": "string", "description": "IANA timezone name (default UTC)."},
                "start_iso": {"type": "string", "description": "Optional ISO-8601 start timestamp."},
                "count": {"type": "integer", "description": "Number of runs to compute (1..50, default 5)."},
                "display_timezones": {"type": "array", "items": {"type": "string"}, "description": "Optional additional IANA timezones for projection."},
            },
            "required": ["expression"],
        },
    },
    {
        "name": "detect_dst_hazards",
        "description": "Scan a date window for DST spring-forward skipped (nonexistent) or fall-back ambiguous (double-run) cron times.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string", "description": "5-field cron expression."},
                "timezone": {"type": "string", "description": "IANA timezone name."},
                "year": {"type": "integer", "description": "Calendar year to scan (default 2026)."},
                "start_date": {"type": "string", "description": "Optional YYYY-MM-DD start date override."},
                "days": {"type": "integer", "description": "Optional number of days to scan (default 365)."},
            },
            "required": ["expression", "timezone"],
        },
    },
    {
        "name": "find_maintenance_windows",
        "description": "Rank candidate maintenance windows across multiple regional timezones to minimize business-hour overlap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "regions": {"type": "array", "description": "List of {name, timezone, work_start_hour, work_end_hour, weight} objects."},
                "duration_hours": {"type": "integer", "description": "Maintenance window duration in hours (1..6, default 2)."},
                "reference_date": {"type": "string", "description": "ISO date YYYY-MM-DD for DST offset calculation (default 2026-06-15)."},
                "top_k": {"type": "integer", "description": "Number of top windows to return (default 5)."},
            },
            "required": ["regions"],
        },
    },
]


def _load_tz(tz_name: str) -> ZoneInfo:
    name = str(tz_name or "UTC").strip()
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"Unknown or invalid IANA timezone '{name}'") from exc


def _parse_iso_dt(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc).replace(second=0, microsecond=0)
    raw = str(value).strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.replace(second=0, microsecond=0)


def _parse_token_value(tok: str, low: int, high: int, names: dict[str, int] | None, is_dow: bool) -> int:
    upper = tok.strip().upper()
    if names and upper in names:
        return names[upper]
    if not upper.isdigit():
        raise ValueError(f"Invalid cron value '{tok}'")
    val = int(upper)
    if is_dow and val == 7:
        val = 0
    if val < low or val > high:
        raise ValueError(f"Cron value {val} out of bounds [{low}, {high}]")
    return val


def _parse_cron_field(field: str, name: str, low: int, high: int, names: dict[str, int] | None) -> tuple[set[int], bool]:
    text = field.strip()
    if not text:
        raise ValueError(f"Empty cron field '{name}'")
    is_dow = name == "dow"
    is_wildcard = text == "*"
    result: set[int] = set()

    for part in text.split(","):
        step = 1
        if "/" in part:
            range_part, step_str = part.split("/", 1)
            if not step_str.isdigit() or int(step_str) <= 0:
                raise ValueError(f"Invalid step '{step_str}' in field '{name}'")
            step = int(step_str)
        else:
            range_part = part

        if range_part == "*":
            start, end = low, high
        elif "-" in range_part:
            lo_s, hi_s = range_part.split("-", 1)
            start = _parse_token_value(lo_s, low, high, names, is_dow)
            end = _parse_token_value(hi_s, low, high, names, is_dow)
            if start > end:
                raise ValueError(f"Range start {start} > end {end} in field '{name}'")
        else:
            single = _parse_token_value(range_part, low, high, names, is_dow)
            start, end = single, (high if "/" in part else single)

        for v in range(start, end + 1, step):
            result.add(v)

    if not result:
        raise ValueError(f"Cron field '{name}' expanded to empty set")
    return result, is_wildcard


def _parse_cron(expression: str) -> dict[str, Any]:
    raw = str(expression or "").strip()
    if not raw:
        raise ValueError("Cron expression must not be empty")
    expanded = _MACROS.get(raw.lower(), raw)
    parts = expanded.split()
    if len(parts) != 5:
        raise ValueError(f"Expected 5 cron fields (got {len(parts)}): '{raw}'")

    fields: dict[str, set[int]] = {}
    wildcards: dict[str, bool] = {}
    for (fname, low, high, names), token in zip(_FIELD_SPECS, parts):
        vals, is_wc = _parse_cron_field(token, fname, low, high, names)
        fields[fname] = vals
        wildcards[fname] = is_wc
    return {"raw": raw, "normalized": expanded, "fields": fields, "wildcards": wildcards}


def _cron_matches_date(parsed: dict[str, Any], dt_naive: datetime) -> bool:
    fields = parsed["fields"]
    wc = parsed["wildcards"]
    if dt_naive.month not in fields["month"]:
        return False
    # Python weekday(): Mon=0..Sun=6; cron: Sun=0..Sat=6
    cron_dow = (dt_naive.weekday() + 1) % 7
    dom_ok = dt_naive.day in fields["dom"]
    dow_ok = cron_dow in fields["dow"]
    if not wc["dom"] and not wc["dow"]:
        return dom_ok or dow_ok
    return dom_ok and dow_ok


def explain_cron_expression(expression: str) -> dict[str, Any]:
    """Parse a 5-field cron expression and return human-readable field expansion."""
    parsed = _parse_cron(expression)
    f = parsed["fields"]
    summary = (
        f"minute={sorted(f['minute'])[:6]}{'...' if len(f['minute']) > 6 else ''}, "
        f"hour={sorted(f['hour'])[:6]}{'...' if len(f['hour']) > 6 else ''}, "
        f"dom={len(f['dom'])} value(s), month={sorted(f['month'])}, dow={sorted(f['dow'])}"
    )
    return {
        "valid": True,
        "expression": parsed["raw"],
        "normalized": parsed["normalized"],
        "fields": {k: sorted(v) for k, v in f.items()},
        "dom_dow_mode": "OR" if (not parsed["wildcards"]["dom"] and not parsed["wildcards"]["dow"]) else "AND",
        "summary": summary,
    }


def _classify_local_dt(naive_dt: datetime, tz: ZoneInfo) -> tuple[str, list[datetime]]:
    dt0 = naive_dt.replace(tzinfo=tz, fold=0)
    dt1 = naive_dt.replace(tzinfo=tz, fold=1)
    u0 = dt0.astimezone(timezone.utc)
    u1 = dt1.astimezone(timezone.utc)
    rt0 = u0.astimezone(tz).replace(tzinfo=None)
    rt1 = u1.astimezone(tz).replace(tzinfo=None)

    if rt0 != naive_dt and rt1 != naive_dt:
        return "skipped", []
    if u0 != u1 and rt0 == naive_dt and rt1 == naive_dt:
        return "ambiguous", sorted([u0, u1])
    return "normal", [u0]


def next_cron_runs(
    expression: str,
    timezone_name: str = "UTC",
    start_iso: str | None = None,
    count: int = 5,
    display_timezones: list[str] | None = None,
) -> dict[str, Any]:
    """Compute upcoming cron fire times in an IANA timezone with multi-TZ projections."""
    parsed = _parse_cron(expression)
    tz = _load_tz(timezone_name)
    limit = max(1, min(50, int(count)))
    display_tzs = [(name, _load_tz(name)) for name in (display_timezones or ["UTC"])]

    start_utc = _parse_iso_dt(start_iso).astimezone(timezone.utc)
    local_cursor = (start_utc + timedelta(minutes=1)).astimezone(tz)
    start_date = local_cursor.date()

    hours = sorted(parsed["fields"]["hour"])
    minutes = sorted(parsed["fields"]["minute"])
    runs: list[dict[str, Any]] = []
    skipped_during_search: list[str] = []

    for day_offset in range(0, 366 * 4):
        if len(runs) >= limit:
            break
        cur_date = start_date + timedelta(days=day_offset)
        probe = datetime(cur_date.year, cur_date.month, cur_date.day)
        if not _cron_matches_date(parsed, probe):
            continue
        for hr in hours:
            for mn in minutes:
                cand = datetime(cur_date.year, cur_date.month, cur_date.day, hr, mn)
                status, utc_instants = _classify_local_dt(cand, tz)
                if status == "skipped":
                    if day_offset <= 366:
                        skipped_during_search.append(cand.strftime("%Y-%m-%d %H:%M"))
                    continue
                for u_dt in utc_instants:
                    if u_dt <= start_utc:
                        continue
                    local_dt = u_dt.astimezone(tz)
                    projections = {
                        dname: u_dt.astimezone(dtz).isoformat()
                        for dname, dtz in display_tzs
                    }
                    runs.append(
                        {
                            "local_iso": local_dt.isoformat(),
                            "utc_iso": u_dt.isoformat(),
                            "dst_status": status,
                            "projections": projections,
                        }
                    )
                    if len(runs) >= limit:
                        break
                if len(runs) >= limit:
                    break
            if len(runs) >= limit:
                break

    return {
        "expression": parsed["normalized"],
        "timezone": str(tz),
        "start_utc": start_utc.isoformat(),
        "run_count": len(runs),
        "skipped_dst_occurrences": skipped_during_search[:10],
        "runs": runs,
    }


def detect_dst_hazards(
    expression: str,
    timezone_name: str,
    year: int = 2026,
    start_date: str | None = None,
    days: int = 365,
) -> dict[str, Any]:
    """Detect DST skipped (spring-forward) and ambiguous (fall-back) cron runs."""
    parsed = _parse_cron(expression)
    tz = _load_tz(timezone_name)
    scan_days = max(1, min(730, int(days)))
    if start_date:
        origin = datetime.fromisoformat(str(start_date).strip()).date()
    else:
        origin = datetime(int(year), 1, 1).date()

    hours = sorted(parsed["fields"]["hour"])
    minutes = sorted(parsed["fields"]["minute"])
    skipped: list[dict[str, str]] = []
    ambiguous: list[dict[str, Any]] = []

    for offset in range(scan_days):
        cur_date = origin + timedelta(days=offset)
        probe = datetime(cur_date.year, cur_date.month, cur_date.day)
        if not _cron_matches_date(parsed, probe):
            continue
        for hr in hours:
            for mn in minutes:
                cand = datetime(cur_date.year, cur_date.month, cur_date.day, hr, mn)
                status, utc_instants = _classify_local_dt(cand, tz)
                if status == "skipped":
                    skipped.append(
                        {
                            "local_time": cand.strftime("%Y-%m-%d %H:%M"),
                            "hazard": "spring_forward_skip",
                            "note": "Nonexistent local time during DST spring-forward; job will be skipped by naive schedulers.",
                        }
                    )
                elif status == "ambiguous":
                    ambiguous.append(
                        {
                            "local_time": cand.strftime("%Y-%m-%d %H:%M"),
                            "hazard": "fall_back_double_run",
                            "utc_occurrences": [u.isoformat() for u in utc_instants],
                            "note": "Ambiguous local time during DST fall-back; job may fire twice unless pinned to UTC.",
                        }
                    )

    return {
        "expression": parsed["normalized"],
        "timezone": str(tz),
        "scan_start": origin.isoformat(),
        "scan_days": scan_days,
        "has_hazards": bool(skipped or ambiguous),
        "skipped_count": len(skipped),
        "ambiguous_count": len(ambiguous),
        "skipped": skipped,
        "ambiguous": ambiguous,
        "recommendation": (
            "Schedule critical jobs in UTC or outside local 01:00-03:59 DST transition hours."
            if (skipped or ambiguous)
            else "No DST skip or double-run hazards found in scanned window."
        ),
    }


def _hour_in_work_window(hour: float, start_h: int, end_h: int) -> bool:
    if start_h <= end_h:
        return start_h <= hour < end_h
    return hour >= start_h or hour < end_h


def find_maintenance_windows(
    regions: list[dict[str, Any]],
    duration_hours: int = 2,
    reference_date: str = "2026-06-15",
    top_k: int = 5,
) -> dict[str, Any]:
    """Rank UTC maintenance windows minimizing weighted regional business-hour impact."""
    if not isinstance(regions, list) or not regions:
        raise ValueError("regions must be a non-empty list")

    dur = max(1, min(6, int(duration_hours)))
    ref_day = datetime.fromisoformat(str(reference_date or "2026-06-15").strip()).date()
    ref_utc = datetime(ref_day.year, ref_day.month, ref_day.day, 0, 0, tzinfo=timezone.utc)
    k = max(1, min(24, int(top_k)))

    norm_regions: list[dict[str, Any]] = []
    for idx, reg in enumerate(regions):
        if not isinstance(reg, dict):
            continue
        rname = str(reg.get("name") or f"region-{idx + 1}").strip()
        tz = _load_tz(str(reg.get("timezone") or "UTC"))
        w_start = max(0, min(23, int(reg.get("work_start_hour", 9))))
        w_end = max(0, min(24, int(reg.get("work_end_hour", 18))))
        weight = max(0.1, float(reg.get("weight", 1.0)))
        norm_regions.append(
            {"name": rname, "tz": tz, "work_start": w_start, "work_end": w_end, "weight": weight}
        )

    if not norm_regions:
        raise ValueError("No valid regions provided")

    total_possible = sum(r["weight"] * dur for r in norm_regions)
    candidates: list[dict[str, Any]] = []

    for start_hr in range(24):
        impact = 0.0
        affected_regions: list[str] = []
        local_spans: dict[str, str] = {}
        for r in norm_regions:
            r_hit = False
            for h_off in range(dur):
                slot_utc = ref_utc + timedelta(hours=(start_hr + h_off))
                loc = slot_utc.astimezone(r["tz"])
                if _hour_in_work_window(loc.hour, r["work_start"], r["work_end"]):
                    impact += r["weight"]
                    r_hit = True
            if r_hit:
                affected_regions.append(r["name"])
            ls = (ref_utc + timedelta(hours=start_hr)).astimezone(r["tz"])
            le = (ref_utc + timedelta(hours=start_hr + dur)).astimezone(r["tz"])
            local_spans[r["name"]] = f"{ls.strftime('%H:%M')}-{le.strftime('%H:%M')} ({r['tz']})"

        impact_pct = round((impact / total_possible) * 100.0, 2) if total_possible else 0.0
        candidates.append(
            {
                "utc_window": f"{start_hr:02d}:00-{(start_hr + dur) % 24:02d}:00 UTC",
                "utc_start_hour": start_hr,
                "duration_hours": dur,
                "impact_score": round(impact, 3),
                "impact_pct": impact_pct,
                "cron_expression": f"0 {start_hr} * * *",
                "affected_regions": affected_regions,
                "local_times": local_spans,
            }
        )

    candidates.sort(key=lambda c: (c["impact_score"], c["utc_start_hour"]))
    return {
        "reference_date": ref_day.isoformat(),
        "duration_hours": dur,
        "region_count": len(norm_regions),
        "best_window": candidates[0],
        "top_windows": candidates[:k],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "explain_cron_expression":
        return explain_cron_expression(expression=args["expression"])
    if name == "next_cron_runs":
        return next_cron_runs(
            expression=args["expression"],
            timezone_name=args.get("timezone", "UTC"),
            start_iso=args.get("start_iso"),
            count=args.get("count", 5),
            display_timezones=args.get("display_timezones"),
        )
    if name == "detect_dst_hazards":
        return detect_dst_hazards(
            expression=args["expression"],
            timezone_name=args["timezone"],
            year=args.get("year", 2026),
            start_date=args.get("start_date"),
            days=args.get("days", 365),
        )
    if name == "find_maintenance_windows":
        return find_maintenance_windows(
            regions=args["regions"],
            duration_hours=args.get("duration_hours", 2),
            reference_date=args.get("reference_date", "2026-06-15"),
            top_k=args.get("top_k", 5),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Global Timezone Cron & Window Planner CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
