"""Pure-stdlib multi-region recurring-meeting timezone fairness optimizer."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-ics-attendee-opt"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_meeting_slot",
        "description": "Score a candidate UTC hour across all attendees' local timezones.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "attendees": {"type": "array", "items": {"type": "object"}},
                "hour_utc": {"type": "integer", "minimum": 0, "maximum": 23},
            },
            "required": ["attendees", "hour_utc"],
        },
    },
    {
        "name": "find_best_single_slot",
        "description": "Evaluate all 24 UTC hours and return the lowest-pain fixed meeting slot.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "attendees": {"type": "array", "items": {"type": "object"}},
                "max_individual_pain": {"type": "number"},
            },
            "required": ["attendees"],
        },
    },
    {
        "name": "build_rotation_schedule",
        "description": "Build a rotating multi-week UTC schedule that minimizes chronic off-hours pain.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "attendees": {"type": "array", "items": {"type": "object"}},
                "weeks": {"type": "integer", "minimum": 1, "maximum": 26},
            },
            "required": ["attendees"],
        },
    },
    {
        "name": "audit_pain_distribution",
        "description": "Measure cumulative pain spread, chronic late-night flags, and Gini equity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "attendees": {"type": "array", "items": {"type": "object"}},
                "schedule_hours_utc": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["attendees", "schedule_hours_utc"],
        },
    },
    {
        "name": "render_fairness_markdown",
        "description": "Render a concise Markdown rotation calendar and regional fairness table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "attendees": {"type": "array", "items": {"type": "object"}},
                "weeks": {"type": "integer", "minimum": 1, "maximum": 26},
                "title": {"type": "string"},
            },
            "required": ["attendees"],
        },
    },
]


def _hour_pain(local_hour: int) -> tuple[float, str]:
    hr = local_hour % 24
    if 9 <= hr <= 16:
        return 0.0, "core"
    if hr in {8, 17}:
        return 1.0, "stretch"
    if hr in {7, 18, 19, 20}:
        return 3.0, "off_hours"
    if hr in {6, 21}:
        return 5.0, "late_early"
    return 10.0, "graveyard"


def _normalize_attendees(attendees: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(attendees, list) or not attendees:
        raise ValueError("attendees must be a non-empty list")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, att in enumerate(attendees):
        if not isinstance(att, dict):
            raise ValueError(f"attendees[{idx}] must be an object")
        name = str(att.get("name", f"member-{idx + 1}")).strip()
        if not name or name in seen:
            raise ValueError(f"attendees[{idx}] requires a unique non-empty 'name'")
        seen.add(name)
        tz = int(att.get("tz_offset", 0))
        if not (-12 <= tz <= 14):
            raise ValueError(f"attendees[{idx}] tz_offset must be within -12..14")
        weight = int(att.get("weight", 1))
        if weight <= 0:
            raise ValueError(f"attendees[{idx}] weight must be positive")
        out.append({"name": name, "tz_offset": tz, "weight": weight})
    return out


def _gini(values: list[float]) -> float:
    n = len(values)
    total = sum(values)
    if n == 0 or total == 0:
        return 0.0
    ordered = sorted(values)
    weighted = sum((i + 1) * v for i, v in enumerate(ordered))
    return round(max(0.0, (2.0 * weighted) / (n * total) - (n + 1.0) / n), 4)


def score_meeting_slot(attendees: list[dict[str, Any]], hour_utc: int) -> dict[str, Any]:
    """Compute per-attendee local hour, comfort tier, and aggregate pain for a UTC slot."""
    norm = _normalize_attendees(attendees)
    hr = int(hour_utc) % 24
    details: list[dict[str, Any]] = []
    total_pain = 0.0
    max_pain = 0.0
    graveyard_count = 0

    for att in norm:
        local_hr = (hr + att["tz_offset"]) % 24
        base_pain, tier = _hour_pain(local_hr)
        weighted = base_pain * att["weight"]
        total_pain += weighted
        max_pain = max(max_pain, base_pain)
        if tier == "graveyard":
            graveyard_count += 1
        details.append({
            "name": att["name"],
            "local_hour": local_hr,
            "tier": tier,
            "pain": base_pain,
            "weighted_pain": weighted,
        })

    return {
        "hour_utc": hr,
        "total_pain": round(total_pain, 2),
        "max_individual_pain": max_pain,
        "graveyard_count": graveyard_count,
        "attendees": details,
    }


def find_best_single_slot(
    attendees: list[dict[str, Any]],
    max_individual_pain: float | None = None,
) -> dict[str, Any]:
    """Evaluate all 24 UTC hours and rank the fairest single fixed meeting slots."""
    candidates = [score_meeting_slot(attendees, h) for h in range(24)]
    if max_individual_pain is not None:
        filtered = [c for c in candidates if c["max_individual_pain"] <= float(max_individual_pain)]
    else:
        filtered = candidates
    pool = filtered if filtered else candidates
    pool.sort(key=lambda c: (c["graveyard_count"], c["max_individual_pain"], c["total_pain"], c["hour_utc"]))
    best = pool[0]
    return {
        "best_hour_utc": best["hour_utc"],
        "meets_pain_cap": bool(filtered) if max_individual_pain is not None else True,
        "best_slot": best,
        "top_slots": pool[:3],
    }


def build_rotation_schedule(
    attendees: list[dict[str, Any]],
    weeks: int = 4,
) -> dict[str, Any]:
    """Build a multi-week rotating schedule balancing cumulative pain across attendees."""
    norm = _normalize_attendees(attendees)
    wk_count = int(weeks)
    if not (1 <= wk_count <= 26):
        raise ValueError("weeks must be between 1 and 26")

    cumulative: dict[str, float] = {a["name"]: 0.0 for a in norm}
    all_slots = [score_meeting_slot(attendees, h) for h in range(24)]
    schedule: list[dict[str, Any]] = []
    last_hour: int | None = None

    for week in range(1, wk_count + 1):
        best_slot: dict[str, Any] | None = None
        best_obj: tuple[float, float, float, int] | None = None
        for slot in all_slots:
            if last_hour is not None and slot["hour_utc"] == last_hour and len(norm) > 1:
                continue
            projected = [
                cumulative[d["name"]] + d["pain"]
                for d in slot["attendees"]
            ]
            spread = max(projected) - min(projected)
            max_proj = max(projected)
            obj = (spread, max_proj, slot["total_pain"], slot["hour_utc"])
            if best_obj is None or obj < best_obj:
                best_obj = obj
                best_slot = slot

        chosen = best_slot if best_slot is not None else all_slots[0]
        last_hour = chosen["hour_utc"]
        for d in chosen["attendees"]:
            cumulative[d["name"]] += d["pain"]
        schedule.append({
            "week": week,
            "hour_utc": chosen["hour_utc"],
            "total_pain": chosen["total_pain"],
            "local_hours": {d["name"]: f"{d['local_hour']:02d}:00 ({d['tier']})" for d in chosen["attendees"]},
        })

    equity = audit_pain_distribution(attendees, [s["hour_utc"] for s in schedule])
    return {
        "weeks": wk_count,
        "distinct_hours_used": len({s["hour_utc"] for s in schedule}),
        "equity_gini": equity["gini"],
        "cumulative_pain": {k: round(v, 2) for k, v in sorted(cumulative.items())},
        "schedule": schedule,
    }


def audit_pain_distribution(
    attendees: list[dict[str, Any]],
    schedule_hours_utc: list[int],
) -> dict[str, Any]:
    """Audit cumulative pain, graveyard counts, and Gini equity over a meeting series."""
    norm = _normalize_attendees(attendees)
    if not isinstance(schedule_hours_utc, list) or not schedule_hours_utc:
        raise ValueError("schedule_hours_utc must be a non-empty list")

    cum_pain: dict[str, float] = {a["name"]: 0.0 for a in norm}
    graveyards: dict[str, int] = {a["name"]: 0 for a in norm}
    for hr in schedule_hours_utc:
        slot = score_meeting_slot(attendees, int(hr))
        for d in slot["attendees"]:
            cum_pain[d["name"]] += d["pain"]
            if d["tier"] == "graveyard":
                graveyards[d["name"]] += 1

    vals = list(cum_pain.values())
    gini = _gini(vals)
    spread = round(max(vals) - min(vals), 2) if vals else 0.0
    chronic = [name for name, cnt in sorted(graveyards.items()) if cnt >= max(2, len(schedule_hours_utc) // 2)]
    return {
        "meetings_analyzed": len(schedule_hours_utc),
        "gini": gini,
        "pain_spread": spread,
        "fair": gini <= 0.25 and not chronic,
        "chronic_burden_attendees": chronic,
        "cumulative_pain": dict(sorted(cum_pain.items())),
        "graveyard_counts": dict(sorted(graveyards.items())),
    }


def render_fairness_markdown(
    attendees: list[dict[str, Any]],
    weeks: int = 4,
    title: str = "Meeting Timezone Rotation",
) -> dict[str, Any]:
    """Export a concise Markdown rotation schedule and cumulative pain summary."""
    rot = build_rotation_schedule(attendees, weeks=weeks)
    lines = [
        f"# {title}",
        "",
        f"- Weeks: {rot['weeks']} | Distinct UTC Hours: {rot['distinct_hours_used']} | Equity Gini: {rot['equity_gini']}",
        "",
        "| Week | UTC Hour | Total Pain | Local Times |",
        "| ---: | ---: | ---: | --- |",
    ]
    for row in rot["schedule"]:
        lt_txt = ", ".join(f"{k}: {v}" for k, v in row["local_hours"].items())
        lines.append(f"| {row['week']} | {row['hour_utc']:02d}:00 | {row['total_pain']} | {lt_txt} |")
    return {"format": "markdown", "content": "\n".join(lines), "weeks": rot["weeks"]}


_HANDLERS = {
    "score_meeting_slot": score_meeting_slot,
    "find_best_single_slot": find_best_single_slot,
    "build_rotation_schedule": build_rotation_schedule,
    "audit_pain_distribution": audit_pain_distribution,
    "render_fairness_markdown": render_fairness_markdown,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with structured ok/error envelopes."""
    if name not in _HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        payload = args if args is not None else {}
        if not isinstance(payload, dict):
            raise ValueError("Tool args must be a JSON object")
        result = _HANDLERS[name](**payload)
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (TypeError, ValueError, KeyError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-region meeting timezone fairness optimizer")
    parser.add_argument("--list-tools", action="store_true", help="Print available tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object arguments for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "tool": ns.tool, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(ns.tool, parsed)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
