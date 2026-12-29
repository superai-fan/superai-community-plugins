"""Pure-stdlib Technical RFC / Design Doc workflow toolkit."""

from __future__ import annotations

import argparse
from datetime import date
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-rfc-spec-skill"

_VALID_STATUSES = ("draft", "in_review", "approved", "rejected", "superseded")
_RFC_ID_RE = re.compile(r"\bRFC-(\d{1,6})\b", re.IGNORECASE)
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$", re.MULTILINE)
_PLACEHOLDER_RE = re.compile(r"\b(TBD|TODO|FIXME|XXX)\b")
_CHECKBOX_RE = re.compile(r"^\s*[-*]\s*\[([ xX])\]\s*(.+?)\s*$")
_OWNER_RE = re.compile(r"@([A-Za-z0-9_.-]+)")

_REQUIRED_SECTIONS: tuple[str, ...] = (
    "context",
    "goals",
    "non-goals",
    "proposed design",
    "alternatives",
    "rollout",
    "security",
    "open questions",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "create_rfc",
        "description": "Scaffold a structured Technical RFC / Design Doc Markdown file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "number": {"type": "integer"},
                "existing_ids": {"type": "array", "items": {"type": "string"}},
                "status": {"type": "string", "enum": list(_VALID_STATUSES)},
                "date": {"type": "string"},
                "authors": {"type": "array", "items": {"type": "string"}},
                "reviewers": {"type": "array", "items": {"type": "string"}},
                "target_release": {"type": "string"},
                "context": {"type": "string"},
                "goals": {"type": "array", "items": {"type": "string"}},
                "non_goals": {"type": "array", "items": {"type": "string"}},
                "design": {"type": "string"},
                "alternatives": {"type": "array", "items": {"type": "object"}},
                "rollout": {"type": "string"},
                "security": {"type": "string"},
                "observability": {"type": "string"},
                "open_questions": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["title"],
        },
    },
    {
        "name": "lint_rfc",
        "description": "Lint an RFC Markdown document for required sections, metadata, and placeholders.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "track_open_questions",
        "description": "Extract resolved and open questions from an RFC and detect blockers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "score_readiness",
        "description": "Score RFC review readiness and emit prioritized remediation steps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "build_decision_summary",
        "description": "Build a Markdown decision summary table across multiple RFCs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rfcs": {"type": "array"},
                "title": {"type": "string"},
            },
            "required": ["rfcs"],
        },
    },
]


def _normalize_id(raw: str) -> str:
    match = _RFC_ID_RE.search(str(raw).strip())
    if not match:
        return str(raw).strip().upper()
    return f"RFC-{int(match.group(1)):04d}"


def _next_rfc_id(existing_ids: list[str] | None = None, number: int | None = None) -> str:
    if number is not None:
        if int(number) < 1:
            raise ValueError("number must be >= 1")
        return f"RFC-{int(number):04d}"
    highest = 0
    for raw in existing_ids or []:
        match = _RFC_ID_RE.search(str(raw))
        if match:
            highest = max(highest, int(match.group(1)))
    return f"RFC-{highest + 1:04d}"


def _parse_list_val(raw: str) -> list[str]:
    text = raw.strip()
    if not text or text in ("[]", "none", "None"):
        return []
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    return [part.strip().strip("'\"") for part in text.split(",") if part.strip()]


def _parse_frontmatter(content: str) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    lines = content.splitlines()
    if lines and lines[0].strip() == "---":
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                for line in lines[1:idx]:
                    if ":" not in line:
                        continue
                    key, val = line.split(":", 1)
                    k = key.strip().lower().replace("-", "_")
                    v = val.strip()
                    if k in ("authors", "reviewers", "tags"):
                        meta[k] = _parse_list_val(v)
                    else:
                        meta[k] = v.strip("'\"")
                break
    return meta


def _extract_section(content: str, heading_keyword: str) -> str:
    matches = list(_HEADING_RE.finditer(content))
    for idx, match in enumerate(matches):
        if heading_keyword.lower() in match.group(2).lower():
            start = match.end()
            level = len(match.group(1))
            end = len(content)
            for nxt in matches[idx + 1:]:
                if len(nxt.group(1)) <= level:
                    end = nxt.start()
                    break
            return content[start:end].strip()
    return ""


def _parse_rfc(entry: Any) -> dict[str, Any]:
    if isinstance(entry, dict) and "content" not in entry:
        return {
            "id": _normalize_id(entry.get("id", "RFC-0000")),
            "title": str(entry.get("title", "Untitled RFC")).strip(),
            "status": str(entry.get("status", "draft")).strip().lower(),
            "date": str(entry.get("date", "")).strip(),
            "authors": [str(a) for a in entry.get("authors", []) if str(a).strip()],
            "reviewers": [str(r) for r in entry.get("reviewers", []) if str(r).strip()],
            "target_release": str(entry.get("target_release", "")).strip(),
            "open_count": int(entry.get("open_questions_count", 0)),
            "body": "",
        }
    content = entry["content"] if isinstance(entry, dict) else str(entry)
    meta = _parse_frontmatter(content)
    h1 = re.search(r"^#\s+(.+?)\s*$", content, re.MULTILINE)
    raw_h1 = h1.group(1).strip() if h1 else ""
    id_match = _RFC_ID_RE.search(raw_h1)
    rfc_id = _normalize_id(meta.get("id") or (id_match.group(0) if id_match else "RFC-0000"))
    title = meta.get("title") or re.sub(r"^RFC-\d+\s*[:—-]?\s*", "", raw_h1, flags=re.IGNORECASE).strip() or "Untitled RFC"
    q_report = track_open_questions(content)
    return {
        "id": rfc_id,
        "title": title,
        "status": str(meta.get("status", "draft")).lower().strip(),
        "date": str(meta.get("date", "")).strip(),
        "authors": meta.get("authors", []),
        "reviewers": meta.get("reviewers", []),
        "target_release": str(meta.get("target_release", "")).strip(),
        "open_count": q_report["open_count"],
        "body": content,
    }


def _slugify(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:64] or "rfc"


def create_rfc(
    title: str,
    number: int | None = None,
    existing_ids: list[str] | None = None,
    status: str = "draft",
    rfc_date: str | None = None,
    authors: list[str] | None = None,
    reviewers: list[str] | None = None,
    target_release: str = "TBD",
    context: str = "",
    goals: list[str] | None = None,
    non_goals: list[str] | None = None,
    design: str = "",
    alternatives: list[dict[str, Any]] | None = None,
    rollout: str = "",
    security: str = "",
    observability: str = "",
    open_questions: list[str] | None = None,
) -> dict[str, Any]:
    """Scaffold a structured Technical RFC Markdown document."""
    if not isinstance(title, str) or not title.strip():
        raise ValueError("title must be a non-empty string")
    st = status.strip().lower()
    if st not in _VALID_STATUSES:
        raise ValueError(f"status must be one of {_VALID_STATUSES}")
    dt = rfc_date or date.today().isoformat()
    if not _ISO_DATE_RE.match(dt):
        raise ValueError("date must be YYYY-MM-DD")

    rfc_id = _next_rfc_id(existing_ids=existing_ids, number=number)
    filename = f"{rfc_id.lower()}-{_slugify(title)}.md"
    auth_list = [str(a).strip() for a in (authors or ["@author"]) if str(a).strip()]
    rev_list = [str(r).strip() for r in (reviewers or ["@reviewer"]) if str(r).strip()]
    goal_list = [str(g).strip() for g in (goals or ["TBD: define measurable engineering goal."]) if str(g).strip()]
    nongoal_list = [str(n).strip() for n in (non_goals or ["TBD: explicitly state out-of-scope items."]) if str(n).strip()]
    alt_list = alternatives if alternatives else [
        {"name": "Proposed Approach", "pros": "Meets requirements cleanly", "cons": "Requires rollout work", "decision": "Chosen"},
        {"name": "Status Quo", "pros": "Zero immediate change", "cons": "Leaves core risk unresolved", "decision": "Rejected"},
    ]
    oq_list = [str(q).strip() for q in (open_questions or []) if str(q).strip()]

    lines: list[str] = [
        "---",
        f"id: {rfc_id}",
        f"title: {title.strip()}",
        f"status: {st}",
        f"date: {dt}",
        f"authors: [{', '.join(auth_list)}]",
        f"reviewers: [{', '.join(rev_list)}]",
        f"target_release: {target_release}",
        "---",
        "",
        f"# {rfc_id}: {title.strip()}",
        "",
        "## Context",
        context.strip() or "TBD: summarize background, constraints, and why this decision is needed now.",
        "",
        "## Goals",
    ]
    lines.extend(f"- {g}" for g in goal_list)
    lines.extend(["", "## Non-Goals"])
    lines.extend(f"- {n}" for n in nongoal_list)
    lines.extend([
        "",
        "## Proposed Design",
        design.strip() or "TBD: describe architecture, interfaces, data flow, and failure handling.",
        "",
        "## Alternatives Considered",
        "| Option | Pros | Cons | Outcome |",
        "| --- | --- | --- | --- |",
    ])
    for alt in alt_list:
        lines.append(
            f"| {alt.get('name', 'Option')} | {alt.get('pros', 'TBD')} | "
            f"{alt.get('cons', 'TBD')} | {alt.get('decision', 'Considered')} |"
        )
    lines.extend([
        "",
        "## Rollout and Rollback Plan",
        rollout.strip() or "TBD: progressive rollout steps, canary criteria, and rollback trigger.",
        "",
        "## Security and Privacy",
        security.strip() or "TBD: authentication, authorization, data sensitivity, and least-privilege review.",
        "",
        "## Observability",
        observability.strip() or "TBD: key SLIs, dashboards, structured logs, and alerts.",
        "",
        "## Open Questions",
    ])
    if oq_list:
        for idx, q in enumerate(oq_list, start=1):
            if q.startswith("- ["):
                lines.append(q)
            else:
                lines.append(f"- [ ] OQ-{idx}: {q}")
    else:
        lines.append("- None open at initial draft.")

    lines.append("")
    return {
        "rfc_id": rfc_id,
        "filename": filename,
        "status": st,
        "date": dt,
        "markdown": "\n".join(lines),
    }


def track_open_questions(content: str) -> dict[str, Any]:
    """Extract resolved and open questions from an RFC Markdown document."""
    if not isinstance(content, str):
        raise ValueError("content must be a string")
    section = _extract_section(content, "open questions")
    open_items: list[dict[str, Any]] = []
    resolved_items: list[dict[str, Any]] = []
    unowned_open = 0

    for line in section.splitlines():
        stripped = line.strip()
        if not stripped or "none open" in stripped.lower():
            continue
        cb = _CHECKBOX_RE.match(line)
        if cb:
            done = cb.group(1).lower() == "x"
            text = cb.group(2).strip()
            owner_match = _OWNER_RE.search(text)
            blocker = bool(re.search(r"\b(blocker|blocking|must resolve|critical)\b", text, re.IGNORECASE))
            entry = {
                "text": text,
                "owner": f"@{owner_match.group(1)}" if owner_match else "",
                "blocker": blocker,
            }
            if done:
                resolved_items.append(entry)
            else:
                if not owner_match:
                    unowned_open += 1
                open_items.append(entry)
        elif stripped.startswith(("-", "*")) and "?" in stripped:
            text = stripped.lstrip("-* ").strip()
            owner_match = _OWNER_RE.search(text)
            if not owner_match:
                unowned_open += 1
            open_items.append({
                "text": text,
                "owner": f"@{owner_match.group(1)}" if owner_match else "",
                "blocker": bool(re.search(r"\b(blocker|blocking)\b", text, re.IGNORECASE)),
            })

    blocker_count = sum(1 for item in open_items if item["blocker"])
    return {
        "open_count": len(open_items),
        "resolved_count": len(resolved_items),
        "unowned_open_count": unowned_open,
        "blocker_count": blocker_count,
        "open_questions": open_items,
        "resolved_questions": resolved_items,
    }


def lint_rfc(content: str) -> dict[str, Any]:
    """Lint an RFC document for required sections, metadata, and placeholders."""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("content must be a non-empty string")
    meta = _parse_frontmatter(content)
    headings = [m.group(2).strip().lower() for m in _HEADING_RE.finditer(content)]
    issues: list[dict[str, str]] = []

    if not meta.get("id") or not _RFC_ID_RE.search(str(meta.get("id", ""))):
        issues.append({"rule": "missing_rfc_id", "severity": "warning", "detail": "Frontmatter should include id: RFC-XXXX."})
    status = str(meta.get("status", "")).lower().strip()
    if status not in _VALID_STATUSES:
        issues.append({"rule": "invalid_status", "severity": "error", "detail": f"Status '{status}' must be one of {_VALID_STATUSES}."})
    if not _ISO_DATE_RE.match(str(meta.get("date", ""))):
        issues.append({"rule": "invalid_or_missing_date", "severity": "warning", "detail": "Use ISO date YYYY-MM-DD in frontmatter."})
    if not meta.get("authors"):
        issues.append({"rule": "missing_authors", "severity": "warning", "detail": "Specify at least one author."})
    if not meta.get("reviewers"):
        issues.append({"rule": "missing_reviewers", "severity": "info", "detail": "Assign reviewers before requesting review."})

    missing_sections: list[str] = []
    for req in _REQUIRED_SECTIONS:
        if not any(req in h for h in headings):
            missing_sections.append(req)
            issues.append({"rule": f"missing_section:{req}", "severity": "error", "detail": f"Required section '{req}' is missing."})

    alt_sec = _extract_section(content, "alternatives")
    if alt_sec:
        table_rows = [ln for ln in alt_sec.splitlines() if ln.strip().startswith("|") and ln.strip().endswith("|")]
        bullet_items = [ln for ln in alt_sec.splitlines() if ln.strip().startswith(("-", "*"))]
        if len(table_rows) < 4 and len(bullet_items) < 2:
            issues.append({"rule": "insufficient_alternatives", "severity": "warning", "detail": "Compare at least 2 alternatives."})

    sec_text = _extract_section(content, "security")
    if sec_text and len(sec_text.split()) < 6:
        issues.append({"rule": "thin_security_section", "severity": "warning", "detail": "Expand security and privacy analysis."})

    rollout_text = _extract_section(content, "rollout")
    if rollout_text and "rollback" not in rollout_text.lower() and "revert" not in rollout_text.lower():
        issues.append({"rule": "missing_rollback_detail", "severity": "warning", "detail": "Rollout section should describe rollback criteria."})

    placeholders = _PLACEHOLDER_RE.findall(content)
    if placeholders:
        issues.append({"rule": "unresolved_placeholders", "severity": "warning", "detail": f"Found {len(placeholders)} TBD/TODO/FIXME placeholders."})

    return {
        "valid": not any(i["severity"] == "error" for i in issues),
        "metadata": meta,
        "missing_sections": missing_sections,
        "placeholder_count": len(placeholders),
        "issues": issues,
    }


def _grade(score: int) -> str:
    if score >= 90:
        return "A"
    if score >= 75:
        return "B"
    if score >= 60:
        return "C"
    return "D"


def score_readiness(content: str) -> dict[str, Any]:
    """Compute review readiness score and verdict for an RFC document."""
    lint = lint_rfc(content)
    oq = track_open_questions(content)

    score = 100
    score -= len(lint["missing_sections"]) * 12
    score -= min(20, lint["placeholder_count"] * 5)
    score -= sum(8 for i in lint["issues"] if i["rule"] in ("invalid_status", "insufficient_alternatives", "missing_rollback_detail"))
    score -= sum(5 for i in lint["issues"] if i["rule"] in ("missing_rfc_id", "invalid_or_missing_date", "missing_authors", "thin_security_section"))
    score -= oq["blocker_count"] * 15
    score -= oq["unowned_open_count"] * 5
    score = max(0, min(100, score))

    if score >= 85 and lint["valid"] and oq["blocker_count"] == 0 and lint["placeholder_count"] == 0:
        verdict = "ready_for_approval"
    elif score >= 60:
        verdict = "needs_revision"
    else:
        verdict = "draft_incomplete"

    actions: list[str] = []
    if lint["missing_sections"]:
        actions.append(f"Add missing sections: {', '.join(lint['missing_sections'])}.")
    if lint["placeholder_count"]:
        actions.append(f"Resolve {lint['placeholder_count']} TBD/TODO placeholder(s).")
    if oq["blocker_count"]:
        actions.append(f"Resolve {oq['blocker_count']} blocking open question(s).")
    if oq["unowned_open_count"]:
        actions.append(f"Assign @owners to {oq['unowned_open_count']} open question(s).")

    return {
        "score": score,
        "grade": _grade(score),
        "verdict": verdict,
        "lint": lint,
        "open_questions": oq,
        "recommended_actions": actions,
    }


def build_decision_summary(rfcs: list[Any], title: str = "RFC Decision Summary") -> dict[str, Any]:
    """Build a Markdown decision summary table across multiple RFC records."""
    if not isinstance(rfcs, list):
        raise ValueError("rfcs must be a list")
    parsed = sorted((_parse_rfc(r) for r in rfcs), key=lambda item: item["id"])
    counts: dict[str, int] = {st: 0 for st in _VALID_STATUSES}
    total_open = 0
    for item in parsed:
        st = item["status"]
        counts[st] = counts.get(st, 0) + 1
        total_open += item["open_count"]

    lines: list[str] = [
        f"# {title.strip() or 'RFC Decision Summary'}",
        "",
        "## Status Breakdown",
        "| Status | Count |",
        "| --- | --- |",
    ]
    for st in _VALID_STATUSES:
        lines.append(f"| `{st}` | {counts.get(st, 0)} |")

    lines.extend([
        "",
        "## RFC Index",
        "| ID | Title | Status | Date | Authors | Open Qs | Target Release |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ])
    for item in parsed:
        authors = ", ".join(item["authors"]) or "—"
        lines.append(
            f"| `{item['id']}` | {item['title']} | `{item['status']}` | "
            f"{item['date'] or 'TBD'} | {authors} | {item['open_count']} | {item['target_release'] or '—'} |"
        )

    return {
        "total_rfcs": len(parsed),
        "total_open_questions": total_open,
        "status_counts": counts,
        "markdown": "\n".join(lines) + "\n",
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "create_rfc":
            result = create_rfc(
                title=payload["title"],
                number=payload.get("number"),
                existing_ids=payload.get("existing_ids"),
                status=str(payload.get("status", "draft")),
                rfc_date=payload.get("date"),
                authors=payload.get("authors"),
                reviewers=payload.get("reviewers"),
                target_release=str(payload.get("target_release", "TBD")),
                context=str(payload.get("context", "")),
                goals=payload.get("goals"),
                non_goals=payload.get("non_goals"),
                design=str(payload.get("design", "")),
                alternatives=payload.get("alternatives"),
                rollout=str(payload.get("rollout", "")),
                security=str(payload.get("security", "")),
                observability=str(payload.get("observability", "")),
                open_questions=payload.get("open_questions"),
            )
        elif name == "lint_rfc":
            result = lint_rfc(payload["content"])
        elif name == "track_open_questions":
            result = track_open_questions(payload["content"])
        elif name == "score_readiness":
            result = score_readiness(payload["content"])
        elif name == "build_decision_summary":
            result = build_decision_summary(payload["rfcs"], str(payload.get("title", "RFC Decision Summary")))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Technical RFC workflow toolkit")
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
