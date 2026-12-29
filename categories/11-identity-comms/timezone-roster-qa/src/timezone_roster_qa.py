"""Pure-stdlib follow-the-sun distributed team handoff and timezone roster analyzer."""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

PLUGIN_ID = "superai-timezone-roster-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_overlap_matrix",
        "description": "Compute pairwise working-hour overlap hours across distributed regional hubs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "regions": {"type": "array", "items": {"type": "object"}},
                "ref_date": {"type": "string"},
            },
            "required": ["regions"],
        },
    },
    {
        "name": "audit_handoff_lag",
        "description": "Detect 24-hour relay coverage gaps and handoff overlap buffers across regions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "regions": {"type": "array", "items": {"type": "object"}},
                "ref_date": {"type": "string"},
            },
            "required": ["regions"],
        },
    },
    {
        "name": "measure_inconvenient_equity",
        "description": "Measure early/late inconvenient-hour meeting burden and fairness CV across attendees.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "meetings": {"type": "array", "items": {"type": "object"}},
                "attendees": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["meetings", "attendees"],
        },
    },
    {
        "name": "detect_holiday_collisions",
        "description": "Detect regional holiday collisions and coverage risk for a target date.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "regions": {"type": "array", "items": {"type": "object"}},
                "target_date": {"type": "string"},
            },
            "required": ["regions", "target_date"],
        },
    },
    {
        "name": "suggest_follow_the_sun_rotation",
        "description": "Build an ordered follow-the-sun baton sequence with UTC shift windows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "regions": {"type": "array", "items": {"type": "object"}},
                "ref_date": {"type": "string"},
            },
            "required": ["regions"],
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


def _parse_hhmm(val: str) -> time:
    parts = str(val).strip().split(":")
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        raise ValueError(f"Invalid HH:MM time: {val!r}")
    return time(int(parts[0]), int(parts[1]))


def _parse_iso(ts: str) -> datetime:
    dt = datetime.fromisoformat(str(ts).strip().replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _region_utc_intervals(regions: list[dict[str, Any]], ref_date: str) -> list[dict[str, Any]]:
    if not isinstance(regions, list) or not regions:
        raise ValueError("regions must be a non-empty list")
    d = date.fromisoformat(str(ref_date).strip()[:10])
    out: list[dict[str, Any]] = []
    for idx, reg in enumerate(regions):
        name = str(reg.get("name", f"R{idx + 1}")).strip()
        tz_name = str(reg.get("timezone", "UTC")).strip()
        tz = _get_zone(tz_name)
        ws = _parse_hhmm(str(reg.get("work_start", "09:00")))
        we = _parse_hhmm(str(reg.get("work_end", "18:00")))
        s_local = datetime.combine(d, ws, tzinfo=tz)
        e_local = datetime.combine(d, we, tzinfo=tz)
        if e_local <= s_local:
            e_local += timedelta(days=1)
        s_utc = s_local.astimezone(timezone.utc)
        e_utc = e_local.astimezone(timezone.utc)
        out.append({
            "name": name,
            "timezone": tz_name,
            "start_utc": s_utc,
            "end_utc": e_utc,
            "start_min": (s_utc.hour * 60 + s_utc.minute),
            "duration_min": int((e_utc - s_utc).total_seconds() // 60),
        })
    return out


def _covered_minute_flags(interval: dict[str, Any]) -> list[bool]:
    flags = [False] * 1440
    start = interval["start_min"]
    for offset in range(min(1440, interval["duration_min"])):
        flags[(start + offset) % 1440] = True
    return flags


def compute_overlap_matrix(regions: list[dict[str, Any]], ref_date: str = "2026-12-26") -> dict[str, Any]:
    """Compute pairwise working-hour overlap matrix across regional hubs."""
    items = _region_utc_intervals(regions, ref_date)
    flags_map = {it["name"]: _covered_minute_flags(it) for it in items}
    matrix: dict[str, dict[str, float]] = {}
    isolated: list[str] = []

    for a in items:
        row: dict[str, float] = {}
        has_partner = False
        for b in items:
            shared = sum(1 for m in range(1440) if flags_map[a["name"]][m] and flags_map[b["name"]][m])
            hours = round(shared / 60.0, 2)
            row[b["name"]] = hours
            if a["name"] != b["name"] and hours > 0:
                has_partner = True
        matrix[a["name"]] = row
        if len(items) > 1 and not has_partner:
            isolated.append(a["name"])

    return {"ref_date": ref_date, "region_count": len(items), "isolated_regions": isolated, "matrix": matrix}


def audit_handoff_lag(regions: list[dict[str, Any]], ref_date: str = "2026-12-26") -> dict[str, Any]:
    """Audit the 24-hour follow-the-sun relay for gaps and overlap buffers."""
    items = _region_utc_intervals(regions, ref_date)
    minute_counts = [0] * 1440
    for it in items:
        flags = _covered_minute_flags(it)
        for m in range(1440):
            if flags[m]:
                minute_counts[m] += 1

    uncovered = sum(1 for c in minute_counts if c == 0)
    overlapping = sum(1 for c in minute_counts if c >= 2)
    gaps: list[dict[str, Any]] = []
    m = 0
    while m < 1440:
        if minute_counts[m] != 0:
            m += 1
            continue
        start = m
        while m < 1440 and minute_counts[m] == 0:
            m += 1
        gaps.append({
            "start_utc": f"{start // 60:02d}:{start % 60:02d}",
            "end_utc": f"{(m % 1440) // 60:02d}:{(m % 1440) % 60:02d}",
            "gap_minutes": m - start,
        })

    if len(gaps) >= 2 and gaps[0]["start_utc"] == "00:00" and gaps[-1]["end_utc"] == "00:00":
        merged_gap = {
            "start_utc": gaps[-1]["start_utc"],
            "end_utc": gaps[0]["end_utc"],
            "gap_minutes": gaps[-1]["gap_minutes"] + gaps[0]["gap_minutes"],
        }
        gaps = [merged_gap] + gaps[1:-1]

    return {
        "ref_date": ref_date,
        "covered_hours": round((1440 - uncovered) / 60.0, 2),
        "coverage_pct": round(((1440 - uncovered) / 1440.0) * 100.0, 1),
        "overlap_hours": round(overlapping / 60.0, 2),
        "gap_count": len(gaps),
        "gaps": gaps,
        "follow_the_sun_ready": uncovered == 0,
    }


def measure_inconvenient_equity(meetings: list[dict[str, Any]], attendees: list[dict[str, Any]]) -> dict[str, Any]:
    """Measure early (<08:00) and late (>=19:00) meeting burden across attendees."""
    if not isinstance(meetings, list) or not isinstance(attendees, list) or not attendees:
        raise ValueError("meetings must be a list and attendees must be a non-empty list")

    stats: dict[str, dict[str, int]] = {}
    for att in attendees:
        name = str(att.get("name", "member")).strip()
        tz = _get_zone(str(att.get("timezone", "UTC")))
        early = late = total_inconv = 0
        for mtg in meetings:
            if not isinstance(mtg, dict):
                continue
            dt = _parse_iso(str(mtg["start"])).astimezone(tz)
            if dt.hour < 8:
                early += 1
                total_inconv += 1
            elif dt.hour >= 19:
                late += 1
                total_inconv += 1
        stats[name] = {"early_hits": early, "late_hits": late, "inconvenient_total": total_inconv}

    totals = [v["inconvenient_total"] for v in stats.values()]
    mean = sum(totals) / len(totals)
    std = math.sqrt(sum((x - mean) ** 2 for x in totals) / len(totals))
    cv = round((std / mean) if mean > 0 else 0.0, 3)

    return {
        "meeting_count": len(meetings),
        "attendee_count": len(attendees),
        "imbalance_cv": cv,
        "equitable": cv <= 0.35,
        "stats": stats,
    }


def detect_holiday_collisions(regions: list[dict[str, Any]], target_date: str) -> dict[str, Any]:
    """Check whether target_date collides with regional holiday lists."""
    if not isinstance(regions, list) or not regions:
        raise ValueError("regions must be a non-empty list")
    day_key = str(target_date or "").strip()[:10]
    date.fromisoformat(day_key)

    impacted: list[str] = []
    available: list[str] = []
    for reg in regions:
        name = str(reg.get("name", "region")).strip()
        hols = {str(h).strip()[:10] for h in (reg.get("holidays") or [])}
        if day_key in hols:
            impacted.append(name)
        else:
            available.append(name)

    if not available:
        risk = "critical"
    elif len(available) == 1 and len(regions) > 1:
        risk = "high"
    elif impacted:
        risk = "medium"
    else:
        risk = "none"

    return {
        "target_date": day_key,
        "impacted_regions": impacted,
        "available_regions": available,
        "collision_count": len(impacted),
        "coverage_risk": risk,
    }


def suggest_follow_the_sun_rotation(regions: list[dict[str, Any]], ref_date: str = "2026-12-26") -> dict[str, Any]:
    """Order hubs around the UTC clock to form a follow-the-sun baton sequence."""
    items = _region_utc_intervals(regions, ref_date)
    items.sort(key=lambda x: x["start_min"])
    baton = [
        {
            "order": idx + 1,
            "region": it["name"],
            "timezone": it["timezone"],
            "start_utc": f"{it['start_min'] // 60:02d}:{it['start_min'] % 60:02d}",
            "end_utc": f"{((it['start_min'] + it['duration_min']) % 1440) // 60:02d}:{((it['start_min'] + it['duration_min']) % 1440) % 60:02d}",
            "duration_hours": round(it["duration_min"] / 60.0, 2),
        }
        for idx, it in enumerate(items)
    ]
    lag = audit_handoff_lag(regions, ref_date=ref_date)
    return {"ref_date": ref_date, "baton_sequence": baton, "coverage_pct": lag["coverage_pct"], "gaps": lag["gaps"]}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "compute_overlap_matrix":
            res = compute_overlap_matrix(args["regions"], str(args.get("ref_date", "2026-12-26")))
        elif tool_name == "audit_handoff_lag":
            res = audit_handoff_lag(args["regions"], str(args.get("ref_date", "2026-12-26")))
        elif tool_name == "measure_inconvenient_equity":
            res = measure_inconvenient_equity(args["meetings"], args["attendees"])
        elif tool_name == "detect_holiday_collisions":
            res = detect_holiday_collisions(args["regions"], args["target_date"])
        elif tool_name == "suggest_follow_the_sun_rotation":
            res = suggest_follow_the_sun_rotation(args["regions"], str(args.get("ref_date", "2026-12-26")))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Follow-the-sun roster QA analyzer")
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
