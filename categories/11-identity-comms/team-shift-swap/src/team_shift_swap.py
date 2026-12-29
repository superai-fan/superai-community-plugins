"""Pure-stdlib on-call and support shift-swap fairness, rest-gap, and handoff validator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

PLUGIN_ID = "superai-team-shift-swap"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_schedule_fairness",
        "description": "Validate rest gaps, overlaps, consecutive-day streaks, and equity across shifts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shifts": {"type": "array", "items": {"type": "object"}},
                "min_rest_hours": {"type": "number"},
                "max_consecutive_days": {"type": "integer"},
                "holidays": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["shifts"],
        },
    },
    {
        "name": "validate_shift_swap",
        "description": "Validate a two-way shift swap against rest gaps, overlaps, streaks, and PTO.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shifts": {"type": "array", "items": {"type": "object"}},
                "shift_a_id": {"type": "string"},
                "shift_b_id": {"type": "string"},
                "min_rest_hours": {"type": "number"},
                "max_consecutive_days": {"type": "integer"},
                "pto_windows": {"type": "object"},
            },
            "required": ["shifts", "shift_a_id", "shift_b_id"],
        },
    },
    {
        "name": "propose_conflict_free_swaps",
        "description": "Rank conflict-free candidate responders to cover a target shift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shifts": {"type": "array", "items": {"type": "object"}},
                "target_shift_id": {"type": "string"},
                "candidates": {"type": "array", "items": {"type": "string"}},
                "min_rest_hours": {"type": "number"},
                "max_consecutive_days": {"type": "integer"},
                "pto_windows": {"type": "object"},
            },
            "required": ["shifts", "target_shift_id", "candidates"],
        },
    },
    {
        "name": "compute_equity_report",
        "description": "Compute hours, weekend shifts, holiday shifts, and CV equity metrics per responder.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shifts": {"type": "array", "items": {"type": "object"}},
                "holidays": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["shifts"],
        },
    },
    {
        "name": "check_timezone_handoff",
        "description": "Evaluate local comfort hours for a cross-timezone shift handoff.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shift_start": {"type": "string"},
                "shift_end": {"type": "string"},
                "from_tz": {"type": "string"},
                "to_tz": {"type": "string"},
            },
            "required": ["shift_start", "shift_end", "from_tz", "to_tz"],
        },
    },
]


def _parse_iso(ts: str) -> datetime:
    dt = datetime.fromisoformat(str(ts).strip().replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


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


def _norm_shifts(shifts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(shifts, list) or not shifts:
        raise ValueError("shifts must be a non-empty list")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(shifts):
        sid = str(raw.get("id", f"s{idx + 1}")).strip()
        if sid in seen:
            raise ValueError(f"Duplicate shift id: {sid!r}")
        seen.add(sid)
        who = str(raw.get("responder", "")).strip()
        if not who:
            raise ValueError(f"Shift '{sid}' requires a non-empty responder")
        s_dt = _parse_iso(str(raw["start"]))
        e_dt = _parse_iso(str(raw["end"]))
        if e_dt <= s_dt:
            raise ValueError(f"Shift '{sid}' end must be after start")
        out.append({"id": sid, "responder": who, "start": s_dt, "end": e_dt})
    return out


def _max_consecutive_streak(days: set[date]) -> int:
    if not days:
        return 0
    ordered = sorted(days)
    best = cur = 1
    for i in range(1, len(ordered)):
        if (ordered[i] - ordered[i - 1]).days == 1:
            cur += 1
            best = max(best, cur)
        else:
            cur = 1
    return best


def compute_equity_report(shifts: list[dict[str, Any]], holidays: list[str] | None = None) -> dict[str, Any]:
    """Compute hours, shift counts, weekend/holiday burden, and CV fairness index."""
    norm = _norm_shifts(shifts)
    hol_set = {str(h).strip()[:10] for h in (holidays or []) if str(h).strip()}
    stats: dict[str, dict[str, Any]] = {}

    for sh in norm:
        entry = stats.setdefault(sh["responder"], {"shifts": 0, "hours": 0.0, "weekend_shifts": 0, "holiday_shifts": 0})
        entry["shifts"] += 1
        entry["hours"] += (sh["end"] - sh["start"]).total_seconds() / 3600.0
        if sh["start"].weekday() >= 5:
            entry["weekend_shifts"] += 1
        if sh["start"].strftime("%Y-%m-%d") in hol_set:
            entry["holiday_shifts"] += 1

    hours_list = [v["hours"] for v in stats.values()]
    for v in stats.values():
        v["hours"] = round(v["hours"], 2)
    mean_h = sum(hours_list) / len(hours_list)
    std_h = math.sqrt(sum((h - mean_h) ** 2 for h in hours_list) / len(hours_list))
    cv = round((std_h / mean_h) if mean_h > 0 else 0.0, 3)

    return {
        "responder_count": len(stats),
        "mean_hours": round(mean_h, 2),
        "imbalance_cv": cv,
        "fair": cv <= 0.25,
        "stats": dict(sorted(stats.items())),
    }


def validate_schedule_fairness(
    shifts: list[dict[str, Any]],
    min_rest_hours: float = 11.0,
    max_consecutive_days: int = 5,
    holidays: list[str] | None = None,
) -> dict[str, Any]:
    """Check double-bookings, minimum rest gaps, consecutive-day streaks, and equity."""
    norm = _norm_shifts(shifts)
    by_person: dict[str, list[dict[str, Any]]] = {}
    for sh in norm:
        by_person.setdefault(sh["responder"], []).append(sh)

    violations: list[dict[str, Any]] = []
    for person, p_shifts in sorted(by_person.items()):
        p_shifts.sort(key=lambda s: (s["start"], s["end"]))
        work_days: set[date] = set()
        for idx, sh in enumerate(p_shifts):
            work_days.add(sh["start"].date())
            if idx == 0:
                continue
            prev = p_shifts[idx - 1]
            if sh["start"] < prev["end"]:
                violations.append({
                    "severity": "critical",
                    "code": "OVERLAPPING_SHIFT",
                    "responder": person,
                    "shift_ids": [prev["id"], sh["id"]],
                    "message": f"{person} has overlapping shifts '{prev['id']}' and '{sh['id']}'",
                })
            else:
                gap_h = (sh["start"] - prev["end"]).total_seconds() / 3600.0
                if gap_h < float(min_rest_hours):
                    violations.append({
                        "severity": "high",
                        "code": "INSUFFICIENT_REST",
                        "responder": person,
                        "shift_ids": [prev["id"], sh["id"]],
                        "rest_hours": round(gap_h, 2),
                        "message": f"{person} has only {gap_h:.1f}h rest (< {min_rest_hours}h) between '{prev['id']}' and '{sh['id']}'",
                    })
        streak = _max_consecutive_streak(work_days)
        if streak > int(max_consecutive_days):
            violations.append({
                "severity": "medium",
                "code": "CONSECUTIVE_DAYS_EXCEEDED",
                "responder": person,
                "streak_days": streak,
                "message": f"{person} works {streak} consecutive days (> {max_consecutive_days})",
            })

    equity = compute_equity_report(shifts, holidays=holidays)
    return {
        "valid": not violations,
        "violation_count": len(violations),
        "violations": violations,
        "equity": equity,
    }


def _check_pto_conflict(responder: str, sh_start: datetime, sh_end: datetime, pto_windows: dict[str, list[dict[str, str]]] | None) -> bool:
    if not isinstance(pto_windows, dict):
        return False
    for win in pto_windows.get(responder, []) or []:
        ws = _parse_iso(str(win["start"]))
        we = _parse_iso(str(win["end"]))
        if sh_start < we and sh_end > ws:
            return True
    return False


def validate_shift_swap(
    shifts: list[dict[str, Any]],
    shift_a_id: str,
    shift_b_id: str,
    min_rest_hours: float = 11.0,
    max_consecutive_days: int = 5,
    pto_windows: dict[str, list[dict[str, str]]] | None = None,
) -> dict[str, Any]:
    """Validate a two-way swap between shift_a_id and shift_b_id."""
    if shift_a_id == shift_b_id:
        raise ValueError("shift_a_id and shift_b_id must differ")
    swapped = [dict(s) for s in shifts]
    by_id = {str(s.get("id")): s for s in swapped}
    if shift_a_id not in by_id or shift_b_id not in by_id:
        raise ValueError("One or both shift IDs were not found")

    a_old = by_id[shift_a_id]["responder"]
    b_old = by_id[shift_b_id]["responder"]
    by_id[shift_a_id]["responder"] = b_old
    by_id[shift_b_id]["responder"] = a_old

    pto_hits: list[str] = []
    for sid in (shift_a_id, shift_b_id):
        s_obj = by_id[sid]
        if _check_pto_conflict(str(s_obj["responder"]), _parse_iso(str(s_obj["start"])), _parse_iso(str(s_obj["end"])), pto_windows):
            pto_hits.append(f"{s_obj['responder']} has PTO during shift '{sid}'")

    check = validate_schedule_fairness(swapped, min_rest_hours=min_rest_hours, max_consecutive_days=max_consecutive_days)
    approved = check["valid"] and not pto_hits
    return {
        "approved": approved,
        "swapped_pair": {shift_a_id: f"{a_old} -> {b_old}", shift_b_id: f"{b_old} -> {a_old}"},
        "pto_conflicts": pto_hits,
        "violations": check["violations"],
        "equity_after": check["equity"],
    }


def propose_conflict_free_swaps(
    shifts: list[dict[str, Any]],
    target_shift_id: str,
    candidates: list[str],
    min_rest_hours: float = 11.0,
    max_consecutive_days: int = 5,
    pto_windows: dict[str, list[dict[str, str]]] | None = None,
) -> dict[str, Any]:
    """Rank conflict-free candidate responders to cover target_shift_id."""
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("candidates must be a non-empty list")
    target = next((s for s in shifts if str(s.get("id")) == target_shift_id), None)
    if target is None:
        raise ValueError(f"Target shift '{target_shift_id}' not found")
    t_start = _parse_iso(str(target["start"]))
    t_end = _parse_iso(str(target["end"]))
    current_owner = str(target["responder"])

    options: list[dict[str, Any]] = []
    for cand in candidates:
        who = str(cand).strip()
        if not who or who == current_owner:
            continue
        if _check_pto_conflict(who, t_start, t_end, pto_windows):
            continue
        trial = [dict(s) for s in shifts]
        for s in trial:
            if str(s.get("id")) == target_shift_id:
                s["responder"] = who
        check = validate_schedule_fairness(trial, min_rest_hours=min_rest_hours, max_consecutive_days=max_consecutive_days)
        if check["valid"]:
            eq = check["equity"]["stats"].get(who, {"hours": 0.0, "weekend_shifts": 0})
            options.append({
                "candidate": who,
                "hours_after": eq["hours"],
                "weekend_shifts_after": eq["weekend_shifts"],
                "imbalance_cv_after": check["equity"]["imbalance_cv"],
            })

    options.sort(key=lambda x: (x["imbalance_cv_after"], x["hours_after"], x["weekend_shifts_after"], x["candidate"]))
    return {"target_shift_id": target_shift_id, "current_owner": current_owner, "valid_option_count": len(options), "options": options}


def check_timezone_handoff(shift_start: str, shift_end: str, from_tz: str, to_tz: str) -> dict[str, Any]:
    """Evaluate local comfort hours for outgoing and incoming responders at handoff."""
    s_utc = _parse_iso(shift_start)
    e_utc = _parse_iso(shift_end)
    if e_utc <= s_utc:
        raise ValueError("shift_end must be after shift_start")
    f_zone = _get_zone(from_tz)
    t_zone = _get_zone(to_tz)
    from_local = s_utc.astimezone(f_zone)
    to_local = e_utc.astimezone(t_zone)
    from_ok = 7 <= from_local.hour <= 22
    to_ok = 7 <= to_local.hour <= 22
    return {
        "from_tz": from_tz,
        "to_tz": to_tz,
        "handoff_start_local": from_local.isoformat(),
        "handoff_end_local": to_local.isoformat(),
        "from_comfortable": from_ok,
        "to_comfortable": to_ok,
        "friendly_handoff": from_ok and to_ok,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_schedule_fairness":
            res = validate_schedule_fairness(
                args["shifts"],
                float(args.get("min_rest_hours", 11.0)),
                int(args.get("max_consecutive_days", 5)),
                args.get("holidays"),
            )
        elif tool_name == "validate_shift_swap":
            res = validate_shift_swap(
                args["shifts"],
                args["shift_a_id"],
                args["shift_b_id"],
                float(args.get("min_rest_hours", 11.0)),
                int(args.get("max_consecutive_days", 5)),
                args.get("pto_windows"),
            )
        elif tool_name == "propose_conflict_free_swaps":
            res = propose_conflict_free_swaps(
                args["shifts"],
                args["target_shift_id"],
                args["candidates"],
                float(args.get("min_rest_hours", 11.0)),
                int(args.get("max_consecutive_days", 5)),
                args.get("pto_windows"),
            )
        elif tool_name == "compute_equity_report":
            res = compute_equity_report(args["shifts"], args.get("holidays"))
        elif tool_name == "check_timezone_handoff":
            res = check_timezone_handoff(args["shift_start"], args["shift_end"], args["from_tz"], args["to_tz"])
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Team shift-swap fairness validator")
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
