"""Meeting Rhythm QA: maker focus blocks, role-based density, fatigue streaks, and rebalance tips."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import sys
from typing import Any

PLUGIN_ID = "superai-meeting-rhythm-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_maker_blocks",
        "description": "Compute longest uninterrupted maker block, deep-work blocks, and fragmented-hour ratio for a schedule day.",
        "parameters": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "description": "Event objects with start/end (HH:MM or minutes)."},
                "workday_start_min": {"type": "integer", "description": "Day start minute (default 540 = 09:00)."},
                "workday_end_min": {"type": "integer", "description": "Day end minute (default 1080 = 18:00)."},
                "deep_block_min": {"type": "integer", "description": "Threshold for uninterrupted maker block (default 90)."},
            },
            "required": ["events"],
        },
    },
    {
        "name": "compute_role_density",
        "description": "Aggregate weekly meeting density by role and flag overloaded makers vs managers.",
        "parameters": {
            "type": "object",
            "properties": {
                "members": {"type": "array", "description": "Member dicts with name, role, weekly_meeting_hours, optional weekly_work_hours."},
            },
            "required": ["members"],
        },
    },
    {
        "name": "detect_meeting_streaks",
        "description": "Detect back-to-back meeting streaks with short recovery gaps and lunch-window overlaps.",
        "parameters": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "description": "Event objects with start/end."},
                "max_gap_min": {"type": "integer", "description": "Max gap treated as back-to-back (default 5)."},
                "streak_warn_min": {"type": "integer", "description": "Total streak minutes triggering warning (default 120)."},
            },
            "required": ["events"],
        },
    },
    {
        "name": "suggest_rebalance_tips",
        "description": "Generate concrete calendar rebalance tips from daily events and optional role member stats.",
        "parameters": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "description": "Daily meeting events."},
                "members": {"type": "array", "description": "Optional team member load stats."},
            },
            "required": ["events"],
        },
    },
    {
        "name": "render_rhythm_report",
        "description": "Render combined Markdown or JSON team meeting-rhythm health report.",
        "parameters": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "description": "Daily meeting events."},
                "members": {"type": "array", "description": "Optional member load list."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["events"],
        },
    },
]

_ROLE_MAX_DENSITY: dict[str, float] = {
    "engineer": 0.25, "maker": 0.25, "ic": 0.25, "designer": 0.30, "researcher": 0.30,
    "qa": 0.30, "pm": 0.50, "lead": 0.45, "manager": 0.60, "director": 0.65,
}


def _to_min(val: Any) -> int:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return int(val)
    if isinstance(val, str) and ":" in val:
        hh, mm = val.strip().split(":", 1)
        return int(hh) * 60 + int(mm)
    raise ValueError(f"Invalid time value: {val}")


def _sorted_intervals(events: list[dict[str, Any]], lo: int = 0, hi: int = 1440) -> list[tuple[int, int]]:
    if not isinstance(events, list):
        raise ValueError("events must be a list.")
    raw: list[tuple[int, int]] = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        s = max(lo, _to_min(ev.get("start_min", ev.get("start"))))
        e = min(hi, _to_min(ev.get("end_min", ev.get("end"))))
        if e > s:
            raw.append((s, e))
    raw.sort()
    return raw


def _merge(intervals: list[tuple[int, int]]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for s, e in intervals:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    return merged


def audit_maker_blocks(
    events: list[dict[str, Any]],
    workday_start_min: int = 540,
    workday_end_min: int = 1080,
    deep_block_min: int = 90,
) -> dict[str, Any]:
    lo, hi = int(workday_start_min), int(workday_end_min)
    if hi <= lo:
        raise ValueError("workday_end_min must exceed workday_start_min.")
    merged = _merge(_sorted_intervals(events, lo, hi))
    gaps: list[int] = []
    cursor = lo
    for s, e in merged:
        if s > cursor:
            gaps.append(s - cursor)
        cursor = max(cursor, e)
    if cursor < hi:
        gaps.append(hi - cursor)

    total_day = hi - lo
    meeting_min = sum(e - s for s, e in merged)
    open_min = max(0, total_day - meeting_min)
    longest_block = max(gaps, default=0)
    deep_blocks = [g for g in gaps if g >= int(deep_block_min)]
    frag_min = sum(g for g in gaps if g < int(deep_block_min))
    frag_ratio = round(frag_min / open_min, 4) if open_min > 0 else 1.0
    health = "healthy" if longest_block >= 120 and frag_ratio <= 0.3 else ("strained" if longest_block < 60 or frag_ratio > 0.6 else "moderate")

    return {
        "meeting_min": meeting_min,
        "meeting_density": round(meeting_min / total_day, 4),
        "longest_maker_block_min": longest_block,
        "deep_block_count": len(deep_blocks),
        "deep_work_hours": round(sum(deep_blocks) / 60.0, 2),
        "fragmented_min": frag_min,
        "fragmented_ratio": frag_ratio,
        "maker_health": health,
    }


def compute_role_density(members: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(members, list) or not members:
        raise ValueError("members must be a non-empty list.")
    by_role: dict[str, list[float]] = defaultdict(list)
    details: list[dict[str, Any]] = []
    overloaded = 0

    for idx, raw in enumerate(members, start=1):
        if not isinstance(raw, dict):
            continue
        name = str(raw.get("name") or f"Member-{idx}").strip()
        role = str(raw.get("role") or "engineer").strip().lower()
        meet_h = max(0.0, float(raw.get("weekly_meeting_hours") or 0.0))
        work_h = max(1.0, float(raw.get("weekly_work_hours") or 40.0))
        density = round(min(1.0, meet_h / work_h), 4)
        cap = _ROLE_MAX_DENSITY.get(role, 0.35)
        is_over = density > cap
        if is_over:
            overloaded += 1
        by_role[role].append(density)
        details.append({
            "name": name, "role": role, "weekly_meeting_hours": meet_h,
            "density": density, "target_max_density": cap, "overloaded": is_over,
        })

    role_summary = {
        role: {"count": len(vals), "avg_density": round(sum(vals) / len(vals), 4), "target_max": _ROLE_MAX_DENSITY.get(role, 0.35)}
        for role, vals in sorted(by_role.items())
    }
    return {
        "member_count": len(details),
        "overloaded_count": overloaded,
        "by_role": role_summary,
        "members": details,
    }


def detect_meeting_streaks(
    events: list[dict[str, Any]],
    max_gap_min: int = 5,
    streak_warn_min: int = 120,
) -> dict[str, Any]:
    intervals = _sorted_intervals(events)
    if not intervals:
        return {"streak_count": 0, "longest_streak_min": 0, "lunch_overlap": False, "streaks": []}

    streaks: list[dict[str, Any]] = []
    cur_start, cur_end, cur_count = intervals[0][0], intervals[0][1], 1
    for s, e in intervals[1:]:
        if s - cur_end <= int(max_gap_min):
            cur_end = max(cur_end, e)
            cur_count += 1
        else:
            if cur_count >= 2 and (cur_end - cur_start) >= int(streak_warn_min):
                streaks.append({"start_min": cur_start, "end_min": cur_end, "duration_min": cur_end - cur_start, "meeting_count": cur_count})
            cur_start, cur_end, cur_count = s, e, 1
    if cur_count >= 2 and (cur_end - cur_start) >= int(streak_warn_min):
        streaks.append({"start_min": cur_start, "end_min": cur_end, "duration_min": cur_end - cur_start, "meeting_count": cur_count})

    lunch_overlap = any(s < 780 and e > 720 for s, e in intervals)
    longest = max((st["duration_min"] for st in streaks), default=0)
    return {
        "streak_count": len(streaks),
        "longest_streak_min": longest,
        "lunch_overlap": lunch_overlap,
        "streaks": streaks,
    }


def suggest_rebalance_tips(
    events: list[dict[str, Any]],
    members: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    blocks = audit_maker_blocks(events)
    streaks = detect_meeting_streaks(events)
    tips: list[dict[str, str]] = []
    if blocks["longest_maker_block_min"] < 90:
        tips.append({"area": "maker_blocks", "priority": "high", "tip": "Cluster syncs together to restore at least one 90-minute uninterrupted maker block."})
    if blocks["fragmented_ratio"] > 0.45:
        tips.append({"area": "fragmentation", "priority": "high", "tip": "Consolidate scattered short meetings into adjacent morning or afternoon office-hour windows."})
    if streaks["streak_count"] > 0:
        tips.append({"area": "fatigue_streaks", "priority": "medium", "tip": "Insert 10-minute buffers or shorten 60m meetings to 50m to break back-to-back streaks."})
    if streaks["lunch_overlap"]:
        tips.append({"area": "lunch_protection", "priority": "medium", "tip": "Move recurring syncs out of the 12:00-13:00 lunch block."})
    if members:
        role_info = compute_role_density(members)
        if role_info["overloaded_count"] > 0:
            over_names = ", ".join(m["name"] for m in role_info["members"] if m["overloaded"])[:60]
            tips.append({"area": "role_overload", "priority": "high", "tip": f"Rebalance or make optional recurring invites for overloaded members: {over_names}."})
    if not tips:
        tips.append({"area": "maintenance", "priority": "low", "tip": "Calendar rhythm looks healthy; preserve current quiet-block norms."})
    return {"tip_count": len(tips), "tips": tips}


def render_rhythm_report(
    events: list[dict[str, Any]],
    members: list[dict[str, Any]] | None = None,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    blocks = audit_maker_blocks(events)
    streaks = detect_meeting_streaks(events)
    role_info = compute_role_density(members) if members else None
    tips = suggest_rebalance_tips(events, members=members)
    payload = {"maker_blocks": blocks, "streaks": streaks, "role_density": role_info, "tips": tips}
    if fmt == "json":
        return {"format": "json", "report": payload}
    lines = [
        "# Team Meeting Rhythm Report",
        "",
        f"- **Maker Health**: `{blocks['maker_health']}` (longest block {blocks['longest_maker_block_min']}m)",
        f"- **Fragmented Ratio**: {round(blocks['fragmented_ratio'] * 100, 1)}% ({blocks['deep_work_hours']}h deep work)",
        f"- **Back-to-Back Streaks**: {streaks['streak_count']} (lunch overlap: {streaks['lunch_overlap']})",
    ]
    if role_info:
        lines.append(f"- **Overloaded Members**: {role_info['overloaded_count']}/{role_info['member_count']}")
    lines.extend(["", "## Rebalance Tips", ""])
    for t in tips["tips"]:
        lines.append(f"- [{t['priority'].upper()}] `{t['area']}`: {t['tip']}")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "audit_maker_blocks":
            res = audit_maker_blocks(
                params.get("events", []), int(params.get("workday_start_min", 540)),
                int(params.get("workday_end_min", 1080)), int(params.get("deep_block_min", 90)),
            )
        elif name == "compute_role_density":
            res = compute_role_density(params.get("members", []))
        elif name == "detect_meeting_streaks":
            res = detect_meeting_streaks(params.get("events", []), int(params.get("max_gap_min", 5)), int(params.get("streak_warn_min", 120)))
        elif name == "suggest_rebalance_tips":
            res = suggest_rebalance_tips(params.get("events", []), params.get("members"))
        elif name == "render_rhythm_report":
            res = render_rhythm_report(params.get("events", []), params.get("members"), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Meeting Rhythm QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
