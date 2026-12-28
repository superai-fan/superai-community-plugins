"""Markdown Math & Diagram Preview UI (pure Python 3.12 stdlib, zero external CDNs)."""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-md-math-diagram-ui"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "inspect_markdown",
        "description": "Detect math spans ($...$, $$...$$), code fences, and Mermaid blocks; validate balanced delimiters and braces.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string", "description": "Markdown source text."},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "render_preview_html",
        "description": "Render a self-contained HTML preview card for Markdown with math and Mermaid placeholders (zero external CDNs).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "title": {"type": "string", "default": "Markdown Preview"},
                "theme": {"type": "string", "enum": ["dark", "light"], "default": "dark"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "extract_outline",
        "description": "Extract heading outline, anchor slugs, word count, reading time, and block statistics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
]

_FENCE_OPEN_RE = re.compile(r"^(`{3,}|~{3,})\s*([^\s`~]*)\s*$")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_MERMAID_TYPES = {
    "flowchart",
    "graph",
    "sequencediagram",
    "classdiagram",
    "statediagram",
    "statediagram-v2",
    "erdiagram",
    "gantt",
    "pie",
    "gitgraph",
    "mindmap",
    "timeline",
    "xychart-beta",
}


def _check_braces_balanced(expr: str) -> bool:
    depth = 0
    escaped = False
    for ch in expr:
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def _detect_mermaid_type(content: str) -> str:
    for line in content.splitlines():
        s = line.strip()
        if not s or s.startswith("%%"):
            continue
        first = s.split()[0].lower()
        return first if first in _MERMAID_TYPES else "unknown"
    return "empty"


def _scan_inline_math(line: str, line_no: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Scan a single prose line for inline $...$ math while ignoring `code` and \\$."""
    spans: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    i = 0
    n = len(line)
    in_code = False
    code_ticks = 0
    while i < n:
        ch = line[i]
        if ch == "\\" and i + 1 < n and not in_code:
            i += 2
            continue
        if ch == "`":
            j = i
            while j < n and line[j] == "`":
                j += 1
            run = j - i
            if not in_code:
                in_code = True
                code_ticks = run
            elif run == code_ticks:
                in_code = False
                code_ticks = 0
            i = j
            continue
        if not in_code and ch == "$":
            if i + 1 < n and line[i + 1] == "$":
                i += 2
                continue
            start = i + 1
            j = start
            found = False
            while j < n:
                if line[j] == "\\":
                    j += 2
                    continue
                if line[j] == "$" and not (j + 1 < n and line[j + 1] == "$"):
                    expr = line[start:j]
                    if expr.strip():
                        spans.append({"line": line_no, "mode": "inline", "expr": expr})
                        if not _check_braces_balanced(expr):
                            issues.append({
                                "line": line_no,
                                "code": "unbalanced_braces",
                                "message": f"Unbalanced braces in inline math: {expr[:40]}",
                            })
                    i = j + 1
                    found = True
                    break
                j += 1
            if not found:
                issues.append({
                    "line": line_no,
                    "code": "unclosed_inline_math",
                    "message": "Unclosed '$' inline math delimiter.",
                })
                break
            continue
        i += 1
    return spans, issues


def _parse_document(markdown: str) -> dict[str, Any]:
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")

    lines = markdown.splitlines()
    code_blocks: list[dict[str, Any]] = []
    mermaid_blocks: list[dict[str, Any]] = []
    math_blocks: list[dict[str, Any]] = []
    inline_math: list[dict[str, Any]] = []
    headings: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    elements: list[dict[str, Any]] = []

    i = 0
    while i < len(lines):
        line = lines[i]
        line_no = i + 1
        fence = _FENCE_OPEN_RE.match(line)
        if fence:
            marker, lang = fence.group(1), fence.group(2).lower()
            fence_char, fence_len = marker[0], len(marker)
            start_line = line_no
            body: list[str] = []
            i += 1
            closed = False
            while i < len(lines):
                stripped = lines[i].strip()
                if stripped and all(c == fence_char for c in stripped) and len(stripped) >= fence_len:
                    closed = True
                    i += 1
                    break
                body.append(lines[i])
                i += 1
            content = "\n".join(body)
            if not closed:
                issues.append({
                    "line": start_line,
                    "code": "unclosed_code_fence",
                    "message": f"Unclosed {fence_char * fence_len} code fence.",
                })
            if lang == "mermaid":
                dtype = _detect_mermaid_type(content)
                entry = {
                    "start_line": start_line,
                    "diagram_type": dtype,
                    "lines": len(body),
                    "source": content,
                }
                mermaid_blocks.append(entry)
                elements.append({"type": "mermaid", **entry})
                if dtype == "unknown":
                    issues.append({
                        "line": start_line,
                        "code": "unknown_mermaid_type",
                        "message": "Mermaid block does not start with a recognized diagram keyword.",
                    })
            else:
                entry = {
                    "start_line": start_line,
                    "language": lang or "text",
                    "lines": len(body),
                    "source": content,
                }
                code_blocks.append(entry)
                elements.append({"type": "code", **entry})
            continue

        stripped = line.strip()
        if stripped.startswith("$$"):
            start_line = line_no
            rest = stripped[2:]
            if rest.endswith("$$") and len(rest) >= 2:
                expr = rest[:-2].strip()
                closed = True
                i += 1
            else:
                buf = [rest] if rest else []
                i += 1
                closed = False
                while i < len(lines):
                    cur = lines[i]
                    if "$$" in cur:
                        before, _ = cur.split("$$", 1)
                        if before.strip():
                            buf.append(before.strip())
                        closed = True
                        i += 1
                        break
                    buf.append(cur)
                    i += 1
                expr = "\n".join(buf).strip()
            entry = {"start_line": start_line, "mode": "display", "expr": expr}
            math_blocks.append(entry)
            elements.append({"type": "math_display", **entry})
            if not closed:
                issues.append({
                    "line": start_line,
                    "code": "unclosed_display_math",
                    "message": "Unclosed '$$' display math block.",
                })
            elif not _check_braces_balanced(expr):
                issues.append({
                    "line": start_line,
                    "code": "unbalanced_braces",
                    "message": "Unbalanced braces in display math block.",
                })
            continue

        hm = _HEADING_RE.match(line)
        if hm:
            level = len(hm.group(1))
            text = hm.group(2).strip()
            slug = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "-", text.lower()).strip("-") or f"section-{line_no}"
            headings.append({"line": line_no, "level": level, "text": text, "slug": slug})
            elements.append({"type": "heading", "level": level, "text": text, "slug": slug})
            i += 1
            continue

        if stripped:
            spans, line_issues = _scan_inline_math(line, line_no)
            inline_math.extend(spans)
            issues.extend(line_issues)
            elements.append({"type": "paragraph", "text": line})
        i += 1

    return {
        "valid": len(issues) == 0,
        "code_blocks": code_blocks,
        "mermaid_blocks": mermaid_blocks,
        "display_math": math_blocks,
        "inline_math": inline_math,
        "headings": headings,
        "issues": issues,
        "elements": elements,
    }


def _inspect_markdown(args: dict[str, Any]) -> dict[str, Any]:
    parsed = _parse_document(args.get("markdown"))
    return {
        "valid": parsed["valid"],
        "counts": {
            "code_blocks": len(parsed["code_blocks"]),
            "mermaid_blocks": len(parsed["mermaid_blocks"]),
            "display_math": len(parsed["display_math"]),
            "inline_math": len(parsed["inline_math"]),
            "headings": len(parsed["headings"]),
            "issues": len(parsed["issues"]),
        },
        "code_blocks": parsed["code_blocks"],
        "mermaid_blocks": parsed["mermaid_blocks"],
        "display_math": parsed["display_math"],
        "inline_math": parsed["inline_math"],
        "issues": parsed["issues"],
    }


def _render_inline_escaped(line: str) -> str:
    escaped = html.escape(line)
    # Highlight inline code safely
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    # Wrap simple inline math $...$ as styled spans without executing anything
    escaped = re.sub(
        r"(?<!\\)\$([^$\n]+?)\$",
        r'<span class="math-inline" data-math-mode="inline">\1</span>',
        escaped,
    )
    return escaped


def _render_preview_html(args: dict[str, Any]) -> dict[str, Any]:
    parsed = _parse_document(args.get("markdown"))
    title = str(args.get("title", "Markdown Preview") or "Markdown Preview")
    theme = str(args.get("theme", "dark") or "dark")
    if theme not in {"dark", "light"}:
        raise ValueError("theme must be 'dark' or 'light'")

    is_light = theme == "light"
    bg = "#ffffff" if is_light else "#0f172a"
    card = "#f8fafc" if is_light else "#1e293b"
    fg = "#0f172a" if is_light else "#e2e8f0"
    muted = "#64748b" if is_light else "#94a3b8"
    border = "#e2e8f0" if is_light else "#334155"
    accent = "#2563eb" if is_light else "#38bdf8"

    parts: list[str] = []
    for el in parsed["elements"]:
        kind = el["type"]
        if kind == "heading":
            lvl = el["level"]
            parts.append(f'<h{lvl} id="{html.escape(el["slug"])}">{html.escape(el["text"])}</h{lvl}>')
        elif kind == "paragraph":
            parts.append(f"<p>{_render_inline_escaped(el['text'])}</p>")
        elif kind == "math_display":
            parts.append(
                '<div class="math-block" data-math-mode="display">'
                f'<span class="badge">MATH</span><pre>{html.escape(el["expr"])}</pre></div>'
            )
        elif kind == "mermaid":
            parts.append(
                f'<div class="mermaid-card" data-diagram-type="{html.escape(el["diagram_type"])}">'
                f'<span class="badge">MERMAID · {html.escape(el["diagram_type"])}</span>'
                f'<pre>{html.escape(el["source"])}</pre></div>'
            )
        elif kind == "code":
            parts.append(
                f'<div class="code-card"><span class="badge">{html.escape(el["language"])}</span>'
                f'<pre><code>{html.escape(el["source"])}</code></pre></div>'
            )

    html_doc = (
        "<!doctype html>\n"
        f'<html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
        "<style>"
        f":root{{--bg:{bg};--card:{card};--fg:{fg};--muted:{muted};--border:{border};--accent:{accent};}}"
        "body{margin:0;padding:24px;background:var(--bg);color:var(--fg);font-family:system-ui,-apple-system,sans-serif;line-height:1.6;}"
        ".md-card{max-width:780px;margin:0 auto;}"
        ".math-block,.mermaid-card,.code-card{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:12px 14px;margin:14px 0;}"
        ".math-block{border-left:3px solid var(--accent);}"
        ".badge{display:inline-block;font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin-bottom:6px;}"
        ".math-inline{font-family:ui-monospace,monospace;background:var(--card);padding:1px 5px;border-radius:4px;border:1px solid var(--border);}"
        "pre{margin:0;overflow-x:auto;font-family:ui-monospace,monospace;font-size:13px;}"
        "</style></head><body>"
        f'<article class="md-card">{"".join(parts)}</article></body></html>'
    )
    return {
        "valid": parsed["valid"],
        "issue_count": len(parsed["issues"]),
        "theme": theme,
        "html": html_doc,
    }


def _extract_outline(args: dict[str, Any]) -> dict[str, Any]:
    raw = args.get("markdown")
    parsed = _parse_document(raw)
    words = len(re.findall(r"\S+", raw))
    return {
        "headings": parsed["headings"],
        "word_count": words,
        "reading_time_min": max(1, math.ceil(words / 220)) if words else 0,
        "counts": {
            "headings": len(parsed["headings"]),
            "code_blocks": len(parsed["code_blocks"]),
            "mermaid_blocks": len(parsed["mermaid_blocks"]),
            "display_math": len(parsed["display_math"]),
            "inline_math": len(parsed["inline_math"]),
        },
    }


_HANDLERS = {
    "inspect_markdown": _inspect_markdown,
    "render_preview_html": _render_preview_html,
    "extract_outline": _extract_outline,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        return {"ok": True, "result": handler(arguments)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Markdown Math & Diagram Preview UI MCP plugin")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    res = handle_tool(ns.tool, parsed_args)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
