"""Pure-stdlib on-call shadowing and onboarding schedule planner."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-oncall-shadow-plan"

DEFAULT_MILESTONES: tuple[str, ...] = (
    "alert_triage",
    "runbook_execution",
    "handoff_notes",
    "postmortem_draft",
    "reverse_shadow",
)

DEFAULT_RUBRIC: dict[str, Any] = {
    "min_shadows": 2,
    "min_distinct_mentors": 2,
    "min_milestone_pct": 100.0,
    "max_missed_drills": 0,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_shadow_schedule",
        "description": "Pair trainees with primary on-call shifts respecting timezone offsets, caps, and mentor diversity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "primary_shifts": {"type": "array", "items": {"type": "object"}},
                "trainees": {"type": "array", "items": {"type": "object"}},
                "max_shadows_per_mentor": {"type": "integer", "minimum": 1},
                "max_tz_diff": {"type": "integer", "minimum": 0},
                "max_consecutive_weeks": {"type": "integer", "minimum": 1},
            },
            "required": ["primary_shifts", "trainees"],
        },
    },
    {
        "name": "audit_shadow_workload",
        "description": "Audit mentor caps, consecutive shadow weeks, and mentor diversity across assignments.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "assignments": {"type": "array", "items": {"type": "object"}},
                "max_shadows_per_mentor": {"type": "integer", "minimum": 1},
                "max_consecutive_weeks": {"type": "integer", "minimum": 1},
                "min_distinct_mentors": {"type": "integer", "minimum": 1},
            },
            "required": ["assignments"],
        },
    },
    {
        "name": "check_milestone_coverage",
        "description": "Verify required onboarding ramp milestones against each trainee's completed items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trainees": {"type": "array", "items": {"type": "object"}},
                "required_milestones": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["trainees"],
        },
    },
    {
        "name": "evaluate_graduation_readiness",
        "description": "Evaluate each trainee against graduation rubric criteria and list remaining blockers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trainees": {"type": "array", "items": {"type": "object"}},
                "assignments": {"type": "array", "items": {"type": "object"}},
                "required_milestones": {"type": "array", "items": {"type": "string"}},
                "rubric": {"type": "object"},
            },
            "required": ["trainees"],
        },
    },
    {
        "name": "render_onboarding_markdown",
        "description": "Export the shadow pairing schedule and trainee graduation status as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "primary_shifts": {"type": "array", "items": {"type": "object"}},
                "trainees": {"type": "array", "items": {"type": "object"}},
                "assignments": {"type": "array", "items": {"type": "object"}},
                "required_milestones": {"type": "array", "items": {"type": "string"}},
                "rubric": {"type": "object"},
                "title": {"type": "string"},
            },
            "required": ["primary_shifts", "trainees"],
        },
    },
]


def _normalize_shifts(shifts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(shifts, list) or not shifts:
        raise ValueError("primary_shifts must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, sh in enumerate(shifts):
        if not isinstance(sh, dict):
            raise ValueError(f"primary_shifts[{idx}] must be an object")
        primary = str(sh.get("primary", "")).strip()
        if not primary:
            raise ValueError(f"primary_shifts[{idx}] requires non-empty 'primary'")
        week = int(sh.get("week", idx + 1))
        if week <= 0:
            raise ValueError(f"primary_shifts[{idx}] week must be positive")
        tz = int(sh.get("tz_offset", 0))
        out.append({
            "shift_id": str(sh.get("shift_id", f"W{week}-{primary}")).strip(),
            "week": week,
            "primary": primary,
            "tz_offset": tz,
            "tier": str(sh.get("tier", "core")).strip(),
        })
    return sorted(out, key=lambda s: (s["week"], s["primary"], s["shift_id"]))


def _normalize_trainees(trainees: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(trainees, list) or not trainees:
        raise ValueError("trainees must be a non-empty list")
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for idx, tr in enumerate(trainees):
        if not isinstance(tr, dict):
            raise ValueError(f"trainees[{idx}] must be an object")
        name = str(tr.get("name", "")).strip()
        if not name or name in seen:
            raise ValueError(f"trainees[{idx}] requires a unique non-empty 'name'")
        seen.add(name)
        milestones = [str(m).strip() for m in tr.get("completed_milestones", []) if str(m).strip()]
        out.append({
            "name": name,
            "tz_offset": int(tr.get("tz_offset", 0)),
            "target_shadows": int(tr.get("target_shadows", 2)),
            "completed_shadows": int(tr.get("completed_shadows", 0)),
            "prior_mentors": [str(m).strip() for m in tr.get("prior_mentors", []) if str(m).strip()],
            "completed_milestones": sorted(set(milestones)),
            "missed_drills": int(tr.get("missed_drills", 0)),
            "blocked_weeks": {int(w) for w in tr.get("blocked_weeks", [])},
        })
    return out


def _consecutive_streak(weeks: list[int]) -> int:
    if not weeks:
        return 0
    ordered = sorted(set(weeks))
    best = cur = 1
    for i in range(1, len(ordered)):
        if ordered[i] == ordered[i - 1] + 1:
            cur += 1
            best = max(best, cur)
        else:
            cur = 1
    return best


def _would_exceed_streak(existing_weeks: list[int], candidate_week: int, limit: int) -> bool:
    return _consecutive_streak(existing_weeks + [candidate_week]) > limit


def build_shadow_schedule(
    primary_shifts: list[dict[str, Any]],
    trainees: list[dict[str, Any]],
    max_shadows_per_mentor: int = 2,
    max_tz_diff: int = 4,
    max_consecutive_weeks: int = 2,
) -> dict[str, Any]:
    """Build balanced trainee-to-primary shadow pairings under workload and timezone caps."""
    if max_shadows_per_mentor <= 0 or max_consecutive_weeks <= 0 or max_tz_diff < 0:
        raise ValueError("Invalid scheduling cap parameter")
    shifts = _normalize_shifts(primary_shifts)
    tr_list = _normalize_trainees(trainees)

    mentor_counts: dict[str, int] = {}
    trainee_weeks: dict[str, list[int]] = {t["name"]: [] for t in tr_list}
    trainee_mentors: dict[str, set[str]] = {t["name"]: set(t["prior_mentors"]) for t in tr_list}
    trainee_counts: dict[str, int] = {t["name"]: 0 for t in tr_list}

    assignments: list[dict[str, Any]] = []
    unfilled_shifts: list[str] = []

    for sh in shifts:
        mentor = sh["primary"]
        if mentor_counts.get(mentor, 0) >= max_shadows_per_mentor:
            unfilled_shifts.append(sh["shift_id"])
            continue

        candidates: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        for tr in tr_list:
            name = tr["name"]
            if name == mentor:
                continue
            if sh["week"] in tr["blocked_weeks"] or sh["week"] in trainee_weeks[name]:
                continue
            if trainee_counts[name] >= tr["target_shadows"]:
                continue
            tz_diff = abs(tr["tz_offset"] - sh["tz_offset"])
            if tz_diff > max_tz_diff:
                continue
            if _would_exceed_streak(trainee_weeks[name], sh["week"], max_consecutive_weeks):
                continue
            repeat_mentor = 1 if mentor in trainee_mentors[name] else 0
            score = (repeat_mentor, trainee_counts[name], tz_diff, name)
            candidates.append((score, tr))

        if not candidates:
            unfilled_shifts.append(sh["shift_id"])
            continue

        candidates.sort(key=lambda pair: pair[0])
        chosen = candidates[0][1]
        name = chosen["name"]
        mentor_counts[mentor] = mentor_counts.get(mentor, 0) + 1
        trainee_weeks[name].append(sh["week"])
        trainee_mentors[name].add(mentor)
        trainee_counts[name] += 1
        assignments.append({
            "shift_id": sh["shift_id"],
            "week": sh["week"],
            "primary": mentor,
            "trainee": name,
            "tz_diff": abs(chosen["tz_offset"] - sh["tz_offset"]),
        })

    under_target = [
        {"trainee": t["name"], "assigned": trainee_counts[t["name"]], "target": t["target_shadows"]}
        for t in tr_list
        if trainee_counts[t["name"]] < t["target_shadows"]
    ]
    return {
        "total_shifts": len(shifts),
        "assigned_count": len(assignments),
        "unfilled_shifts": unfilled_shifts,
        "mentor_loads": dict(sorted(mentor_counts.items())),
        "under_target_trainees": under_target,
        "assignments": assignments,
    }


def audit_shadow_workload(
    assignments: list[dict[str, Any]],
    max_shadows_per_mentor: int = 2,
    max_consecutive_weeks: int = 2,
    min_distinct_mentors: int = 2,
) -> dict[str, Any]:
    """Audit mentor caps, trainee consecutive streaks, and mentor diversity."""
    if not isinstance(assignments, list):
        raise ValueError("assignments must be a list")
    mentor_counts: dict[str, int] = {}
    trainee_weeks: dict[str, list[int]] = {}
    trainee_mentors: dict[str, set[str]] = {}

    for item in assignments:
        mentor = str(item.get("primary", "")).strip()
        trainee = str(item.get("trainee", "")).strip()
        week = int(item.get("week", 0))
        if not mentor or not trainee:
            raise ValueError("Each assignment requires non-empty 'primary' and 'trainee'")
        mentor_counts[mentor] = mentor_counts.get(mentor, 0) + 1
        trainee_weeks.setdefault(trainee, []).append(week)
        trainee_mentors.setdefault(trainee, set()).add(mentor)

    findings: list[dict[str, Any]] = []
    for mentor, count in sorted(mentor_counts.items()):
        if count > max_shadows_per_mentor:
            findings.append({
                "severity": "high",
                "rule": "mentor_cap_exceeded",
                "subject": mentor,
                "detail": f"{count} shadows exceeds cap {max_shadows_per_mentor}",
            })
    for trainee, weeks in sorted(trainee_weeks.items()):
        streak = _consecutive_streak(weeks)
        if streak > max_consecutive_weeks:
            findings.append({
                "severity": "medium",
                "rule": "consecutive_weeks_exceeded",
                "subject": trainee,
                "detail": f"{streak} consecutive weeks exceeds cap {max_consecutive_weeks}",
            })
        distinct = len(trainee_mentors.get(trainee, set()))
        if distinct < min_distinct_mentors:
            findings.append({
                "severity": "low",
                "rule": "low_mentor_diversity",
                "subject": trainee,
                "detail": f"{distinct} distinct mentor(s), recommended >= {min_distinct_mentors}",
            })

    return {
        "assignment_count": len(assignments),
        "finding_count": len(findings),
        "compliant": len(findings) == 0,
        "mentor_loads": dict(sorted(mentor_counts.items())),
        "findings": findings,
    }


def check_milestone_coverage(
    trainees: list[dict[str, Any]],
    required_milestones: list[str] | None = None,
) -> dict[str, Any]:
    """Check each trainee's completed milestones against required ramp items."""
    tr_list = _normalize_trainees(trainees)
    req = [str(m).strip() for m in (required_milestones or list(DEFAULT_MILESTONES)) if str(m).strip()]
    if not req:
        raise ValueError("required_milestones must not be empty")
    req_set = set(req)

    reports: list[dict[str, Any]] = []
    complete_count = 0
    for tr in tr_list:
        done = sorted(req_set.intersection(tr["completed_milestones"]))
        missing = sorted(req_set.difference(tr["completed_milestones"]))
        pct = round((len(done) / len(req_set)) * 100.0, 2)
        if not missing:
            complete_count += 1
        reports.append({
            "trainee": tr["name"],
            "completed": done,
            "missing": missing,
            "coverage_pct": pct,
            "all_complete": len(missing) == 0,
        })
    return {
        "required_milestones": req,
        "trainee_count": len(tr_list),
        "fully_complete_count": complete_count,
        "reports": reports,
    }


def evaluate_graduation_readiness(
    trainees: list[dict[str, Any]],
    assignments: list[dict[str, Any]] | None = None,
    required_milestones: list[str] | None = None,
    rubric: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Score trainees against the graduation rubric and list any blockers."""
    tr_list = _normalize_trainees(trainees)
    cfg = dict(DEFAULT_RUBRIC)
    if rubric:
        cfg.update(rubric)
    coverage = check_milestone_coverage(trainees, required_milestones=required_milestones)
    cov_map = {r["trainee"]: r for r in coverage["reports"]}

    assigned_map: dict[str, list[str]] = {}
    for item in assignments or []:
        t_name = str(item.get("trainee", "")).strip()
        m_name = str(item.get("primary", "")).strip()
        if t_name and m_name:
            assigned_map.setdefault(t_name, []).append(m_name)

    results: list[dict[str, Any]] = []
    ready_count = 0
    for tr in tr_list:
        name = tr["name"]
        extra_mentors = assigned_map.get(name, [])
        total_shadows = tr["completed_shadows"] + len(extra_mentors)
        mentors = set(tr["prior_mentors"]) | set(extra_mentors)
        pct = cov_map[name]["coverage_pct"]
        blockers: list[str] = []

        if total_shadows < int(cfg["min_shadows"]):
            blockers.append(f"shadows {total_shadows}/{cfg['min_shadows']}")
        if len(mentors) < int(cfg["min_distinct_mentors"]):
            blockers.append(f"mentors {len(mentors)}/{cfg['min_distinct_mentors']}")
        if pct < float(cfg["min_milestone_pct"]):
            blockers.append(f"milestones {pct}%/{cfg['min_milestone_pct']}%")
        if tr["missed_drills"] > int(cfg["max_missed_drills"]):
            blockers.append(f"missed_drills {tr['missed_drills']}>{cfg['max_missed_drills']}")

        score_parts = [
            min(1.0, total_shadows / max(1, int(cfg["min_shadows"]))) * 30.0,
            min(1.0, len(mentors) / max(1, int(cfg["min_distinct_mentors"]))) * 20.0,
            (pct / 100.0) * 40.0,
            10.0 if tr["missed_drills"] <= int(cfg["max_missed_drills"]) else 0.0,
        ]
        ready = len(blockers) == 0
        if ready:
            ready_count += 1
        results.append({
            "trainee": name,
            "total_shadows": total_shadows,
            "distinct_mentors": len(mentors),
            "milestone_pct": pct,
            "score": round(sum(score_parts), 2),
            "status": "ready" if ready else "needs_ramp",
            "blockers": blockers,
        })

    return {
        "rubric": cfg,
        "ready_count": ready_count,
        "needs_ramp_count": len(results) - ready_count,
        "evaluations": results,
    }


def render_onboarding_markdown(
    primary_shifts: list[dict[str, Any]],
    trainees: list[dict[str, Any]],
    assignments: list[dict[str, Any]] | None = None,
    required_milestones: list[str] | None = None,
    rubric: dict[str, Any] | None = None,
    title: str = "On-Call Shadowing Plan",
) -> dict[str, Any]:
    """Render a Markdown report combining the pairing schedule and graduation status."""
    pair_rows = assignments if assignments is not None else build_shadow_schedule(primary_shifts, trainees)["assignments"]
    eval_rep = evaluate_graduation_readiness(
        trainees,
        assignments=pair_rows,
        required_milestones=required_milestones,
        rubric=rubric,
    )
    lines = [
        f"# {title}",
        "",
        f"- Pairings: {len(pair_rows)} | Ready: {eval_rep['ready_count']} | Needs Ramp: {eval_rep['needs_ramp_count']}",
        "",
        "## Shadow Schedule",
        "| Week | Shift | Primary | Trainee | TZ Diff |",
        "| ---: | --- | --- | --- | ---: |",
    ]
    for p in pair_rows:
        lines.append(f"| {p['week']} | {p['shift_id']} | {p['primary']} | {p['trainee']} | {p.get('tz_diff', 0)} |")
    lines.extend([
        "",
        "## Graduation Readiness",
        "| Trainee | Shadows | Mentors | Milestones | Score | Status |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ])
    for ev in eval_rep["evaluations"]:
        lines.append(
            f"| {ev['trainee']} | {ev['total_shadows']} | {ev['distinct_mentors']} | {ev['milestone_pct']}% | {ev['score']} | {ev['status']} |"
        )
    return {"format": "markdown", "content": "\n".join(lines), "pairing_count": len(pair_rows)}


_HANDLERS = {
    "build_shadow_schedule": build_shadow_schedule,
    "audit_shadow_workload": audit_shadow_workload,
    "check_milestone_coverage": check_milestone_coverage,
    "evaluate_graduation_readiness": evaluate_graduation_readiness,
    "render_onboarding_markdown": render_onboarding_markdown,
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
    parser = argparse.ArgumentParser(description="On-call shadowing and onboarding planner")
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
