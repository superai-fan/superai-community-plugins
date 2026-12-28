"""Markdown Footnote, Citation & Ref Tidier (Markdown 脚注与引用编号整理器).

Pure Python 3.12 standard-library plugin providing:
- Footnote auditing for undefined references, orphan definitions, and duplicates
- Sequential footnote renumbering in reading order (code-fence safe)
- Inline-to-reference Markdown link conversion with URL deduplication
- Bibliography generation in simple, APA-like, and IEEE-like styles
"""

from __future__ import annotations

import argparse
from collections import OrderedDict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-md-footnote-tidy"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_footnotes",
        "description": "Audit Markdown footnotes for undefined refs, orphan defs, and duplicates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "renumber_footnotes",
        "description": "Renumber Markdown footnotes sequentially by order of first appearance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "prefix": {"type": "string", "default": ""},
                "keep_orphans": {"type": "boolean", "default": True},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "convert_inline_to_ref_links",
        "description": "Convert inline Markdown links to deduplicated reference-style definitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "section_title": {"type": "string", "default": ""},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "build_bibliography",
        "description": "Format structured citations into a Markdown bibliography section.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "citations": {"type": "array", "items": {"type": "object"}},
                "style": {"type": "string", "enum": ["apa", "ieee", "simple"], "default": "ieee"},
                "title": {"type": "string", "default": "References"},
            },
            "required": ["citations"],
        },
    },
]


def _extract_defs_and_body(markdown: str) -> tuple[list[str], OrderedDict[str, str], list[str]]:
    body_lines: list[str] = []
    defs: OrderedDict[str, str] = OrderedDict()
    duplicates: list[str] = []
    in_fence = False

    for line in markdown.replace("\r\n", "\n").splitlines():
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            body_lines.append(line)
            continue
        if not in_fence:
            m_def = re.match(r"^\[\^([^\]]+)\][:][ \t]*(.+)$", s)
            if m_def:
                fid = m_def.group(1).strip()
                text = m_def.group(2).strip()
                if fid in defs:
                    duplicates.append(fid)
                else:
                    defs[fid] = text
                continue
        body_lines.append(line)

    return body_lines, defs, sorted(set(duplicates))


def _scan_footnote_refs(body_lines: list[str]) -> list[str]:
    refs: list[str] = []
    in_fence = False
    for line in body_lines:
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        clean = re.sub(r"`[^`]+`", "", line)
        for m in re.finditer(r"\[\^([^\]]+)\](?!:)", clean):
            refs.append(m.group(1).strip())
    return refs


def audit_footnotes(markdown: str) -> dict[str, Any]:
    """Audit Markdown footnotes for undefined refs, orphan defs, and duplicate IDs."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")

    body_lines, defs, duplicates = _extract_defs_and_body(markdown)
    refs = _scan_footnote_refs(body_lines)
    ref_set = set(refs)
    def_set = set(defs.keys())

    undefined = sorted(ref_set - def_set)
    orphans = sorted(def_set - ref_set)
    valid = not undefined and not orphans and not duplicates

    return {
        "valid": valid,
        "reference_count": len(refs),
        "unique_references": len(ref_set),
        "definition_count": len(defs),
        "undefined_refs": undefined,
        "orphan_defs": orphans,
        "duplicate_defs": duplicates,
    }


def renumber_footnotes(
    markdown: str,
    prefix: str = "",
    keep_orphans: bool = True,
) -> dict[str, Any]:
    """Renumber Markdown footnotes sequentially by first appearance in prose."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")

    body_lines, defs, _ = _extract_defs_and_body(markdown)
    mapping: OrderedDict[str, str] = OrderedDict()
    next_num = 1
    out_lines: list[str] = []
    in_fence = False

    def _assign(fid: str) -> str:
        nonlocal next_num
        if fid not in mapping:
            mapping[fid] = f"{prefix}{next_num}"
            next_num += 1
        return mapping[fid]

    for line in body_lines:
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            out_lines.append(line)
            continue
        if in_fence:
            out_lines.append(line)
            continue
        segments = re.split(r"(`[^`]+`)", line)
        new_segs: list[str] = []
        for seg in segments:
            if seg.startswith("`"):
                new_segs.append(seg)
            else:
                new_segs.append(re.sub(r"\[\^([^\]]+)\](?!:)", lambda m: f"[^{_assign(m.group(1).strip())}]", seg))
        out_lines.append("".join(new_segs))

    # Strip trailing blank lines before appending sorted footnote definitions
    while out_lines and not out_lines[-1].strip():
        out_lines.pop()

    def_lines: list[str] = []
    missing_defs: list[str] = []
    for old_id, new_id in mapping.items():
        if old_id in defs:
            def_lines.append(f"[^{new_id}]: {defs[old_id]}")
        else:
            missing_defs.append(old_id)
            def_lines.append(f"[^{new_id}]: TODO missing definition for '{old_id}'.")

    dropped_orphans: list[str] = []
    for old_id, text in defs.items():
        if old_id in mapping:
            continue
        if keep_orphans:
            new_id = f"{prefix}{next_num}"
            next_num += 1
            def_lines.append(f"[^{new_id}]: {text}")
        else:
            dropped_orphans.append(old_id)

    if def_lines:
        out_lines.append("")
        out_lines.extend(def_lines)

    return {
        "renumbered_count": len(mapping),
        "mapping": dict(mapping),
        "missing_definitions": missing_defs,
        "dropped_orphans": dropped_orphans,
        "markdown": "\n".join(out_lines),
    }


def convert_inline_to_ref_links(
    markdown: str,
    section_title: str = "",
) -> dict[str, Any]:
    """Convert inline Markdown links to deduplicated reference-style definitions."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")

    url_to_id: OrderedDict[str, str] = OrderedDict()
    total_converted = 0
    out_lines: list[str] = []
    in_fence = False

    def _get_ref_id(url: str) -> str:
        if url not in url_to_id:
            url_to_id[url] = str(len(url_to_id) + 1)
        return url_to_id[url]

    for line in markdown.replace("\r\n", "\n").splitlines():
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            out_lines.append(line)
            continue
        if in_fence:
            out_lines.append(line)
            continue

        segments = re.split(r"(`[^`]+`)", line)
        new_segs: list[str] = []
        for seg in segments:
            if seg.startswith("`"):
                new_segs.append(seg)
                continue

            def _repl(m: re.Match[str]) -> str:
                nonlocal total_converted
                label = m.group(1)
                url = m.group(2).strip()
                if url.startswith("#"):
                    return m.group(0)
                total_converted += 1
                ref_id = _get_ref_id(url)
                return f"[{label}][{ref_id}]"

            new_segs.append(re.sub(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)\)", _repl, seg))
        out_lines.append("".join(new_segs))

    if url_to_id:
        while out_lines and not out_lines[-1].strip():
            out_lines.pop()
        out_lines.append("")
        if section_title.strip():
            out_lines.append(f"## {section_title.strip()}")
            out_lines.append("")
        for url, ref_id in url_to_id.items():
            out_lines.append(f"[{ref_id}]: {url}")

    return {
        "converted_count": total_converted,
        "unique_urls": len(url_to_id),
        "references": {rid: url for url, rid in url_to_id.items()},
        "markdown": "\n".join(out_lines),
    }


def build_bibliography(
    citations: list[dict[str, Any]],
    style: str = "ieee",
    title: str = "References",
) -> dict[str, Any]:
    """Format structured citation records into a Markdown bibliography section."""
    if not isinstance(citations, list) or not citations:
        raise ValueError("citations must be a non-empty list")
    if style not in ("apa", "ieee", "simple"):
        raise ValueError(f"Unsupported bibliography style: {style}")

    lines = [f"## {title}", ""]
    formatted_entries: list[str] = []

    for idx, cit in enumerate(citations, start=1):
        author = str(cit.get("author", "Unknown Author")).strip()
        year = str(cit.get("year", "n.d.")).strip()
        ctitle = str(cit.get("title", "Untitled")).strip()
        venue = str(cit.get("venue", "")).strip()
        url = str(cit.get("url", "")).strip()

        if style == "ieee":
            parts = [f"{author},", f'"{ctitle},"']
            if venue:
                parts.append(f"*{venue}*,")
            parts.append(f"{year}.")
            if url:
                parts.append(f"Available: {url}")
            entry = f"[{idx}] " + " ".join(parts)
        elif style == "apa":
            entry = f"- {author} ({year}). *{ctitle}*."
            if venue:
                entry += f" {venue}."
            if url:
                entry += f" {url}"
        else:
            entry = f"- **{ctitle}** — {author} ({year})" + (f" ({url})" if url else "")

        formatted_entries.append(entry)
        lines.append(entry)

    return {
        "style": style,
        "count": len(formatted_entries),
        "entries": formatted_entries,
        "markdown": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "audit_footnotes":
        return audit_footnotes(markdown=args.get("markdown", ""))
    if name == "renumber_footnotes":
        return renumber_footnotes(
            markdown=args.get("markdown", ""),
            prefix=args.get("prefix", ""),
            keep_orphans=bool(args.get("keep_orphans", True)),
        )
    if name == "convert_inline_to_ref_links":
        return convert_inline_to_ref_links(
            markdown=args.get("markdown", ""),
            section_title=args.get("section_title", ""),
        )
    if name == "build_bibliography":
        return build_bibliography(
            citations=args.get("citations", []),
            style=args.get("style", "ieee"),
            title=args.get("title", "References"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Markdown Footnote, Citation & Ref Tidier CLI")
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
