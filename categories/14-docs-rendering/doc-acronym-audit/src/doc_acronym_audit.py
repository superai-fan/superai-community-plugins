"""Technical document acronym extractor, definition auditor, and glossary builder."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-doc-acronym-audit"

_COMMON_ALLOWLIST = frozenset(
    {
        "API", "CLI", "CPU", "CSS", "CSV", "DNS", "FAQ", "GPU", "HTML",
        "HTTP", "HTTPS", "ID", "JSON", "PDF", "RAM", "REST", "SDK",
        "SQL", "SSL", "SVG", "TCP", "TLS", "UDP", "UI", "URI", "URL",
        "UTC", "UX", "XML", "YAML",
    }
)

_FENCE_PAT = r"^\s*(```+|~~~+)"
_INLINE_CODE_PAT = r"`+[^`]*`+"
_ACR_PAT = r"(?<![A-Za-z0-9_])([A-Z]{2,8})(?![A-Za-z0-9_])"
_EXP_BEFORE_PAT = r"([A-Z][A-Za-z0-9-]+(?:[ \t]+(?:of|for|and|the|to|in|[A-Z][A-Za-z0-9-]*)){1,6})[ \t]*\(([A-Z]{2,8})\)"
_EXP_AFTER_PAT = r"(?<![A-Za-z0-9_])([A-Z]{2,8})[ \t]*\(([A-Za-z][A-Za-z0-9 -]{3,60})\)"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_acronyms",
        "description": "Extract uppercase acronyms, occurrence lines, and detected inline expansions from Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "min_length": {"type": "integer"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "audit_acronym_definitions",
        "description": "Audit Markdown for undefined, used-before-defined, or inconsistently expanded acronyms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "allowlist": {"type": "array", "items": {"type": "string"}},
                "known_definitions": {"type": "object"},
                "use_common_allowlist": {"type": "boolean"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "build_acronym_glossary",
        "description": "Generate a sorted Markdown Acronym Glossary table from document text and known definitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "known_definitions": {"type": "object"},
                "heading": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "suggest_first_expansions",
        "description": "Suggest first-occurrence inline expansions for undefined acronyms using a definitions map.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "known_definitions": {"type": "object"},
            },
            "required": ["markdown", "known_definitions"],
        },
    },
]


def _clean_prose_lines(markdown: str) -> list[tuple[int, str]]:
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    result: list[tuple[int, str]] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    for idx, line in enumerate(markdown.splitlines(), start=1):
        fm = re.match(_FENCE_PAT, line)
        if fm:
            marker = fm.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
            continue
        if in_fence:
            continue
        # Strip inline code and URLs to avoid noise.
        cleaned = re.sub(_INLINE_CODE_PAT, " ", line)
        cleaned = re.sub(r"https?://\S+", " ", cleaned)
        result.append((idx, cleaned))
    return result


def _scan_document(markdown: str, min_length: int = 2) -> dict[str, Any]:
    if min_length < 2:
        raise ValueError("min_length must be >= 2")
    prose = _clean_prose_lines(markdown)
    occurrences: dict[str, list[int]] = defaultdict(list)
    expansions: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for line_no, text in prose:
        # Skip markdown heading rows for expansion detection noise; still track occurrences.
        for m in re.finditer(_ACR_PAT, text):
            acr = m.group(1)
            if len(acr) >= min_length:
                occurrences[acr].append(line_no)
        for m in re.finditer(_EXP_BEFORE_PAT, text):
            phrase = " ".join(m.group(1).split())
            acr = m.group(2)
            if len(acr) >= min_length:
                expansions[acr].append({"line": line_no, "expansion": phrase})
        for m in re.finditer(_EXP_AFTER_PAT, text):
            acr = m.group(1)
            phrase = " ".join(m.group(2).split())
            # Ignore short noise like "API (v2)".
            if len(acr) >= min_length and " " in phrase and not re.match(r"^v\d", phrase, re.I):
                expansions[acr].append({"line": line_no, "expansion": phrase})

    return {"occurrences": occurrences, "expansions": expansions}


def extract_acronyms(markdown: str, min_length: int = 2) -> dict[str, Any]:
    """Return sorted acronym statistics with line lists and inline definitions."""
    scan = _scan_document(markdown, min_length=min_length)
    items: list[dict[str, Any]] = []
    for acr in sorted(scan["occurrences"].keys()):
        lines = scan["occurrences"][acr]
        exps = scan["expansions"].get(acr, [])
        items.append(
            {
                "acronym": acr,
                "count": len(lines),
                "first_line": lines[0],
                "lines": sorted(set(lines)),
                "defined_inline": bool(exps),
                "expansions": exps,
            }
        )
    return {"acronym_count": len(items), "acronyms": items}


def audit_acronym_definitions(
    markdown: str,
    allowlist: list[str] | None = None,
    known_definitions: dict[str, str] | None = None,
    use_common_allowlist: bool = True,
) -> dict[str, Any]:
    """Check undefined, used-before-defined, and inconsistently expanded acronyms."""
    scan = _scan_document(markdown)
    allowed = set(_COMMON_ALLOWLIST) if use_common_allowlist else set()
    for a in (allowlist or []):
        if str(a).strip():
            allowed.add(str(a).strip().upper())
    known = {str(k).strip().upper(): str(v).strip() for k, v in (known_definitions or {}).items() if str(k).strip()}

    issues: list[dict[str, Any]] = []
    undefined: list[str] = []
    inconsistent: list[str] = []
    late_defined: list[str] = []

    for acr in sorted(scan["occurrences"].keys()):
        if acr in allowed:
            continue
        lines = scan["occurrences"][acr]
        first_seen = lines[0]
        exps = scan["expansions"].get(acr, [])
        if not exps and acr not in known:
            undefined.append(acr)
            issues.append(
                {
                    "acronym": acr,
                    "line": first_seen,
                    "severity": "warning",
                    "code": "undefined_acronym",
                    "message": f"Acronym '{acr}' first used on line {first_seen} without inline definition",
                }
            )
            continue
        if exps:
            first_def_line = exps[0]["line"]
            if first_seen < first_def_line:
                late_defined.append(acr)
                issues.append(
                    {
                        "acronym": acr,
                        "line": first_seen,
                        "severity": "warning",
                        "code": "used_before_defined",
                        "message": f"Acronym '{acr}' used on line {first_seen} before definition on line {first_def_line}",
                    }
                )
            uniq_forms = sorted({e["expansion"].lower() for e in exps})
            if len(uniq_forms) > 1:
                inconsistent.append(acr)
                issues.append(
                    {
                        "acronym": acr,
                        "line": exps[1]["line"],
                        "severity": "error",
                        "code": "inconsistent_expansion",
                        "message": f"Acronym '{acr}' has conflicting expansions: {', '.join(uniq_forms)}",
                    }
                )

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "acronym_count": len(scan["occurrences"]),
        "undefined_acronyms": undefined,
        "late_defined_acronyms": late_defined,
        "inconsistent_acronyms": inconsistent,
        "error_count": errors,
        "warning_count": len(issues) - errors,
        "issues": issues,
    }


def build_acronym_glossary(
    markdown: str,
    known_definitions: dict[str, str] | None = None,
    heading: str = "## Acronym Glossary",
) -> dict[str, Any]:
    """Generate a Markdown glossary table combining detected and known expansions."""
    scan = _scan_document(markdown)
    known = {str(k).strip().upper(): str(v).strip() for k, v in (known_definitions or {}).items() if str(k).strip()}
    rows: list[tuple[str, str, int, int]] = []
    for acr in sorted(scan["occurrences"].keys()):
        exps = scan["expansions"].get(acr, [])
        defn = exps[0]["expansion"] if exps else known.get(acr, "_TBD_")
        lines = scan["occurrences"][acr]
        rows.append((acr, defn, len(lines), lines[0]))

    md_lines = [heading.strip(), "", "| Acronym | Expansion | Count | First Line |", "| --- | --- | ---: | ---: |"]
    for acr, defn, cnt, first in rows:
        md_lines.append(f"| **{acr}** | {defn} | {cnt} | {first} |")
    if not rows:
        md_lines.append("| - | _No acronyms detected_ | 0 | - |")
    return {
        "entry_count": len(rows),
        "markdown": "\n".join(md_lines),
    }


def suggest_first_expansions(
    markdown: str,
    known_definitions: dict[str, str],
) -> dict[str, Any]:
    """Suggest inline expansions at the first mention of undefined acronyms."""
    if not isinstance(known_definitions, dict):
        raise ValueError("known_definitions must be a dict")
    scan = _scan_document(markdown)
    known = {str(k).strip().upper(): str(v).strip() for k, v in known_definitions.items() if str(k).strip()}
    suggestions: list[dict[str, Any]] = []
    for acr in sorted(scan["occurrences"].keys()):
        if scan["expansions"].get(acr):
            continue
        if acr not in known:
            continue
        first_line = scan["occurrences"][acr][0]
        suggestions.append(
            {
                "acronym": acr,
                "line": first_line,
                "suggested": f"{known[acr]} ({acr})",
            }
        )
    return {"suggestion_count": len(suggestions), "suggestions": suggestions}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "extract_acronyms":
        return extract_acronyms(args.get("markdown", ""), min_length=int(args.get("min_length", 2)))
    if name == "audit_acronym_definitions":
        return audit_acronym_definitions(
            args.get("markdown", ""),
            allowlist=args.get("allowlist"),
            known_definitions=args.get("known_definitions"),
            use_common_allowlist=bool(args.get("use_common_allowlist", True)),
        )
    if name == "build_acronym_glossary":
        return build_acronym_glossary(
            args.get("markdown", ""),
            known_definitions=args.get("known_definitions"),
            heading=str(args.get("heading", "## Acronym Glossary")),
        )
    if name == "suggest_first_expansions":
        return suggest_first_expansions(args.get("markdown", ""), args.get("known_definitions", {}))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Markdown acronym auditor CLI")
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
