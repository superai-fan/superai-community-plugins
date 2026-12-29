"""Pure-stdlib contract and spec negotiation thread differ and redline renderer."""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-redline-clause-diff"

_TOKEN_SPLIT_RE = re.compile(r"\S+")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_word_redline",
        "description": "Compute word-level [-deleted-] and {+added+} inline redline diff between two texts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "string"},
                "after": {"type": "string"},
            },
            "required": ["before", "after"],
        },
    },
    {
        "name": "track_clause_negotiation",
        "description": "Track proposed, accepted, rejected, and conflicting edits across contract/spec clauses.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_clauses": {"type": "object"},
                "events": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["base_clauses", "events"],
        },
    },
    {
        "name": "detect_clause_conflicts",
        "description": "Flag clauses containing competing pending proposals from multiple authors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tracked": {"type": "object"},
            },
            "required": ["tracked"],
        },
    },
    {
        "name": "assemble_clean_clauses",
        "description": "Apply accepted clause revisions onto baseline clauses to emit a clean final draft.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tracked": {"type": "object"},
            },
            "required": ["tracked"],
        },
    },
    {
        "name": "render_redline_markdown",
        "description": "Render tracked clause negotiation state as Markdown redline report or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tracked": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
            "required": ["tracked"],
        },
    },
]


def compute_word_redline(before: str, after: str) -> dict[str, Any]:
    """Generate inline word-level [-removed-] and {+added+} redline markup."""
    if not isinstance(before, str) or not isinstance(after, str):
        raise ValueError("before and after must be strings")
    tokens_a = _TOKEN_SPLIT_RE.findall(before)
    tokens_b = _TOKEN_SPLIT_RE.findall(after)
    matcher = difflib.SequenceMatcher(a=tokens_a, b=tokens_b, autojunk=False)
    parts: list[str] = []
    added = 0
    removed = 0

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            parts.extend(tokens_a[i1:i2])
        elif tag == "delete":
            seg = " ".join(tokens_a[i1:i2])
            parts.append(f"[-{seg}-]")
            removed += i2 - i1
        elif tag == "insert":
            seg = " ".join(tokens_b[j1:j2])
            parts.append(f"{{+{seg}+}}")
            added += j2 - j1
        elif tag == "replace":
            del_seg = " ".join(tokens_a[i1:i2])
            ins_seg = " ".join(tokens_b[j1:j2])
            parts.append(f"[-{del_seg}-] {{+{ins_seg}+}}")
            removed += i2 - i1
            added += j2 - j1

    return {
        "changed": added > 0 or removed > 0,
        "added_words": added,
        "removed_words": removed,
        "similarity": round(matcher.ratio(), 3),
        "redline": " ".join(parts),
    }


def track_clause_negotiation(
    base_clauses: dict[str, str],
    events: list[dict[str, Any]],
) -> dict[str, Any]:
    """Process base clauses and negotiation events into tracked clause states."""
    if not isinstance(base_clauses, dict) or not base_clauses:
        raise ValueError("base_clauses must be a non-empty object")
    if not isinstance(events, list):
        raise ValueError("events must be a list of objects")

    clauses: dict[str, dict[str, Any]] = {}
    for cid, text in base_clauses.items():
        clauses[str(cid)] = {
            "clause_id": str(cid),
            "base_text": str(text),
            "current_text": str(text),
            "status": "unchanged",
            "pending_proposals": [],
            "revisions": [],
        }

    for idx, ev in enumerate(events, start=1):
        if not isinstance(ev, dict):
            continue
        cid = str(ev.get("clause_id", "")).strip()
        if not cid:
            continue
        if cid not in clauses:
            clauses[cid] = {
                "clause_id": cid,
                "base_text": "",
                "current_text": "",
                "status": "unchanged",
                "pending_proposals": [],
                "revisions": [],
            }
        rec = clauses[cid]
        action = str(ev.get("action", "propose")).strip().lower()
        author = str(ev.get("author", "Unknown")).strip()
        comment = str(ev.get("comment", "")).strip()

        if action == "propose":
            new_text = str(ev.get("text", "")).strip()
            prop_id = str(ev.get("proposal_id", f"P{idx}"))
            diff = compute_word_redline(rec["current_text"], new_text)
            proposal = {
                "proposal_id": prop_id,
                "author": author,
                "text": new_text,
                "comment": comment,
                "status": "pending",
                "redline": diff["redline"],
            }
            rec["pending_proposals"].append(proposal)
            rec["revisions"].append({"seq": idx, "action": "propose", "author": author, "proposal_id": prop_id, "comment": comment})
            distinct_authors = {p["author"] for p in rec["pending_proposals"]}
            rec["status"] = "conflicting" if len(distinct_authors) >= 2 else "pending"
        elif action == "accept":
            target_id = str(ev.get("proposal_id") or "").strip()
            chosen = None
            if target_id:
                chosen = next((p for p in rec["pending_proposals"] if p["proposal_id"] == target_id), None)
            elif rec["pending_proposals"]:
                chosen = rec["pending_proposals"][-1]
            if chosen is not None:
                rec["current_text"] = chosen["text"]
                chosen["status"] = "accepted"
                rec["pending_proposals"] = []
                rec["status"] = "accepted"
                rec["revisions"].append({"seq": idx, "action": "accept", "author": author, "proposal_id": chosen["proposal_id"], "comment": comment})
        elif action == "reject":
            target_id = str(ev.get("proposal_id") or "").strip()
            if target_id:
                rec["pending_proposals"] = [p for p in rec["pending_proposals"] if p["proposal_id"] != target_id]
            elif rec["pending_proposals"]:
                rec["pending_proposals"].pop()
            if not rec["pending_proposals"]:
                rec["status"] = "rejected" if not rec["revisions"] or rec["current_text"] == rec["base_text"] else "accepted"
            else:
                distinct_authors = {p["author"] for p in rec["pending_proposals"]}
                rec["status"] = "conflicting" if len(distinct_authors) >= 2 else "pending"
            rec["revisions"].append({"seq": idx, "action": "reject", "author": author, "proposal_id": target_id, "comment": comment})
        else:
            raise ValueError(f"Unknown negotiation action '{action}'; expected propose, accept, or reject")

    counts: dict[str, int] = {"unchanged": 0, "accepted": 0, "rejected": 0, "pending": 0, "conflicting": 0}
    for rec in clauses.values():
        counts[rec["status"]] = counts.get(rec["status"], 0) + 1
    return {
        "clause_count": len(clauses),
        "status_counts": counts,
        "ready_to_sign": counts["pending"] == 0 and counts["conflicting"] == 0,
        "clauses": clauses,
    }


def detect_clause_conflicts(tracked: dict[str, Any]) -> dict[str, Any]:
    """Identify clauses with competing pending edits from distinct authors."""
    if not isinstance(tracked, dict):
        raise ValueError("tracked must be an object")
    conflicts: list[dict[str, Any]] = []
    for cid, rec in tracked.get("clauses", {}).items():
        if rec.get("status") == "conflicting":
            conflicts.append({
                "clause_id": cid,
                "proposal_count": len(rec.get("pending_proposals", [])),
                "authors": sorted({p["author"] for p in rec.get("pending_proposals", [])}),
                "proposals": rec.get("pending_proposals", []),
            })
    return {
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
    }


def assemble_clean_clauses(tracked: dict[str, Any]) -> dict[str, Any]:
    """Assemble final clean clause texts from baseline plus accepted revisions."""
    if not isinstance(tracked, dict):
        raise ValueError("tracked must be an object")
    final_clauses = {
        cid: rec.get("current_text", rec.get("base_text", ""))
        for cid, rec in tracked.get("clauses", {}).items()
    }
    unresolved = [
        cid for cid, rec in tracked.get("clauses", {}).items()
        if rec.get("status") in ("pending", "conflicting")
    ]
    return {
        "clause_count": len(final_clauses),
        "unresolved_clauses": sorted(unresolved),
        "clean_to_finalize": len(unresolved) == 0,
        "clauses": final_clauses,
    }


def render_redline_markdown(
    tracked: dict[str, Any],
    fmt: str = "markdown",
    title: str = "Clause Negotiation Redline",
) -> dict[str, Any]:
    """Render tracked clause states as Markdown redline report or JSON."""
    if not isinstance(tracked, dict):
        raise ValueError("tracked must be an object")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, **tracked}, ensure_ascii=False, indent=2)}

    sc = tracked.get("status_counts", {})
    lines = [
        f"# {title}",
        f"- **Clauses**: {tracked.get('clause_count', 0)} | **Accepted**: {sc.get('accepted', 0)} | **Pending**: {sc.get('pending', 0)} | **Conflicting**: {sc.get('conflicting', 0)} | **Ready**: {tracked.get('ready_to_sign', False)}",
    ]
    for cid, rec in tracked.get("clauses", {}).items():
        lines.extend(["", f"## Clause {cid} (`{rec['status']}`)"])
        if rec["status"] == "accepted":
            diff = compute_word_redline(rec.get("base_text", ""), rec.get("current_text", ""))
            lines.append(f"- **Redline**: {diff['redline']}")
        else:
            lines.append(f"- **Current**: {rec.get('current_text', '')}")
        for prop in rec.get("pending_proposals", []):
            lines.append(f"  - Pending `{prop['proposal_id']}` ({prop['author']}): {prop['redline']}")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "compute_word_redline":
            result = compute_word_redline(payload["before"], payload["after"])
        elif name == "track_clause_negotiation":
            result = track_clause_negotiation(payload["base_clauses"], payload["events"])
        elif name == "detect_clause_conflicts":
            result = detect_clause_conflicts(payload["tracked"])
        elif name == "assemble_clean_clauses":
            result = assemble_clean_clauses(payload["tracked"])
        elif name == "render_redline_markdown":
            result = render_redline_markdown(
                payload["tracked"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "Clause Negotiation Redline")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Contract/spec clause redline negotiation differ")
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
