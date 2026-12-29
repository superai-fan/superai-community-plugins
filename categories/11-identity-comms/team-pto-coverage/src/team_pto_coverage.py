"""Pure-stdlib leave/PTO overlap and specialty-coverage analyzer."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from typing import Any

PLUGIN_ID = "superai-team-pto-coverage"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_daily_coverage",
        "description": "Compute daily active headcount per skill and minimum-staffing breaches across a date range.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "roster": {"type": "array", "items": {"type": "object"}},
                "approved_pto": {"type": "array", "items": {"type": "object"}},
                "min_coverage": {"type": "object"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
            },
            "required": ["roster", "approved_pto", "min_coverage", "start_date", "end_date"],
        },
    },
    {
        "name": "detect_spof_dates",
        "description": "Identify single-point-of-failure (1 remaining) and zero-coverage dates per skill.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "roster": {"type": "array", "items": {"type": "object"}},
                "approved_pto": {"type": "array", "items": {"type": "object"}},
                "min_coverage": {"type": "object"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
            },
            "required": ["roster", "approved_pto", "min_coverage", "start_date", "end_date"],
        },
    },
    {
        "name": "plan_pto_approvals",
        "description": "Process pending leave requests into approved vs deferred without violating minimums.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "roster": {"type": "array", "items": {"type": "object"}},
                "approved_pto": {"type": "array", "items": {"type": "object"}},
                "pending_requests": {"type": "array", "items": {"type": "object"}},
                "min_coverage": {"type": "object"},
            },
            "required": ["roster", "pending_requests", "min_coverage"],
        },
    },
    {
        "name": "compute_skill_buffer",
        "description": "Calculate bus-factor headroom and redundancy tier for each specialty skill.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "roster": {"type": "array", "items": {"type": "object"}},
                "min_coverage": {"type": "object"},
            },
            "required": ["roster", "min_coverage"],
        },
    },
    {
        "name": "render_coverage_markdown",
        "description": "Export a concise Markdown PTO coverage and SPOF risk report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "roster": {"type": "array", "items": {"type": "object"}},
                "approved_pto": {"type": "array", "items": {"type": "object"}},
                "min_coverage": {"type": "object"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "title": {"type": "string"},
            },
            "required": ["roster", "approved_pto", "min_coverage", "start_date", "end_date"],
        },
    },
]


def _parse_date(text: str) -> date:
    return date.fromisoformat(str(text).strip())


def _daterange(start_d: date, end_d: date) -> list[date]:
    if start_d > end_d:
        raise ValueError("start_date must be on or before end_date")
    days: list[date] = []
    cur = start_d
    while cur <= end_d:
        days.append(cur)
        cur += timedelta(days=1)
    return days


def _normalize_roster(roster: list[dict[str, Any]]) -> dict[str, set[str]]:
    if not isinstance(roster, list) or not roster:
        raise ValueError("roster must be a non-empty list")
    out: dict[str, set[str]] = {}
    for idx, member in enumerate(roster):
        if not isinstance(member, dict):
            raise ValueError(f"roster[{idx}] must be an object")
        name = str(member.get("name", "")).strip().lower()
        if not name:
            raise ValueError(f"roster[{idx}] requires non-empty 'name'")
        out[name] = {str(s).strip().lower() for s in (member.get("skills") or []) if str(s).strip()}
    return out


def _normalize_pto(pto_list: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(pto_list or []):
        name = str(item.get("name", "")).strip().lower()
        if not name:
            raise ValueError(f"PTO item {idx} requires non-empty 'name'")
        s = _parse_date(item["start_date"])
        e = _parse_date(item["end_date"])
        if s > e:
            raise ValueError(f"PTO item {idx} start_date after end_date")
        out.append({
            "id": str(item.get("id", f"PTO-{idx + 1}")),
            "name": name,
            "start": s,
            "end": e,
            "priority": int(item.get("priority", 1)),
            "submitted_day": int(item.get("submitted_day", idx)),
        })
    return out


def _normalize_mins(min_coverage: dict[str, Any]) -> dict[str, int]:
    if not isinstance(min_coverage, dict) or not min_coverage:
        raise ValueError("min_coverage must be a non-empty object")
    out: dict[str, int] = {}
    for skill, val in min_coverage.items():
        iv = int(val)
        if iv < 0:
            raise ValueError(f"min_coverage for '{skill}' cannot be negative")
        out[str(skill).strip().lower()] = iv
    return out


def _absent_on(day: date, pto_rows: list[dict[str, Any]]) -> set[str]:
    return {p["name"] for p in pto_rows if p["start"] <= day <= p["end"]}


def analyze_daily_coverage(
    roster: list[dict[str, Any]],
    approved_pto: list[dict[str, Any]],
    min_coverage: dict[str, Any],
    start_date: str,
    end_date: str,
) -> dict[str, Any]:
    """Compute per-date active headcount per skill and flag minimum staffing breaches."""
    rmap = _normalize_roster(roster)
    pto = _normalize_pto(approved_pto)
    mins = _normalize_mins(min_coverage)
    days = _daterange(_parse_date(start_date), _parse_date(end_date))

    daily_rows: list[dict[str, Any]] = []
    breach_count = 0
    for day in days:
        absent = _absent_on(day, pto)
        counts: dict[str, int] = {}
        day_breaches: list[str] = []
        for skill, req in sorted(mins.items()):
            active = sum(1 for name, skills in rmap.items() if name not in absent and skill in skills)
            counts[skill] = active
            if active < req:
                day_breaches.append(f"{skill} ({active}/{req})")
        if day_breaches:
            breach_count += 1
        daily_rows.append({
            "date": day.isoformat(),
            "absent": sorted(absent),
            "coverage": counts,
            "breaches": day_breaches,
            "ok": len(day_breaches) == 0,
        })

    return {
        "days_checked": len(days),
        "breach_days": breach_count,
        "all_covered": breach_count == 0,
        "daily": daily_rows,
    }


def detect_spof_dates(
    roster: list[dict[str, Any]],
    approved_pto: list[dict[str, Any]],
    min_coverage: dict[str, Any],
    start_date: str,
    end_date: str,
) -> dict[str, Any]:
    """Flag dates with single-point-of-failure (1 remaining) or zero coverage per skill."""
    cov = analyze_daily_coverage(roster, approved_pto, min_coverage, start_date, end_date)
    spof: list[dict[str, Any]] = []
    uncovered: list[dict[str, Any]] = []
    for row in cov["daily"]:
        for skill, cnt in sorted(row["coverage"].items()):
            if cnt == 0:
                uncovered.append({"date": row["date"], "skill": skill, "remaining": 0})
            elif cnt == 1:
                spof.append({"date": row["date"], "skill": skill, "remaining": 1})
    return {
        "days_checked": cov["days_checked"],
        "spof_count": len(spof),
        "uncovered_count": len(uncovered),
        "spof_dates": spof,
        "uncovered_dates": uncovered,
    }


def plan_pto_approvals(
    roster: list[dict[str, Any]],
    pending_requests: list[dict[str, Any]],
    min_coverage: dict[str, Any],
    approved_pto: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Greedily approve pending PTO requests in priority/FIFO order without breaking minimums."""
    rmap = _normalize_roster(roster)
    mins = _normalize_mins(min_coverage)
    active_pto = _normalize_pto(approved_pto)
    pending = _normalize_pto(pending_requests)
    pending.sort(key=lambda r: (-r["priority"], r["submitted_day"], r["id"]))

    approved: list[dict[str, Any]] = []
    deferred: list[dict[str, Any]] = []

    for req in pending:
        conflict_detail = ""
        for day in _daterange(req["start"], req["end"]):
            absent = _absent_on(day, active_pto) | {req["name"]}
            for skill, min_req in sorted(mins.items()):
                avail = sum(1 for name, skills in rmap.items() if name not in absent and skill in skills)
                if avail < min_req:
                    conflict_detail = f"{day.isoformat()} {skill} drops to {avail}/{min_req}"
                    break
            if conflict_detail:
                break

        if conflict_detail:
            deferred.append({
                "id": req["id"],
                "name": req["name"],
                "start_date": req["start"].isoformat(),
                "end_date": req["end"].isoformat(),
                "reason": conflict_detail,
            })
        else:
            active_pto.append(req)
            approved.append({
                "id": req["id"],
                "name": req["name"],
                "start_date": req["start"].isoformat(),
                "end_date": req["end"].isoformat(),
            })

    return {
        "approved_count": len(approved),
        "deferred_count": len(deferred),
        "approved": approved,
        "deferred": deferred,
    }


def compute_skill_buffer(
    roster: list[dict[str, Any]],
    min_coverage: dict[str, Any],
) -> dict[str, Any]:
    """Compute bus-factor headroom and redundancy tier for each skill."""
    rmap = _normalize_roster(roster)
    mins = _normalize_mins(min_coverage)
    skills_report: dict[str, dict[str, Any]] = {}
    fragile = 0
    for skill, req in sorted(mins.items()):
        total = sum(1 for skills in rmap.values() if skill in skills)
        headroom = total - req
        tier = "fragile" if headroom <= 0 else ("thin" if headroom == 1 else "healthy")
        if tier == "fragile":
            fragile += 1
        skills_report[skill] = {
            "qualified_count": total,
            "min_required": req,
            "headroom": headroom,
            "tier": tier,
        }
    return {"skill_count": len(mins), "fragile_count": fragile, "skills": skills_report}


def render_coverage_markdown(
    roster: list[dict[str, Any]],
    approved_pto: list[dict[str, Any]],
    min_coverage: dict[str, Any],
    start_date: str,
    end_date: str,
    title: str = "Team PTO Coverage Report",
) -> dict[str, Any]:
    """Render a concise Markdown daily coverage and SPOF risk report."""
    cov = analyze_daily_coverage(roster, approved_pto, min_coverage, start_date, end_date)
    spof = detect_spof_dates(roster, approved_pto, min_coverage, start_date, end_date)
    skills = sorted(_normalize_mins(min_coverage))
    header = "| Date | Absent | " + " | ".join(skills) + " | Status |"
    sep = "| --- | --- | " + " | ".join("---:" for _ in skills) + " | --- |"
    lines = [
        f"# {title}",
        "",
        f"- Days: {cov['days_checked']} | Breach Days: {cov['breach_days']} | SPOF Events: {spof['spof_count']} | Uncovered: {spof['uncovered_count']}",
        "",
        header,
        sep,
    ]
    for row in cov["daily"]:
        absent_txt = ", ".join(row["absent"]) or "-"
        vals = " | ".join(str(row["coverage"][s]) for s in skills)
        status = "ok" if row["ok"] else "BREACH"
        lines.append(f"| {row['date']} | {absent_txt} | {vals} | {status} |")
    return {"format": "markdown", "content": "\n".join(lines), "days_checked": cov["days_checked"]}


_HANDLERS = {
    "analyze_daily_coverage": analyze_daily_coverage,
    "detect_spof_dates": detect_spof_dates,
    "plan_pto_approvals": plan_pto_approvals,
    "compute_skill_buffer": compute_skill_buffer,
    "render_coverage_markdown": render_coverage_markdown,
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
    parser = argparse.ArgumentParser(description="Leave/PTO overlap and specialty coverage analyzer")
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
