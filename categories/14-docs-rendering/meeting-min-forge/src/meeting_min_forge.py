"""Structured Meeting Minutes & Action Compiler (结构化会议纪要与待办行动编译器).

Pure Python 3.12 standard-library plugin providing:
- Bilingual raw meeting-note parsing (metadata, decisions, actions, open questions)
- Action-item auditing (ownerless, missing due dates, overdue detection, load balance)
- Clean Markdown meeting minutes rendering
- Owner-grouped follow-up reminder payload generation
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-meeting-min-forge"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_meeting_notes",
        "description": "Parse raw meeting notes into metadata, decisions, actions, and open questions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notes": {"type": "string"},
            },
            "required": ["notes"],
        },
    },
    {
        "name": "audit_action_items",
        "description": "Audit action items for missing owners, missing due dates, and overdue status.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notes": {"type": "string"},
                "reference_date": {"type": "string", "description": "Optional YYYY-MM-DD reference date."},
            },
            "required": ["notes"],
        },
    },
    {
        "name": "render_minutes_markdown",
        "description": "Render structured bilingual meeting minutes as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notes": {"type": "string"},
                "reference_date": {"type": "string"},
            },
            "required": ["notes"],
        },
    },
    {
        "name": "build_followup_reminders",
        "description": "Group pending action items by owner into structured follow-up reminders.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notes": {"type": "string"},
                "reference_date": {"type": "string"},
            },
            "required": ["notes"],
        },
    },
]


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


def _extract_action_fields(text: str, done: bool, idx: int) -> dict[str, Any]:
    owner_m = re.search(r"@([A-Za-z0-9_.\u4e00-\u9fff-]+)", text)
    owner = owner_m.group(1) if owner_m else ""
    if not owner:
        zh_owner = re.search(r"(?:负责人|owner)[:：][ \t]*([A-Za-z0-9_.\u4e00-\u9fff-]+)", text, re.IGNORECASE)
        if zh_owner:
            owner = zh_owner.group(1)

    due_m = re.search(r"(?:due|by|deadline|截止(?:日期)?)[:：]?[ \t]*(\d{4}-\d{2}-\d{2})", text, re.IGNORECASE)
    if not due_m:
        due_m = re.search(r"(\d{4}-\d{2}-\d{2})", text)
    due_date = due_m.group(1) if due_m else ""

    clean = re.sub(r"@[A-Za-z0-9_.\u4e00-\u9fff-]+", "", text)
    clean = re.sub(r"\(?\b(?:due|by|deadline|截止(?:日期)?)[:：]?[ \t]*\d{4}-\d{2}-\d{2}\)?", "", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\s{2,}", " ", clean).strip(" ,;；-—")

    return {
        "id": f"ACT-{idx:03d}",
        "task": clean or text.strip(),
        "owner": owner,
        "due_date": due_date,
        "done": done,
    }


def parse_meeting_notes(notes: str) -> dict[str, Any]:
    """Parse raw meeting notes into structured metadata, decisions, actions, and questions."""
    if not isinstance(notes, str):
        raise ValueError("notes must be a string")

    title = "Untitled Meeting"
    meeting_date = ""
    attendees: list[str] = []
    decisions: list[str] = []
    actions: list[dict[str, Any]] = []
    questions: list[str] = []
    risks: list[str] = []

    for raw in notes.replace("\r\n", "\n").splitlines():
        s = raw.strip()
        if not s:
            continue

        m_title = re.match(r"^(?:Meeting|Title|会议|主题)[:：][ \t]*(.+)$", s, re.IGNORECASE)
        if m_title:
            title = m_title.group(1).strip()
            continue

        m_date = re.match(r"^(?:Date|日期)[:：][ \t]*(\d{4}-\d{2}-\d{2})", s, re.IGNORECASE)
        if m_date:
            meeting_date = m_date.group(1)
            continue

        m_att = re.match(r"^(?:Attendees|Participants|参会人)[:：][ \t]*(.+)$", s, re.IGNORECASE)
        if m_att:
            attendees = [a.strip().lstrip("@") for a in re.split(r"[,，;；]+", m_att.group(1)) if a.strip()]
            continue

        m_dec = re.match(r"^(?:[-*+]\s+)?(?:\[DECISION\]|(?:Decision|决议|结论)[:：])[ \t]*(.+)$", s, re.IGNORECASE)
        if m_dec:
            decisions.append(m_dec.group(1).strip())
            continue

        m_chk = re.match(r"^[-*+]\s+\[([ xX])\]\s+(.+)$", s)
        if m_chk:
            done = m_chk.group(1).lower() == "x"
            actions.append(_extract_action_fields(m_chk.group(2).strip(), done=done, idx=len(actions) + 1))
            continue

        m_act = re.match(r"^(?:[-*+]\s+)?(?:\[ACTION\]|(?:Action|TODO|AI|待办|行动)[:：])[ \t]*(.+)$", s, re.IGNORECASE)
        if m_act:
            actions.append(_extract_action_fields(m_act.group(1).strip(), done=False, idx=len(actions) + 1))
            continue

        m_q = re.match(r"^(?:[-*+]\s+)?(?:\[OPEN\]|(?:Open\s+Question|Question|Q|待确认|问题)[:：])[ \t]*(.+)$", s, re.IGNORECASE)
        if m_q:
            questions.append(m_q.group(1).strip())
            continue

        m_r = re.match(r"^(?:[-*+]\s+)?(?:\[RISK\]|(?:Risk|Blocker|风险|阻塞)[:：])[ \t]*(.+)$", s, re.IGNORECASE)
        if m_r:
            risks.append(m_r.group(1).strip())
            continue

    return {
        "title": title,
        "date": meeting_date,
        "attendees": attendees,
        "decision_count": len(decisions),
        "action_count": len(actions),
        "question_count": len(questions),
        "decisions": decisions,
        "actions": actions,
        "open_questions": questions,
        "risks": risks,
    }


def audit_action_items(notes: str, reference_date: str | None = None) -> dict[str, Any]:
    """Audit parsed action items for missing owners, missing due dates, and overdue items."""
    parsed = parse_meeting_notes(notes)
    ref_day = _parse_iso_date(reference_date) or _parse_iso_date(parsed["date"]) or date.today()

    ownerless: list[str] = []
    undated: list[str] = []
    overdue: list[str] = []
    owner_load: Counter[str] = Counter()

    for act in parsed["actions"]:
        if act["done"]:
            continue
        if not act["owner"]:
            ownerless.append(act["id"])
        else:
            owner_load[act["owner"]] += 1

        if not act["due_date"]:
            undated.append(act["id"])
        else:
            due_d = _parse_iso_date(act["due_date"])
            if due_d is not None and due_d < ref_day:
                overdue.append(act["id"])

    healthy = not ownerless and not overdue
    return {
        "healthy": healthy,
        "reference_date": ref_day.isoformat(),
        "open_action_count": sum(1 for a in parsed["actions"] if not a["done"]),
        "ownerless_ids": ownerless,
        "undated_ids": undated,
        "overdue_ids": overdue,
        "owner_load": dict(owner_load.most_common()),
    }


def render_minutes_markdown(notes: str, reference_date: str | None = None) -> dict[str, Any]:
    """Render structured bilingual meeting minutes as Markdown."""
    parsed = parse_meeting_notes(notes)
    audit = audit_action_items(notes, reference_date=reference_date)
    lines = [
        f"# {parsed['title']}",
        "",
        f"- **Date / 日期:** {parsed['date'] or 'TBD'}",
        f"- **Attendees / 参会人:** {', '.join(parsed['attendees']) or 'TBD'}",
        "",
    ]

    if parsed["decisions"]:
        lines.extend(["## Decisions / 决议", ""])
        for idx, dec in enumerate(parsed["decisions"], start=1):
            lines.append(f"{idx}. {dec}")
        lines.append("")

    if parsed["actions"]:
        lines.extend([
            "## Action Items / 待办行动",
            "",
            "| ID | Status | Owner | Due Date | Task |",
            "| --- | --- | --- | --- | --- |",
        ])
        for act in parsed["actions"]:
            st = "DONE" if act["done"] else ("OVERDUE" if act["id"] in audit["overdue_ids"] else "OPEN")
            owner = f"@{act['owner']}" if act["owner"] else "**UNASSIGNED**"
            due = act["due_date"] or "TBD"
            lines.append(f"| `{act['id']}` | `{st}` | {owner} | {due} | {act['task'].replace('|', '/')} |")
        lines.append("")

    if parsed["open_questions"]:
        lines.extend(["## Open Questions / 待确认问题", ""])
        for q in parsed["open_questions"]:
            lines.append(f"- {q}")
        lines.append("")

    if parsed["risks"]:
        lines.extend(["## Risks & Blockers / 风险与阻塞", ""])
        for r in parsed["risks"]:
            lines.append(f"- {r}")

    return {
        "title": parsed["title"],
        "healthy": audit["healthy"],
        "markdown": "\n".join(lines).strip(),
    }


def build_followup_reminders(notes: str, reference_date: str | None = None) -> dict[str, Any]:
    """Group open action items by owner into structured follow-up reminders."""
    parsed = parse_meeting_notes(notes)
    audit = audit_action_items(notes, reference_date=reference_date)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for act in parsed["actions"]:
        if act["done"]:
            continue
        owner_key = act["owner"] or "UNASSIGNED"
        grouped[owner_key].append(
            {
                "id": act["id"],
                "task": act["task"],
                "due_date": act["due_date"] or "TBD",
                "overdue": act["id"] in audit["overdue_ids"],
            }
        )

    reminders = [
        {
            "owner": owner,
            "open_count": len(items),
            "items": items,
            "message": f"Follow-up ({parsed['title']}): {len(items)} open item(s) — " + "; ".join(f"{it['id']}: {it['task']} (due {it['due_date']})" for it in items),
        }
        for owner, items in sorted(grouped.items())
    ]
    return {
        "meeting_title": parsed["title"],
        "owner_count": len(reminders),
        "total_open": sum(r["open_count"] for r in reminders),
        "reminders": reminders,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "parse_meeting_notes":
        return parse_meeting_notes(notes=args.get("notes", ""))
    if name == "audit_action_items":
        return audit_action_items(notes=args.get("notes", ""), reference_date=args.get("reference_date"))
    if name == "render_minutes_markdown":
        return render_minutes_markdown(notes=args.get("notes", ""), reference_date=args.get("reference_date"))
    if name == "build_followup_reminders":
        return build_followup_reminders(notes=args.get("notes", ""), reference_date=args.get("reference_date"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Structured Meeting Minutes & Action Compiler CLI")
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
