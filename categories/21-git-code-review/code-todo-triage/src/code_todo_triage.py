"""Source comment TODO/FIXME/HACK tech-debt extractor and backlog prioritizer (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-code-todo-triage"

TAG_BASE_SCORE: dict[str, int] = {
    "FIXME": 45,
    "BUG": 45,
    "HACK": 35,
    "XXX": 32,
    "TODO": 20,
    "NOTE": 5,
}

MARKER_PATTERN = r"(?:#|//|/\*|\*)\s*(?P<tag>TODO|FIXME|HACK|XXX|BUG|NOTE)(?:\((?P<owner>[^)]+)\))?(?:\[(?P<ticket>[^\]]+)\])?\s*[:\-]?\s*(?P<text>.+)"
INLINE_TICKET_PATTERN = r"\b([A-Z]{2,8}-\d+|#\d+)\b"
CRITICAL_PATHS = ("auth", "security", "crypto", "payment", "billing", "core", "migration", "sql")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_todo_items",
        "description": "Extract TODO, FIXME, HACK, XXX, BUG, and NOTE comments from file contents.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["files"],
        },
    },
    {
        "name": "triage_todo_backlog",
        "description": "Score and prioritize extracted tech-debt items into P0/P1/P2/P3 queues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": {"type": "object"}},
                "critical_keywords": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["files"],
        },
    },
    {
        "name": "summarize_debt_by_tag",
        "description": "Aggregate tech-debt counts by marker tag, owner, and missing-ticket ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["files"],
        },
    },
    {
        "name": "render_todo_backlog_md",
        "description": "Render a prioritized Markdown tech-debt backlog grouped by P0-P3.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "array", "items": {"type": "object"}},
                "repo_name": {"type": "string"},
            },
            "required": ["files"],
        },
    },
]


def _clean_text(text: str) -> str:
    cleaned = text.strip()
    if cleaned.endswith("*/"):
        cleaned = cleaned[:-2].strip()
    return cleaned


def extract_todo_items(files: list[dict[str, Any]]) -> dict[str, Any]:
    """Scan source buffers for TODO/FIXME/HACK/XXX/BUG/NOTE markers."""
    if not isinstance(files, list):
        raise ValueError("'files' must be a list of {path, content} objects.")
    items: list[dict[str, Any]] = []

    for raw in files:
        if not isinstance(raw, dict):
            raise ValueError("Each file entry must be a JSON object.")
        path = str(raw.get("path", "")).strip().replace("\\", "/").lstrip("/")
        if not path:
            raise ValueError("Each file entry requires a non-empty 'path'.")
        content = str(raw.get("content", ""))
        age_days = max(0, int(raw.get("age_days", 0)))

        for line_no, line in enumerate(content.splitlines(), 1):
            match = re.search(MARKER_PATTERN, line)
            if not match:
                continue
            tag = match.group("tag").upper()
            owner = (match.group("owner") or "").strip()
            ticket = (match.group("ticket") or "").strip()
            text = _clean_text(match.group("text"))
            if not ticket:
                t_match = re.search(INLINE_TICKET_PATTERN, text)
                if t_match:
                    ticket = t_match.group(1)
            items.append(
                {
                    "path": path,
                    "line": line_no,
                    "tag": tag,
                    "owner": owner or "unassigned",
                    "ticket": ticket,
                    "has_ticket": bool(ticket),
                    "age_days": age_days,
                    "text": text,
                }
            )

    return {
        "file_count": len(files),
        "item_count": len(items),
        "items": items,
    }


def _priority_for_score(score: int) -> str:
    if score >= 70:
        return "P0"
    if score >= 50:
        return "P1"
    if score >= 30:
        return "P2"
    return "P3"


def triage_todo_backlog(
    files: list[dict[str, Any]],
    critical_keywords: list[str] | None = None,
) -> dict[str, Any]:
    """Score and rank tech-debt markers into P0/P1/P2/P3 buckets."""
    extracted = extract_todo_items(files)
    crit = tuple(k.strip().lower() for k in (critical_keywords or CRITICAL_PATHS) if k.strip())
    triaged: list[dict[str, Any]] = []
    buckets: dict[str, list[dict[str, Any]]] = {"P0": [], "P1": [], "P2": [], "P3": []}

    for item in extracted["items"]:
        score = TAG_BASE_SCORE.get(item["tag"], 15)
        reasons: list[str] = [f"tag:{item['tag']}"]

        path_low = item["path"].lower()
        text_low = item["text"].lower()
        if any(kw in path_low for kw in crit):
            score += 20
            reasons.append("critical_path")
        if any(kw in text_low for kw in ("security", "leak", "crash", "race", "data loss", "vuln", "expiry")):
            score += 18
            reasons.append("high_risk_keyword")
        if item["age_days"] >= 180:
            score += 15
            reasons.append("aged_180d+")
        elif item["age_days"] >= 60:
            score += 8
            reasons.append("aged_60d+")
        if not item["has_ticket"] and item["tag"] != "NOTE":
            score += 7
            reasons.append("missing_ticket")

        final_score = min(100, score)
        priority = _priority_for_score(final_score)
        entry = {**item, "score": final_score, "priority": priority, "reasons": reasons}
        triaged.append(entry)
        buckets[priority].append(entry)

    triaged.sort(key=lambda e: (-e["score"], e["path"], e["line"]))
    for prio in buckets:
        buckets[prio].sort(key=lambda e: (-e["score"], e["path"], e["line"]))

    return {
        "total_items": len(triaged),
        "counts_by_priority": {p: len(buckets[p]) for p in ("P0", "P1", "P2", "P3")},
        "buckets": buckets,
        "items": triaged,
    }


def summarize_debt_by_tag(files: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize tech-debt counts by marker tag, owner, and missing-ticket percentage."""
    extracted = extract_todo_items(files)
    tag_counts = Counter(item["tag"] for item in extracted["items"])
    owner_counts = Counter(item["owner"] for item in extracted["items"])
    actionable = [item for item in extracted["items"] if item["tag"] != "NOTE"]
    missing_ticket = sum(1 for item in actionable if not item["has_ticket"])
    missing_pct = round((missing_ticket / len(actionable)) * 100.0, 1) if actionable else 0.0

    return {
        "total_items": extracted["item_count"],
        "actionable_count": len(actionable),
        "missing_ticket_count": missing_ticket,
        "missing_ticket_pct": missing_pct,
        "by_tag": dict(tag_counts.most_common()),
        "by_owner": dict(owner_counts.most_common()),
    }


def render_todo_backlog_md(
    files: list[dict[str, Any]],
    repo_name: str = "repository",
) -> dict[str, Any]:
    """Render a prioritized Markdown tech-debt backlog grouped by P0-P3."""
    triaged = triage_todo_backlog(files)
    stats = summarize_debt_by_tag(files)
    lines = [
        f"# Tech-Debt & TODO Backlog: {repo_name}",
        "",
        f"- Total items: **{triaged['total_items']}** (P0={triaged['counts_by_priority']['P0']}, P1={triaged['counts_by_priority']['P1']}, P2={triaged['counts_by_priority']['P2']}, P3={triaged['counts_by_priority']['P3']})",
        f"- Actionable items missing ticket link: **{stats['missing_ticket_count']} / {stats['actionable_count']}** ({stats['missing_ticket_pct']}%)",
        "",
    ]
    for prio in ("P0", "P1", "P2", "P3"):
        bucket = triaged["buckets"][prio]
        if not bucket:
            continue
        lines.append(f"## {prio} ({len(bucket)})")
        lines.append("")
        lines.append("| Score | Tag | Location | Owner | Ticket | Note |")
        lines.append("| ---: | --- | --- | --- | --- | --- |")
        for entry in bucket:
            loc = f"`{entry['path']}:{entry['line']}`"
            tkt = entry["ticket"] or "-"
            lines.append(
                f"| {entry['score']} | `{entry['tag']}` | {loc} | {entry['owner']} | {tkt} | {entry['text']} |"
            )
        lines.append("")

    return {
        "repo_name": repo_name,
        "total_items": triaged["total_items"],
        "counts_by_priority": triaged["counts_by_priority"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for code-todo-triage."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "extract_todo_items":
        return extract_todo_items(files=args.get("files", []))
    if name == "triage_todo_backlog":
        return triage_todo_backlog(
            files=args.get("files", []),
            critical_keywords=args.get("critical_keywords"),
        )
    if name == "summarize_debt_by_tag":
        return summarize_debt_by_tag(files=args.get("files", []))
    if name == "render_todo_backlog_md":
        return render_todo_backlog_md(
            files=args.get("files", []),
            repo_name=str(args.get("repo_name", "repository")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="code_todo_triage", description="Tech-debt TODO backlog triage CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
