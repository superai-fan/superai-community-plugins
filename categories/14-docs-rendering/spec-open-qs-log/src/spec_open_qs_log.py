"""RFC/design-doc open-question extractor, decision log, and signoff gatekeeper."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-spec-open-qs-log"

_FENCE_PAT = r"^\s*(```+|~~~+)"
_HEADING_PAT = r"^#{1,6}\s+(.+?)\s*$"
_TAG_PAT = r"\[(OPEN|TBD|TODO|DECISION|RESOLVED)\]"
_PRIO_PAT = r"\[(P[0-3])\]"
_OWNER_PAT = r"@([A-Za-z0-9_.-]+)"
_DUE_PAT = r"\bdue[:=](\d{4}-\d{2}-\d{2})\b"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_open_items",
        "description": "Extract [OPEN], [TBD], [TODO], [DECISION], and [RESOLVED] markers with owner/due/priority.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "check_signoff_gate",
        "description": "Evaluate signoff readiness by blocking unresolved P0/TBD items and flagging overdue owners.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "as_of": {"type": "string"},
                "require_owners": {"type": "boolean"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "render_status_table",
        "description": "Generate a Markdown open-questions and decision-log status table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "title": {"type": "string"},
                "as_of": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "summarize_by_owner",
        "description": "Summarize open, P0, overdue, and decided items per owner.",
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


def _is_valid_date(raw: str) -> bool:
    return bool(re.match(r"^\d{4}-\d{2}-\d{2}$", raw.strip()))


def extract_open_items(markdown: str) -> dict[str, Any]:
    """Scan Markdown draft for tagged open questions and decisions."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    items: list[dict[str, Any]] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    section = "Overview"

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

        tm = re.search(_TAG_PAT, line, flags=re.IGNORECASE)
        if not tm:
            continue
        tag = tm.group(1).upper()
        status = "closed" if tag in ("DECISION", "RESOLVED") else "open"
        pm = re.search(_PRIO_PAT, line, flags=re.IGNORECASE)
        priority = pm.group(1).upper() if pm else "P2"
        om = re.search(_OWNER_PAT, line)
        owner = om.group(1) if om else ""
        dm = re.search(_DUE_PAT, line, flags=re.IGNORECASE)
        due = dm.group(1) if dm else ""

        clean = re.sub(r"^\s*[-*+]\s+", "", line).strip()
        clean = re.sub(_TAG_PAT, "", clean, flags=re.IGNORECASE)
        clean = re.sub(_PRIO_PAT, "", clean, flags=re.IGNORECASE)
        clean = re.sub(_OWNER_PAT, "", clean)
        clean = re.sub(_DUE_PAT, "", clean, flags=re.IGNORECASE)
        summary = " ".join(clean.split()).strip(" :-")

        items.append(
            {
                "id": f"Q-{len(items) + 1}",
                "line": line_no,
                "section": section,
                "tag": tag,
                "status": status,
                "priority": priority,
                "owner": owner,
                "due": due,
                "summary": summary or "Untitled item",
            }
        )

    open_count = sum(1 for i in items if i["status"] == "open")
    closed_count = len(items) - open_count
    return {
        "total_count": len(items),
        "open_count": open_count,
        "closed_count": closed_count,
        "items": items,
    }


def check_signoff_gate(
    markdown: str,
    as_of: str = "2026-12-26",
    require_owners: bool = True,
) -> dict[str, Any]:
    """Check whether unresolved blockers prevent design-doc signoff."""
    if not _is_valid_date(as_of):
        raise ValueError("as_of must be YYYY-MM-DD")
    extracted = extract_open_items(markdown)
    blockers: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    for item in extracted["items"]:
        if item["status"] != "open":
            continue
        if item["priority"] == "P0":
            blockers.append(
                {
                    "id": item["id"],
                    "line": item["line"],
                    "code": "unresolved_p0",
                    "message": f"Unresolved P0 {item['tag']}: {item['summary']}",
                }
            )
        if require_owners and not item["owner"]:
            warnings.append(
                {
                    "id": item["id"],
                    "line": item["line"],
                    "code": "missing_owner",
                    "message": f"Open item {item['id']} has no @owner assigned",
                }
            )
        if item["due"] and item["due"] < as_of:
            warnings.append(
                {
                    "id": item["id"],
                    "line": item["line"],
                    "code": "overdue",
                    "message": f"Open item {item['id']} overdue (due {item['due']} < {as_of})",
                }
            )

    return {
        "ready_for_signoff": len(blockers) == 0,
        "as_of": as_of,
        "total_count": extracted["total_count"],
        "open_count": extracted["open_count"],
        "blocker_count": len(blockers),
        "warning_count": len(warnings),
        "blockers": blockers,
        "warnings": warnings,
    }


def summarize_by_owner(markdown: str, as_of: str = "2026-12-26") -> dict[str, Any]:
    """Group item counts and overdue totals by owner."""
    if not _is_valid_date(as_of):
        raise ValueError("as_of must be YYYY-MM-DD")
    extracted = extract_open_items(markdown)
    buckets: dict[str, dict[str, int]] = defaultdict(
        lambda: {"open": 0, "closed": 0, "p0_open": 0, "overdue": 0}
    )
    for item in extracted["items"]:
        owner = item["owner"] or "unassigned"
        b = buckets[owner]
        if item["status"] == "open":
            b["open"] += 1
            if item["priority"] == "P0":
                b["p0_open"] += 1
            if item["due"] and item["due"] < as_of:
                b["overdue"] += 1
        else:
            b["closed"] += 1

    rows = [{"owner": k, **v} for k, v in sorted(buckets.items())]
    return {"owner_count": len(rows), "owners": rows}


def render_status_table(
    markdown: str,
    title: str = "Open Questions & Decision Log",
    as_of: str = "2026-12-26",
) -> dict[str, Any]:
    """Build a Markdown status table and signoff verdict banner."""
    extracted = extract_open_items(markdown)
    gate = check_signoff_gate(markdown, as_of=as_of)
    verdict = "READY" if gate["ready_for_signoff"] else f"BLOCKED ({gate['blocker_count']} P0)"
    lines = [
        f"# {title}",
        "",
        f"- **Signoff Status:** {verdict} | **Open:** {extracted['open_count']} | **Closed:** {extracted['closed_count']}",
        "",
        "| ID | Tag | Prio | Status | Owner | Due | Section | Summary |",
        "| --- | :---: | :---: | :---: | --- | :---: | --- | --- |",
    ]
    for item in extracted["items"]:
        owner = f"@{item['owner']}" if item["owner"] else "_unassigned_"
        due = item["due"] or "-"
        if item["status"] == "open" and item["due"] and item["due"] < as_of:
            due += " (!)"
        lines.append(
            f"| {item['id']} | `{item['tag']}` | {item['priority']} | {item['status']} | "
            f"{owner} | {due} | {item['section']} | {item['summary']} |"
        )
    if not extracted["items"]:
        lines.append("| - | - | - | - | - | - | - | _No tagged items found_ |")
    return {
        "ready_for_signoff": gate["ready_for_signoff"],
        "markdown": "\n".join(lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "extract_open_items":
        return extract_open_items(args.get("markdown", ""))
    if name == "check_signoff_gate":
        return check_signoff_gate(
            args.get("markdown", ""),
            as_of=str(args.get("as_of", "2026-12-26")),
            require_owners=bool(args.get("require_owners", True)),
        )
    if name == "render_status_table":
        return render_status_table(
            args.get("markdown", ""),
            title=str(args.get("title", "Open Questions & Decision Log")),
            as_of=str(args.get("as_of", "2026-12-26")),
        )
    if name == "summarize_by_owner":
        return summarize_by_owner(args.get("markdown", ""), as_of=str(args.get("as_of", "2026-12-26")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Design doc open-questions & signoff CLI")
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
