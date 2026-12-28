"""Pure-stdlib meeting-notes structure, action-item hygiene, and completeness linter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-meeting-notes-lint"

_DATE_RE = re.compile(r"\b\d{4}-\d{1,2}-\d{1,2}\b|\d{4}年\d{1,2}月\d{1,2}日")
_CHECKLIST_RE = re.compile(r"^\s*[-*]\s+\[[ xX]\]\s+(.+)$")
_OWNER_RE = re.compile(r"@[A-Za-z\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff.-]*|\bowner\s*[:=]\s*\S+|负责人\s*[:：]\s*\S+", re.IGNORECASE)
_PLACEHOLDER_RE = re.compile(r"\b(?:TBD|FIXME|XXX|YYYY-MM-DD)\b|<(?:owner|name|date|todo)>|\[fill\]|待补充|待定|占位", re.IGNORECASE)

_SECTION_SPECS: tuple[tuple[str, str, int, str, str], ...] = (
    ("date", "date", 12, r"(?:date|日期)\s*[:：]|\b\d{4}-\d{2}-\d{2}\b", "- **Date**: YYYY-MM-DD"),
    ("attendees", "attendees", 12, r"(?:attendees?|participants?|参会人|参与人)\s*[:：]?", "- **Attendees**: @person1, @person2"),
    ("context", "heading", 15, r"^#{1,3}\s*(?:context|agenda|background|summary|背景|议题|会议背景|摘要)", "## Context\n- Brief purpose and key discussion points."),
    ("decisions", "heading", 20, r"^#{1,3}\s*(?:decisions?|agreed|决议|决策|结论)", "## Decisions\n- Record agreed decisions and rationale."),
    ("actions", "heading", 21, r"^#{1,3}\s*(?:action items?|actions?|next steps?|todos?|行动项|待办|下一步)", "## Action Items\n- [ ] Task description — @owner (due: YYYY-MM-DD)"),
    ("parking_lot", "heading", 10, r"^#{1,3}\s*(?:parking lot|open questions?|follow[- ]?ups?|deferred|待议|遗留问题|后续)", "## Parking Lot\n- Capture deferred topics or open questions."),
    ("next_sync", "inline", 10, r"(?:next meeting|next sync|follow[- ]?up date|下次会议|下次同步)\s*[:：]?", "## Next Sync\n- **Next meeting**: YYYY-MM-DD"),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_meeting_notes",
        "description": "Lint Markdown meeting notes across date, attendees, context, decisions, actions, parking lot, and placeholders.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "check_action_item_hygiene",
        "description": "Verify every checklist action item includes an owner and an ISO due date.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "scaffold_missing_sections",
        "description": "Append missing standard sections to an existing Markdown meeting-notes draft.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "generate_notes_template",
        "description": "Generate a blank EN or ZH meeting-notes Markdown template.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "language": {"type": "string", "enum": ["en", "zh"]},
            },
        },
    },
    {
        "name": "render_lint_report",
        "description": "Render a lint_meeting_notes result as Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "lint": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
            "required": ["lint"],
        },
    },
]


def check_action_item_hygiene(markdown: str) -> dict[str, Any]:
    """Check checklist lines (`- [ ] ...`) for owner and due-date completeness."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    items: list[dict[str, Any]] = []
    missing_owner = 0
    missing_due = 0

    for line_no, raw in enumerate(markdown.splitlines(), start=1):
        m = _CHECKLIST_RE.match(raw)
        if not m:
            continue
        body = m.group(1).strip()
        has_owner = bool(_OWNER_RE.search(body))
        has_due = bool(_DATE_RE.search(body))
        issues: list[str] = []
        if not has_owner:
            missing_owner += 1
            issues.append("missing_owner")
        if not has_due:
            missing_due += 1
            issues.append("missing_due_date")
        items.append({
            "line": line_no,
            "text": body[:120],
            "has_owner": has_owner,
            "has_due_date": has_due,
            "issues": issues,
        })

    clean_count = sum(1 for it in items if not it["issues"])
    hygiene_pct = round((clean_count / len(items)) * 100.0, 1) if items else 100.0
    return {
        "total_actions": len(items),
        "clean_actions": clean_count,
        "missing_owner_count": missing_owner,
        "missing_due_count": missing_due,
        "hygiene_pct": hygiene_pct,
        "items": items,
    }


def lint_meeting_notes(markdown: str) -> dict[str, Any]:
    """Lint Markdown meeting notes for structural invariants, hygiene, and leftover placeholders."""
    if not isinstance(markdown, str) or not markdown.strip():
        raise ValueError("markdown must be a non-empty string")
    lines = markdown.splitlines()
    present: list[str] = []
    missing: list[str] = []
    score = 0

    for key, _kind, weight, pattern, _stub in _SECTION_SPECS:
        rx = re.compile(pattern, re.IGNORECASE | re.MULTILINE)
        found = any(rx.search(ln) for ln in lines)
        if found:
            present.append(key)
            score += weight
        else:
            missing.append(key)

    placeholders: list[dict[str, Any]] = []
    for line_no, raw in enumerate(lines, start=1):
        for m in _PLACEHOLDER_RE.finditer(raw):
            placeholders.append({"line": line_no, "token": m.group(0)})

    hygiene = check_action_item_hygiene(markdown)
    if hygiene["total_actions"] > 0:
        penalty = min(18, hygiene["missing_owner_count"] * 5 + hygiene["missing_due_count"] * 4)
        score -= penalty
    if placeholders:
        score -= min(12, len(placeholders) * 3)

    final_score = max(0, min(100, score))
    grade = "A" if final_score >= 90 else "B" if final_score >= 80 else "C" if final_score >= 65 else "D" if final_score >= 50 else "F"
    passed = final_score >= 75 and "decisions" in present and "actions" in present and not placeholders
    return {
        "score": final_score,
        "grade": grade,
        "passed": passed,
        "present_sections": present,
        "missing_sections": missing,
        "action_hygiene": hygiene,
        "placeholder_count": len(placeholders),
        "placeholders": placeholders,
    }


def scaffold_missing_sections(markdown: str) -> dict[str, Any]:
    """Append Markdown stubs for every missing standard meeting-notes section."""
    lint = lint_meeting_notes(markdown)
    missing = lint["missing_sections"]
    if not missing:
        return {"added_sections": [], "markdown": markdown.rstrip()}

    stub_map = {key: stub for key, _kind, _w, _pat, stub in _SECTION_SPECS}
    parts = [markdown.rstrip()]
    meta_stubs = [stub_map[k] for k in missing if k in ("date", "attendees")]
    body_stubs = [stub_map[k] for k in missing if k not in ("date", "attendees")]

    if meta_stubs:
        parts.append("\n".join(meta_stubs))
    for st in body_stubs:
        parts.append(st)

    return {
        "added_sections": missing,
        "markdown": "\n\n".join(parts),
    }


def generate_notes_template(title: str = "Team Sync Notes", language: str = "en") -> dict[str, Any]:
    """Generate a complete EN or ZH meeting-notes Markdown template."""
    if language not in ("en", "zh"):
        raise ValueError("language must be 'en' or 'zh'")
    if language == "zh":
        md = (
            f"# {title}\n\n"
            "- **日期**: YYYY-MM-DD\n"
            "- **参会人**: @成员1, @成员2\n\n"
            "## 背景\n- 简要说明本次会议目标与讨论范围。\n\n"
            "## 决策\n- 记录达成的结论及原因。\n\n"
            "## 行动项\n- [ ] 任务描述 — @owner (due: YYYY-MM-DD)\n\n"
            "## 待议\n- 记录遗留问题或延后议题。\n\n"
            "## 下次同步\n- **下次会议**: YYYY-MM-DD\n"
        )
    else:
        md = (
            f"# {title}\n\n"
            "- **Date**: YYYY-MM-DD\n"
            "- **Attendees**: @person1, @person2\n\n"
            "## Context\n- Brief purpose and key discussion points.\n\n"
            "## Decisions\n- Record agreed decisions and rationale.\n\n"
            "## Action Items\n- [ ] Task description — @owner (due: YYYY-MM-DD)\n\n"
            "## Parking Lot\n- Capture deferred topics or open questions.\n\n"
            "## Next Sync\n- **Next meeting**: YYYY-MM-DD\n"
        )
    return {"language": language, "title": title, "markdown": md}


def render_lint_report(
    lint: dict[str, Any],
    fmt: str = "markdown",
    title: str = "Meeting Notes Lint Report",
) -> dict[str, Any]:
    """Render a lint_meeting_notes result as Markdown or JSON."""
    if not isinstance(lint, dict):
        raise ValueError("lint must be an object")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, **lint}, ensure_ascii=False, indent=2)}

    hy = lint.get("action_hygiene", {})
    lines = [
        f"# {title}",
        f"- **Score**: {lint.get('score', 0)}/100 (Grade **{lint.get('grade', 'N/A')}**) | **Passed**: {'Yes' if lint.get('passed') else 'No'}",
        f"- **Missing Sections**: {', '.join(lint.get('missing_sections', [])) or 'none'}",
        f"- **Action Hygiene**: {hy.get('hygiene_pct', 100)}% (missing owner: {hy.get('missing_owner_count', 0)}, missing due: {hy.get('missing_due_count', 0)})",
        f"- **Placeholders Found**: {lint.get('placeholder_count', 0)}",
    ]
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "lint_meeting_notes":
            result = lint_meeting_notes(payload["markdown"])
        elif name == "check_action_item_hygiene":
            result = check_action_item_hygiene(payload["markdown"])
        elif name == "scaffold_missing_sections":
            result = scaffold_missing_sections(payload["markdown"])
        elif name == "generate_notes_template":
            result = generate_notes_template(
                str(payload.get("title", "Team Sync Notes")),
                str(payload.get("language", "en")),
            )
        elif name == "render_lint_report":
            result = render_lint_report(
                payload["lint"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "Meeting Notes Lint Report")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Meeting notes structure and hygiene linter")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, args_obj)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
