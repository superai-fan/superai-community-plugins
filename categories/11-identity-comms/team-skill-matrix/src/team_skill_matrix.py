"""Pure-stdlib team skills and bus-factor matrix analyzer."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-team-skill-matrix"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_skill_coverage",
        "description": "Compute primary/backup counts and coverage health per skill from a member-skill proficiency matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "object"},
                "critical_skills": {"type": "array", "items": {"type": "string"}},
                "primary_level": {"type": "integer", "minimum": 1, "maximum": 5},
                "backup_level": {"type": "integer", "minimum": 1, "maximum": 5},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "detect_bus_factor_risks",
        "description": "Identify uncovered and single-point-of-failure skills and compute team bus-factor index.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "object"},
                "critical_skills": {"type": "array", "items": {"type": "string"}},
                "backup_level": {"type": "integer", "minimum": 1, "maximum": 5},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "suggest_crosstraining_pairs",
        "description": "Recommend mentor-to-learner pairings prioritizing vulnerable single-owner skills.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "object"},
                "critical_skills": {"type": "array", "items": {"type": "string"}},
                "max_pairs_per_mentor": {"type": "integer", "minimum": 1},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "diff_skill_matrices",
        "description": "Compare two skill matrix revisions to highlight upgrades, losses, and new SPOFs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_matrix": {"type": "object"},
                "new_matrix": {"type": "object"},
                "critical_skills": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["old_matrix", "new_matrix"],
        },
    },
    {
        "name": "render_matrix_markdown",
        "description": "Export a Markdown table showing team skill coverage, risks, and cross-training plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "object"},
                "critical_skills": {"type": "array", "items": {"type": "string"}},
                "title": {"type": "string"},
            },
            "required": ["matrix"],
        },
    },
]


def _normalize_matrix(matrix: dict[str, Any]) -> tuple[dict[str, dict[str, int]], list[str]]:
    if not isinstance(matrix, dict) or not matrix:
        raise ValueError("matrix must be a non-empty object mapping member -> {skill: level}")
    norm: dict[str, dict[str, int]] = {}
    all_skills: set[str] = set()
    for member, skills in matrix.items():
        mname = str(member).strip()
        if not mname or not isinstance(skills, dict):
            raise ValueError(f"Invalid matrix entry for '{member}'")
        norm[mname] = {}
        for skill, level in skills.items():
            sname = str(skill).strip().lower()
            lvl = int(level)
            if not (0 <= lvl <= 5):
                raise ValueError(f"Proficiency level for {mname}.{sname} must be in 0..5")
            norm[mname][sname] = lvl
            all_skills.add(sname)
    return norm, sorted(all_skills)


def analyze_skill_coverage(
    matrix: dict[str, Any],
    critical_skills: list[str] | None = None,
    primary_level: int = 3,
    backup_level: int = 2,
) -> dict[str, Any]:
    """Compute primary, backup, shadow, and health status for every skill."""
    norm, all_skills = _normalize_matrix(matrix)
    crit_set = {str(s).strip().lower() for s in (critical_skills or all_skills) if str(s).strip()}
    skills_union = sorted(set(all_skills) | crit_set)

    report: dict[str, dict[str, Any]] = {}
    for skill in skills_union:
        primaries = sorted(m for m, s in norm.items() if s.get(skill, 0) >= primary_level)
        backups = sorted(m for m, s in norm.items() if backup_level <= s.get(skill, 0) < primary_level)
        shadows = sorted(m for m, s in norm.items() if 0 < s.get(skill, 0) < backup_level)
        capable = len(primaries) + len(backups)
        if capable == 0:
            status = "uncovered"
        elif capable == 1:
            status = "spof"
        elif len(primaries) == 0:
            status = "no_primary"
        else:
            status = "healthy"
        report[skill] = {
            "critical": skill in crit_set,
            "primaries": primaries,
            "backups": backups,
            "shadows": shadows,
            "capable_count": capable,
            "status": status,
        }

    return {
        "member_count": len(norm),
        "skill_count": len(skills_union),
        "skills": report,
    }


def detect_bus_factor_risks(
    matrix: dict[str, Any],
    critical_skills: list[str] | None = None,
    backup_level: int = 2,
) -> dict[str, Any]:
    """Flag uncovered/SPOF skills and calculate minimum team bus-factor score."""
    cov = analyze_skill_coverage(matrix, critical_skills=critical_skills, backup_level=backup_level)
    uncovered = sorted(k for k, v in cov["skills"].items() if v["critical"] and v["capable_count"] == 0)
    spof = sorted(k for k, v in cov["skills"].items() if v["critical"] and v["capable_count"] == 1)
    crit_counts = [v["capable_count"] for v in cov["skills"].values() if v["critical"]]
    min_bf = min(crit_counts) if crit_counts else 0
    avg_bf = round(sum(crit_counts) / len(crit_counts), 2) if crit_counts else 0.0
    healthy = sum(1 for v in cov["skills"].values() if v["critical"] and v["status"] == "healthy")
    total_crit = len(crit_counts)
    resilience = round((healthy / total_crit) * 100.0, 2) if total_crit > 0 else 0.0

    return {
        "critical_skill_count": total_crit,
        "min_bus_factor": min_bf,
        "avg_bus_factor": avg_bf,
        "resilience_pct": resilience,
        "uncovered_skills": uncovered,
        "spof_skills": spof,
        "at_risk_count": len(uncovered) + len(spof),
    }


def suggest_crosstraining_pairs(
    matrix: dict[str, Any],
    critical_skills: list[str] | None = None,
    max_pairs_per_mentor: int = 2,
) -> dict[str, Any]:
    """Recommend mentor-learner pairs prioritizing critical single-owner skills."""
    norm, _ = _normalize_matrix(matrix)
    cov = analyze_skill_coverage(matrix, critical_skills=critical_skills)
    mentor_loads = {m: 0 for m in norm}
    learner_loads = {m: 0 for m in norm}
    pairs: list[dict[str, Any]] = []

    vulnerable = [
        (skill, info)
        for skill, info in cov["skills"].items()
        if info["capable_count"] <= 1 and len(info["primaries"] + info["backups"]) >= 1
    ]
    vulnerable.sort(key=lambda item: (0 if item[1]["critical"] else 1, item[1]["capable_count"], item[0]))

    for skill, info in vulnerable:
        mentors = [m for m in (info["primaries"] + info["backups"]) if mentor_loads[m] < max_pairs_per_mentor]
        if not mentors:
            continue
        mentor = min(mentors, key=lambda m: (mentor_loads[m], m))
        learners = [m for m in norm if m != mentor and norm[m].get(skill, 0) < 2]
        if not learners:
            continue
        # Prefer someone already shadowing (level 1) with lightest learning load
        learner = min(learners, key=lambda m: (0 if norm[m].get(skill, 0) == 1 else 1, learner_loads[m], m))
        mentor_loads[mentor] += 1
        learner_loads[learner] += 1
        pairs.append({
            "skill": skill,
            "critical": info["critical"],
            "mentor": mentor,
            "learner": learner,
            "learner_current_level": norm[learner].get(skill, 0),
            "target_level": 2,
        })

    return {"pair_count": len(pairs), "pairs": pairs}


def diff_skill_matrices(
    old_matrix: dict[str, Any],
    new_matrix: dict[str, Any],
    critical_skills: list[str] | None = None,
) -> dict[str, Any]:
    """Compare two skill matrix snapshots for newly formed or resolved SPOF risks."""
    old_risk = detect_bus_factor_risks(old_matrix, critical_skills=critical_skills)
    new_risk = detect_bus_factor_risks(new_matrix, critical_skills=critical_skills)
    old_set = set(old_risk["spof_skills"]) | set(old_risk["uncovered_skills"])
    new_set = set(new_risk["spof_skills"]) | set(new_risk["uncovered_skills"])

    return {
        "old_resilience_pct": old_risk["resilience_pct"],
        "new_resilience_pct": new_risk["resilience_pct"],
        "resilience_delta_pct": round(new_risk["resilience_pct"] - old_risk["resilience_pct"], 2),
        "resolved_risks": sorted(old_set - new_set),
        "new_risks": sorted(new_set - old_set),
    }


def render_matrix_markdown(
    matrix: dict[str, Any],
    critical_skills: list[str] | None = None,
    title: str = "Team Skill Matrix",
) -> dict[str, Any]:
    """Export a concise Markdown table of skill coverage and bus-factor risks."""
    cov = analyze_skill_coverage(matrix, critical_skills=critical_skills)
    risk = detect_bus_factor_risks(matrix, critical_skills=critical_skills)
    lines = [
        f"# {title}",
        "",
        f"- Members: {cov['member_count']} | Skills: {cov['skill_count']} | Min Bus Factor: {risk['min_bus_factor']} | Resilience: {risk['resilience_pct']}%",
        "",
        "| Skill | Primaries | Backups | Capable | Status |",
        "| --- | --- | --- | ---: | --- |",
    ]
    for skill, info in sorted(cov["skills"].items()):
        p_txt = ", ".join(info["primaries"]) or "-"
        b_txt = ", ".join(info["backups"]) or "-"
        lines.append(f"| `{skill}` | {p_txt} | {b_txt} | {info['capable_count']} | {info['status']} |")
    return {"format": "markdown", "content": "\n".join(lines), "skill_count": cov["skill_count"]}


_HANDLERS = {
    "analyze_skill_coverage": analyze_skill_coverage,
    "detect_bus_factor_risks": detect_bus_factor_risks,
    "suggest_crosstraining_pairs": suggest_crosstraining_pairs,
    "diff_skill_matrices": diff_skill_matrices,
    "render_matrix_markdown": render_matrix_markdown,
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
    parser = argparse.ArgumentParser(description="Team skill matrix and bus-factor analyzer")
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
