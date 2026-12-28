"""Markdown Code-Fence Syntax & Info Auditor (Markdown 代码块语法与语言标注审计器).

Pure Python 3.12 standard-library plugin providing:
- Fenced code-block extraction (``` and ~~~) with info strings and line numbers
- Zero-execution static syntax checking for json, python (AST), and ini blocks
- Missing language-tag, unclosed-fence, and line-width overflow auditing
- Language distribution statistics and Markdown audit report rendering
"""

from __future__ import annotations

import argparse
import ast
from collections import Counter
import configparser
import json
import sys
from typing import Any

PLUGIN_ID = "superai-md-codeblock-lint"

_LANG_ALIASES = {
    "py": "python",
    "python3": "python",
    "jsonc": "json",
    "cfg": "ini",
    "conf": "ini",
    "toml-like": "ini",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_code_blocks",
        "description": "Extract fenced code blocks with language tags, line numbers, and max width.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "audit_code_blocks",
        "description": "Validate JSON/Python-AST/INI syntax, missing tags, unclosed fences, and line widths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "max_line_width": {"type": "integer", "default": 100},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "summarize_code_languages",
        "description": "Summarize code block counts and line counts grouped by language.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "render_codeblock_report_markdown",
        "description": "Render a concise Markdown QA report summarizing code-block findings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "max_line_width": {"type": "integer", "default": 100},
                "title": {"type": "string", "default": "Code-Block Hygiene Report"},
            },
            "required": ["markdown"],
        },
    },
]


def _normalize_lang(info: str) -> str:
    token = info.strip().split()[0].lower() if info.strip() else ""
    return _LANG_ALIASES.get(token, token)


def extract_code_blocks(markdown: str) -> dict[str, Any]:
    """Extract all fenced code blocks (``` and ~~~) from Markdown text."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")

    blocks: list[dict[str, Any]] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    start_line = 0
    raw_info = ""
    buf: list[str] = []

    for line_no, raw in enumerate(markdown.replace("\r\n", "\n").splitlines(), start=1):
        stripped = raw.lstrip()
        if not in_fence:
            if stripped.startswith("```") or stripped.startswith("~~~"):
                ch = stripped[0]
                run = len(stripped) - len(stripped.lstrip(ch))
                if run >= 3:
                    in_fence = True
                    fence_char = ch
                    fence_len = run
                    start_line = line_no
                    raw_info = stripped[run:].strip()
                    buf = []
                    continue
        else:
            if stripped.startswith(fence_char * fence_len) and stripped[fence_len:].strip() == "":
                code = "\n".join(buf)
                max_w = max((len(ln) for ln in buf), default=0)
                blocks.append(
                    {
                        "index": len(blocks) + 1,
                        "start_line": start_line,
                        "end_line": line_no,
                        "language": _normalize_lang(raw_info),
                        "info": raw_info,
                        "line_count": len(buf),
                        "max_line_width": max_w,
                        "closed": True,
                        "code": code,
                    }
                )
                in_fence = False
                continue
            buf.append(raw)

    unclosed = in_fence
    if unclosed:
        max_w = max((len(ln) for ln in buf), default=0)
        blocks.append(
            {
                "index": len(blocks) + 1,
                "start_line": start_line,
                "end_line": start_line + len(buf),
                "language": _normalize_lang(raw_info),
                "info": raw_info,
                "line_count": len(buf),
                "max_line_width": max_w,
                "closed": False,
                "code": "\n".join(buf),
            }
        )

    return {
        "block_count": len(blocks),
        "has_unclosed_fence": unclosed,
        "blocks": blocks,
    }


def _check_block_syntax(lang: str, code: str) -> str | None:
    if lang == "json":
        try:
            json.loads(code)
            return None
        except json.JSONDecodeError as exc:
            return f"Invalid JSON at line {exc.lineno}, col {exc.colno}: {exc.msg}"
    if lang == "python":
        try:
            ast.parse(code)
            return None
        except SyntaxError as exc:
            return f"Invalid Python syntax at line {exc.lineno}: {exc.msg}"
    if lang == "ini":
        parser = configparser.ConfigParser(interpolation=None)
        try:
            parser.read_string(code)
            return None
        except configparser.Error as exc:
            return f"Invalid INI syntax: {exc}"
    return None


def audit_code_blocks(markdown: str, max_line_width: int = 100) -> dict[str, Any]:
    """Audit extracted fenced code blocks for syntax, tags, closure, and width."""
    if max_line_width <= 0:
        raise ValueError("max_line_width must be positive")

    extracted = extract_code_blocks(markdown)
    findings: list[dict[str, Any]] = []
    syntax_checked = 0
    syntax_errors = 0

    for blk in extracted["blocks"]:
        idx = blk["index"]
        lang = blk["language"]
        if not blk["closed"]:
            findings.append({"block": idx, "line": blk["start_line"], "severity": "error", "code": "UNCLOSED_FENCE", "message": f"Code block #{idx} is unclosed."})
        if not lang:
            findings.append({"block": idx, "line": blk["start_line"], "severity": "warning", "code": "MISSING_LANGUAGE_TAG", "message": f"Code block #{idx} lacks a language identifier."})
        if blk["line_count"] == 0:
            findings.append({"block": idx, "line": blk["start_line"], "severity": "info", "code": "EMPTY_CODE_BLOCK", "message": f"Code block #{idx} is empty."})
        if blk["max_line_width"] > max_line_width:
            findings.append(
                {
                    "block": idx,
                    "line": blk["start_line"],
                    "severity": "warning",
                    "code": "LINE_WIDTH_OVERFLOW",
                    "message": f"Code block #{idx} has line width {blk['max_line_width']} (limit {max_line_width}).",
                }
            )
        if lang in ("json", "python", "ini") and blk["code"].strip():
            syntax_checked += 1
            err = _check_block_syntax(lang, blk["code"])
            if err:
                syntax_errors += 1
                findings.append({"block": idx, "line": blk["start_line"], "severity": "error", "code": "SYNTAX_ERROR", "message": f"[{lang}] {err}"})

    valid = not any(f["severity"] == "error" for f in findings)
    return {
        "valid": valid,
        "block_count": extracted["block_count"],
        "syntax_checked": syntax_checked,
        "syntax_error_count": syntax_errors,
        "finding_count": len(findings),
        "findings": findings,
    }


def summarize_code_languages(markdown: str) -> dict[str, Any]:
    """Summarize fenced code block counts and total line counts by language."""
    extracted = extract_code_blocks(markdown)
    block_counts: Counter[str] = Counter()
    line_counts: Counter[str] = Counter()
    total_lines = 0

    for blk in extracted["blocks"]:
        lang = blk["language"] or "unlabeled"
        block_counts[lang] += 1
        line_counts[lang] += blk["line_count"]
        total_lines += blk["line_count"]

    languages = [
        {
            "language": lang,
            "blocks": cnt,
            "lines": line_counts[lang],
            "line_share_pct": round((line_counts[lang] / total_lines) * 100.0, 1) if total_lines else 0.0,
        }
        for lang, cnt in block_counts.most_common()
    ]
    return {
        "block_count": extracted["block_count"],
        "total_lines": total_lines,
        "languages": languages,
    }


def render_codeblock_report_markdown(
    markdown: str,
    max_line_width: int = 100,
    title: str = "Code-Block Hygiene Report",
) -> dict[str, Any]:
    """Render a concise Markdown QA report for fenced code blocks."""
    audit = audit_code_blocks(markdown, max_line_width=max_line_width)
    summary = summarize_code_languages(markdown)
    lines = [
        f"# {title}",
        "",
        f"- **Status:** `{'PASS' if audit['valid'] else 'FAIL'}` | **Blocks:** `{audit['block_count']}` | **Syntax Checked:** `{audit['syntax_checked']}`",
        "",
        "## Language Breakdown",
        "",
        "| Language | Blocks | Lines | Share |",
        "| --- | ---: | ---: | ---: |",
    ]
    for row in summary["languages"]:
        lines.append(f"| `{row['language']}` | {row['blocks']} | {row['lines']} | {row['line_share_pct']:.1f}% |")
    if audit["findings"]:
        lines.extend(["", "## Findings", ""])
        for f in audit["findings"]:
            lines.append(f"- **[{f['severity'].upper()}]** Block #{f['block']} (L{f['line']}) `{f['code']}`: {f['message']}")
    return {"valid": audit["valid"], "finding_count": audit["finding_count"], "markdown": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "extract_code_blocks":
        return extract_code_blocks(markdown=args.get("markdown", ""))
    if name == "audit_code_blocks":
        return audit_code_blocks(markdown=args.get("markdown", ""), max_line_width=int(args.get("max_line_width", 100)))
    if name == "summarize_code_languages":
        return summarize_code_languages(markdown=args.get("markdown", ""))
    if name == "render_codeblock_report_markdown":
        return render_codeblock_report_markdown(
            markdown=args.get("markdown", ""),
            max_line_width=int(args.get("max_line_width", 100)),
            title=args.get("title", "Code-Block Hygiene Report"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Markdown Code-Fence Syntax & Info Auditor CLI")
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
