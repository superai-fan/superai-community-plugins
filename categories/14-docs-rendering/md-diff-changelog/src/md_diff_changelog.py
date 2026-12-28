"""Section-aware two-version Markdown differ and migration-notes generator."""

from __future__ import annotations

import argparse
from collections import OrderedDict
import difflib
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-md-diff-changelog"

_FENCE_PAT = r"^\s*(```+|~~~+)([A-Za-z0-9_+-]*)"
_HEADING_PAT = r"^(#{1,6})\s+(.+?)\s*$"
_TABLE_SEP_PAT = r"^\|?(?:\s*:?-+:?\s*\|)+\s*:?-+:?\s*\|?$"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_doc_sections",
        "description": "Compare two Markdown documents section by section (added, removed, modified).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_md": {"type": "string"},
                "new_md": {"type": "string"},
            },
            "required": ["old_md", "new_md"],
        },
    },
    {
        "name": "diff_code_blocks",
        "description": "Compare fenced code blocks between two Markdown document versions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_md": {"type": "string"},
                "new_md": {"type": "string"},
            },
            "required": ["old_md", "new_md"],
        },
    },
    {
        "name": "diff_markdown_tables",
        "description": "Compare Markdown tables and flag added/removed rows or changed column schemas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_md": {"type": "string"},
                "new_md": {"type": "string"},
            },
            "required": ["old_md", "new_md"],
        },
    },
    {
        "name": "generate_migration_notes",
        "description": "Generate structured Markdown migration notes summarizing v1-to-v2 doc changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_md": {"type": "string"},
                "new_md": {"type": "string"},
                "from_version": {"type": "string"},
                "to_version": {"type": "string"},
            },
            "required": ["old_md", "new_md"],
        },
    },
]


def _parse_sections(md: str) -> OrderedDict[str, dict[str, Any]]:
    if not isinstance(md, str):
        raise ValueError("markdown input must be a string")
    sections: OrderedDict[str, dict[str, Any]] = OrderedDict()
    cur_key = "__preamble__"
    cur_level = 0
    cur_title = "Preamble"
    cur_lines: list[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0

    def _flush() -> None:
        text = "\n".join(cur_lines).strip()
        if cur_key != "__preamble__" or text:
            sections[cur_key] = {"title": cur_title, "level": cur_level, "body": text}

    for line in md.splitlines():
        fm = re.match(_FENCE_PAT, line)
        if fm:
            marker = fm.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
            cur_lines.append(line)
            continue
        if not in_fence:
            hm = re.match(_HEADING_PAT, line)
            if hm:
                _flush()
                cur_level = len(hm.group(1))
                cur_title = hm.group(2).strip()
                base_key = cur_title.lower()
                key = base_key
                suffix = 2
                while key in sections:
                    key = f"{base_key}#{suffix}"
                    suffix += 1
                cur_key = key
                cur_lines = []
                continue
        cur_lines.append(line)
    _flush()
    return sections


def _extract_code_blocks(md: str) -> list[dict[str, str]]:
    if not isinstance(md, str):
        raise ValueError("markdown input must be a string")
    blocks: list[dict[str, str]] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    lang = ""
    section = "Preamble"
    buf: list[str] = []

    for line in md.splitlines():
        fm = re.match(_FENCE_PAT, line)
        if fm:
            marker = fm.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
                lang = (fm.group(2) or "text").lower()
                buf = []
            elif marker[0] == fence_char and len(marker) >= fence_len:
                blocks.append({"section": section, "lang": lang, "code": "\n".join(buf).strip()})
                in_fence = False
            else:
                buf.append(line)
            continue
        if in_fence:
            buf.append(line)
        else:
            hm = re.match(_HEADING_PAT, line)
            if hm:
                section = hm.group(2).strip()
    return blocks


def _split_row(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _extract_tables(md: str) -> list[dict[str, Any]]:
    if not isinstance(md, str):
        raise ValueError("markdown input must be a string")
    lines = md.splitlines()
    tables: list[dict[str, Any]] = []
    section = "Preamble"
    in_fence = False
    fence_char = ""
    fence_len = 0
    i = 0
    while i < len(lines):
        fm = re.match(_FENCE_PAT, lines[i])
        if fm:
            marker = fm.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
            i += 1
            continue
        if in_fence:
            i += 1
            continue
        hm = re.match(_HEADING_PAT, lines[i])
        if hm:
            section = hm.group(2).strip()
            i += 1
            continue
        if "|" in lines[i] and i + 1 < len(lines) and re.match(_TABLE_SEP_PAT, lines[i + 1].strip()):
            headers = _split_row(lines[i])
            rows: list[list[str]] = []
            j = i + 2
            while j < len(lines) and "|" in lines[j] and lines[j].strip():
                rows.append(_split_row(lines[j]))
                j += 1
            tables.append({"section": section, "headers": headers, "rows": rows})
            i = j
            continue
        i += 1
    return tables


def diff_doc_sections(old_md: str, new_md: str) -> dict[str, Any]:
    """Compare sections across old and new Markdown documents."""
    old_sec = _parse_sections(old_md)
    new_sec = _parse_sections(new_md)

    added: list[dict[str, Any]] = []
    removed: list[dict[str, Any]] = []
    modified: list[dict[str, Any]] = []
    unchanged = 0

    for k, v in new_sec.items():
        if k not in old_sec:
            added.append({"title": v["title"], "level": v["level"], "chars": len(v["body"])})
        else:
            old_body = old_sec[k]["body"]
            new_body = v["body"]
            if old_body == new_body:
                unchanged += 1
            else:
                ratio = difflib.SequenceMatcher(None, old_body, new_body).ratio()
                delta_lines = list(
                    difflib.unified_diff(
                        old_body.splitlines(),
                        new_body.splitlines(),
                        lineterm="",
                        n=1,
                    )
                )
                modified.append(
                    {
                        "title": v["title"],
                        "level": v["level"],
                        "similarity": round(ratio, 3),
                        "added_lines": sum(1 for ln in delta_lines if ln.startswith("+") and not ln.startswith("+++")),
                        "removed_lines": sum(1 for ln in delta_lines if ln.startswith("-") and not ln.startswith("---")),
                    }
                )

    for k, v in old_sec.items():
        if k not in new_sec:
            removed.append({"title": v["title"], "level": v["level"], "chars": len(v["body"])})

    return {
        "added_count": len(added),
        "removed_count": len(removed),
        "modified_count": len(modified),
        "unchanged_count": unchanged,
        "added": added,
        "removed": removed,
        "modified": modified,
    }


def diff_code_blocks(old_md: str, new_md: str) -> dict[str, Any]:
    """Compare fenced code blocks across two Markdown versions."""
    old_b = _extract_code_blocks(old_md)
    new_b = _extract_code_blocks(new_md)
    old_set = {(b["lang"], b["code"]) for b in old_b}
    new_set = {(b["lang"], b["code"]) for b in new_b}

    added = [{"section": b["section"], "lang": b["lang"], "lines": len(b["code"].splitlines())} for b in new_b if (b["lang"], b["code"]) not in old_set]
    removed = [{"section": b["section"], "lang": b["lang"], "lines": len(b["code"].splitlines())} for b in old_b if (b["lang"], b["code"]) not in new_set]
    unchanged = len(old_set & new_set)
    return {
        "old_count": len(old_b),
        "new_count": len(new_b),
        "added_count": len(added),
        "removed_count": len(removed),
        "unchanged_count": unchanged,
        "added": added,
        "removed": removed,
    }


def diff_markdown_tables(old_md: str, new_md: str) -> dict[str, Any]:
    """Compare Markdown tables keyed by section and header schema."""
    old_t = _extract_tables(old_md)
    new_t = _extract_tables(new_md)
    old_map = {(t["section"].lower(), tuple(t["headers"])): t for t in old_t}
    new_map = {(t["section"].lower(), tuple(t["headers"])): t for t in new_t}

    changes: list[dict[str, Any]] = []
    for key, nt in new_map.items():
        if key not in old_map:
            changes.append({"kind": "added_table", "section": nt["section"], "headers": nt["headers"], "row_count": len(nt["rows"])})
            continue
        ot = old_map[key]
        old_rows = {tuple(r) for r in ot["rows"]}
        new_rows = {tuple(r) for r in nt["rows"]}
        add_r = [list(r) for r in sorted(new_rows - old_rows)]
        rem_r = [list(r) for r in sorted(old_rows - new_rows)]
        if add_r or rem_r:
            changes.append(
                {
                    "kind": "modified_table",
                    "section": nt["section"],
                    "headers": nt["headers"],
                    "added_rows": add_r,
                    "removed_rows": rem_r,
                }
            )
    for key, ot in old_map.items():
        if key not in new_map:
            changes.append({"kind": "removed_table", "section": ot["section"], "headers": ot["headers"], "row_count": len(ot["rows"])})

    return {
        "old_table_count": len(old_t),
        "new_table_count": len(new_t),
        "change_count": len(changes),
        "changes": changes,
    }


def generate_migration_notes(
    old_md: str,
    new_md: str,
    from_version: str = "v1",
    to_version: str = "v2",
) -> dict[str, Any]:
    """Synthesize a Markdown migration guide from structural diffs."""
    sec = diff_doc_sections(old_md, new_md)
    code = diff_code_blocks(old_md, new_md)
    tbl = diff_markdown_tables(old_md, new_md)

    lines = [
        f"# Migration Notes ({from_version} -> {to_version})",
        "",
        f"- **Sections:** +{sec['added_count']} / -{sec['removed_count']} / ~{sec['modified_count']}",
        f"- **Code Blocks:** +{code['added_count']} / -{code['removed_count']} ({code['unchanged_count']} unchanged)",
        f"- **Table Changes:** {tbl['change_count']}",
    ]

    if sec["removed"]:
        lines.extend(["", "## Removed Sections (Action Required)", ""])
        for s in sec["removed"]:
            lines.append(f"- `{s['title']}` (H{s['level']})")

    if sec["modified"]:
        lines.extend(["", "## Updated Sections", ""])
        for s in sec["modified"]:
            lines.append(
                f"- **{s['title']}** (+{s['added_lines']}/-{s['removed_lines']} lines, similarity {s['similarity']:.2f})"
            )

    if sec["added"]:
        lines.extend(["", "## New Sections", ""])
        for s in sec["added"]:
            lines.append(f"- {s['title']} (H{s['level']})")

    if tbl["changes"]:
        lines.extend(["", "## Table & Schema Changes", ""])
        for ch in tbl["changes"]:
            lines.append(f"- `{ch['kind']}` in **{ch['section']}** (`{', '.join(ch['headers'])}`)")

    return {
        "has_changes": bool(sec["added"] or sec["removed"] or sec["modified"] or code["added"] or code["removed"] or tbl["changes"]),
        "breaking_section_count": sec["removed_count"],
        "markdown": "\n".join(lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "diff_doc_sections":
        return diff_doc_sections(args.get("old_md", ""), args.get("new_md", ""))
    if name == "diff_code_blocks":
        return diff_code_blocks(args.get("old_md", ""), args.get("new_md", ""))
    if name == "diff_markdown_tables":
        return diff_markdown_tables(args.get("old_md", ""), args.get("new_md", ""))
    if name == "generate_migration_notes":
        return generate_migration_notes(
            args.get("old_md", ""),
            args.get("new_md", ""),
            from_version=str(args.get("from_version", "v1")),
            to_version=str(args.get("to_version", "v2")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Markdown docs diff & migration notes CLI")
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
