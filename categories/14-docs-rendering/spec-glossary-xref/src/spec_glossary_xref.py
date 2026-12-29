"""Auto-cross-reference Markdown glossary linker and back-of-doc index builder."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-spec-glossary-xref"

_FENCE_PAT = r"^\s*(```+|~~~+)"
_HEADING_PAT = r"^(#{1,6})\s+(.+?)\s*$"
_PROTECTED_INLINE_PAT = r"(`+[^`]*`+|\[[^\]]*\]\([^)]*\)|https?://\S+)"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_glossary_aliases",
        "description": "Audit glossary definitions for duplicate terms, ambiguous aliases, and anchor collisions.",
        "inputSchema": {
            "type": "object",
            "properties": {"glossary": {"type": "array", "items": {"type": "object"}}},
            "required": ["glossary"],
        },
    },
    {
        "name": "inject_glossary_links",
        "description": "Inject Markdown anchor links on glossary terms, skipping headings, code, and existing links.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "glossary": {"type": "array", "items": {"type": "object"}},
                "first_only": {"type": "boolean"},
                "anchor_prefix": {"type": "string"},
                "append_glossary": {"type": "boolean"},
            },
            "required": ["markdown", "glossary"],
        },
    },
    {
        "name": "build_term_index",
        "description": "Build a back-of-doc Markdown index mapping glossary terms to line numbers and section headings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "glossary": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["markdown", "glossary"],
        },
    },
    {
        "name": "find_unlinked_mentions",
        "description": "Find glossary term occurrences in prose that are not yet linked.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "glossary": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["markdown", "glossary"],
        },
    },
]


def _slugify(text: str) -> str:
    lowered = text.strip().lower()
    cleaned = re.sub(r"[^a-z0-9\u4e00-\u9fff\s-]+", "", lowered)
    return re.sub(r"[\s-]+", "-", cleaned).strip("-") or "term"


def _is_ascii_word(text: str) -> bool:
    return bool(re.match(r"^[A-Za-z0-9][A-Za-z0-9 _.-]*[A-Za-z0-9]$|^[A-Za-z0-9]$", text))


def _normalize_glossary(glossary: list[dict[str, Any]], anchor_prefix: str = "#glossary-") -> list[dict[str, Any]]:
    if not isinstance(glossary, list):
        raise ValueError("glossary must be a list")
    entries: list[dict[str, Any]] = []
    for idx, raw in enumerate(glossary):
        if not isinstance(raw, dict):
            raise ValueError(f"glossary item {idx} must be a dict")
        term = str(raw.get("term") or "").strip()
        if not term:
            raise ValueError(f"glossary item {idx} missing term")
        aliases = [str(a).strip() for a in (raw.get("aliases") or []) if str(a).strip()]
        anchor = str(raw.get("anchor") or f"{anchor_prefix}{_slugify(term)}").strip()
        definition = str(raw.get("definition") or "").strip()
        case_sensitive = bool(raw.get("case_sensitive", False))
        entries.append(
            {
                "term": term,
                "aliases": aliases,
                "anchor": anchor,
                "definition": definition,
                "case_sensitive": case_sensitive,
                "all_forms": [term] + [a for a in aliases if a.lower() != term.lower()],
            }
        )
    return entries


def _build_pattern_pairs(entries: list[dict[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
    pairs: list[tuple[str, dict[str, Any]]] = []
    for entry in entries:
        for form in entry["all_forms"]:
            pairs.append((form, entry))
    # Longest form first so multi-word phrases win over nested sub-terms.
    pairs.sort(key=lambda item: (-len(item[0]), item[0].lower()))
    return pairs


def _match_form_pattern(form: str) -> str:
    escaped = re.escape(form)
    if _is_ascii_word(form):
        return rf"(?<![A-Za-z0-9_]){escaped}(?![A-Za-z0-9_])"
    return escaped


def audit_glossary_aliases(glossary: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect duplicate terms, ambiguous aliases, anchor collisions, and blank definitions."""
    entries = _normalize_glossary(glossary)
    term_seen: dict[str, str] = {}
    alias_owners: dict[str, list[str]] = defaultdict(list)
    anchor_owners: dict[str, list[str]] = defaultdict(list)
    issues: list[dict[str, str]] = []

    for entry in entries:
        low_term = entry["term"].lower()
        if low_term in term_seen:
            issues.append(
                {
                    "severity": "error",
                    "code": "duplicate_term",
                    "message": f"Duplicate term: {entry['term']}",
                }
            )
        term_seen[low_term] = entry["term"]
        anchor_owners[entry["anchor"]].append(entry["term"])
        if not entry["definition"]:
            issues.append(
                {
                    "severity": "warning",
                    "code": "missing_definition",
                    "message": f"Term missing definition: {entry['term']}",
                }
            )
        for form in entry["all_forms"]:
            key = form if entry["case_sensitive"] else form.lower()
            if entry["term"] not in alias_owners[key]:
                alias_owners[key].append(entry["term"])

    ambiguous: list[dict[str, Any]] = []
    for key, owners in sorted(alias_owners.items()):
        if len(owners) > 1:
            ambiguous.append({"alias": key, "terms": owners})
            issues.append(
                {
                    "severity": "error",
                    "code": "ambiguous_alias",
                    "message": f"Alias '{key}' maps to multiple terms: {', '.join(owners)}",
                }
            )

    for anchor, owners in sorted(anchor_owners.items()):
        if len(owners) > 1:
            issues.append(
                {
                    "severity": "error",
                    "code": "anchor_collision",
                    "message": f"Anchor '{anchor}' shared by: {', '.join(owners)}",
                }
            )

    error_count = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": error_count == 0,
        "term_count": len(entries),
        "ambiguous_aliases": ambiguous,
        "error_count": error_count,
        "warning_count": len(issues) - error_count,
        "issues": issues,
    }


def _split_protected_segments(line: str) -> list[tuple[bool, str]]:
    """Split a line into (is_protected, text) spans skipping code, links, and URLs."""
    segments: list[tuple[bool, str]] = []
    cursor = 0
    for m in re.finditer(_PROTECTED_INLINE_PAT, line):
        if m.start() > cursor:
            segments.append((False, line[cursor : m.start()]))
        segments.append((True, m.group(0)))
        cursor = m.end()
    if cursor < len(line):
        segments.append((False, line[cursor:]))
    return segments


def _link_plain_segment(
    text: str,
    pairs: list[tuple[str, dict[str, Any]]],
    linked_terms: set[str],
    first_only: bool,
    replacements: list[dict[str, Any]],
    line_no: int,
    section: str,
) -> str:
    # Build single-pass alternation using unique group placeholders to avoid re-linking links.
    tokens: list[tuple[int, int, str, dict[str, Any]]] = []
    occupied: list[tuple[int, int]] = []
    for form, entry in pairs:
        if first_only and entry["term"] in linked_terms:
            continue
        flags = 0 if entry["case_sensitive"] else re.IGNORECASE
        pat = _match_form_pattern(form)
        for m in re.finditer(pat, text, flags):
            if first_only and entry["term"] in linked_terms:
                break
            start, end = m.span()
            if any(start < oe and end > os for os, oe in occupied):
                continue
            occupied.append((start, end))
            tokens.append((start, end, m.group(0), entry))
            if first_only:
                linked_terms.add(entry["term"])
                break
    if not tokens:
        return text
    tokens.sort(key=lambda t: t[0])
    pieces: list[str] = []
    cursor = 0
    for start, end, matched, entry in tokens:
        pieces.append(text[cursor:start])
        pieces.append(f"[{matched}]({entry['anchor']})")
        replacements.append(
            {
                "term": entry["term"],
                "matched": matched,
                "anchor": entry["anchor"],
                "line": line_no,
                "section": section,
            }
        )
        cursor = end
    pieces.append(text[cursor:])
    return "".join(pieces)


def inject_glossary_links(
    markdown: str,
    glossary: list[dict[str, Any]],
    first_only: bool = True,
    anchor_prefix: str = "#glossary-",
    append_glossary: bool = False,
) -> dict[str, Any]:
    """Inject Markdown links for glossary terms while respecting protected zones."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    entries = _normalize_glossary(glossary, anchor_prefix=anchor_prefix)
    pairs = _build_pattern_pairs(entries)
    lines = markdown.splitlines()
    out_lines: list[str] = []
    linked_terms: set[str] = set()
    replacements: list[dict[str, Any]] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    current_section = "Intro"

    for idx, line in enumerate(lines, start=1):
        fm = re.match(_FENCE_PAT, line)
        if fm:
            marker = fm.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
            out_lines.append(line)
            continue
        if in_fence:
            out_lines.append(line)
            continue
        hm = re.match(_HEADING_PAT, line)
        if hm:
            current_section = hm.group(2).strip()
            out_lines.append(line)
            continue
        if line.lstrip().startswith("<!--"):
            out_lines.append(line)
            continue

        new_parts: list[str] = []
        for is_prot, seg in _split_protected_segments(line):
            if is_prot:
                new_parts.append(seg)
            else:
                new_parts.append(
                    _link_plain_segment(
                        seg, pairs, linked_terms, first_only, replacements, idx, current_section
                    )
                )
        out_lines.append("".join(new_parts))

    result_md = "\n".join(out_lines)
    if append_glossary and entries:
        glossary_lines = ["", "## Glossary", ""]
        for entry in sorted(entries, key=lambda e: e["term"].lower()):
            slug_id = entry["anchor"].lstrip("#")
            defn = entry["definition"] or "No definition provided."
            glossary_lines.append(f'<a id="{slug_id}"></a>')
            glossary_lines.append(f"- **{entry['term']}**: {defn}")
        result_md += "\n" + "\n".join(glossary_lines)
    if markdown.endswith("\n"):
        result_md += "\n"

    return {
        "link_count": len(replacements),
        "linked_terms": sorted(linked_terms if first_only else {r["term"] for r in replacements}),
        "replacements": replacements,
        "markdown": result_md,
    }


def find_unlinked_mentions(markdown: str, glossary: list[dict[str, Any]]) -> dict[str, Any]:
    """Locate prose mentions of glossary terms that are not wrapped in Markdown links."""
    res = inject_glossary_links(markdown, glossary, first_only=False)
    by_term: dict[str, list[int]] = defaultdict(list)
    for rep in res["replacements"]:
        by_term[rep["term"]].append(rep["line"])
    mentions = [
        {"term": term, "count": len(lines), "lines": sorted(set(lines))}
        for term, lines in sorted(by_term.items())
    ]
    return {
        "mention_count": res["link_count"],
        "terms_found": len(mentions),
        "mentions": mentions,
    }


def build_term_index(markdown: str, glossary: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate an alphabetical back-of-doc Markdown index of glossary occurrences."""
    entries = _normalize_glossary(glossary)
    res = inject_glossary_links(markdown, glossary, first_only=False)
    refs: dict[str, dict[str, Any]] = {}
    for rep in res["replacements"]:
        bucket = refs.setdefault(rep["term"], {"anchor": rep["anchor"], "lines": set(), "sections": []})
        bucket["lines"].add(rep["line"])
        if rep["section"] not in bucket["sections"]:
            bucket["sections"].append(rep["section"])

    lines = ["## Index", ""]
    indexed_terms: list[str] = []
    current_letter = ""
    for entry in sorted(entries, key=lambda e: e["term"].lower()):
        term = entry["term"]
        if term not in refs:
            continue
        letter = term[0].upper()
        if letter != current_letter:
            current_letter = letter
            lines.append(f"### {letter}")
            lines.append("")
        info = refs[term]
        line_str = ", ".join(str(n) for n in sorted(info["lines"]))
        sec_str = "; ".join(info["sections"][:3])
        lines.append(f"- [{term}]({info['anchor']}) — lines {line_str} ({sec_str})")
        indexed_terms.append(term)

    if not indexed_terms:
        lines.append("_No glossary mentions found._")

    return {
        "indexed_term_count": len(indexed_terms),
        "indexed_terms": indexed_terms,
        "index_markdown": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "audit_glossary_aliases":
        return audit_glossary_aliases(args.get("glossary", []))
    if name == "inject_glossary_links":
        return inject_glossary_links(
            args.get("markdown", ""),
            args.get("glossary", []),
            first_only=bool(args.get("first_only", True)),
            anchor_prefix=str(args.get("anchor_prefix", "#glossary-")),
            append_glossary=bool(args.get("append_glossary", False)),
        )
    if name == "build_term_index":
        return build_term_index(args.get("markdown", ""), args.get("glossary", []))
    if name == "find_unlinked_mentions":
        return find_unlinked_mentions(args.get("markdown", ""), args.get("glossary", []))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Markdown glossary cross-reference linker CLI")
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
