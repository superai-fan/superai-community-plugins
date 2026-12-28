"""Markdown heading hierarchy linter, outline extractor, and section auto-numberer."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-doc-heading-lint"

_FENCE_PAT = r"^\s*(```+|~~~+)"
_ATX_PAT = r"^(#{1,6})(?:[ \t]+(.*?))?[ \t]*#*$"
_NUM_PREFIX_PAT = r"^\d+(?:\.\d+)*\.?[ \t]+"
_TRAILING_PUNCT = set(".,;:!?。，；：！？")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_headings",
        "description": "Audit Markdown headings for skip levels, duplicates, trailing punctuation, depth, and H1 rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "max_depth": {"type": "integer"},
                "require_h1": {"type": "boolean"},
                "single_h1": {"type": "boolean"},
                "forbid_trailing_punct": {"type": "boolean"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "auto_number_headings",
        "description": "Add clean hierarchical numeric prefixes (e.g. 1., 1.1) to Markdown headings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "start_level": {"type": "integer"},
                "max_level": {"type": "integer"},
                "trailing_dot_top": {"type": "boolean"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "strip_heading_numbers",
        "description": "Remove existing numeric section prefixes from Markdown headings.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "extract_heading_outline",
        "description": "Extract a structured heading list and indented Markdown outline.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
]


def _scan_headings(markdown: str) -> tuple[list[str], list[dict[str, Any]]]:
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    lines = markdown.splitlines()
    headings: list[dict[str, Any]] = []
    in_fence = False
    fence_char = ""
    fence_len = 0

    for idx, line in enumerate(lines):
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
        # Skip YAML frontmatter lines at the top of the document.
        hm = re.match(_ATX_PAT, line)
        if hm:
            hashes = hm.group(1)
            title = (hm.group(2) or "").strip()
            # Ensure closing hashes only removed when preceded by whitespace.
            if line.rstrip().endswith("#") and title == "":
                title = ""
            headings.append(
                {
                    "line_idx": idx,
                    "line": idx + 1,
                    "level": len(hashes),
                    "text": title,
                    "raw": line,
                }
            )
    return lines, headings


def lint_headings(
    markdown: str,
    max_depth: int = 4,
    require_h1: bool = True,
    single_h1: bool = True,
    forbid_trailing_punct: bool = True,
) -> dict[str, Any]:
    """Check heading hierarchy, uniqueness, depth, and punctuation rules."""
    if max_depth < 1 or max_depth > 6:
        raise ValueError("max_depth must be between 1 and 6")
    _, headings = _scan_headings(markdown)
    issues: list[dict[str, Any]] = []

    h1_items = [h for h in headings if h["level"] == 1]
    if require_h1 and not h1_items:
        issues.append(
            {
                "line": 1,
                "severity": "error",
                "code": "missing_h1",
                "message": "Document is missing a top-level H1 heading",
            }
        )
    if single_h1 and len(h1_items) > 1:
        for extra in h1_items[1:]:
            issues.append(
                {
                    "line": extra["line"],
                    "severity": "warning",
                    "code": "multiple_h1",
                    "message": f"Multiple H1 heading: '{extra['text']}'",
                }
            )

    prev_level: int | None = None
    seen_titles: dict[tuple[int, str], list[int]] = defaultdict(list)

    for h in headings:
        lvl = h["level"]
        txt = h["text"]
        if not txt:
            issues.append(
                {
                    "line": h["line"],
                    "severity": "error",
                    "code": "empty_heading",
                    "message": f"H{lvl} heading has no text",
                }
            )
            prev_level = lvl
            continue
        if prev_level is not None and lvl > prev_level + 1:
            issues.append(
                {
                    "line": h["line"],
                    "severity": "error",
                    "code": "skipped_level",
                    "message": f"Heading jumped from H{prev_level} to H{lvl}: '{txt}'",
                }
            )
        if lvl > max_depth:
            issues.append(
                {
                    "line": h["line"],
                    "severity": "warning",
                    "code": "max_depth_exceeded",
                    "message": f"H{lvl} exceeds max_depth={max_depth}: '{txt}'",
                }
            )
        if forbid_trailing_punct and txt[-1] in _TRAILING_PUNCT:
            issues.append(
                {
                    "line": h["line"],
                    "severity": "warning",
                    "code": "trailing_punctuation",
                    "message": f"Heading ends with punctuation '{txt[-1]}': '{txt}'",
                }
            )
        clean_key = re.sub(_NUM_PREFIX_PAT, "", txt).strip().rstrip("".join(_TRAILING_PUNCT)).strip().lower()
        seen_titles[(lvl, clean_key)].append(h["line"])
        prev_level = lvl

    for (lvl, clean_key), line_list in sorted(seen_titles.items()):
        if len(line_list) > 1:
            issues.append(
                {
                    "line": line_list[1],
                    "severity": "warning",
                    "code": "duplicate_heading",
                    "message": f"Duplicate H{lvl} heading '{clean_key}' at lines {line_list}",
                }
            )

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "heading_count": len(headings),
        "error_count": errors,
        "warning_count": len(issues) - errors,
        "issues": issues,
    }


def auto_number_headings(
    markdown: str,
    start_level: int = 2,
    max_level: int = 4,
    trailing_dot_top: bool = True,
) -> dict[str, Any]:
    """Rewrite Markdown headings with clean hierarchical section numbers."""
    if not (1 <= start_level <= max_level <= 6):
        raise ValueError("Require 1 <= start_level <= max_level <= 6")
    lines, headings = _scan_headings(markdown)
    counters = [0] * (max_level - start_level + 1)
    updated = 0

    for h in headings:
        lvl = h["level"]
        if lvl < start_level or lvl > max_level or not h["text"]:
            continue
        depth = lvl - start_level
        counters[depth] += 1
        for k in range(depth + 1, len(counters)):
            counters[k] = 0
        num_parts = [str(counters[k]) for k in range(depth + 1) if counters[k] > 0 or k == depth]
        num_str = ".".join(num_parts)
        if depth == 0 and trailing_dot_top:
            num_str += "."
        clean_title = re.sub(_NUM_PREFIX_PAT, "", h["text"]).strip()
        new_line = f"{'#' * lvl} {num_str} {clean_title}"
        if lines[h["line_idx"]] != new_line:
            lines[h["line_idx"]] = new_line
            updated += 1

    trailing = "\n" if markdown.endswith("\n") else ""
    return {
        "numbered_count": updated,
        "markdown": "\n".join(lines) + trailing,
    }


def strip_heading_numbers(markdown: str) -> dict[str, Any]:
    """Remove leading numeric section prefixes from all Markdown headings."""
    lines, headings = _scan_headings(markdown)
    stripped_count = 0
    for h in headings:
        clean_title = re.sub(_NUM_PREFIX_PAT, "", h["text"]).strip()
        if clean_title != h["text"]:
            lines[h["line_idx"]] = f"{'#' * h['level']} {clean_title}"
            stripped_count += 1
    trailing = "\n" if markdown.endswith("\n") else ""
    return {
        "stripped_count": stripped_count,
        "markdown": "\n".join(lines) + trailing,
    }


def extract_heading_outline(markdown: str) -> dict[str, Any]:
    """Build a structured outline list and indented Markdown bullet view."""
    _, headings = _scan_headings(markdown)
    outline = [
        {"line": h["line"], "level": h["level"], "text": h["text"]}
        for h in headings
        if h["text"]
    ]
    md_lines = [f"{'  ' * (item['level'] - 1)}- {item['text']}" for item in outline]
    max_lvl = max((item["level"] for item in outline), default=0)
    return {
        "heading_count": len(outline),
        "max_level": max_lvl,
        "outline": outline,
        "outline_markdown": "\n".join(md_lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "lint_headings":
        return lint_headings(
            args.get("markdown", ""),
            max_depth=int(args.get("max_depth", 4)),
            require_h1=bool(args.get("require_h1", True)),
            single_h1=bool(args.get("single_h1", True)),
            forbid_trailing_punct=bool(args.get("forbid_trailing_punct", True)),
        )
    if name == "auto_number_headings":
        return auto_number_headings(
            args.get("markdown", ""),
            start_level=int(args.get("start_level", 2)),
            max_level=int(args.get("max_level", 4)),
            trailing_dot_top=bool(args.get("trailing_dot_top", True)),
        )
    if name == "strip_heading_numbers":
        return strip_heading_numbers(args.get("markdown", ""))
    if name == "extract_heading_outline":
        return extract_heading_outline(args.get("markdown", ""))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Markdown heading hierarchy linter CLI")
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
