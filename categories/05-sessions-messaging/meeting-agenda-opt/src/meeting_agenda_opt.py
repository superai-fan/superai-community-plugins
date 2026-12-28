"""Meeting Agenda Opt: recurring-series overlap, fragmentation, async candidates, and hour savings."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-meeting-agenda-opt"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_series_overlap",
        "description": "Detect recurring meeting series sharing high attendee and topic overlap.",
        "parameters": {
            "type": "object",
            "properties": {
                "series": {"type": "array", "description": "Series objects with name, attendees, topics, duration_min, cadence_per_month."},
                "min_overlap": {"type": "number", "description": "Combined overlap threshold (default 0.45)."},
            },
            "required": ["series"],
        },
    },
    {
        "name": "measure_calendar_fragmentation",
        "description": "Measure daily calendar fragmentation, unusable short gaps, and remaining deep-focus hours.",
        "parameters": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "description": "Events with start_min and end_min (or HH:MM start/end)."},
                "workday_start_min": {"type": "integer", "description": "Workday start minute (default 540 = 09:00)."},
                "workday_end_min": {"type": "integer", "description": "Workday end minute (default 1080 = 18:00)."},
                "min_focus_min": {"type": "integer", "description": "Minimum gap counted as focus block (default 60)."},
            },
            "required": ["events"],
        },
    },
    {
        "name": "find_async_candidates",
        "description": "Flag recurring meetings suited for async written updates (status/FYI/round-robin syncs).",
        "parameters": {
            "type": "object",
            "properties": {"series": {"type": "array", "description": "Recurring meeting series objects."}},
            "required": ["series"],
        },
    },
    {
        "name": "plan_series_consolidation",
        "description": "Build merge/async recommendations and compute monthly attendee-hour savings.",
        "parameters": {
            "type": "object",
            "properties": {
                "series": {"type": "array", "description": "Recurring meeting series."},
                "min_overlap": {"type": "number", "description": "Overlap threshold for merging (default 0.50)."},
            },
            "required": ["series"],
        },
    },
    {
        "name": "render_consolidation_report",
        "description": "Render Markdown or JSON recurring-meeting optimization report.",
        "parameters": {
            "type": "object",
            "properties": {
                "series": {"type": "array", "description": "Recurring meeting series."},
                "events": {"type": "array", "description": "Optional sample day events for fragmentation analysis."},
                "min_overlap": {"type": "number", "description": "Overlap threshold (default 0.50)."},
                "format": {"type": "string", "enum": ["markdown", "json"], "description": "Output format."},
            },
            "required": ["series"],
        },
    },
]

_WORD_RE = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]{2}")
_ASYNC_RE = re.compile(r"(?:\b(?:status|update|round[\s-]?robin|fyi|sync|check[\s-]?in|standup|readout|report[\s-]?out|weekly\s+digest)\b|周报|状态同步|进度同步|例行汇报|通报|晨会)", re.IGNORECASE)
_DECISION_RE = re.compile(r"(?:\b(?:decision|design\s+review|retro|postmortem|architecture|1:1|interview|planning|negotiation)\b|评审|复盘|架构|决策|一对一|面试)", re.IGNORECASE)


def _jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def _norm_series(series: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(series, list) or not series:
        raise ValueError("series must be a non-empty list of objects.")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(series, start=1):
        if not isinstance(raw, dict):
            raise ValueError(f"series[{idx - 1}] must be an object.")
        name = str(raw.get("name") or raw.get("title") or f"Series-{idx}").strip()
        attendees = {str(a).strip().lower() for a in (raw.get("attendees") or []) if str(a).strip()}
        topic_list = raw.get("topics") or []
        topic_text = " ".join(str(t) for t in topic_list) + " " + name
        topics = {tok for tok in _WORD_RE.findall(topic_text.lower()) if len(tok) >= 2 and tok not in {"meeting", "weekly", "daily", "monthly", "team"}}
        dur = max(5.0, float(raw.get("duration_min") or 30.0))
        cadence = max(1.0, float(raw.get("cadence_per_month") or 4.0))
        att_count = len(attendees) or max(1, int(raw.get("attendee_count") or 1))
        monthly_hours = (dur / 60.0) * cadence * att_count
        out.append({
            "name": name,
            "attendees": attendees,
            "attendee_count": att_count,
            "topics": topics,
            "duration_min": dur,
            "cadence_per_month": cadence,
            "monthly_attendee_hours": round(monthly_hours, 2),
            "decision_density": raw.get("decision_density"),
            "notes": str(raw.get("notes") or ""),
        })
    return out


def detect_series_overlap(series: list[dict[str, Any]], min_overlap: float = 0.45) -> dict[str, Any]:
    items = _norm_series(series)
    pairs: list[dict[str, Any]] = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            att_sim = _jaccard(items[i]["attendees"], items[j]["attendees"])
            top_sim = _jaccard(items[i]["topics"], items[j]["topics"])
            combined = round(0.55 * att_sim + 0.45 * top_sim, 4)
            if combined >= min_overlap:
                pairs.append({
                    "series_left": items[i]["name"],
                    "series_right": items[j]["name"],
                    "combined_overlap": combined,
                    "attendee_overlap": round(att_sim, 4),
                    "topic_overlap": round(top_sim, 4),
                    "shared_topics": sorted(items[i]["topics"] & items[j]["topics"])[:5],
                })
    pairs.sort(key=lambda p: (-p["combined_overlap"], p["series_left"]))
    return {"series_count": len(items), "overlap_count": len(pairs), "overlap_pairs": pairs}


def _to_minutes(val: Any) -> int:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return int(val)
    if isinstance(val, str) and ":" in val:
        hh, mm = val.strip().split(":", 1)
        return int(hh) * 60 + int(mm)
    raise ValueError(f"Invalid event time: {val}")


def measure_calendar_fragmentation(
    events: list[dict[str, Any]],
    workday_start_min: int = 540,
    workday_end_min: int = 1080,
    min_focus_min: int = 60,
) -> dict[str, Any]:
    if not isinstance(events, list):
        raise ValueError("events must be a list.")
    start_day = int(workday_start_min)
    end_day = int(workday_end_min)
    if end_day <= start_day:
        raise ValueError("workday_end_min must exceed workday_start_min.")

    intervals: list[tuple[int, int]] = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        s = max(start_day, _to_minutes(ev.get("start_min", ev.get("start"))))
        e = min(end_day, _to_minutes(ev.get("end_min", ev.get("end"))))
        if e > s:
            intervals.append((s, e))
    intervals.sort()

    merged: list[tuple[int, int]] = []
    for s, e in intervals:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))

    gaps: list[int] = []
    cursor = start_day
    for s, e in merged:
        if s > cursor:
            gaps.append(s - cursor)
        cursor = max(cursor, e)
    if cursor < end_day:
        gaps.append(end_day - cursor)

    total_min = end_day - start_day
    meeting_min = sum(e - s for s, e in merged)
    focus_min = sum(g for g in gaps if g >= int(min_focus_min))
    short_gap_min = sum(g for g in gaps if g < int(min_focus_min))
    frag_score = round((1.0 - (focus_min / max(1, total_min - meeting_min))) * 100.0, 1) if total_min > meeting_min else 100.0
    return {
        "workday_hours": round(total_min / 60.0, 2),
        "meeting_hours": round(meeting_min / 60.0, 2),
        "focus_hours": round(focus_min / 60.0, 2),
        "fragmented_gap_min": short_gap_min,
        "gap_count": len(gaps),
        "focus_block_count": sum(1 for g in gaps if g >= int(min_focus_min)),
        "fragmentation_score": frag_score,
        "health": "healthy" if frag_score <= 25 else ("moderate" if frag_score <= 55 else "fragmented"),
    }


def find_async_candidates(series: list[dict[str, Any]]) -> dict[str, Any]:
    items = _norm_series(series)
    candidates: list[dict[str, Any]] = []
    for it in items:
        combined = f"{it['name']} {' '.join(it['topics'])} {it['notes']}"
        is_sync_like = bool(_ASYNC_RE.search(combined))
        is_decision = bool(_DECISION_RE.search(combined))
        low_dec = isinstance(it["decision_density"], (int, float)) and float(it["decision_density"]) < 0.25
        if (is_sync_like and not is_decision) or low_dec:
            reason = "low_decision_density" if low_dec else "status_update_series"
            candidates.append({
                "name": it["name"],
                "reason": reason,
                "monthly_attendee_hours": it["monthly_attendee_hours"],
                "est_savings_hours": round(it["monthly_attendee_hours"] * 0.70, 2),
            })
    return {
        "candidate_count": len(candidates),
        "total_est_savings_hours": round(sum(c["est_savings_hours"] for c in candidates), 2),
        "candidates": candidates,
    }


def plan_series_consolidation(series: list[dict[str, Any]], min_overlap: float = 0.50) -> dict[str, Any]:
    items = _norm_series(series)
    by_name = {it["name"]: it for it in items}
    overlaps = detect_series_overlap(series, min_overlap=min_overlap)
    async_info = find_async_candidates(series)

    actions: list[dict[str, Any]] = []
    consumed: set[str] = set()
    saved_hours = 0.0

    for pair in overlaps["overlap_pairs"]:
        left, right = pair["series_left"], pair["series_right"]
        if left in consumed or right in consumed:
            continue
        shorter = right if by_name[right]["monthly_attendee_hours"] <= by_name[left]["monthly_attendee_hours"] else left
        keeper = left if shorter == right else right
        saved = round(by_name[shorter]["monthly_attendee_hours"] * 0.60, 2)
        saved_hours += saved
        consumed.add(shorter)
        actions.append({
            "action": "merge_series",
            "source": shorter,
            "target": keeper,
            "overlap": pair["combined_overlap"],
            "est_monthly_hours_saved": saved,
        })

    for cand in async_info["candidates"]:
        if cand["name"] in consumed:
            continue
        consumed.add(cand["name"])
        saved_hours += cand["est_savings_hours"]
        actions.append({
            "action": "convert_to_async",
            "source": cand["name"],
            "target": "async_written_update",
            "reason": cand["reason"],
            "est_monthly_hours_saved": cand["est_savings_hours"],
        })

    total_before = sum(it["monthly_attendee_hours"] for it in items)
    return {
        "series_count": len(items),
        "action_count": len(actions),
        "monthly_hours_before": round(total_before, 2),
        "est_monthly_hours_saved": round(saved_hours, 2),
        "est_reduction_pct": round((saved_hours / max(0.1, total_before)) * 100.0, 1),
        "actions": actions,
    }


def render_consolidation_report(
    series: list[dict[str, Any]],
    events: list[dict[str, Any]] | None = None,
    min_overlap: float = 0.50,
    output_format: str = "markdown",
) -> dict[str, Any]:
    fmt = str(output_format or "markdown").strip().lower()
    if fmt not in {"markdown", "json"}:
        raise ValueError("format must be 'markdown' or 'json'.")
    plan = plan_series_consolidation(series, min_overlap=min_overlap)
    frag = measure_calendar_fragmentation(events) if events is not None else None
    payload = {"consolidation": plan, "fragmentation": frag}
    if fmt == "json":
        return {"format": "json", "report": payload}
    lines = [
        "# Meeting Consolidation Report",
        "",
        f"- **Series Analyzed**: {plan['series_count']}",
        f"- **Monthly Hours Before**: {plan['monthly_hours_before']}h",
        f"- **Estimated Savings**: {plan['est_monthly_hours_saved']}h/month ({plan['est_reduction_pct']}%)",
    ]
    if frag:
        lines.append(f"- **Calendar Fragmentation**: {frag['fragmentation_score']} (`{frag['health']}`, {frag['focus_hours']}h focus)")
    if plan["actions"]:
        lines.extend(["", "## Recommended Actions", ""])
        for act in plan["actions"]:
            lines.append(f"- `{act['action']}`: **{act['source']}** -> `{act['target']}` (saves {act['est_monthly_hours_saved']}h/mo)")
    return {"format": "markdown", "markdown": "\n".join(lines), "summary": payload}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    if not isinstance(params, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be a JSON object."}
    try:
        if name == "detect_series_overlap":
            res = detect_series_overlap(params.get("series", []), float(params.get("min_overlap", 0.45)))
        elif name == "measure_calendar_fragmentation":
            res = measure_calendar_fragmentation(
                params.get("events", []), int(params.get("workday_start_min", 540)),
                int(params.get("workday_end_min", 1080)), int(params.get("min_focus_min", 60)),
            )
        elif name == "find_async_candidates":
            res = find_async_candidates(params.get("series", []))
        elif name == "plan_series_consolidation":
            res = plan_series_consolidation(params.get("series", []), float(params.get("min_overlap", 0.50)))
        elif name == "render_consolidation_report":
            res = render_consolidation_report(params.get("series", []), params.get("events"), float(params.get("min_overlap", 0.50)), params.get("format", "markdown"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Meeting Agenda Opt CLI")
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
