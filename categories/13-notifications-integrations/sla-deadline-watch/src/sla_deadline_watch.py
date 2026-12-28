#!/usr/bin/env python3
"""SLA Deadline Watch - business-hours SLA calculator, burn-rate classifier, escalation planner."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from typing import Any

PLUGIN_ID = "superai-sla-deadline-watch"

DEFAULT_MILESTONES: list[dict[str, Any]] = [
    {"ratio": 0.5, "level": "info", "target": "assignee"},
    {"ratio": 0.75, "level": "warning", "target": "team_lead"},
    {"ratio": 0.9, "level": "high", "target": "engineering_manager"},
    {"ratio": 1.0, "level": "critical", "target": "oncall_director"},
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calculate_deadline",
        "description": "Calculate a business-hours aware SLA deadline excluding weekends and configured holidays.",
        "inputSchema": {
            "type": "object",
            "required": ["start_time", "sla_minutes"],
            "properties": {
                "start_time": {"type": "string"},
                "sla_minutes": {"type": "integer", "minimum": 1},
                "now_time": {"type": "string"},
                "work_start": {"type": "string"},
                "work_end": {"type": "string"},
                "work_days": {"type": "array", "items": {"type": "integer"}},
                "holidays": {"type": "array", "items": {"type": "string"}},
                "utc_offset_minutes": {"type": "integer"},
            },
        },
    },
    {
        "name": "classify_burn_rate",
        "description": "Classify SLA burn-rate risk tier from elapsed/total budget and optional error budget metrics.",
        "inputSchema": {
            "type": "object",
            "required": ["total_minutes", "elapsed_minutes"],
            "properties": {
                "total_minutes": {"type": "number", "exclusiveMinimum": 0},
                "elapsed_minutes": {"type": "number", "minimum": 0},
                "error_budget_consumed_ratio": {"type": "number", "minimum": 0},
            },
        },
    },
    {
        "name": "build_escalation_schedule",
        "description": "Build milestone escalation notifications mapped to business-hours timestamps.",
        "inputSchema": {
            "type": "object",
            "required": ["start_time", "sla_minutes"],
            "properties": {
                "start_time": {"type": "string"},
                "sla_minutes": {"type": "integer", "minimum": 1},
                "milestones": {"type": "array", "items": {"type": "object"}},
                "work_start": {"type": "string"},
                "work_end": {"type": "string"},
                "work_days": {"type": "array", "items": {"type": "integer"}},
                "holidays": {"type": "array", "items": {"type": "string"}},
                "utc_offset_minutes": {"type": "integer"},
            },
        },
    },
]


def _parse_iso(value: str) -> dt.datetime:
    s = value.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    parsed = dt.datetime.fromisoformat(s)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=dt.timezone.utc)
    return parsed


def _parse_hhmm(value: str) -> tuple[int, int]:
    parts = value.strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid HH:MM time: {value!r}")
    hour, minute = int(parts[0]), int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"Time out of range: {value!r}")
    return hour, minute


def _parse_calendar_config(arguments: dict[str, Any]) -> dict[str, Any]:
    start_hm = _parse_hhmm(str(arguments.get("work_start", "09:00")))
    end_hm = _parse_hhmm(str(arguments.get("work_end", "18:00")))
    if start_hm >= end_hm:
        raise ValueError("work_end must be after work_start")
    work_days_raw = arguments.get("work_days", [0, 1, 2, 3, 4])
    work_days = {int(d) for d in work_days_raw if 0 <= int(d) <= 6}
    if not work_days:
        raise ValueError("work_days must contain at least one weekday (0=Mon..6=Sun)")
    holidays = {str(h).strip()[:10] for h in (arguments.get("holidays") or []) if str(h).strip()}
    offset_minutes = int(arguments.get("utc_offset_minutes", 0))
    tz = dt.timezone(dt.timedelta(minutes=offset_minutes))
    return {
        "start_hm": start_hm,
        "end_hm": end_hm,
        "work_days": work_days,
        "holidays": holidays,
        "tz": tz,
    }


def _add_business_minutes(start: dt.datetime, minutes: int, cfg: dict[str, Any]) -> dt.datetime:
    tz: dt.timezone = cfg["tz"]
    sh, sm = cfg["start_hm"]
    eh, em = cfg["end_hm"]
    work_days: set[int] = cfg["work_days"]
    holidays: set[str] = cfg["holidays"]

    cursor = start.astimezone(tz)
    remaining = int(minutes)

    for _ in range(3660):
        day_str = cursor.date().isoformat()
        if cursor.weekday() not in work_days or day_str in holidays:
            next_day = cursor.date() + dt.timedelta(days=1)
            cursor = dt.datetime(next_day.year, next_day.month, next_day.day, sh, sm, tzinfo=tz)
            continue

        day_start = cursor.replace(hour=sh, minute=sm, second=0, microsecond=0)
        day_end = cursor.replace(hour=eh, minute=em, second=0, microsecond=0)
        if cursor < day_start:
            cursor = day_start
        if cursor >= day_end:
            next_day = cursor.date() + dt.timedelta(days=1)
            cursor = dt.datetime(next_day.year, next_day.month, next_day.day, sh, sm, tzinfo=tz)
            continue

        available = (day_end - cursor).total_seconds() / 60.0
        if remaining <= available:
            return cursor + dt.timedelta(minutes=remaining)
        remaining -= int(available) if available.is_integer() else round(available)
        next_day = cursor.date() + dt.timedelta(days=1)
        cursor = dt.datetime(next_day.year, next_day.month, next_day.day, sh, sm, tzinfo=tz)

    raise ValueError("SLA calculation exceeded 10-year horizon")


def _business_minutes_between(start: dt.datetime, end: dt.datetime, cfg: dict[str, Any]) -> int:
    if end <= start:
        return 0
    tz: dt.timezone = cfg["tz"]
    sh, sm = cfg["start_hm"]
    eh, em = cfg["end_hm"]
    work_days: set[int] = cfg["work_days"]
    holidays: set[str] = cfg["holidays"]

    cur_date = start.astimezone(tz).date()
    end_dt = end.astimezone(tz)
    end_date = end_dt.date()
    total = 0.0
    s_local = start.astimezone(tz)

    while cur_date <= end_date:
        if cur_date.weekday() in work_days and cur_date.isoformat() not in holidays:
            win_s = dt.datetime(cur_date.year, cur_date.month, cur_date.day, sh, sm, tzinfo=tz)
            win_e = dt.datetime(cur_date.year, cur_date.month, cur_date.day, eh, em, tzinfo=tz)
            eff_s = max(win_s, s_local)
            eff_e = min(win_e, end_dt)
            if eff_e > eff_s:
                total += (eff_e - eff_s).total_seconds() / 60.0
        cur_date += dt.timedelta(days=1)

    return round(total)


def calculate_deadline(arguments: dict[str, Any]) -> dict[str, Any]:
    start_dt = _parse_iso(str(arguments.get("start_time", "")))
    sla_minutes = int(arguments.get("sla_minutes", 0))
    if sla_minutes <= 0:
        raise ValueError("sla_minutes must be positive")
    cfg = _parse_calendar_config(arguments)
    due_dt = _add_business_minutes(start_dt, sla_minutes, cfg)

    result: dict[str, Any] = {
        "start_time": start_dt.astimezone(cfg["tz"]).isoformat(),
        "due_time": due_dt.isoformat(),
        "due_time_utc": due_dt.astimezone(dt.timezone.utc).isoformat(),
        "sla_minutes": sla_minutes,
        "sla_hours": round(sla_minutes / 60.0, 2),
        "holidays_excluded": sorted(cfg["holidays"]),
    }

    if arguments.get("now_time"):
        now_dt = _parse_iso(str(arguments["now_time"]))
        elapsed_bm = _business_minutes_between(start_dt, now_dt, cfg)
        remaining_bm = max(0, sla_minutes - elapsed_bm)
        breached = now_dt > due_dt
        overdue_bm = _business_minutes_between(due_dt, now_dt, cfg) if breached else 0
        result.update({
            "now_time": now_dt.astimezone(cfg["tz"]).isoformat(),
            "elapsed_business_minutes": elapsed_bm,
            "remaining_business_minutes": remaining_bm,
            "overdue_business_minutes": overdue_bm,
            "breached": breached,
        })
    return result


def classify_burn_rate(arguments: dict[str, Any]) -> dict[str, Any]:
    total = float(arguments.get("total_minutes", 0))
    elapsed = float(arguments.get("elapsed_minutes", 0))
    if total <= 0:
        raise ValueError("total_minutes must be > 0")
    if elapsed < 0:
        raise ValueError("elapsed_minutes must be >= 0")

    ratio = elapsed / total
    error_ratio = float(arguments.get("error_budget_consumed_ratio", 0.0))
    burn_rate = round(error_ratio / ratio, 2) if (error_ratio > 0 and ratio > 0) else round(ratio, 2)

    if ratio >= 1.0 or error_ratio >= 1.0:
        tier = "breached"
    elif ratio >= 0.9 or error_ratio >= 0.85:
        tier = "critical"
    elif ratio >= 0.75 or error_ratio >= 0.65:
        tier = "warning"
    elif ratio >= 0.5 or error_ratio >= 0.4:
        tier = "watch"
    else:
        tier = "healthy"

    return {
        "risk_tier": tier,
        "time_consumed_ratio": round(ratio, 4),
        "remaining_minutes": round(max(0.0, total - elapsed), 2),
        "error_budget_consumed_ratio": round(error_ratio, 4),
        "burn_rate": burn_rate,
    }


def build_escalation_schedule(arguments: dict[str, Any]) -> dict[str, Any]:
    start_dt = _parse_iso(str(arguments.get("start_time", "")))
    sla_minutes = int(arguments.get("sla_minutes", 0))
    if sla_minutes <= 0:
        raise ValueError("sla_minutes must be positive")
    cfg = _parse_calendar_config(arguments)
    milestones = arguments.get("milestones") or DEFAULT_MILESTONES
    if not isinstance(milestones, list):
        raise ValueError("milestones must be a list")

    due_dt = _add_business_minutes(start_dt, sla_minutes, cfg)
    schedule: list[dict[str, Any]] = []
    for item in milestones:
        if not isinstance(item, dict):
            continue
        ratio = float(item.get("ratio", 1.0))
        if ratio <= 0:
            raise ValueError("milestone ratio must be > 0")
        offset_min = max(1, round(sla_minutes * ratio))
        trigger_dt = _add_business_minutes(start_dt, offset_min, cfg)
        schedule.append({
            "ratio": ratio,
            "percent": round(ratio * 100, 1),
            "business_minutes_from_start": offset_min,
            "trigger_time": trigger_dt.isoformat(),
            "level": str(item.get("level", "info")),
            "target": str(item.get("target", "owner")),
        })

    schedule.sort(key=lambda x: (x["ratio"], x["level"]))
    return {
        "start_time": start_dt.astimezone(cfg["tz"]).isoformat(),
        "due_time": due_dt.isoformat(),
        "sla_minutes": sla_minutes,
        "milestone_count": len(schedule),
        "schedule": schedule,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(arguments, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "calculate_deadline":
            return {"ok": True, "result": calculate_deadline(arguments)}
        if tool_name == "classify_burn_rate":
            return {"ok": True, "result": classify_burn_rate(arguments)}
        if tool_name == "build_escalation_schedule":
            return {"ok": True, "result": build_escalation_schedule(arguments)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI SLA Deadline Watch CLI")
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
