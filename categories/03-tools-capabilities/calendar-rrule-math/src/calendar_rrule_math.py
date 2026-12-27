"""Pure-Python calendrical, Julian Day, solar/lunar approximation, and RRULE math."""

from __future__ import annotations

import argparse
import calendar
import datetime as dt
import json
import math
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-calendar-rrule-math"
SYNODIC_MONTH = 29.530588853
REF_NEW_MOON_JDN = 2451550.1  # 2000-01-06 18:14 UTC

WEEKDAY_MAP = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "date_to_jdn",
        "description": "Convert Gregorian ISO date <-> JDN/MJD and compute ISO week/leap metadata.",
        "input_schema": {
            "type": "object",
            "properties": {
                "date": {"type": "string", "description": "ISO date YYYY-MM-DD."},
                "jdn": {"type": "integer", "description": "Alternative Julian Day Number input."},
            },
        },
    },
    {
        "name": "solar_times",
        "description": "Approximate sunrise, sunset, solar noon (UTC), and daylight hours.",
        "input_schema": {
            "type": "object",
            "properties": {
                "date": {"type": "string"},
                "lat": {"type": "number"},
                "lon": {"type": "number"},
            },
            "required": ["date", "lat", "lon"],
        },
    },
    {
        "name": "lunar_phase",
        "description": "Approximate lunar age, illumination ratio, phase name, and next full/new moon.",
        "input_schema": {
            "type": "object",
            "properties": {
                "date": {"type": "string"},
            },
            "required": ["date"],
        },
    },
    {
        "name": "date_diff_business",
        "description": "Compute calendar day diff, weekend count, and Mon-Fri business days.",
        "input_schema": {
            "type": "object",
            "properties": {
                "start": {"type": "string"},
                "end": {"type": "string"},
                "holidays": {"type": "array", "default": []},
            },
            "required": ["start", "end"],
        },
    },
    {
        "name": "expand_recurrence",
        "description": "Expand a simple DAILY/WEEKLY/MONTHLY/YEARLY recurrence rule into ISO dates.",
        "input_schema": {
            "type": "object",
            "properties": {
                "start": {"type": "string"},
                "freq": {"type": "string", "enum": ["DAILY", "WEEKLY", "MONTHLY", "YEARLY"]},
                "interval": {"type": "integer", "default": 1},
                "count": {"type": "integer", "default": 10},
                "until": {"type": "string"},
                "byweekday": {"type": "array"},
            },
            "required": ["start", "freq"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_date(raw: Any, label: str = "date") -> dt.date:
    if not isinstance(raw, str):
        raise ValueError(f"{label} must be an ISO string 'YYYY-MM-DD'")
    return dt.date.fromisoformat(raw.strip())


def _gregorian_to_jdn(d: dt.date) -> int:
    # Fliegel-Van Flandern algorithm (exact integer JDN at noon UTC)
    y, m, day = d.year, d.month, d.day
    a = (14 - m) // 12
    y2 = y + 4800 - a
    m2 = m + 12 * a - 3
    return day + (153 * m2 + 2) // 5 + 365 * y2 + y2 // 4 - y2 // 100 + y2 // 400 - 32045


def _jdn_to_gregorian(jdn: int) -> dt.date:
    a = jdn + 32044
    b = (4 * a + 3) // 146097
    c = a - (146097 * b) // 4
    d = (4 * c + 3) // 1461
    e = c - (1461 * d) // 4
    m = (5 * e + 2) // 153
    day = e - (153 * m + 2) // 5 + 1
    month = m + 3 - 12 * (m // 10)
    year = 100 * b + d - 4800 + (m // 10)
    return dt.date(year, month, day)


def _format_minutes_utc(minutes: float) -> str:
    wrapped = minutes % 1440.0
    hh = int(wrapped // 60)
    mm = int(round(wrapped - hh * 60))
    if mm == 60:
        mm = 0
        hh = (hh + 1) % 24
    return f"{hh:02d}:{mm:02d}"


def _phase_labels(age_ratio: float) -> tuple[str, str]:
    if age_ratio < 0.03 or age_ratio >= 0.97:
        return ("New Moon", "新月")
    if age_ratio < 0.22:
        return ("Waxing Crescent", "蛾眉月")
    if age_ratio < 0.28:
        return ("First Quarter", "上弦月")
    if age_ratio < 0.47:
        return ("Waxing Gibbous", "盈凸月")
    if age_ratio < 0.53:
        return ("Full Moon", "满月")
    if age_ratio < 0.72:
        return ("Waning Gibbous", "亏凸月")
    if age_ratio < 0.78:
        return ("Last Quarter", "下弦月")
    return ("Waning Crescent", "残月")


def _tool_date_to_jdn(args: dict[str, Any]) -> dict[str, Any]:
    if args.get("date") is not None:
        d = _parse_date(args["date"])
        jdn = _gregorian_to_jdn(d)
    elif args.get("jdn") is not None:
        raw_jdn = args["jdn"]
        if isinstance(raw_jdn, bool) or not isinstance(raw_jdn, int):
            raise ValueError("jdn must be an integer")
        jdn = raw_jdn
        d = _jdn_to_gregorian(jdn)
    else:
        raise ValueError("provide either 'date' or 'jdn'")

    iso_year, iso_week, iso_weekday = d.isocalendar()
    doy = d.timetuple().tm_yday
    is_leap = calendar.isleap(d.year)
    return {
        "date": d.isoformat(),
        "jdn": jdn,
        "mjd": round(jdn - 2400000.5, 2),
        "weekday": WEEKDAY_NAMES[d.weekday()],
        "iso_year": iso_year,
        "iso_week": iso_week,
        "iso_weekday": iso_weekday,
        "day_of_year": doy,
        "days_in_year": 366 if is_leap else 365,
        "is_leap_year": is_leap,
    }


def _tool_solar_times(args: dict[str, Any]) -> dict[str, Any]:
    d = _parse_date(args.get("date"))
    lat = float(args.get("lat"))
    lon = float(args.get("lon"))
    if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lon <= 180.0):
        raise ValueError("lat must be in [-90, 90] and lon in [-180, 180]")

    doy = d.timetuple().tm_yday
    days_in_year = 366 if calendar.isleap(d.year) else 365
    gamma = 2.0 * math.pi / days_in_year * (doy - 1)
    eqtime = 229.18 * (
        0.000075
        + 0.001868 * math.cos(gamma)
        - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2 * gamma)
        - 0.040849 * math.sin(2 * gamma)
    )
    decl = (
        0.006918
        - 0.399912 * math.cos(gamma)
        + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2 * gamma)
        + 0.000907 * math.sin(2 * gamma)
        - 0.002697 * math.cos(3 * gamma)
        + 0.00148 * math.sin(3 * gamma)
    )
    lat_rad = math.radians(lat)
    zenith_rad = math.radians(90.833)
    solar_noon_min = 720.0 - 4.0 * lon - eqtime

    cos_ha = (math.cos(zenith_rad) / (math.cos(lat_rad) * math.cos(decl))) - (
        math.tan(lat_rad) * math.tan(decl)
    ) if abs(lat) < 89.9 else (-1.0 if lat * decl > 0 else 1.0)

    polar_state = "normal"
    sunrise_utc: str | None = None
    sunset_utc: str | None = None
    if cos_ha <= -1.0:
        polar_state = "polar_day"
        daylight_hours = 24.0
    elif cos_ha >= 1.0:
        polar_state = "polar_night"
        daylight_hours = 0.0
    else:
        ha_deg = math.degrees(math.acos(cos_ha))
        sunrise_min = solar_noon_min - 4.0 * ha_deg
        sunset_min = solar_noon_min + 4.0 * ha_deg
        sunrise_utc = _format_minutes_utc(sunrise_min)
        sunset_utc = _format_minutes_utc(sunset_min)
        daylight_hours = (8.0 * ha_deg) / 60.0

    return {
        "date": d.isoformat(),
        "lat": round(lat, 4),
        "lon": round(lon, 4),
        "solar_declination_deg": round(math.degrees(decl), 4),
        "equation_of_time_min": round(eqtime, 4),
        "solar_noon_utc": _format_minutes_utc(solar_noon_min),
        "sunrise_utc": sunrise_utc,
        "sunset_utc": sunset_utc,
        "daylight_hours": round(daylight_hours, 4),
        "polar_state": polar_state,
    }


def _tool_lunar_phase(args: dict[str, Any]) -> dict[str, Any]:
    d = _parse_date(args.get("date"))
    jdn = _gregorian_to_jdn(d)
    days_since = jdn - REF_NEW_MOON_JDN
    cycles = days_since / SYNODIC_MONTH
    age_days = (cycles - math.floor(cycles)) * SYNODIC_MONTH
    age_ratio = age_days / SYNODIC_MONTH
    illum = 0.5 * (1.0 - math.cos(2.0 * math.pi * age_ratio))
    phase_en, phase_zh = _phase_labels(age_ratio)

    days_to_new = SYNODIC_MONTH - age_days
    days_to_full = (0.5 * SYNODIC_MONTH - age_days) % SYNODIC_MONTH
    return {
        "date": d.isoformat(),
        "jdn": jdn,
        "age_days": round(age_days, 4),
        "cycle_fraction": round(age_ratio, 6),
        "illumination": round(illum, 6),
        "phase_en": phase_en,
        "phase_zh": phase_zh,
        "days_to_next_new_moon": round(days_to_new, 2),
        "days_to_next_full_moon": round(days_to_full, 2),
    }


def _tool_date_diff_business(args: dict[str, Any]) -> dict[str, Any]:
    start = _parse_date(args.get("start"), "start")
    end = _parse_date(args.get("end"), "end")
    raw_hols = args.get("holidays", [])
    if not isinstance(raw_hols, list):
        raise ValueError("holidays must be a list of ISO date strings")
    holidays = {_parse_date(h, "holidays[]") for h in raw_hols}

    sign = 1 if end >= start else -1
    lo, hi = (start, end) if end >= start else (end, start)
    total_days = (hi - lo).days
    weekend_days = 0
    holiday_weekdays = 0
    business_days = 0
    cur = lo
    while cur < hi:
        if cur.weekday() >= 5:
            weekend_days += 1
        elif cur in holidays:
            holiday_weekdays += 1
        else:
            business_days += 1
        cur += dt.timedelta(days=1)

    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "direction": sign,
        "calendar_days": sign * total_days,
        "iso_weeks": round((sign * total_days) / 7.0, 4),
        "weekend_days": weekend_days,
        "holiday_weekdays_excluded": holiday_weekdays,
        "business_days": sign * business_days,
    }


def _add_months(d: dt.date, months: int) -> dt.date:
    total = (d.year * 12 + (d.month - 1)) + months
    year = total // 12
    month = (total % 12) + 1
    last_day = calendar.monthrange(year, month)[1]
    return dt.date(year, month, min(d.day, last_day))


def _tool_expand_recurrence(args: dict[str, Any]) -> dict[str, Any]:
    start = _parse_date(args.get("start"), "start")
    freq = str(args.get("freq", "")).upper()
    if freq not in {"DAILY", "WEEKLY", "MONTHLY", "YEARLY"}:
        raise ValueError("freq must be DAILY, WEEKLY, MONTHLY, or YEARLY")
    interval = args.get("interval", 1)
    if isinstance(interval, bool) or not isinstance(interval, int) or interval < 1:
        raise ValueError("interval must be a positive integer")
    count = args.get("count", 10)
    if isinstance(count, bool) or not isinstance(count, int) or count < 1 or count > 500:
        raise ValueError("count must be an integer between 1 and 500")
    until = _parse_date(args["until"], "until") if args.get("until") is not None else None
    raw_byday = args.get("byweekday")
    byday: list[int] | None = None
    if raw_byday is not None:
        if not isinstance(raw_byday, list) or not raw_byday:
            raise ValueError("byweekday must be a non-empty list like ['MO','WE','FR']")
        byday = []
        for token in raw_byday:
            key = str(token).upper()
            if key not in WEEKDAY_MAP:
                raise ValueError(f"invalid weekday token: {token}")
            byday.append(WEEKDAY_MAP[key])
        byday = sorted(set(byday))

    dates: list[str] = []
    step = 0
    if freq == "WEEKLY" and byday is not None:
        week_start = start - dt.timedelta(days=start.weekday())
        while len(dates) < count and step < 2000:
            base = week_start + dt.timedelta(weeks=step * interval)
            for wd in byday:
                cand = base + dt.timedelta(days=wd)
                if cand < start:
                    continue
                if until is not None and cand > until:
                    return {"freq": freq, "interval": interval, "count": len(dates), "dates": dates}
                dates.append(cand.isoformat())
                if len(dates) >= count:
                    break
            step += 1
    else:
        while len(dates) < count and step < 2000:
            if freq == "DAILY":
                cand = start + dt.timedelta(days=step * interval)
            elif freq == "WEEKLY":
                cand = start + dt.timedelta(weeks=step * interval)
            elif freq == "MONTHLY":
                cand = _add_months(start, step * interval)
            else:
                cand = _add_months(start, step * interval * 12)
            step += 1
            if until is not None and cand > until:
                break
            if byday is not None and cand.weekday() not in byday:
                continue
            dates.append(cand.isoformat())

    return {
        "freq": freq,
        "interval": interval,
        "count": len(dates),
        "dates": dates,
    }


_DISPATCH = {
    "date_to_jdn": _tool_date_to_jdn,
    "solar_times": _tool_solar_times,
    "lunar_phase": _tool_lunar_phase,
    "date_diff_business": _tool_date_diff_business,
    "expand_recurrence": _tool_expand_recurrence,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return the standard SuperAI envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return _err(str(name), f"Unknown tool: {name}")
    if args is not None and not isinstance(args, dict):
        return _err(name, "args must be a JSON object")
    try:
        return _ok(name, handler(args or {}))
    except (ValueError, TypeError) as exc:
        return _err(name, str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="calendar_rrule_math")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps(_err(parsed.tool, f"Invalid JSON args: {exc}"), ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
