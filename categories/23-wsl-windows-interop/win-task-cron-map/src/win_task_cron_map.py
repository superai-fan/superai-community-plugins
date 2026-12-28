#!/usr/bin/env python3
"""Cron Expression to Scheduled-Task Spec Map (pure Python 3.12 stdlib).

Bidirectional converter between 5-field cron expressions and declarative
cross-OS scheduled-task JSON specs with deterministic next-run previews.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from typing import Any

PLUGIN_ID = "superai-win-task-cron-map"

FIELD_BOUNDS: tuple[tuple[str, int, int], ...] = (
    ("minute", 0, 59),
    ("hour", 0, 23),
    ("dom", 1, 31),
    ("month", 1, 12),
    ("dow", 0, 6),
)
DOW_NAMES = ("SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT")
DOW_MAP = {name: idx for idx, name in enumerate(DOW_NAMES)}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "cron_to_task_spec",
        "description": (
            "Parse a 5-field cron expression and emit a declarative cross-OS "
            "scheduled-task JSON spec with human-readable summary."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "cron": {"type": "string"},
                "name": {"type": "string", "default": "scheduled-task"},
                "command": {"type": "string", "default": ""},
            },
            "required": ["cron"],
        },
    },
    {
        "name": "task_spec_to_cron",
        "description": (
            "Convert a declarative scheduled-task JSON spec (interval, daily, "
            "weekly, monthly) into a canonical 5-field cron expression."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
            },
            "required": ["spec"],
        },
    },
    {
        "name": "preview_next_runs",
        "description": (
            "Compute the next N deterministic ISO timestamps matching a 5-field "
            "cron expression starting from start_iso."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "cron": {"type": "string"},
                "start_iso": {"type": "string", "default": "2026-12-26T00:00:00"},
                "count": {"type": "integer", "default": 5},
            },
            "required": ["cron"],
        },
    },
    {
        "name": "validate_cron_expr",
        "description": (
            "Validate a 5-field cron expression and return expanded value sets "
            "or detailed error diagnostics."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "cron": {"type": "string"},
            },
            "required": ["cron"],
        },
    },
]


def _parse_atom(token: str, lo: int, hi: int, is_dow: bool) -> int:
    up = token.strip().upper()
    if is_dow and up in DOW_MAP:
        return DOW_MAP[up]
    if not up.isdigit():
        raise ValueError(f"Invalid cron token {token!r}")
    val = int(up)
    if is_dow and val == 7:
        return 0
    if not (lo <= val <= hi):
        raise ValueError(f"Value {val} outside bounds {lo}..{hi}")
    return val


def _expand_field(expr: str, lo: int, hi: int, is_dow: bool = False) -> list[int]:
    values: set[int] = set()
    for part in expr.split(","):
        part = part.strip()
        if not part:
            raise ValueError(f"Empty segment in cron field {expr!r}")
        step = 1
        if "/" in part:
            base, step_raw = part.split("/", 1)
            if not step_raw.isdigit() or int(step_raw) < 1:
                raise ValueError(f"Invalid step {step_raw!r} in {expr!r}")
            step = int(step_raw)
        else:
            base = part

        if base == "*":
            start, end = lo, hi
        elif "-" in base:
            s_raw, e_raw = base.split("-", 1)
            start = _parse_atom(s_raw, lo, hi, is_dow)
            end = _parse_atom(e_raw, lo, hi, is_dow)
            if start > end:
                raise ValueError(f"Range start > end in {base!r}")
        else:
            single = _parse_atom(base, lo, hi, is_dow)
            start = single
            end = hi if "/" in part else single

        for v in range(start, end + 1, step):
            values.add(v)
    return sorted(values)


def _parse_cron(cron: str) -> dict[str, Any]:
    if not isinstance(cron, str):
        raise ValueError("cron must be a string")
    fields = cron.strip().split()
    if len(fields) != 5:
        raise ValueError(f"Expected 5 cron fields, got {len(fields)}")
    expanded: dict[str, list[int]] = {}
    for (name, lo, hi), raw in zip(FIELD_BOUNDS, fields):
        expanded[name] = _expand_field(raw, lo, hi, is_dow=(name == "dow"))
    return {"raw_fields": fields, "expanded": expanded}


def validate_cron_expr(cron: str) -> dict[str, Any]:
    """Validate a 5-field cron expression and return expanded sets."""
    try:
        parsed = _parse_cron(cron)
    except ValueError as exc:
        return {"valid": False, "cron": cron, "error": str(exc)}
    return {
        "valid": True,
        "cron": cron.strip(),
        "expanded": parsed["expanded"],
    }


def _describe_cron(raw_fields: list[str], exp: dict[str, list[int]]) -> str:
    minute, hour, dom, month, dow = raw_fields
    if minute.startswith("*/") and hour == "*" and dom == "*" and month == "*" and dow == "*":
        return f"Every {minute[2:]} minutes"
    if minute.isdigit() and hour.isdigit() and dom == "*" and month == "*" and dow == "*":
        return f"Daily at {int(hour):02d}:{int(minute):02d}"
    if minute.isdigit() and hour.isdigit() and dom == "*" and month == "*" and dow != "*":
        days = ", ".join(DOW_NAMES[d] for d in exp["dow"])
        return f"Weekly on {days} at {int(hour):02d}:{int(minute):02d}"
    if minute.isdigit() and hour.isdigit() and dom.isdigit() and month == "*" and dow == "*":
        return f"Monthly on day {int(dom)} at {int(hour):02d}:{int(minute):02d}"
    return f"Cron schedule ({' '.join(raw_fields)})"


def cron_to_task_spec(
    cron: str,
    name: str = "scheduled-task",
    command: str = "",
) -> dict[str, Any]:
    """Convert a 5-field cron expression to a declarative task spec."""
    parsed = _parse_cron(cron)
    raw = parsed["raw_fields"]
    exp = parsed["expanded"]
    minute, hour, dom, month, dow = raw

    if minute.startswith("*/") and hour == "*" and dom == "*" and month == "*" and dow == "*":
        trigger: dict[str, Any] = {
            "trigger": "interval",
            "interval_minutes": int(minute[2:]),
        }
    elif minute.isdigit() and hour.isdigit() and dom == "*" and month == "*" and dow == "*":
        trigger = {
            "trigger": "daily",
            "hour": int(hour),
            "minute": int(minute),
        }
    elif minute.isdigit() and hour.isdigit() and dom == "*" and month == "*" and dow != "*":
        trigger = {
            "trigger": "weekly",
            "hour": int(hour),
            "minute": int(minute),
            "days_of_week": exp["dow"],
            "day_names": [DOW_NAMES[d] for d in exp["dow"]],
        }
    elif minute.isdigit() and hour.isdigit() and dom.isdigit() and month == "*" and dow == "*":
        trigger = {
            "trigger": "monthly",
            "day_of_month": int(dom),
            "hour": int(hour),
            "minute": int(minute),
        }
    else:
        trigger = {
            "trigger": "custom",
            "expanded": exp,
        }

    return {
        "schema_version": "1.0",
        "name": name.strip() or "scheduled-task",
        "cron": " ".join(raw),
        "command": command.strip(),
        "schedule": trigger,
        "summary": _describe_cron(raw, exp),
    }


def _compress_ints(values: list[int]) -> str:
    if not values:
        raise ValueError("Value list must be non-empty")
    nums = sorted(set(values))
    ranges: list[str] = []
    start = prev = nums[0]
    for v in nums[1:]:
        if v == prev + 1:
            prev = v
            continue
        ranges.append(f"{start}-{prev}" if start != prev else str(start))
        start = prev = v
    ranges.append(f"{start}-{prev}" if start != prev else str(start))
    return ",".join(ranges)


def task_spec_to_cron(spec: dict[str, Any]) -> dict[str, Any]:
    """Convert a declarative scheduled-task JSON spec into a 5-field cron string."""
    if not isinstance(spec, dict):
        raise ValueError("spec must be an object")
    trigger = str(spec.get("trigger", "")).strip().lower()
    minute = int(spec.get("minute", 0))
    hour = int(spec.get("hour", 0))
    if not (0 <= minute <= 59) or not (0 <= hour <= 23):
        raise ValueError("minute must be 0..59 and hour must be 0..23")

    if trigger == "interval":
        interval = int(spec.get("interval_minutes", 15))
        if interval < 1 or interval > 59:
            raise ValueError("interval_minutes must be 1..59")
        cron = f"*/{interval} * * * *"
    elif trigger == "daily":
        cron = f"{minute} {hour} * * *"
    elif trigger == "weekly":
        days = spec.get("days_of_week", [1])
        if not isinstance(days, list) or not days:
            raise ValueError("days_of_week must be a non-empty list")
        parsed_days = [_parse_atom(str(d), 0, 6, is_dow=True) for d in days]
        cron = f"{minute} {hour} * * {_compress_ints(parsed_days)}"
    elif trigger == "monthly":
        dom = int(spec.get("day_of_month", 1))
        if not (1 <= dom <= 31):
            raise ValueError("day_of_month must be 1..31")
        cron = f"{minute} {hour} {dom} * *"
    else:
        raise ValueError(f"Unsupported trigger: {trigger}")

    check = _parse_cron(cron)
    return {
        "trigger": trigger,
        "cron": cron,
        "summary": _describe_cron(check["raw_fields"], check["expanded"]),
    }


def _cron_dow_matches(candidate: dt.datetime, allowed_dow: set[int]) -> bool:
    # Python weekday(): Mon=0..Sun=6 -> cron Sun=0..Sat=6
    cron_dow = (candidate.weekday() + 1) % 7
    return cron_dow in allowed_dow


def preview_next_runs(
    cron: str,
    start_iso: str = "2026-12-26T00:00:00",
    count: int = 5,
) -> dict[str, Any]:
    """Compute the next N deterministic timestamps matching a cron expression."""
    if count < 1 or count > 50:
        raise ValueError("count must be between 1 and 50")
    parsed = _parse_cron(cron)
    exp = parsed["expanded"]
    mins = set(exp["minute"])
    hrs = set(exp["hour"])
    doms = set(exp["dom"])
    months = set(exp["month"])
    dows = set(exp["dow"])

    start = dt.datetime.fromisoformat(start_iso.strip())
    cur = start.replace(second=0, microsecond=0) + dt.timedelta(minutes=1)
    max_iters = 525600 * 2
    runs: list[str] = []

    for _ in range(max_iters):
        if cur.month not in months:
            if cur.month == 12:
                cur = cur.replace(year=cur.year + 1, month=1, day=1, hour=0, minute=0)
            else:
                cur = cur.replace(month=cur.month + 1, day=1, hour=0, minute=0)
            continue
        if cur.day not in doms or not _cron_dow_matches(cur, dows):
            cur = (cur + dt.timedelta(days=1)).replace(hour=0, minute=0)
            continue
        if cur.hour not in hrs:
            cur = (cur + dt.timedelta(hours=1)).replace(minute=0)
            continue
        if cur.minute in mins:
            runs.append(cur.isoformat())
            if len(runs) >= count:
                break
        cur += dt.timedelta(minutes=1)

    return {
        "cron": cron.strip(),
        "start_iso": start.isoformat(),
        "count": len(runs),
        "next_runs": runs,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the cron/task mapper."""
    args = arguments or {}
    if name == "cron_to_task_spec":
        return cron_to_task_spec(
            cron=args["cron"],
            name=args.get("name", "scheduled-task"),
            command=args.get("command", ""),
        )
    if name == "task_spec_to_cron":
        return task_spec_to_cron(spec=args["spec"])
    if name == "preview_next_runs":
        return preview_next_runs(
            cron=args["cron"],
            start_iso=args.get("start_iso", "2026-12-26T00:00:00"),
            count=int(args.get("count", 5)),
        )
    if name == "validate_cron_expr":
        return validate_cron_expr(cron=args["cron"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cron Expression to Scheduled-Task Spec Map")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")

    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
