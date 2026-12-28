"""Markdown inline footnote, endnote, and IEEE/APA bibliography converter."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-md-footnotes-to-end"

_FENCE_PAT = r"^\s*(```+|~~~+)"
_INLINE_FN_PAT = r"\^\[([^\[\]]+)\]"
_DEF_PAT = r"^\[\^([A-Za-z0-9_.-]+)\]:[ \t]*(.*)$"
_REF_PAT = r"\[\^([A-Za-z0-9_.-]+)\]"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "inline_to_endnotes",
        "description": "Convert Pandoc-style ^[inline note] footnotes into ordered Markdown [^n] endnotes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "section_heading": {"type": "string"},
                "prefix": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "endnotes_to_inline",
        "description": "Expand single-use Markdown [^id] endnotes back into ^[inline] syntax.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "format_bibliography",
        "description": "Format structured bibliography entries as IEEE or APA Markdown reference lists.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "style": {"type": "string", "enum": ["ieee", "apa"]},
                "heading": {"type": "string"},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "audit_citations",
        "description": "Audit Markdown documents for undefined footnote refs, unused defs, and duplicate IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
]


def _toggle_fence(line: str, state: tuple[bool, str, int]) -> tuple[bool, tuple[bool, str, int]]:
    in_fence, ch, flen = state
    m = re.match(_FENCE_PAT, line)
    if not m:
        return False, state
    marker = m.group(1)
    if not in_fence:
        return True, (True, marker[0], len(marker))
    if marker[0] == ch and len(marker) >= flen:
        return True, (False, "", 0)
    return False, state


def inline_to_endnotes(
    markdown: str,
    section_heading: str = "## Notes",
    prefix: str = "",
) -> dict[str, Any]:
    """Convert ^[inline] footnotes into numbered [^n] endnotes."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    lines = markdown.splitlines()
    out_lines: list[str] = []
    notes: list[tuple[str, str]] = []
    state = (False, "", 0)
    idx = 0

    for line in lines:
        toggled, state = _toggle_fence(line, state)
        if toggled or state[0]:
            out_lines.append(line)
            continue

        def _repl(match: re.Match[str]) -> str:
            nonlocal idx
            idx += 1
            note_id = f"{prefix}{idx}"
            notes.append((note_id, match.group(1).strip()))
            return f"[^{note_id}]"

        out_lines.append(re.sub(_INLINE_FN_PAT, _repl, line))

    if notes:
        if out_lines and out_lines[-1].strip():
            out_lines.append("")
        if section_heading.strip():
            out_lines.append(section_heading.strip())
            out_lines.append("")
        for nid, text in notes:
            out_lines.append(f"[^{nid}]: {text}")

    trailing = "\n" if markdown.endswith("\n") else ""
    return {
        "converted_count": len(notes),
        "notes": [{"id": nid, "text": txt} for nid, txt in notes],
        "markdown": "\n".join(out_lines) + trailing,
    }


def _collect_definitions(lines: list[str]) -> tuple[dict[str, str], list[str], set[int]]:
    defs: dict[str, str] = {}
    duplicates: list[str] = []
    def_line_idxs: set[int] = set()
    state = (False, "", 0)
    i = 0
    while i < len(lines):
        toggled, state = _toggle_fence(lines[i], state)
        if toggled or state[0]:
            i += 1
            continue
        dm = re.match(_DEF_PAT, lines[i])
        if dm:
            fid = dm.group(1)
            body = [dm.group(2).strip()]
            def_line_idxs.add(i)
            j = i + 1
            while j < len(lines) and (lines[j].startswith("    ") or lines[j].startswith("\t")):
                body.append(lines[j].strip())
                def_line_idxs.add(j)
                j += 1
            if fid in defs:
                duplicates.append(fid)
            defs[fid] = " ".join(p for p in body if p)
            i = j
            continue
        i += 1
    return defs, duplicates, def_line_idxs


def endnotes_to_inline(markdown: str) -> dict[str, Any]:
    """Expand single-use [^id] endnotes into ^[inline] syntax."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    lines = markdown.splitlines()
    defs, _, def_idxs = _collect_definitions(lines)
    ref_counts: Counter[str] = Counter()
    state = (False, "", 0)
    for i, line in enumerate(lines):
        if i in def_idxs:
            continue
        toggled, state = _toggle_fence(line, state)
        if toggled or state[0]:
            continue
        for rm in re.finditer(_REF_PAT, line):
            ref_counts[rm.group(1)] += 1

    inlined_ids: set[str] = set()
    kept_defs: list[str] = []
    out_lines: list[str] = []
    state = (False, "", 0)

    for i, line in enumerate(lines):
        if i in def_idxs:
            dm = re.match(_DEF_PAT, line)
            if dm and dm.group(1) not in inlined_ids:
                fid = dm.group(1)
                if ref_counts[fid] == 1 and fid in defs:
                    continue
                kept_defs.append(f"[^{fid}]: {defs[fid]}")
            continue
        toggled, state = _toggle_fence(line, state)
        if toggled or state[0]:
            out_lines.append(line)
            continue

        def _repl(match: re.Match[str]) -> str:
            fid = match.group(1)
            if fid in defs and ref_counts[fid] == 1:
                inlined_ids.add(fid)
                return f"^[{defs[fid]}]"
            return match.group(0)

        out_lines.append(re.sub(_REF_PAT, _repl, line))

    while out_lines and not out_lines[-1].strip():
        out_lines.pop()
    if kept_defs:
        out_lines.append("")
        out_lines.extend(kept_defs)
    trailing = "\n" if markdown.endswith("\n") else ""
    return {
        "inlined_count": len(inlined_ids),
        "preserved_multi_use": sorted(set(defs) - inlined_ids),
        "markdown": "\n".join(out_lines) + trailing,
    }


def _fmt_authors_apa(authors: list[str]) -> str:
    if not authors:
        return "Unknown"
    if len(authors) == 1:
        return authors[0]
    if len(authors) == 2:
        return f"{authors[0]} & {authors[1]}"
    return ", ".join(authors[:-1]) + f", & {authors[-1]}"


def format_bibliography(
    entries: list[dict[str, Any]],
    style: str = "ieee",
    heading: str = "## References",
) -> dict[str, Any]:
    """Render structured bibliography entries in IEEE or APA Markdown style."""
    if not isinstance(entries, list):
        raise ValueError("entries must be a list")
    st = style.strip().lower()
    if st not in ("ieee", "apa"):
        raise ValueError(f"Unsupported style: {style}")

    norm_entries: list[dict[str, Any]] = []
    for idx, raw in enumerate(entries):
        if not isinstance(raw, dict):
            raise ValueError(f"entry at index {idx} must be a dict")
        title = str(raw.get("title") or "").strip()
        if not title:
            raise ValueError(f"entry at index {idx} missing title")
        authors = [str(a).strip() for a in (raw.get("authors") or []) if str(a).strip()]
        norm_entries.append(
            {
                "id": str(raw.get("id") or f"ref-{idx + 1}").strip(),
                "authors": authors,
                "title": title,
                "venue": str(raw.get("venue") or "").strip(),
                "year": str(raw.get("year") or "n.d.").strip(),
                "url": str(raw.get("url") or "").strip(),
            }
        )

    if st == "apa":
        norm_entries.sort(key=lambda e: ((e["authors"][0] if e["authors"] else e["title"]).lower(), e["year"]))

    lines: list[str] = []
    if heading.strip():
        lines.extend([heading.strip(), ""])

    citation_keys: list[str] = []
    for num, e in enumerate(norm_entries, start=1):
        url_part = f" {e['url']}" if e["url"] else ""
        if st == "ieee":
            auth_str = ", ".join(e["authors"]) if e["authors"] else "Unknown"
            venue_part = f" *{e['venue']}*," if e["venue"] else ""
            lines.append(f"[{num}] {auth_str}, \"{e['title']},\"{venue_part} {e['year']}.{url_part}".rstrip())
            citation_keys.append(f"[{num}]")
        else:
            auth_str = _fmt_authors_apa(e["authors"])
            venue_part = f" *{e['venue']}*." if e["venue"] else ""
            lines.append(f"- {auth_str} ({e['year']}). {e['title']}.{venue_part}{url_part}".rstrip())
            first = e["authors"][0].split(",")[0].strip() if e["authors"] else e["id"]
            citation_keys.append(f"({first}, {e['year']})")

    return {
        "style": st,
        "entry_count": len(norm_entries),
        "citation_keys": citation_keys,
        "markdown": "\n".join(lines),
    }


def audit_citations(markdown: str) -> dict[str, Any]:
    """Check Markdown footnotes for undefined refs, unused defs, and duplicates."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    lines = markdown.splitlines()
    defs, dup_defs, def_idxs = _collect_definitions(lines)
    refs: list[str] = []
    state = (False, "", 0)
    for i, line in enumerate(lines):
        if i in def_idxs:
            continue
        toggled, state = _toggle_fence(line, state)
        if toggled or state[0]:
            continue
        refs.extend(re.findall(_REF_PAT, line))

    ref_set = set(refs)
    def_set = set(defs.keys())
    undefined = sorted(ref_set - def_set)
    unused = sorted(def_set - ref_set)
    issues: list[dict[str, str]] = []
    for u in undefined:
        issues.append({"severity": "error", "code": "undefined_ref", "message": f"Undefined footnote ref: [^{u}]"})
    for d in sorted(set(dup_defs)):
        issues.append({"severity": "error", "code": "duplicate_def", "message": f"Duplicate footnote def: [^{d}]"})
    for u in unused:
        issues.append({"severity": "warning", "code": "unused_def", "message": f"Unused footnote def: [^{u}]"})

    errors = sum(1 for item in issues if item["severity"] == "error")
    return {
        "valid": errors == 0,
        "reference_count": len(refs),
        "definition_count": len(defs),
        "undefined_refs": undefined,
        "unused_defs": unused,
        "duplicate_defs": sorted(set(dup_defs)),
        "error_count": errors,
        "warning_count": len(issues) - errors,
        "issues": issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "inline_to_endnotes":
        return inline_to_endnotes(
            args.get("markdown", ""),
            section_heading=str(args.get("section_heading", "## Notes")),
            prefix=str(args.get("prefix", "")),
        )
    if name == "endnotes_to_inline":
        return endnotes_to_inline(args.get("markdown", ""))
    if name == "format_bibliography":
        return format_bibliography(
            args.get("entries", []),
            style=str(args.get("style", "ieee")),
            heading=str(args.get("heading", "## References")),
        )
    if name == "audit_citations":
        return audit_citations(args.get("markdown", ""))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Markdown citation & bibliography CLI")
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
