"""Markdown checkbox task-list rollup, overdue, owner, and blocker tracker."""

from __future__ import annotations

import argparse
from collections import OrderedDict, defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-doc-checklist-md"

_FENCE_PAT = r"^\s*(```+|~~~+)"
_HEADING_PAT = r"^#{1,6}\s+(.+?)\s*$"
_TASK_PAT = r"^\s*[-*+]\s+\[([ xX])\]\s+(.+?)\s*$"
_OWNER_PAT = r"@([A-Za-z0-9_.-]+)"
_DUE_PAT = r"\bdue[:=](\d{4}-\d{2}-\d{2})\b"
_PRIO_PAT = r"\[(P[0-3])\]"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_task_checklists",
        "description": "Parse - [x] / - [ ] Markdown tasks with section, owner, due date, and blocked state.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "compute_checklist_rollup",
        "description": "Compute overall/section completion %, overdue counts, blockers, and owner totals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "as_of": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "render_progress_markdown",
        "description": "Render a Markdown progress report with ASCII bars, section table, and blockers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "as_of": {"type": "string"},
                "title": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "extract_action_digest",
        "description": "List open blocked or overdue tasks sorted by priority for stand-up digests.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "as_of": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
]


def _progress_bar(pct: float, width: int = 12) -> str:
    filled = int(round(max(0.0, min(100.0, pct)) / 100.0 * width))
    return "#" * filled + "-" * (width - filled)


def parse_task_checklists(markdown: str) -> dict[str, Any]:
    """Extract all checkbox tasks from Markdown skipping fenced code blocks."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    tasks: list[dict[str, Any]] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    section = "General"

    for line_no, line in enumerate(markdown.splitlines(), start=1):
        fm = re.match(_FENCE_PAT, line)
        if fm:
            mk = fm.group(1)
            if not in_fence:
                in_fence, fence_char, fence_len = True, mk[0], len(mk)
            elif mk[0] == fence_char and len(mk) >= fence_len:
                in_fence = False
            continue
        if in_fence:
            continue
        hm = re.match(_HEADING_PAT, line)
        if hm:
            section = hm.group(1).strip()
            continue
        tm = re.match(_TASK_PAT, line)
        if not tm:
            continue
        done = tm.group(1).lower() == "x"
        raw_text = tm.group(2).strip()
        blocked = bool(re.search(r"\[(BLOCKED|阻塞)\]", raw_text, flags=re.IGNORECASE))
        om = re.search(_OWNER_PAT, raw_text)
        owner = om.group(1) if om else ""
        dm = re.search(_DUE_PAT, raw_text, flags=re.IGNORECASE)
        due = dm.group(1) if dm else ""
        pm = re.search(_PRIO_PAT, raw_text, flags=re.IGNORECASE)
        prio = pm.group(1).upper() if pm else "P2"

        clean = re.sub(r"\[(BLOCKED|阻塞)\]", "", raw_text, flags=re.IGNORECASE)
        clean = re.sub(_PRIO_PAT, "", clean, flags=re.IGNORECASE)
        clean = re.sub(_OWNER_PAT, "", clean)
        clean = re.sub(_DUE_PAT, "", clean, flags=re.IGNORECASE)
        label = " ".join(clean.split()).strip()

        tasks.append(
            {
                "line": line_no,
                "section": section,
                "done": done,
                "blocked": blocked,
                "owner": owner,
                "due": due,
                "priority": prio,
                "text": label or raw_text,
            }
        )

    done_cnt = sum(1 for t in tasks if t["done"])
    return {
        "total_count": len(tasks),
        "done_count": done_cnt,
        "open_count": len(tasks) - done_cnt,
        "tasks": tasks,
    }


def compute_checklist_rollup(markdown: str, as_of: str = "2026-12-26") -> dict[str, Any]:
    """Compute completion %, section metrics, overdue counts, and owner rollup."""
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", as_of.strip()):
        raise ValueError("as_of must be YYYY-MM-DD")
    parsed = parse_task_checklists(markdown)
    tasks = parsed["tasks"]
    by_sec: OrderedDict[str, dict[str, int]] = OrderedDict()
    by_owner: dict[str, dict[str, int]] = defaultdict(lambda: {"done": 0, "open": 0, "overdue": 0, "blocked": 0})
    overdue_count = 0
    blocked_count = 0

    for t in tasks:
        sec_b = by_sec.setdefault(t["section"], {"total": 0, "done": 0, "open": 0, "blocked": 0, "overdue": 0})
        sec_b["total"] += 1
        ow = t["owner"] or "unassigned"
        is_overdue = (not t["done"]) and bool(t["due"]) and t["due"] < as_of
        if t["done"]:
            sec_b["done"] += 1
            by_owner[ow]["done"] += 1
        else:
            sec_b["open"] += 1
            by_owner[ow]["open"] += 1
            if t["blocked"]:
                sec_b["blocked"] += 1
                by_owner[ow]["blocked"] += 1
                blocked_count += 1
            if is_overdue:
                sec_b["overdue"] += 1
                by_owner[ow]["overdue"] += 1
                overdue_count += 1

    sections = []
    for name, st in by_sec.items():
        pct = round((st["done"] / st["total"]) * 100.0, 1) if st["total"] else 100.0
        sections.append({"section": name, **st, "completion_pct": pct})

    total = parsed["total_count"]
    overall_pct = round((parsed["done_count"] / total) * 100.0, 1) if total else 100.0
    owners = [{"owner": k, **v} for k, v in sorted(by_owner.items())]
    return {
        "as_of": as_of,
        "total_count": total,
        "done_count": parsed["done_count"],
        "open_count": parsed["open_count"],
        "overdue_count": overdue_count,
        "blocked_count": blocked_count,
        "completion_pct": overall_pct,
        "sections": sections,
        "owners": owners,
    }


def extract_action_digest(markdown: str, as_of: str = "2026-12-26") -> dict[str, Any]:
    """Return open blocked or overdue tasks sorted by priority."""
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", as_of.strip()):
        raise ValueError("as_of must be YYYY-MM-DD")
    parsed = parse_task_checklists(markdown)
    urgent: list[dict[str, Any]] = []
    for t in parsed["tasks"]:
        if t["done"]:
            continue
        overdue = bool(t["due"]) and t["due"] < as_of
        if t["blocked"] or overdue:
            urgent.append(
                {
                    **t,
                    "overdue": overdue,
                    "reason": "blocked+overdue" if (t["blocked"] and overdue) else ("blocked" if t["blocked"] else "overdue"),
                }
            )
    urgent.sort(key=lambda x: (x["priority"], not x["blocked"], x["due"] or "9999-99-99", x["line"]))
    return {"as_of": as_of, "urgent_count": len(urgent), "items": urgent}


def render_progress_markdown(
    markdown: str,
    as_of: str = "2026-12-26",
    title: str = "Checklist Progress Rollup",
) -> dict[str, Any]:
    """Render a Markdown progress summary with ASCII bars and blocker digest."""
    rollup = compute_checklist_rollup(markdown, as_of=as_of)
    digest = extract_action_digest(markdown, as_of=as_of)
    bar = _progress_bar(rollup["completion_pct"])
    lines = [
        f"# {title}",
        "",
        f"- **Overall:** `[{bar}]` **{rollup['completion_pct']:.1f}%** ({rollup['done_count']}/{rollup['total_count']} done · {rollup['overdue_count']} overdue · {rollup['blocked_count']} blocked)",
        "",
        "| Section | Progress | Done/Total | Overdue | Blocked |",
        "| --- | --- | :---: | ---: | ---: |",
    ]
    for s in rollup["sections"]:
        lines.append(
            f"| {s['section']} | `{_progress_bar(s['completion_pct'], 8)}` {s['completion_pct']:.0f}% | "
            f"{s['done']}/{s['total']} | {s['overdue']} | {s['blocked']} |"
        )
    if digest["items"]:
        lines.extend(["", "## Attention Needed", ""])
        for it in digest["items"]:
            ow = f"@{it['owner']}" if it["owner"] else "@unassigned"
            lines.append(f"- `{it['priority']}` [{it['reason']}] {it['text']} ({ow})")
    return {
        "completion_pct": rollup["completion_pct"],
        "markdown": "\n".join(lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "parse_task_checklists":
        return parse_task_checklists(args.get("markdown", ""))
    if name == "compute_checklist_rollup":
        return compute_checklist_rollup(args.get("markdown", ""), as_of=str(args.get("as_of", "2026-12-26")))
    if name == "render_progress_markdown":
        return render_progress_markdown(
            args.get("markdown", ""),
            as_of=str(args.get("as_of", "2026-12-26")),
            title=str(args.get("title", "Checklist Progress Rollup")),
        )
    if name == "extract_action_digest":
        return extract_action_digest(args.get("markdown", ""), as_of=str(args.get("as_of", "2026-12-26")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Markdown checklist rollup CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments payload")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")
    payload = json.loads(ns.args)
    print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
