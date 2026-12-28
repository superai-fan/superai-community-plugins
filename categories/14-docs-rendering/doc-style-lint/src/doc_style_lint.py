"""Bilingual EN/ZH technical writing typography, CJK spacing, and style linter."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-doc-style-lint"

_FENCE_PAT = r"^\s*(```+|~~~+)"
_INLINE_CODE_PAT = r"(`+[^`]*`+)"
_CJK = r"[\u4e00-\u9fff]"
_CJK_LATIN_PAT = rf"({_CJK}[A-Za-z0-9]|[A-Za-z0-9]{_CJK})"
_HALF_PUNCT_IN_CJK = rf"{_CJK}[,;!?]|[。，；：！？][A-Za-z0-9]"
_CURLY_QUOTES = "“”‘’"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_doc_style",
        "description": "Audit Markdown for CJK/Latin spacing, mixed punctuation, double spaces, tabs, and trailing whitespace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "check_curly_quotes": {"type": "boolean"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "fix_cjk_spacing",
        "description": "Insert pangu-style single spaces between CJK characters and ASCII words/numbers outside code.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "normalize_whitespace",
        "description": "Trim trailing spaces, collapse prose double spaces, and normalize tabs outside code blocks.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}},
            "required": ["markdown"],
        },
    },
    {
        "name": "render_style_report",
        "description": "Emit a Markdown editing checklist summarizing style violations by rule.",
        "inputSchema": {
            "type": "object",
            "properties": {"markdown": {"type": "string"}, "title": {"type": "string"}},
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


def _outside_code_segments(line: str) -> str:
    parts = re.split(_INLINE_CODE_PAT, line)
    return " ".join(parts[i] for i in range(0, len(parts), 2))


def _insert_cjk_spaces(text: str) -> str:
    text = re.sub(rf"({_CJK})([A-Za-z0-9])", r"\1 \2", text)
    text = re.sub(rf"([A-Za-z0-9])({_CJK})", r"\1 \2", text)
    return text


def lint_doc_style(markdown: str, check_curly_quotes: bool = True) -> dict[str, Any]:
    """Audit bilingual Markdown typography and whitespace rules."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    issues: list[dict[str, Any]] = []
    state = (False, "", 0)

    for line_no, line in enumerate(markdown.splitlines(), start=1):
        toggled, state = _toggle_fence(line, state)
        if toggled or state[0]:
            continue
        if line != line.rstrip(" \t"):
            issues.append({"line": line_no, "code": "trailing_whitespace", "message": "Line has trailing whitespace"})
        if "\t" in line:
            issues.append({"line": line_no, "code": "tab_char", "message": "Line contains tab character in prose"})

        prose = _outside_code_segments(line)
        # Skip URLs inside double-space and punctuation checks.
        prose_clean = re.sub(r"https?://\S+", "", prose)

        spacing_hits = re.findall(_CJK_LATIN_PAT, prose_clean)
        if spacing_hits:
            issues.append(
                {
                    "line": line_no,
                    "code": "cjk_latin_spacing",
                    "message": f"Missing CJK/Latin space near: {', '.join(spacing_hits[:3])}",
                }
            )
        # Detect half-width comma/semicolon/exclamation/question immediately after CJK.
        if re.search(_HALF_PUNCT_IN_CJK, prose_clean):
            issues.append(
                {
                    "line": line_no,
                    "code": "mixed_punctuation",
                    "message": "Mixed half-width punctuation adjacent to CJK text",
                }
            )
        # Collapse leading indentation before checking internal double spaces.
        stripped = prose_clean.lstrip(" ")
        if not stripped.startswith("|") and re.search(r"[^ ]  +[^ ]", stripped):
            issues.append({"line": line_no, "code": "double_space", "message": "Multiple consecutive spaces in prose"})
        if check_curly_quotes and any(q in prose_clean for q in _CURLY_QUOTES):
            issues.append({"line": line_no, "code": "curly_quote", "message": "Contains typographic curly quote"})

    counts = Counter(i["code"] for i in issues)
    score = round(max(0.0, 100.0 - len(issues) * 5.0), 1)
    return {
        "issue_count": len(issues),
        "score": score,
        "by_rule": dict(counts),
        "issues": issues,
    }


def fix_cjk_spacing(markdown: str) -> dict[str, Any]:
    """Insert single spaces between CJK and ASCII alphanumerics outside code."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    out_lines: list[str] = []
    state = (False, "", 0)
    changed_lines = 0

    for line in markdown.splitlines():
        toggled, state = _toggle_fence(line, state)
        if toggled or state[0]:
            out_lines.append(line)
            continue
        parts = re.split(_INLINE_CODE_PAT, line)
        new_parts: list[str] = []
        for idx, part in enumerate(parts):
            if idx % 2 == 1:
                new_parts.append(part)
            else:
                new_parts.append(_insert_cjk_spaces(part))
        rebuilt = "".join(new_parts)
        if rebuilt != line:
            changed_lines += 1
        out_lines.append(rebuilt)

    trailing = "\n" if markdown.endswith("\n") else ""
    return {
        "changed_lines": changed_lines,
        "markdown": "\n".join(out_lines) + trailing,
    }


def normalize_whitespace(markdown: str) -> dict[str, Any]:
    """Trim trailing spaces, expand prose tabs, and collapse double spaces."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    out_lines: list[str] = []
    state = (False, "", 0)
    changed_lines = 0

    for line in markdown.splitlines():
        toggled, state = _toggle_fence(line, state)
        if toggled or state[0]:
            out_lines.append(line)
            continue
        cleaned = line.rstrip(" \t").replace("\t", "    ")
        if not cleaned.lstrip().startswith("|"):
            lead_len = len(cleaned) - len(cleaned.lstrip(" "))
            lead = cleaned[:lead_len]
            rest = cleaned[lead_len:]
            parts = re.split(_INLINE_CODE_PAT, rest)
            for idx in range(0, len(parts), 2):
                parts[idx] = re.sub(r"  +", " ", parts[idx])
            cleaned = lead + "".join(parts)
        if cleaned != line:
            changed_lines += 1
        out_lines.append(cleaned)

    trailing = "\n" if markdown.endswith("\n") else ""
    return {
        "changed_lines": changed_lines,
        "markdown": "\n".join(out_lines) + trailing,
    }


def render_style_report(markdown: str, title: str = "Writing Style Audit") -> dict[str, Any]:
    """Format style audit summary and line findings as Markdown."""
    res = lint_doc_style(markdown)
    lines = [
        f"# {title}",
        "",
        f"- **Score:** {res['score']:.1f}/100 | **Issues:** {res['issue_count']}",
    ]
    if res["by_rule"]:
        lines.extend(["", "## Summary by Rule", ""])
        for rule, cnt in sorted(res["by_rule"].items()):
            lines.append(f"- `{rule}`: {cnt}")
    if res["issues"]:
        lines.extend(["", "| Line | Rule | Message |", "| ---: | --- | --- |"])
        for iss in res["issues"]:
            lines.append(f"| {iss['line']} | `{iss['code']}` | {iss['message']} |")
    return {"score": res["score"], "issue_count": res["issue_count"], "markdown": "\n".join(lines) + "\n"}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "lint_doc_style":
        return lint_doc_style(args.get("markdown", ""), check_curly_quotes=bool(args.get("check_curly_quotes", True)))
    if name == "fix_cjk_spacing":
        return fix_cjk_spacing(args.get("markdown", ""))
    if name == "normalize_whitespace":
        return normalize_whitespace(args.get("markdown", ""))
    if name == "render_style_report":
        return render_style_report(args.get("markdown", ""), title=str(args.get("title", "Writing Style Audit")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bilingual Markdown style linter CLI")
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
