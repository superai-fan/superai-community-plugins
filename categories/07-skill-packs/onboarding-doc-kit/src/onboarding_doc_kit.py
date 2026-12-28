"""Pure-stdlib bilingual onboarding guide scaffolder and completeness auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-onboarding-doc-kit"

_VALID_STAGES = ("day1", "week1", "day30")
_REQUIRED_SECTIONS = (
    ("prerequisites", ("prerequisite", "前置")),
    ("setup", ("setup", "environment", "环境")),
    ("day1", ("day 1", "day-1", "day1", "首日")),
    ("week1", ("week 1", "week-1", "week1", "第一周")),
    ("glossary", ("glossary", "术语")),
    ("troubleshooting", ("troubleshoot", "faq", "排障")),
)
_PLACEHOLDER_RE = re.compile(r"\b(TBD|TODO|FIXME)\b")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "scaffold_onboarding_doc",
        "description": "Generate a bilingual EN/ZH onboarding guide Markdown document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string"},
                "buddy": {"type": "string"},
                "prerequisites": {"type": "array", "items": {"type": "object"}},
                "milestones": {"type": "array", "items": {"type": "object"}},
                "glossary": {"type": "array", "items": {"type": "object"}},
                "troubleshooting": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["project"],
        },
    },
    {
        "name": "audit_onboarding_doc",
        "description": "Audit an onboarding Markdown guide for required sections, placeholders, and score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "validate_milestones",
        "description": "Validate day-1/week-1/day-30 onboarding milestones for checks and ownership.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "milestones": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["milestones"],
        },
    },
    {
        "name": "build_glossary_table",
        "description": "Build a sorted, deduplicated bilingual glossary Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "render_setup_checklist",
        "description": "Render a local environment setup verification checklist table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prerequisites": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["prerequisites"],
        },
    },
]


def render_setup_checklist(prerequisites: list[dict[str, Any]]) -> dict[str, Any]:
    """Render a local setup verification checklist table."""
    if not isinstance(prerequisites, list) or not prerequisites:
        raise ValueError("prerequisites must be a non-empty list")
    lines = [
        "| Done | Tool | Min Version | Check Command | Expected Result |",
        "| --- | --- | --- | --- | --- |",
    ]
    missing_check = 0
    for item in prerequisites:
        if not isinstance(item, dict):
            continue
        tool = str(item.get("tool", "Tool")).strip()
        ver = str(item.get("version", "latest")).strip()
        cmd = str(item.get("check", "")).strip()
        exp = str(item.get("expected", "Exit code 0")).strip()
        if not cmd:
            missing_check += 1
        cmd_fmt = f"`{cmd}`" if cmd else "TBD"
        lines.append(f"| [ ] | {tool} | {ver} | {cmd_fmt} | {exp} |")
    return {
        "count": len(prerequisites),
        "missing_check_commands": missing_check,
        "markdown": "\n".join(lines) + "\n",
    }


def build_glossary_table(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Deduplicate, sort, and render a bilingual glossary Markdown table."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list")
    seen: dict[str, dict[str, str]] = {}
    duplicates: list[str] = []
    missing_bilingual: list[str] = []
    for raw in entries:
        if not isinstance(raw, dict):
            continue
        term = str(raw.get("term", "")).strip()
        if not term:
            continue
        key = term.lower()
        if key in seen:
            duplicates.append(term)
        en_def = str(raw.get("en", "")).strip()
        zh_def = str(raw.get("zh", "")).strip()
        if not en_def or not zh_def:
            missing_bilingual.append(term)
        seen[key] = {"term": term, "en": en_def or "TBD", "zh": zh_def or "待补充"}

    ordered = sorted(seen.values(), key=lambda x: x["term"].lower())
    lines = ["| Term | English | 中文说明 |", "| --- | --- | --- |"]
    for item in ordered:
        lines.append(f"| `{item['term']}` | {item['en']} | {item['zh']} |")
    return {
        "count": len(ordered),
        "duplicates": duplicates,
        "missing_bilingual": missing_bilingual,
        "markdown": "\n".join(lines) + "\n",
    }


def validate_milestones(milestones: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate day-1/week-1/day-30 onboarding milestones."""
    if not isinstance(milestones, list) or not milestones:
        raise ValueError("milestones must be a non-empty list")
    issues: list[dict[str, str]] = []
    stages_seen: set[str] = set()
    total_hours = 0.0
    for idx, raw in enumerate(milestones, start=1):
        if not isinstance(raw, dict):
            issues.append({"index": str(idx), "rule": "invalid_entry"})
            continue
        stage = str(raw.get("stage", "")).strip().lower()
        title = str(raw.get("title", "")).strip()
        verify = str(raw.get("verify", "")).strip()
        owner = str(raw.get("owner", "")).strip()
        hours = float(raw.get("hours", 0))
        total_hours += max(0.0, hours)
        if stage not in _VALID_STAGES:
            issues.append({"index": str(idx), "rule": f"invalid_stage:{stage}"})
        else:
            stages_seen.add(stage)
        if not title:
            issues.append({"index": str(idx), "rule": "missing_title"})
        if not verify:
            issues.append({"index": str(idx), "rule": "missing_verification_check"})
        if not owner:
            issues.append({"index": str(idx), "rule": "missing_owner"})
    missing_stages = [st for st in _VALID_STAGES if st not in stages_seen]
    return {
        "valid": len(issues) == 0,
        "total_milestones": len(milestones),
        "estimated_hours": round(total_hours, 1),
        "stages_covered": sorted(stages_seen),
        "missing_stages": missing_stages,
        "issues": issues,
    }


def audit_onboarding_doc(markdown: str) -> dict[str, Any]:
    """Audit an onboarding Markdown doc for required sections and quality."""
    if not isinstance(markdown, str) or not markdown.strip():
        raise ValueError("markdown must be a non-empty string")
    lower = markdown.lower()
    present: list[str] = []
    missing: list[str] = []
    for key, keywords in _REQUIRED_SECTIONS:
        if any(kw in lower for kw in keywords):
            present.append(key)
        else:
            missing.append(key)

    placeholders = _PLACEHOLDER_RE.findall(markdown)
    untagged_fences = len(re.findall(r"^```\s*$", markdown, re.MULTILINE))
    # Paired closing fences match ``` so only flag odd untagged openings roughly.
    all_fences = len(re.findall(r"^```", markdown, re.MULTILINE))
    score = round((len(present) / len(_REQUIRED_SECTIONS)) * 100)
    score = max(0, score - min(20, len(placeholders) * 5))
    if all_fences % 2 != 0:
        score = max(0, score - 15)
    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    return {
        "score": score,
        "grade": grade,
        "present_sections": present,
        "missing_sections": missing,
        "placeholder_count": len(placeholders),
        "unbalanced_fences": all_fences % 2 != 0,
        "fence_markers": all_fences,
        "blank_fence_lines": untagged_fences,
    }


def scaffold_onboarding_doc(
    project: str,
    buddy: str = "@onboarding-buddy",
    prerequisites: list[dict[str, Any]] | None = None,
    milestones: list[dict[str, Any]] | None = None,
    glossary: list[dict[str, Any]] | None = None,
    troubleshooting: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate a complete bilingual onboarding guide Markdown document."""
    if not isinstance(project, str) or not project.strip():
        raise ValueError("project must be a non-empty string")
    prereqs = prerequisites or [
        {"tool": "Python", "version": "3.12+", "check": "python --version", "expected": "Python 3.12.x"},
        {"tool": "pytest", "version": "8+", "check": "python -m pytest --version", "expected": "pytest 8.x"},
    ]
    ms = milestones or [
        {"stage": "day1", "title": "Run local test suite", "verify": "pytest exits 0", "owner": buddy, "hours": 2},
        {"stage": "week1", "title": "Ship first small PR with review", "verify": "PR approved and merged", "owner": buddy, "hours": 6},
        {"stage": "day30", "title": "Shadow on-call rotation or design review", "verify": "Completed review note", "owner": buddy, "hours": 8},
    ]
    gloss = glossary or [
        {"term": "SLO", "en": "Service Level Objective", "zh": "服务等级目标"},
        {"term": "ADR", "en": "Architecture Decision Record", "zh": "架构决策记录"},
    ]
    troubles = troubleshooting or [
        {"symptom": "Module import failure / 模块导入失败", "fix": "Run commands from repository root directory. / 请在仓库根目录执行命令。"},
    ]

    setup_tbl = render_setup_checklist(prereqs)["markdown"]
    gloss_tbl = build_glossary_table(gloss)["markdown"]
    ms_audit = validate_milestones(ms)

    lines: list[str] = [
        f"# Onboarding Guide: {project.strip()} / {project.strip()} 上手指南",
        "",
        f"Welcome! Assigned buddy / 导师联系人: {buddy}",
        "",
        "## Prerequisites & Local Setup / 前置依赖与环境自检",
        setup_tbl.rstrip(),
        "",
        "```bash",
        "python -m pytest -q",
        "```",
        "",
        "## Day-1 Milestones / 首日里程碑",
    ]
    for item in ms:
        if str(item.get("stage", "")).lower() == "day1":
            lines.append(f"- [ ] **{item['title']}** — Verify: {item['verify']} ({item.get('owner', buddy)})")

    lines.extend(["", "## Week-1 Milestones / 第一周里程碑"])
    for item in ms:
        if str(item.get("stage", "")).lower() == "week1":
            lines.append(f"- [ ] **{item['title']}** — Verify: {item['verify']} ({item.get('owner', buddy)})")

    lines.extend(["", "## Day-30 Milestones / 首月里程碑"])
    for item in ms:
        if str(item.get("stage", "")).lower() == "day30":
            lines.append(f"- [ ] **{item['title']}** — Verify: {item['verify']} ({item.get('owner', buddy)})")

    lines.extend(["", "## Glossary / 术语表", gloss_tbl.rstrip(), "", "## Troubleshooting / 常见问题排障"])
    for t in troubles:
        lines.append(f"- **{t.get('symptom', 'Issue')}**: {t.get('fix', 'Check setup guide.')}")

    markdown = "\n".join(lines) + "\n"
    audit = audit_onboarding_doc(markdown)
    return {
        "project": project.strip(),
        "markdown": markdown,
        "audit": audit,
        "milestones": ms_audit,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "scaffold_onboarding_doc":
            result = scaffold_onboarding_doc(
                project=payload["project"],
                buddy=str(payload.get("buddy", "@onboarding-buddy")),
                prerequisites=payload.get("prerequisites"),
                milestones=payload.get("milestones"),
                glossary=payload.get("glossary"),
                troubleshooting=payload.get("troubleshooting"),
            )
        elif name == "audit_onboarding_doc":
            result = audit_onboarding_doc(payload["markdown"])
        elif name == "validate_milestones":
            result = validate_milestones(payload["milestones"])
        elif name == "build_glossary_table":
            result = build_glossary_table(payload["entries"])
        elif name == "render_setup_checklist":
            result = render_setup_checklist(payload["prerequisites"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Bilingual onboarding guide skill")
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
