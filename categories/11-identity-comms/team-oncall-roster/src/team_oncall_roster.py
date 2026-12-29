"""Team On-Call Roster — timezone-aware rotation generator, swap resolver, escalation & exporter."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

PLUGIN_ID = "superai-team-oncall-roster"

_OFFSET_RE = re.compile(r"^([+-])(\d{2}):(\d{2})$")
_BUILTIN_TZ_OFFSETS: dict[str, int] = {
    "UTC": 0,
    "GMT": 0,
    "Z": 0,
    "ASIA/SHANGHAI": 8 * 60,
    "ASIA/SINGAPORE": 8 * 60,
    "ASIA/TOKYO": 9 * 60,
    "ASIA/SEOUL": 9 * 60,
    "ASIA/HONG_KONG": 8 * 60,
    "ASIA/TAIPEI": 8 * 60,
    "EUROPE/LONDON": 0,
    "EUROPE/BERLIN": 60,
    "EUROPE/PARIS": 60,
    "AMERICA/NEW_YORK": -5 * 60,
    "AMERICA/CHICAGO": -6 * 60,
    "AMERICA/LOS_ANGELES": -8 * 60,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_oncall_schedule",
        "description": "Generate a timezone-aware daily or weekly rotating on-call schedule.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "members": {"type": "array"},
                "start_date": {"type": "string", "description": "ISO date YYYY-MM-DD"},
                "cadence": {"type": "string", "enum": ["daily", "weekly"], "default": "weekly"},
                "shift_count": {"type": "integer", "minimum": 1, "maximum": 104, "default": 4},
                "timezone": {"type": "string", "default": "UTC"},
                "handoff_hour": {"type": "integer", "minimum": 0, "maximum": 23, "default": 9},
                "include_backup": {"type": "boolean", "default": True},
            },
            "required": ["members", "start_date"],
        },
    },
    {
        "name": "resolve_swaps_and_overrides",
        "description": "Apply holiday overrides and shift swaps to a schedule with audit logs and fatigue warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shifts": {"type": "array", "items": {"type": "object"}},
                "holiday_overrides": {"type": "array", "items": {"type": "object"}},
                "swaps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["shifts"],
        },
    },
    {
        "name": "build_escalation_chain",
        "description": "Build a tiered L1/L2/L3 escalation chain for a shift or ISO timestamp.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shifts": {"type": "array", "items": {"type": "object"}},
                "shift_index": {"type": "integer", "minimum": 0},
                "at_time": {"type": "string"},
                "fallback_contact": {"type": "string", "default": "engineering-manager"},
                "ack_minutes": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["shifts"],
        },
    },
    {
        "name": "export_roster",
        "description": "Export an on-call schedule to Markdown table or RFC-5545 ICS calendar format.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "On-Call Roster"},
                "shifts": {"type": "array", "items": {"type": "object"}},
                "output_format": {"type": "string", "enum": ["markdown", "ics"], "default": "markdown"},
                "timezone": {"type": "string", "default": "UTC"},
            },
            "required": ["shifts"],
        },
    },
]


def _resolve_tz(tz_name: str) -> tuple[dt.tzinfo, str]:
    raw = (tz_name or "UTC").strip()
    m = _OFFSET_RE.match(raw)
    if m:
        sign = 1 if m.group(1) == "+" else -1
        hours = int(m.group(2))
        minutes = int(m.group(3))
        if hours > 14 or minutes >= 60:
            raise ValueError(f"Invalid UTC offset timezone: {tz_name!r}")
        return dt.timezone(dt.timedelta(minutes=sign * (hours * 60 + minutes))), raw
    if raw.upper() in ("UTC", "GMT", "Z"):
        return dt.timezone.utc, "UTC"
    try:
        return ZoneInfo(raw), raw
    except (ZoneInfoNotFoundError, ValueError):
        key = raw.upper()
        if key in _BUILTIN_TZ_OFFSETS:
            mins = _BUILTIN_TZ_OFFSETS[key]
            return dt.timezone(dt.timedelta(minutes=mins)), raw
        raise ValueError(f"Unknown timezone: {tz_name!r}")


def _normalize_member(entry: Any) -> dict[str, str]:
    if isinstance(entry, str):
        handle = entry.strip()
        if not handle:
            raise ValueError("Member name must be non-empty")
        return {"name": handle, "handle": handle.lower().replace(" ", ".")}
    if isinstance(entry, dict):
        name = str(entry.get("name") or entry.get("handle") or "").strip()
        handle = str(entry.get("handle") or name.lower().replace(" ", ".")).strip()
        if not name:
            raise ValueError("Member object must include 'name' or 'handle'")
        out = {"name": name, "handle": handle}
        if entry.get("role"):
            out["role"] = str(entry["role"]).strip()
        return out
    raise ValueError("Each member must be a string or object")


def generate_oncall_schedule(
    members: list[Any],
    start_date: str,
    *,
    cadence: str = "weekly",
    shift_count: int = 4,
    timezone: str = "UTC",
    handoff_hour: int = 9,
    include_backup: bool = True,
) -> dict[str, Any]:
    if not isinstance(members, list) or not members:
        raise ValueError("members must be a non-empty list")
    cad = cadence.strip().lower()
    if cad not in ("daily", "weekly"):
        raise ValueError(f"Unsupported cadence {cadence!r}; expected 'daily' or 'weekly'")
    if not (1 <= int(shift_count) <= 104):
        raise ValueError("shift_count must be between 1 and 104")
    if not (0 <= int(handoff_hour) <= 23):
        raise ValueError("handoff_hour must be between 0 and 23")

    try:
        base_date = dt.date.fromisoformat(start_date.strip())
    except ValueError as exc:
        raise ValueError(f"start_date must be ISO YYYY-MM-DD: {start_date!r}") from exc

    tz, tz_label = _resolve_tz(timezone)
    norm_members = [_normalize_member(m) for m in members]
    step = dt.timedelta(days=1 if cad == "daily" else 7)
    cursor = dt.datetime(base_date.year, base_date.month, base_date.day, int(handoff_hour), 0, tzinfo=tz)

    shifts: list[dict[str, Any]] = []
    for idx in range(int(shift_count)):
        end_dt = cursor + step
        primary = norm_members[idx % len(norm_members)]
        backup = norm_members[(idx + 1) % len(norm_members)] if (include_backup and len(norm_members) > 1) else None
        shifts.append({
            "shift_index": idx,
            "start": cursor.isoformat(),
            "end": end_dt.isoformat(),
            "date": cursor.date().isoformat(),
            "primary": primary["handle"],
            "primary_name": primary["name"],
            "backup": backup["handle"] if backup else None,
            "backup_name": backup["name"] if backup else None,
            "override_reason": None,
        })
        cursor = end_dt

    return {
        "timezone": tz_label,
        "cadence": cad,
        "member_count": len(norm_members),
        "shift_count": len(shifts),
        "shifts": shifts,
    }


def _fatigue_warnings(shifts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    warnings: list[dict[str, Any]] = []
    for i in range(1, len(shifts)):
        prev_p = shifts[i - 1].get("primary")
        curr_p = shifts[i].get("primary")
        if prev_p and curr_p and prev_p == curr_p:
            warnings.append({
                "type": "consecutive_primary",
                "member": curr_p,
                "shift_indices": [shifts[i - 1].get("shift_index", i - 1), shifts[i].get("shift_index", i)],
                "message": f"{curr_p} is assigned primary on consecutive shifts",
            })
    return warnings


def resolve_swaps_and_overrides(
    shifts: list[dict[str, Any]],
    *,
    holiday_overrides: list[dict[str, Any]] | None = None,
    swaps: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if not isinstance(shifts, list) or not shifts:
        raise ValueError("shifts must be a non-empty list")
    updated = [dict(s) for s in shifts]
    audit: list[dict[str, Any]] = []

    for ov in holiday_overrides or []:
        if not isinstance(ov, dict):
            continue
        target_date = str(ov.get("date") or "").strip()
        replacement = str(ov.get("primary") or "").strip()
        reason = str(ov.get("reason") or "holiday override").strip()
        if not target_date or not replacement:
            raise ValueError("Each holiday_override requires 'date' and 'primary'")
        matched = False
        for s in updated:
            s_start = str(s.get("start", ""))[:10]
            s_end = str(s.get("end", ""))[:10]
            if s.get("date") == target_date or (s_start <= target_date < s_end):
                old_p = s.get("primary")
                s["primary"] = replacement
                s["primary_name"] = str(ov.get("primary_name") or replacement)
                s["override_reason"] = reason
                audit.append({
                    "action": "holiday_override",
                    "shift_index": s.get("shift_index"),
                    "from": old_p,
                    "to": replacement,
                    "reason": reason,
                })
                matched = True
        if not matched:
            audit.append({"action": "holiday_override_unmatched", "date": target_date, "reason": reason})

    for sw in swaps or []:
        if not isinstance(sw, dict):
            continue
        if "shift_a" in sw and "shift_b" in sw:
            ia = int(sw["shift_a"])
            ib = int(sw["shift_b"])
            if not (0 <= ia < len(updated) and 0 <= ib < len(updated)):
                raise ValueError(f"Swap shift index out of bounds: {ia}, {ib}")
            a, b = updated[ia], updated[ib]
            a["primary"], b["primary"] = b.get("primary"), a.get("primary")
            a["primary_name"], b["primary_name"] = b.get("primary_name"), a.get("primary_name")
            reason = str(sw.get("reason") or "shift swap").strip()
            a["override_reason"] = reason
            b["override_reason"] = reason
            audit.append({"action": "swap", "shift_a": ia, "shift_b": ib, "reason": reason})
        elif "shift_index" in sw and "new_primary" in sw:
            idx = int(sw["shift_index"])
            if not (0 <= idx < len(updated)):
                raise ValueError(f"Swap shift_index out of bounds: {idx}")
            old_p = updated[idx].get("primary")
            new_p = str(sw["new_primary"]).strip()
            if not new_p:
                raise ValueError("new_primary must be non-empty")
            updated[idx]["primary"] = new_p
            updated[idx]["primary_name"] = str(sw.get("new_primary_name") or new_p)
            updated[idx]["override_reason"] = str(sw.get("reason") or "direct handoff")
            audit.append({"action": "reassign", "shift_index": idx, "from": old_p, "to": new_p})
        else:
            raise ValueError("Swap entry requires (shift_a, shift_b) or (shift_index, new_primary)")

    warnings = _fatigue_warnings(updated)
    return {
        "shift_count": len(updated),
        "audit_log": audit,
        "warnings": warnings,
        "shifts": updated,
    }


def build_escalation_chain(
    shifts: list[dict[str, Any]],
    *,
    shift_index: int | None = None,
    at_time: str | None = None,
    fallback_contact: str = "engineering-manager",
    ack_minutes: list[int] | None = None,
) -> dict[str, Any]:
    if not isinstance(shifts, list) or not shifts:
        raise ValueError("shifts must be a non-empty list")
    selected: dict[str, Any] | None = None
    if shift_index is not None:
        idx = int(shift_index)
        if not (0 <= idx < len(shifts)):
            raise ValueError(f"shift_index {idx} out of bounds")
        selected = shifts[idx]
    elif at_time:
        target = dt.datetime.fromisoformat(at_time.strip().replace("Z", "+00:00"))
        for s in shifts:
            st = dt.datetime.fromisoformat(str(s["start"]).replace("Z", "+00:00"))
            en = dt.datetime.fromisoformat(str(s["end"]).replace("Z", "+00:00"))
            if st <= target < en:
                selected = s
                break
        if selected is None:
            raise ValueError(f"No shift covers timestamp {at_time!r}")
    else:
        selected = shifts[0]

    timeouts = ack_minutes if ack_minutes and len(ack_minutes) >= 3 else [5, 15, 30]
    levels: list[dict[str, Any]] = [
        {"level": "L1", "responder": selected.get("primary"), "ack_timeout_minutes": int(timeouts[0])},
    ]
    if selected.get("backup"):
        levels.append({"level": "L2", "responder": selected.get("backup"), "ack_timeout_minutes": int(timeouts[1])})
    else:
        levels.append({"level": "L2", "responder": fallback_contact, "ack_timeout_minutes": int(timeouts[1])})
    levels.append({"level": "L3", "responder": fallback_contact, "ack_timeout_minutes": int(timeouts[2])})

    return {
        "shift_index": selected.get("shift_index"),
        "window_start": selected.get("start"),
        "window_end": selected.get("end"),
        "levels": levels,
    }


def _ics_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", r"\;").replace(",", r"\,").replace("\n", r"\n")


def _to_ics_utc(iso_str: str) -> str:
    parsed = dt.datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def export_roster(
    shifts: list[dict[str, Any]],
    *,
    title: str = "On-Call Roster",
    output_format: str = "markdown",
    timezone: str = "UTC",
) -> dict[str, Any]:
    if not isinstance(shifts, list) or not shifts:
        raise ValueError("shifts must be a non-empty list")
    fmt = output_format.strip().lower()
    if fmt == "markdown":
        lines = [
            f"# {title.strip() or 'On-Call Roster'}",
            "",
            f"- Timezone: `{timezone}`",
            f"- Shifts: {len(shifts)}",
            "",
            "| # | Start | End | Primary | Backup | Note |",
            "|---:|---|---|---|---|---|",
        ]
        for s in shifts:
            idx = s.get("shift_index", 0)
            lines.append(
                f"| {idx} | `{s.get('start', '')}` | `{s.get('end', '')}` | "
                f"`{s.get('primary', '')}` | `{s.get('backup') or '-'}` | "
                f"{s.get('override_reason') or ''} |"
            )
        content = "\n".join(lines) + "\n"
    elif fmt == "ics":
        lines = [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//SuperAI//Team On-Call Roster//EN",
            "CALSCALE:GREGORIAN",
            f"X-WR-CALNAME:{_ics_escape(title.strip() or 'On-Call Roster')}",
        ]
        for s in shifts:
            idx = s.get("shift_index", 0)
            primary = str(s.get("primary", ""))
            backup = str(s.get("backup") or "none")
            note = str(s.get("override_reason") or "Scheduled rotation")
            lines.extend([
                "BEGIN:VEVENT",
                f"UID:oncall-{idx}-{_to_ics_utc(str(s['start']))}@example.com",
                f"DTSTART:{_to_ics_utc(str(s['start']))}",
                f"DTEND:{_to_ics_utc(str(s['end']))}",
                f"SUMMARY:{_ics_escape(f'On-Call: {primary}')}",
                f"DESCRIPTION:{_ics_escape(f'Primary: {primary}; Backup: {backup}; Note: {note}')}",
                "END:VEVENT",
            ])
        lines.append("END:VCALENDAR")
        content = "\r\n".join(lines) + "\r\n"
    else:
        raise ValueError(f"Unsupported output_format: {output_format!r}")

    return {
        "output_format": fmt,
        "shift_count": len(shifts),
        "content": content,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "generate_oncall_schedule":
            return {
                "ok": True,
                "result": generate_oncall_schedule(
                    members=args["members"],
                    start_date=str(args["start_date"]),
                    cadence=str(args.get("cadence", "weekly")),
                    shift_count=int(args.get("shift_count", 4)),
                    timezone=str(args.get("timezone", "UTC")),
                    handoff_hour=int(args.get("handoff_hour", 9)),
                    include_backup=bool(args.get("include_backup", True)),
                ),
            }
        if tool_name == "resolve_swaps_and_overrides":
            return {
                "ok": True,
                "result": resolve_swaps_and_overrides(
                    shifts=args["shifts"],
                    holiday_overrides=args.get("holiday_overrides"),
                    swaps=args.get("swaps"),
                ),
            }
        if tool_name == "build_escalation_chain":
            return {
                "ok": True,
                "result": build_escalation_chain(
                    shifts=args["shifts"],
                    shift_index=args.get("shift_index"),
                    at_time=args.get("at_time"),
                    fallback_contact=str(args.get("fallback_contact", "engineering-manager")),
                    ack_minutes=args.get("ack_minutes"),
                ),
            }
        if tool_name == "export_roster":
            return {
                "ok": True,
                "result": export_roster(
                    shifts=args["shifts"],
                    title=str(args.get("title", "On-Call Roster")),
                    output_format=str(args.get("output_format", "markdown")),
                    timezone=str(args.get("timezone", "UTC")),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Team On-Call Roster CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON --args: {exc}"}, ensure_ascii=False))
        return 1
    out = handle_tool(parsed.tool, args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
