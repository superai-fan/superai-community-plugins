"""Fair On-Call Rotation & Override Planner (superai-oncall-rot-builder).

Pure Python 3.12 standard-library module for generating weekly, daily, and
follow-the-sun on-call schedules, applying holiday/OOO overrides, scoring
fairness equity, and exporting RFC 5545 ICS schedules.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-oncall-rot-builder"
ROTATION_MODES = ("weekly", "daily", "follow_the_sun")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_rotation_schedule",
        "description": "Generate a primary/secondary on-call rotation schedule in weekly, daily, or follow-the-sun mode.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "members": {"type": "array", "items": {"type": "string"}},
                "start_date": {"type": "string"},
                "weeks": {"type": "integer", "minimum": 1, "maximum": 26, "default": 4},
                "mode": {"type": "string", "enum": list(ROTATION_MODES), "default": "weekly"},
                "include_secondary": {"type": "boolean", "default": True},
                "holidays": {"type": "array", "items": {"type": "string"}, "default": []},
                "region_blocks": {"type": "array", "items": {"type": "object"}, "default": []},
            },
            "required": ["members", "start_date"],
        },
    },
    {
        "name": "apply_rotation_overrides",
        "description": "Apply OOO/holiday overrides to a schedule and detect conflict issues such as unavailable owners or double-booking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shifts": {"type": "array", "items": {"type": "object"}},
                "overrides": {"type": "array", "items": {"type": "object"}, "default": []},
                "ooo_windows": {"type": "array", "items": {"type": "object"}, "default": []},
            },
            "required": ["shifts"],
        },
    },
    {
        "name": "score_rotation_fairness",
        "description": "Calculate shift count, hours, weekend days, holiday burden, and equity score (0-100) across responders.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shifts": {"type": "array", "items": {"type": "object"}},
                "holidays": {"type": "array", "items": {"type": "string"}, "default": []},
            },
            "required": ["shifts"],
        },
    },
    {
        "name": "export_rotation_ics",
        "description": "Export a list of on-call shifts as an RFC 5545 VCALENDAR/VEVENT block.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calendar_name": {"type": "string", "default": "On-Call Rotation"},
                "shifts": {"type": "array", "items": {"type": "object"}},
                "organizer": {"type": "string", "default": "oncall@example.test"},
            },
            "required": ["shifts"],
        },
    },
]


def _parse_date(raw: str, field: str = "date") -> date:
    text = str(raw or "").strip()[:10]
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO date for {field}: {raw!r}; expected YYYY-MM-DD") from exc


def _parse_iso_utc(raw: str, field: str = "timestamp") -> datetime:
    text = str(raw or "").strip()
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        text = text + "T00:00:00Z"
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO timestamp for {field}: {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _fmt_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _fmt_ics_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _count_weekend_and_holidays(start_dt: datetime, end_dt: datetime, holidays: set[date]) -> tuple[int, int]:
    cur = start_dt.date()
    last_day = (end_dt - timedelta(seconds=1)).date()
    weekends = 0
    hols = 0
    while cur <= last_day:
        if cur.weekday() >= 5:
            weekends += 1
        if cur in holidays:
            hols += 1
        cur += timedelta(days=1)
    return weekends, hols


def generate_rotation_schedule(
    members: list[str],
    start_date: str,
    weeks: int = 4,
    mode: str = "weekly",
    include_secondary: bool = True,
    holidays: list[str] | None = None,
    region_blocks: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate primary/secondary shifts in weekly, daily, or follow-the-sun mode."""
    clean_members = [str(m).strip() for m in (members or []) if str(m).strip()]
    if not clean_members:
        raise ValueError("members must be a non-empty list")
    mode_key = str(mode).strip().lower()
    if mode_key not in ROTATION_MODES:
        raise ValueError(f"Unsupported mode: {mode!r}. Expected one of {ROTATION_MODES}")
    wk_count = int(weeks)
    if wk_count < 1 or wk_count > 26:
        raise ValueError("weeks must be between 1 and 26")
    if include_secondary and len(clean_members) < 2:
        include_secondary = False

    start_d = _parse_date(start_date, "start_date")
    hol_set = {_parse_date(h, "holiday") for h in (holidays or [])}
    shifts: list[dict[str, Any]] = []
    shift_idx = 1

    if mode_key == "weekly":
        for w in range(wk_count):
            s_dt = datetime.combine(start_d + timedelta(days=w * 7), datetime.min.time(), tzinfo=timezone.utc)
            e_dt = s_dt + timedelta(days=7)
            primary = clean_members[w % len(clean_members)]
            secondary = clean_members[(w + 1) % len(clean_members)] if include_secondary else ""
            wknd, hols = _count_weekend_and_holidays(s_dt, e_dt, hol_set)
            shifts.append(
                {
                    "shift_id": f"SH-{shift_idx:03d}",
                    "region": "global",
                    "start": _fmt_utc(s_dt),
                    "end": _fmt_utc(e_dt),
                    "primary": primary,
                    "secondary": secondary,
                    "hours": 168.0,
                    "weekend_days": wknd,
                    "holiday_days": hols,
                }
            )
            shift_idx += 1
    elif mode_key == "daily":
        total_days = wk_count * 7
        for d in range(total_days):
            s_dt = datetime.combine(start_d + timedelta(days=d), datetime.min.time(), tzinfo=timezone.utc)
            e_dt = s_dt + timedelta(days=1)
            primary = clean_members[d % len(clean_members)]
            secondary = clean_members[(d + 1) % len(clean_members)] if include_secondary else ""
            wknd, hols = _count_weekend_and_holidays(s_dt, e_dt, hol_set)
            shifts.append(
                {
                    "shift_id": f"SH-{shift_idx:03d}",
                    "region": "global",
                    "start": _fmt_utc(s_dt),
                    "end": _fmt_utc(e_dt),
                    "primary": primary,
                    "secondary": secondary,
                    "hours": 24.0,
                    "weekend_days": wknd,
                    "holiday_days": hols,
                }
            )
            shift_idx += 1
    else:
        blocks = region_blocks or [
            {"region": "APAC", "start_hour_utc": 0, "duration_hours": 8, "members": clean_members},
            {"region": "EMEA", "start_hour_utc": 8, "duration_hours": 8, "members": clean_members[1:] + clean_members[:1]},
            {"region": "AMER", "start_hour_utc": 16, "duration_hours": 8, "members": clean_members[2:] + clean_members[:2]},
        ]
        total_days = wk_count * 7
        for d in range(total_days):
            base_dt = datetime.combine(start_d + timedelta(days=d), datetime.min.time(), tzinfo=timezone.utc)
            for blk in blocks:
                pool = [str(m).strip() for m in (blk.get("members") or clean_members) if str(m).strip()]
                if not pool:
                    raise ValueError(f"region block {blk.get('region')} has empty members list")
                sh = int(blk.get("start_hour_utc", 0))
                dur = float(blk.get("duration_hours", 8.0))
                s_dt = base_dt + timedelta(hours=sh)
                e_dt = s_dt + timedelta(hours=dur)
                week_rot = d // 7
                primary = pool[week_rot % len(pool)]
                secondary = pool[(week_rot + 1) % len(pool)] if include_secondary and len(pool) >= 2 else ""
                wknd, hols = _count_weekend_and_holidays(s_dt, e_dt, hol_set)
                shifts.append(
                    {
                        "shift_id": f"SH-{shift_idx:03d}",
                        "region": str(blk.get("region", "global")).strip(),
                        "start": _fmt_utc(s_dt),
                        "end": _fmt_utc(e_dt),
                        "primary": primary,
                        "secondary": secondary,
                        "hours": dur,
                        "weekend_days": wknd,
                        "holiday_days": hols,
                    }
                )
                shift_idx += 1

    return {
        "mode": mode_key,
        "start_date": start_d.isoformat(),
        "weeks": wk_count,
        "member_count": len(clean_members),
        "shift_count": len(shifts),
        "shifts": shifts,
    }


def apply_rotation_overrides(
    shifts: list[dict[str, Any]],
    overrides: list[dict[str, Any]] | None = None,
    ooo_windows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Apply overrides to a shift schedule and flag OOO or double-booking conflicts."""
    if not isinstance(shifts, list):
        raise ValueError("shifts must be a list")

    updated = [dict(s) for s in shifts]
    override_hits = 0

    for idx, ov in enumerate(overrides or []):
        if not isinstance(ov, dict):
            raise ValueError(f"overrides[{idx}] must be an object")
        target_id = str(ov.get("shift_id", "")).strip()
        replacement = str(ov.get("replacement", "")).strip()
        role = str(ov.get("role", "primary")).strip().lower()
        if role not in {"primary", "secondary"}:
            raise ValueError(f"overrides[{idx}].role must be 'primary' or 'secondary'")
        if not replacement:
            raise ValueError(f"overrides[{idx}].replacement must be non-empty")
        for shift in updated:
            if shift.get("shift_id") == target_id:
                shift[role] = replacement
                shift["overridden"] = True
                shift["override_reason"] = str(ov.get("reason", "manual override")).strip()
                override_hits += 1
                break

    conflicts: list[dict[str, Any]] = []
    ooo_parsed: list[tuple[str, datetime, datetime]] = []
    for idx, win in enumerate(ooo_windows or []):
        if not isinstance(win, dict):
            raise ValueError(f"ooo_windows[{idx}] must be an object")
        member = str(win.get("member", "")).strip()
        s_dt = _parse_iso_utc(win.get("start", ""), f"ooo_windows[{idx}].start")
        e_dt = _parse_iso_utc(win.get("end", ""), f"ooo_windows[{idx}].end")
        if e_dt <= s_dt:
            raise ValueError(f"ooo_windows[{idx}] end must be after start")
        ooo_parsed.append((member, s_dt, e_dt))

    parsed_shifts: list[tuple[dict[str, Any], datetime, datetime]] = []
    for shift in updated:
        s_dt = _parse_iso_utc(shift.get("start", ""), "shift.start")
        e_dt = _parse_iso_utc(shift.get("end", ""), "shift.end")
        parsed_shifts.append((shift, s_dt, e_dt))

        prim = str(shift.get("primary", "")).strip()
        sec = str(shift.get("secondary", "")).strip()
        if prim and sec and prim == sec:
            conflicts.append(
                {
                    "type": "self_backup",
                    "shift_id": shift.get("shift_id"),
                    "member": prim,
                    "detail": "primary and secondary responder are identical",
                }
            )
        for member, os_dt, oe_dt in ooo_parsed:
            if s_dt < oe_dt and e_dt > os_dt:
                if member == prim:
                    conflicts.append(
                        {
                            "type": "ooo_conflict",
                            "shift_id": shift.get("shift_id"),
                            "member": member,
                            "role": "primary",
                            "detail": f"{member} is OOO during shift {shift.get('shift_id')}",
                        }
                    )
                if member == sec:
                    conflicts.append(
                        {
                            "type": "ooo_conflict",
                            "shift_id": shift.get("shift_id"),
                            "member": member,
                            "role": "secondary",
                            "detail": f"{member} is OOO during secondary shift {shift.get('shift_id')}",
                        }
                    )

    for i in range(len(parsed_shifts)):
        sa, as_dt, ae_dt = parsed_shifts[i]
        for j in range(i + 1, len(parsed_shifts)):
            sb, bs_dt, be_dt = parsed_shifts[j]
            if as_dt < be_dt and ae_dt > bs_dt:
                if sa.get("primary") and sa.get("primary") == sb.get("primary"):
                    conflicts.append(
                        {
                            "type": "double_booked",
                            "shift_id": f"{sa.get('shift_id')}+{sb.get('shift_id')}",
                            "member": sa.get("primary"),
                            "detail": "member assigned primary on overlapping shifts",
                        }
                    )

    return {
        "overrides_applied": override_hits,
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
        "shifts": updated,
    }


def score_rotation_fairness(
    shifts: list[dict[str, Any]],
    holidays: list[str] | None = None,
) -> dict[str, Any]:
    """Score rotation fairness across members using hours, weekends, and holidays."""
    if not isinstance(shifts, list):
        raise ValueError("shifts must be a list")
    hol_set = {_parse_date(h, "holiday") for h in (holidays or [])}

    stats: dict[str, dict[str, float]] = {}
    for shift in shifts:
        s_dt = _parse_iso_utc(shift.get("start", ""), "shift.start")
        e_dt = _parse_iso_utc(shift.get("end", ""), "shift.end")
        hours = float(shift.get("hours", round((e_dt - s_dt).total_seconds() / 3600.0, 2)))
        wknd, hols = _count_weekend_and_holidays(s_dt, e_dt, hol_set)
        prim = str(shift.get("primary", "")).strip()
        if prim:
            row = stats.setdefault(prim, {"primary_shifts": 0.0, "primary_hours": 0.0, "weekend_days": 0.0, "holiday_days": 0.0})
            row["primary_shifts"] += 1.0
            row["primary_hours"] += hours
            row["weekend_days"] += float(shift.get("weekend_days", wknd))
            row["holiday_days"] += float(shift.get("holiday_days", hols))

    hours_list = [r["primary_hours"] for r in stats.values()]
    if not hours_list:
        return {"equity_score": 100.0, "fairness_tier": "balanced", "max_min_hour_spread": 0.0, "members": {}}

    avg_h = sum(hours_list) / len(hours_list)
    spread = max(hours_list) - min(hours_list)
    norm_spread = spread / max(1.0, avg_h)
    equity_score = round(max(0.0, 100.0 - norm_spread * 65.0), 1)
    tier = "balanced" if equity_score >= 85 else ("moderate_skew" if equity_score >= 65 else "imbalanced")

    return {
        "member_count": len(stats),
        "average_primary_hours": round(avg_h, 1),
        "max_min_hour_spread": round(spread, 1),
        "equity_score": equity_score,
        "fairness_tier": tier,
        "members": {
            k: {mk: round(mv, 1) for mk, mv in v.items()}
            for k, v in sorted(stats.items())
        },
    }


def export_rotation_ics(
    shifts: list[dict[str, Any]],
    calendar_name: str = "On-Call Rotation",
    organizer: str = "oncall@example.test",
) -> dict[str, Any]:
    """Export shifts as a clean RFC 5545 VCALENDAR/VEVENT block."""
    if not isinstance(shifts, list):
        raise ValueError("shifts must be a list")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SuperAI//oncall-rot-builder//EN",
        f"X-WR-CALNAME:{str(calendar_name).strip() or 'On-Call Rotation'}",
    ]
    for shift in shifts:
        s_dt = _parse_iso_utc(shift.get("start", ""), "shift.start")
        e_dt = _parse_iso_utc(shift.get("end", ""), "shift.end")
        sid = str(shift.get("shift_id", "SH-000")).strip()
        prim = str(shift.get("primary", "unassigned")).strip()
        sec = str(shift.get("secondary", "")).strip()
        region = str(shift.get("region", "global")).strip()
        summary = f"On-Call ({region}): {prim}" + (f" / backup: {sec}" if sec else "")
        uid_hash = hashlib.sha256(f"{sid}|{prim}|{_fmt_utc(s_dt)}".encode("utf-8")).hexdigest()[:10]
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{uid_hash}@example.test",
                f"DTSTAMP:{_fmt_ics_utc(s_dt)}",
                f"DTSTART:{_fmt_ics_utc(s_dt)}",
                f"DTEND:{_fmt_ics_utc(e_dt)}",
                f"SUMMARY:{summary}",
                f"ORGANIZER:mailto:{organizer}",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    ics_text = "\r\n".join(lines) + "\r\n"
    return {
        "calendar_name": calendar_name,
        "event_count": len(shifts),
        "ics": ics_text,
    }


TOOL_HANDLERS = {
    "generate_rotation_schedule": generate_rotation_schedule,
    "apply_rotation_overrides": apply_rotation_overrides,
    "score_rotation_fairness": score_rotation_fairness,
    "export_rotation_ics": export_rotation_ics,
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
    parser = argparse.ArgumentParser(description="Fair On-Call Rotation & Override Planner CLI")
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
