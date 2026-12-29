"""Runbook & SOP Completeness Auditor (运维手册与 SOP 规范质检器).

Pure Python 3.12 standard-library plugin providing:
- Runbook/SOP completeness auditing (prerequisites, steps, verification, rollback, escalation)
- Review-date freshness validation and risky-operation warnings
- Internal Markdown heading anchor checking
- Structured JSON checklist extraction and Markdown QA readiness summaries
"""

from __future__ import annotations

import argparse
from datetime import date
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sop-runbook-lint"

_REQUIRED_SECTIONS: list[tuple[str, int, tuple[str, ...]]] = [
    ("prerequisites", 20, ("prerequisite", "requirements", "before you begin", "pre-check", "前置条件", "准备工作")),
    ("procedure", 25, ("procedure", "steps", "execution", "remediation", "mitigation", "操作步骤", "执行步骤", "处理流程")),
    ("verification", 20, ("verification", "validation", "confirm", "health check", "verify", "验收", "验证", "确认")),
    ("rollback", 25, ("rollback", "revert", "backout", "recovery", "fallback", "回滚", "恢复", "撤销")),
    ("escalation", 10, ("escalation", "owner", "contact", "on-call", "support", "升级", "联系人", "负责人")),
]

_RISKY_MARKERS: list[tuple[str, str]] = [
    (r"\bdrop\s+table\b|\btruncate\s+table\b", "Destructive SQL operation without explicit backup note."),
    (r"\bdelete\s+from\b(?!.*\bwhere\b)", "Unfiltered DELETE statement detected."),
    (r"\bforce[- ]?push\b|\b--force\b", "Force flag detected; ensure confirmation guard is documented."),
    (r"\brm\s+-rf\b", "Recursive force deletion command detected; double-check path scoping."),
    (r"\brestart\s+all\b|\breboot\b", "Broad restart/reboot action detected; document blast radius."),
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_runbook",
        "description": "Audit a Markdown runbook/SOP for completeness, freshness, anchors, and risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string", "description": "Raw Markdown runbook/SOP text."},
                "max_review_age_days": {"type": "integer", "default": 180},
                "reference_date": {"type": "string", "description": "Optional YYYY-MM-DD reference date."},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "check_runbook_anchors",
        "description": "Check internal #anchor links against heading slugs inside a Markdown runbook.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string", "description": "Raw Markdown runbook text."},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "extract_sop_checklist",
        "description": "Extract ordered executable checklist items grouped by phase as JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string", "description": "Raw Markdown runbook/SOP text."},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "render_readiness_markdown",
        "description": "Render a compact Markdown QA sign-off summary from a runbook audit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string", "description": "Raw Markdown runbook/SOP text."},
                "title": {"type": "string", "default": "Runbook Readiness Report"},
                "max_review_age_days": {"type": "integer", "default": 180},
                "reference_date": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
]


def _slugify(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "-", text.strip().lower()).strip("-") or "section"


def _parse_frontmatter(markdown: str) -> tuple[dict[str, str], str]:
    text = markdown.replace("\r\n", "\n").lstrip("\ufeff")
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---", 4)
    if end == -1:
        return {}, text
    meta: dict[str, str] = {}
    for line in text[4:end].splitlines():
        if ":" not in line or line.strip().startswith("#"):
            continue
        k, v = line.split(":", 1)
        meta[k.strip().lower()] = v.strip().strip('"').strip("'")
    return meta, text[end + 4 :].lstrip("\n")


def _extract_sections(body: str) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    buf: list[str] = []
    in_fence = False

    def _flush() -> None:
        nonlocal cur, buf
        if cur is not None:
            cur["content"] = "\n".join(buf).strip()
            sections.append(cur)
            buf = []

    for line in body.splitlines():
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            if cur is not None:
                buf.append(line)
            continue
        if not in_fence:
            m = re.match(r"^(#{1,6})\s+(.+?)\s*$", s)
            if m:
                _flush()
                title = m.group(2).strip()
                cur = {"level": len(m.group(1)), "title": title, "slug": _slugify(title), "content": ""}
                continue
        if cur is not None:
            buf.append(line)
    _flush()
    return sections


def _parse_iso_date(raw: str | None) -> date | None:
    if not raw:
        return None
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", raw)
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def check_runbook_anchors(markdown: str) -> dict[str, Any]:
    """Verify all internal #anchor links resolve to heading slugs."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    _, body = _parse_frontmatter(markdown)
    sections = _extract_sections(body)
    valid_slugs = {sec["slug"] for sec in sections}
    broken: list[dict[str, Any]] = []
    checked = 0
    in_fence = False

    for line_no, line in enumerate(body.splitlines(), start=1):
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        clean = re.sub(r"`[^`]+`", "", line)
        for m in re.finditer(r"\[([^\]]+)\]\((#[^)]+)\)", clean):
            frag = m.group(2)[1:].strip().lower()
            checked += 1
            if frag not in valid_slugs:
                broken.append({"line": line_no, "label": m.group(1), "anchor": m.group(2)})

    return {
        "valid": len(broken) == 0,
        "heading_count": len(sections),
        "anchors_checked": checked,
        "broken_count": len(broken),
        "broken_anchors": broken,
    }


def _find_review_date(meta: dict[str, str], body: str) -> str | None:
    for key in ("last_reviewed", "reviewed_at", "review_date", "updated"):
        if meta.get(key):
            return meta[key]
    m = re.search(r"(?:last\s+reviewed|review\s+date|复审日期|更新日期)\s*[:：]\s*(\d{4}-\d{2}-\d{2})", body, re.IGNORECASE)
    return m.group(1) if m else None


def audit_runbook(
    markdown: str,
    max_review_age_days: int = 180,
    reference_date: str | None = None,
) -> dict[str, Any]:
    """Audit runbook/SOP completeness, review freshness, anchors, and risky commands."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    if max_review_age_days <= 0:
        raise ValueError("max_review_age_days must be positive")

    meta, body = _parse_frontmatter(markdown)
    sections = _extract_sections(body)
    titles_lower = [sec["title"].lower() for sec in sections]

    score = 0
    section_checks: dict[str, dict[str, Any]] = {}
    missing_sections: list[str] = []
    findings: list[dict[str, str]] = []

    for key, weight, aliases in _REQUIRED_SECTIONS:
        matched = None
        for sec, tl in zip(sections, titles_lower):
            if any(a in tl for a in aliases):
                matched = sec
                break
        if matched is not None:
            has_body = len(matched["content"].strip()) >= 8
            if has_body:
                score += weight
            else:
                score += max(0, weight // 2)
                findings.append({"severity": "warning", "code": f"THIN_{key.upper()}", "message": f"Section '{matched['title']}' has minimal content."})
            section_checks[key] = {"present": True, "heading": matched["title"], "substantial": has_body}
        else:
            missing_sections.append(key)
            sev = "error" if key in ("rollback", "verification", "procedure") else "warning"
            findings.append({"severity": sev, "code": f"MISSING_{key.upper()}", "message": f"Missing required section: {key}."})
            section_checks[key] = {"present": False, "heading": "", "substantial": False}

    raw_review = _find_review_date(meta, body)
    parsed_review = _parse_iso_date(raw_review)
    ref_day = _parse_iso_date(reference_date) or date.today()
    review_age_days: int | None = None
    review_fresh = False
    if parsed_review is None:
        findings.append({"severity": "warning", "code": "MISSING_REVIEW_DATE", "message": "No valid YYYY-MM-DD review date found."})
    else:
        review_age_days = (ref_day - parsed_review).days
        review_fresh = review_age_days <= max_review_age_days
        if not review_fresh:
            findings.append(
                {
                    "severity": "warning",
                    "code": "STALE_REVIEW",
                    "message": f"Runbook last reviewed {review_age_days} days ago (limit {max_review_age_days}).",
                }
            )
            score = max(0, score - 8)

    if not meta.get("owner") and not section_checks["escalation"]["present"]:
        findings.append({"severity": "info", "code": "MISSING_OWNER", "message": "Consider adding frontmatter 'owner' field."})

    anchor_report = check_runbook_anchors(markdown)
    if not anchor_report["valid"]:
        findings.append(
            {
                "severity": "error",
                "code": "BROKEN_ANCHORS",
                "message": f"Found {anchor_report['broken_count']} broken internal anchor(s).",
            }
        )
        score = max(0, score - 10)

    risky_hits: list[dict[str, Any]] = []
    for line_no, line in enumerate(body.splitlines(), start=1):
        for pat, msg in _RISKY_MARKERS:
            if re.search(pat, line, re.IGNORECASE):
                risky_hits.append({"line": line_no, "snippet": line.strip()[:100], "message": msg})
                findings.append({"severity": "warning", "code": "RISKY_OPERATION", "message": f"Line {line_no}: {msg}"})

    score = max(0, min(100, score))
    ready = score >= 80 and not any(f["severity"] == "error" for f in findings)
    return {
        "ready": ready,
        "score": score,
        "owner": meta.get("owner", ""),
        "last_reviewed": parsed_review.isoformat() if parsed_review else None,
        "review_age_days": review_age_days,
        "review_fresh": review_fresh,
        "section_checks": section_checks,
        "missing_sections": missing_sections,
        "broken_anchors": anchor_report["broken_anchors"],
        "risky_operations": risky_hits,
        "finding_count": len(findings),
        "findings": findings,
    }


def _classify_phase(heading: str) -> str:
    hl = heading.lower()
    for key, _, aliases in _REQUIRED_SECTIONS:
        if any(a in hl for a in aliases):
            return key
    return "general"


def extract_sop_checklist(markdown: str) -> dict[str, Any]:
    """Extract executable checklist steps grouped by operational phase."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    _, body = _parse_frontmatter(markdown)
    sections = _extract_sections(body)
    items: list[dict[str, Any]] = []
    step_id = 1

    for sec in sections:
        phase = _classify_phase(sec["title"])
        in_fence = False
        for line in sec["content"].splitlines():
            s = line.strip()
            if s.startswith("```") or s.startswith("~~~"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            m = re.match(r"^(?:\d+[.)]|[-*+]\s+\[[ xX]\]|[-*+])\s+(.+)$", s)
            if m:
                items.append(
                    {
                        "id": f"STEP-{step_id:03d}",
                        "phase": phase,
                        "section": sec["title"],
                        "text": m.group(1).strip(),
                        "checked": False,
                    }
                )
                step_id += 1

    phase_counts: dict[str, int] = {}
    for item in items:
        phase_counts[item["phase"]] = phase_counts.get(item["phase"], 0) + 1

    return {
        "total_steps": len(items),
        "phase_counts": phase_counts,
        "items": items,
    }


def render_readiness_markdown(
    markdown: str,
    title: str = "Runbook Readiness Report",
    max_review_age_days: int = 180,
    reference_date: str | None = None,
) -> dict[str, Any]:
    """Render a compact Markdown QA sign-off summary for a runbook audit."""
    audit = audit_runbook(markdown, max_review_age_days=max_review_age_days, reference_date=reference_date)
    status_badge = "READY" if audit["ready"] else "NEEDS_WORK"
    lines = [
        f"# {title}",
        "",
        f"- **Status:** `{status_badge}`",
        f"- **Score:** `{audit['score']}/100`",
        f"- **Owner:** {audit['owner'] or 'Unassigned'}",
        f"- **Last Reviewed:** {audit['last_reviewed'] or 'Missing'}",
        "",
        "## Required Sections",
        "",
        "| Section | Present | Substantial | Heading |",
        "| --- | --- | --- | --- |",
    ]
    for key, info in audit["section_checks"].items():
        lines.append(
            f"| `{key}` | {'Yes' if info['present'] else 'No'} | "
            f"{'Yes' if info['substantial'] else 'No'} | {info['heading'] or '-'} |"
        )
    if audit["findings"]:
        lines.extend(["", "## Findings", ""])
        for f in audit["findings"]:
            lines.append(f"- **[{f['severity'].upper()}]** `{f['code']}`: {f['message']}")
    return {
        "ready": audit["ready"],
        "score": audit["score"],
        "markdown": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "audit_runbook":
        return audit_runbook(
            markdown=args.get("markdown", ""),
            max_review_age_days=int(args.get("max_review_age_days", 180)),
            reference_date=args.get("reference_date"),
        )
    if name == "check_runbook_anchors":
        return check_runbook_anchors(markdown=args.get("markdown", ""))
    if name == "extract_sop_checklist":
        return extract_sop_checklist(markdown=args.get("markdown", ""))
    if name == "render_readiness_markdown":
        return render_readiness_markdown(
            markdown=args.get("markdown", ""),
            title=args.get("title", "Runbook Readiness Report"),
            max_review_age_days=int(args.get("max_review_age_days", 180)),
            reference_date=args.get("reference_date"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Runbook & SOP Completeness Auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, payload)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
