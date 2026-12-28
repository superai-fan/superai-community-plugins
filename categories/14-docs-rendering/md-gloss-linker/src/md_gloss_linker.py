"""Markdown *[ABBR]: definition manager, auditor, and HTML <abbr> hover renderer."""

from __future__ import annotations

import argparse
from collections import OrderedDict
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-md-gloss-linker"

_FENCE_PAT = r"^\s*(```+|~~~+)"
_INLINE_CODE_PAT = r"(`+[^`]*`+)"
_ABBR_DEF_PAT = r"^\*\[([^\[\]]+)\]:[ \t]*(.*?)[ \t]*$"
_ACR_PAT = r"(?<![A-Za-z0-9_])([A-Z]{2,7})(?![A-Za-z0-9_])"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_abbreviations",
        "description": "Extract existing *[TERM]: definition entries and flag duplicates or blanks.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "inject_abbreviation_defs",
        "description": "Append sorted *[TERM]: definition lines for terms appearing in document prose.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "definitions": {"type": "object"},
                "only_used": {"type": "boolean"},
            },
            "required": ["markdown", "definitions"],
        },
    },
    {
        "name": "render_abbr_html",
        "description": "Annotate defined abbreviations in prose with accessible HTML <abbr title=\"...\"> tags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "definitions": {"type": "object"},
                "first_only": {"type": "boolean"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "audit_abbreviations",
        "description": "Audit uppercase acronyms missing *[TERM]: definitions, unused defs, and duplicates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "allowlist": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["markdown"],
        },
    },
]


def _toggle_fence(line: str, state: tuple[bool, str, int]) -> tuple[bool, tuple[bool, str, int]]:
    in_fence, ch, flen = state
    m = re.match(_FENCE_PAT, line)
    if not m:
        return False, state
    mk = m.group(1)
    if not in_fence:
        return True, (True, mk[0], len(mk))
    if mk[0] == ch and len(mk) >= flen:
        return True, (False, "", 0)
    return False, state


def _parse_doc(markdown: str) -> tuple[list[str], OrderedDict[str, str], list[str], list[str], set[int]]:
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    lines = markdown.splitlines()
    defs: OrderedDict[str, str] = OrderedDict()
    duplicates: list[str] = []
    blanks: list[str] = []
    def_idxs: set[int] = set()
    state = (False, "", 0)

    for i, line in enumerate(lines):
        toggled, state = _toggle_fence(line, state)
        if toggled or state[0]:
            continue
        m = re.match(_ABBR_DEF_PAT, line)
        if m:
            term = m.group(1).strip()
            exp = m.group(2).strip()
            if term in defs:
                duplicates.append(term)
            if not exp:
                blanks.append(term)
            defs[term] = exp
            def_idxs.add(i)
    return lines, defs, sorted(set(duplicates)), sorted(set(blanks)), def_idxs


def extract_abbreviations(markdown: str) -> dict[str, Any]:
    """Return parsed *[TERM]: definition entries plus duplicate/blank flags."""
    _, defs, dups, blanks, _ = _parse_doc(markdown)
    return {
        "definition_count": len(defs),
        "definitions": dict(defs),
        "duplicates": dups,
        "blank_definitions": blanks,
    }


def _prose_text(lines: list[str], def_idxs: set[int]) -> str:
    state = (False, "", 0)
    chunks: list[str] = []
    for i, line in enumerate(lines):
        if i in def_idxs:
            continue
        toggled, state = _toggle_fence(line, state)
        if toggled or state[0]:
            continue
        clean = re.sub(_INLINE_CODE_PAT, " ", line)
        clean = re.sub(r"https?://\S+", " ", clean)
        chunks.append(clean)
    return "\n".join(chunks)


def inject_abbreviation_defs(
    markdown: str,
    definitions: dict[str, str],
    only_used: bool = True,
) -> dict[str, Any]:
    """Merge and append sorted *[TERM]: definition lines to Markdown."""
    if not isinstance(definitions, dict):
        raise ValueError("definitions must be a dict")
    lines, existing, _, _, def_idxs = _parse_doc(markdown)
    prose = _prose_text(lines, def_idxs)
    merged: dict[str, str] = dict(existing)
    added = 0

    for raw_term, raw_exp in definitions.items():
        term = str(raw_term).strip()
        exp = str(raw_exp).strip()
        if not term or not exp:
            continue
        pat = rf"(?<![A-Za-z0-9_]){re.escape(term)}(?![A-Za-z0-9_])"
        if only_used and not re.search(pat, prose):
            continue
        if term not in merged:
            added += 1
        merged[term] = exp

    body_lines = [ln for i, ln in enumerate(lines) if i not in def_idxs]
    while body_lines and not body_lines[-1].strip():
        body_lines.pop()

    if merged:
        body_lines.append("")
        for term in sorted(merged.keys()):
            body_lines.append(f"*[{term}]: {merged[term]}")

    trailing = "\n" if markdown.endswith("\n") else ""
    return {
        "added_count": added,
        "total_definitions": len(merged),
        "markdown": "\n".join(body_lines) + trailing,
    }


def render_abbr_html(
    markdown: str,
    definitions: dict[str, str] | None = None,
    first_only: bool = True,
) -> dict[str, Any]:
    """Annotate prose occurrences of defined terms with HTML <abbr> tags."""
    lines, existing, _, _, def_idxs = _parse_doc(markdown)
    merged: dict[str, str] = dict(existing)
    if definitions:
        for k, v in definitions.items():
            if str(k).strip() and str(v).strip():
                merged[str(k).strip()] = str(v).strip()

    terms_sorted = sorted(merged.keys(), key=lambda t: (-len(t), t))
    used: set[str] = set()
    annotated = 0
    out_lines: list[str] = []
    state = (False, "", 0)

    for i, line in enumerate(lines):
        if i in def_idxs:
            continue
        toggled, state = _toggle_fence(line, state)
        if toggled or state[0]:
            out_lines.append(line)
            continue
        parts = re.split(_INLINE_CODE_PAT, line)
        for p_idx in range(0, len(parts), 2):
            seg = parts[p_idx]
            for term in terms_sorted:
                if first_only and term in used:
                    continue
                pat = rf"(?<![A-Za-z0-9_]){re.escape(term)}(?![A-Za-z0-9_])"
                if not re.search(pat, seg):
                    continue
                title_attr = html.escape(merged[term], quote=True)
                repl = f'<abbr title="{title_attr}">{html.escape(term)}</abbr>'
                if first_only:
                    seg, cnt = re.subn(pat, repl, seg, count=1)
                else:
                    seg, cnt = re.subn(pat, repl, seg)
                if cnt > 0:
                    annotated += cnt
                    used.add(term)
            parts[p_idx] = seg
        out_lines.append("".join(parts))

    while out_lines and not out_lines[-1].strip():
        out_lines.pop()
    trailing = "\n" if markdown.endswith("\n") else ""
    return {
        "annotated_count": annotated,
        "annotated_terms": sorted(used),
        "html": "\n".join(out_lines) + trailing,
    }


def audit_abbreviations(
    markdown: str,
    allowlist: list[str] | None = None,
) -> dict[str, Any]:
    """Audit undefined uppercase acronyms, unused defs, and duplicates."""
    lines, defs, dups, blanks, def_idxs = _parse_doc(markdown)
    prose = _prose_text(lines, def_idxs)
    allowed = {str(a).strip() for a in (allowlist or []) if str(a).strip()}
    seen_acrs = set(re.findall(_ACR_PAT, prose))
    undefined = sorted(a for a in seen_acrs if a not in defs and a not in allowed)
    unused = sorted(t for t in defs if not re.search(rf"(?<![A-Za-z0-9_]){re.escape(t)}(?![A-Za-z0-9_])", prose))

    issues: list[dict[str, str]] = []
    for d in dups:
        issues.append({"severity": "error", "code": "duplicate_def", "message": f"Duplicate abbreviation definition: *[{d}]"})
    for b in blanks:
        issues.append({"severity": "error", "code": "blank_def", "message": f"Blank expansion for *[{b}]"})
    for u in undefined:
        issues.append({"severity": "warning", "code": "undefined_abbr", "message": f"Acronym '{u}' has no *[{u}]: definition"})
    for un in unused:
        issues.append({"severity": "warning", "code": "unused_def", "message": f"Abbreviation *[{un}] is defined but unused"})

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "defined_count": len(defs),
        "undefined_acronyms": undefined,
        "unused_definitions": unused,
        "duplicate_definitions": dups,
        "error_count": errors,
        "warning_count": len(issues) - errors,
        "issues": issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "extract_abbreviations":
        return extract_abbreviations(args.get("markdown", ""))
    if name == "inject_abbreviation_defs":
        return inject_abbreviation_defs(
            args.get("markdown", ""),
            args.get("definitions", {}),
            only_used=bool(args.get("only_used", True)),
        )
    if name == "render_abbr_html":
        return render_abbr_html(
            args.get("markdown", ""),
            definitions=args.get("definitions"),
            first_only=bool(args.get("first_only", True)),
        )
    if name == "audit_abbreviations":
        return audit_abbreviations(args.get("markdown", ""), allowlist=args.get("allowlist"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Markdown abbreviation linker CLI")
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
