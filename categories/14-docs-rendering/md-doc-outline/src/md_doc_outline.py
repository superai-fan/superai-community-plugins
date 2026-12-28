"""Markdown-to-outline, print-ready HTML, and slide-deck outline converter.

Pure-Python 3.12 stdlib implementation for the SuperAI community plugin ecosystem.
"""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-md-doc-outline"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_outline",
        "description": "Parse Markdown headings into a nested outline tree, anchor-linked TOC, and reading metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string", "description": "Source Markdown text."},
                "max_depth": {"type": "integer", "minimum": 1, "maximum": 6, "default": 4},
                "include_toc_md": {"type": "boolean", "default": True},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "render_print_html",
        "description": "Render Markdown to a 100% self-contained print-ready HTML document with inline CSS and TOC.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string", "description": "Source Markdown text."},
                "title": {"type": "string", "description": "Optional document title."},
                "include_toc": {"type": "boolean", "default": True},
                "page_size": {"type": "string", "enum": ["A4", "Letter"], "default": "A4"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "split_slide_outline",
        "description": "Split Markdown by heading level into a PPT slide-deck outline in JSON and Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string", "description": "Source Markdown text."},
                "split_level": {"type": "integer", "minimum": 1, "maximum": 4, "default": 2},
                "max_bullets_per_slide": {"type": "integer", "minimum": 1, "maximum": 12, "default": 6},
            },
            "required": ["markdown"],
        },
    },
]

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE_RE = re.compile(r"^(`{3,}|~{3,})(.*)$")
_LIST_RE = re.compile(r"^(\s*)([-*+]|\d+\.)\s+(.+)$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-+:?\s*\|)+\s*:?-+:?\s*\|?\s*$")
_SAFE_URL_RE = re.compile(r"^(?:https?://|mailto:|#)", re.IGNORECASE)


def _slugify(text: str, seen: dict[str, int]) -> str:
    cleaned = re.sub(r"[`*_~]", "", text).strip().lower()
    cleaned = re.sub(r"[^\w\u4e00-\u9fff\s-]", "", cleaned)
    base = re.sub(r"[\s_]+", "-", cleaned).strip("-") or "section"
    count = seen.get(base, 0)
    seen[base] = count + 1
    return base if count == 0 else f"{base}-{count}"


def _extract_headings(markdown: str, max_depth: int = 6) -> list[dict[str, Any]]:
    headings: list[dict[str, Any]] = []
    seen_slugs: dict[str, int] = {}
    in_fence = False
    fence_char = ""
    for line_no, line in enumerate(markdown.splitlines(), start=1):
        fence_m = _FENCE_RE.match(line.strip())
        if fence_m:
            marker = fence_m.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
            elif marker[0] == fence_char:
                in_fence = False
            continue
        if in_fence:
            continue
        m = _HEADING_RE.match(line)
        if not m:
            continue
        level = len(m.group(1))
        if level > max_depth:
            continue
        title = m.group(2).strip()
        headings.append(
            {
                "level": level,
                "title": title,
                "anchor": _slugify(title, seen_slugs),
                "line": line_no,
            }
        )
    return headings


def _build_tree(headings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    roots: list[dict[str, Any]] = []
    stack: list[dict[str, Any]] = []
    for h in headings:
        node = {
            "level": h["level"],
            "title": h["title"],
            "anchor": h["anchor"],
            "line": h["line"],
            "children": [],
        }
        while stack and stack[-1]["level"] >= node["level"]:
            stack.pop()
        if stack:
            stack[-1]["children"].append(node)
        else:
            roots.append(node)
        stack.append(node)
    return roots


def _count_words(text: str) -> int:
    cjk_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    latin_words = len(re.findall(r"[A-Za-z0-9]+(?:['-][A-Za-z0-9]+)*", text))
    return cjk_chars + latin_words


def _format_inline(text: str) -> str:
    escaped = html.escape(text, quote=True)
    # Restore safe markdown links only (http/https/mailto/#)
    def _link_repl(match: re.Match[str]) -> str:
        label, url = match.group(1), html.unescape(match.group(2)).strip()
        if _SAFE_URL_RE.match(url):
            return f'<a href="{html.escape(url, quote=True)}">{label}</a>'
        return label

    escaped = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", _link_repl, escaped)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", escaped)
    return escaped


def _render_markdown_body(markdown: str) -> tuple[str, list[dict[str, Any]]]:
    lines = markdown.splitlines()
    out: list[str] = []
    headings: list[dict[str, Any]] = []
    seen_slugs: dict[str, int] = {}
    i = 0
    in_code = False
    code_lang = ""
    code_lines: list[str] = []

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        fence_m = _FENCE_RE.match(stripped)
        if fence_m:
            if not in_code:
                in_code = True
                code_lang = html.escape(fence_m.group(2).strip())
                code_lines = []
            else:
                lang_attr = f' class="language-{code_lang}"' if code_lang else ""
                out.append(f"<pre><code{lang_attr}>{html.escape(chr(10).join(code_lines))}</code></pre>")
                in_code = False
            i += 1
            continue
        if in_code:
            code_lines.append(line)
            i += 1
            continue
        if not stripped:
            i += 1
            continue
        h_m = _HEADING_RE.match(line)
        if h_m:
            lvl = len(h_m.group(1))
            title = h_m.group(2).strip()
            anchor = _slugify(title, seen_slugs)
            headings.append({"level": lvl, "title": title, "anchor": anchor, "line": i + 1})
            out.append(f'<h{lvl} id="{anchor}">{_format_inline(title)}</h{lvl}>')
            i += 1
            continue
        if stripped.startswith(">"):
            quote_lines: list[str] = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append(f"<blockquote><p>{_format_inline(' '.join(quote_lines))}</p></blockquote>")
            continue
        if "|" in line and i + 1 < len(lines) and _TABLE_SEP_RE.match(lines[i + 1]):
            headers = [c.strip() for c in line.strip().strip("|").split("|")]
            i += 2
            rows: list[list[str]] = []
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            thead = "".join(f"<th>{_format_inline(h)}</th>" for h in headers)
            tbody = "".join(
                "<tr>" + "".join(f"<td>{_format_inline(cell)}</td>" for cell in row) + "</tr>"
                for row in rows
            )
            out.append(f"<table><thead><tr>{thead}</tr></thead><tbody>{tbody}</tbody></table>")
            continue
        list_m = _LIST_RE.match(line)
        if list_m:
            tag = "ol" if list_m.group(2).endswith(".") else "ul"
            items: list[str] = []
            while i < len(lines):
                lm = _LIST_RE.match(lines[i])
                if not lm:
                    break
                items.append(f"<li>{_format_inline(lm.group(3))}</li>")
                i += 1
            out.append(f"<{tag}>{''.join(items)}</{tag}>")
            continue
        para_lines = [stripped]
        i += 1
        while i < len(lines) and lines[i].strip():
            nxt = lines[i]
            if _FENCE_RE.match(nxt.strip()) or _HEADING_RE.match(nxt) or _LIST_RE.match(nxt):
                break
            if nxt.strip().startswith(">"):
                break
            para_lines.append(nxt.strip())
            i += 1
        out.append(f"<p>{_format_inline(' '.join(para_lines))}</p>")

    if in_code and code_lines:
        out.append(f"<pre><code>{html.escape(chr(10).join(code_lines))}</code></pre>")
    return "\n".join(out), headings


def _build_outline(args: dict[str, Any]) -> dict[str, Any]:
    markdown = args.get("markdown")
    if not isinstance(markdown, str):
        raise ValueError("'markdown' must be a string")
    max_depth = int(args.get("max_depth", 4))
    if not (1 <= max_depth <= 6):
        raise ValueError("'max_depth' must be between 1 and 6")
    include_toc_md = bool(args.get("include_toc_md", True))

    headings = _extract_headings(markdown, max_depth=max_depth)
    tree = _build_tree(headings)
    min_level = min((h["level"] for h in headings), default=1)
    toc_lines = [
        f"{'  ' * (h['level'] - min_level)}- [{h['title']}](#{h['anchor']})"
        for h in headings
    ]
    word_count = _count_words(markdown)
    result: dict[str, Any] = {
        "heading_count": len(headings),
        "word_count": word_count,
        "estimated_reading_minutes": max(1, math.ceil(word_count / 240)) if word_count else 0,
        "headings": headings,
        "tree": tree,
    }
    if include_toc_md:
        result["toc_markdown"] = "\n".join(toc_lines)
    return result


def _render_print_html(args: dict[str, Any]) -> dict[str, Any]:
    markdown = args.get("markdown")
    if not isinstance(markdown, str):
        raise ValueError("'markdown' must be a string")
    include_toc = bool(args.get("include_toc", True))
    page_size = str(args.get("page_size", "A4"))
    if page_size not in {"A4", "Letter"}:
        raise ValueError("'page_size' must be 'A4' or 'Letter'")

    body_html, headings = _render_markdown_body(markdown)
    title = str(args.get("title") or (headings[0]["title"] if headings else "Document")).strip()
    toc_html = ""
    if include_toc and headings:
        items = "".join(
            f'<li class="toc-lvl-{h["level"]}"><a href="#{h["anchor"]}">{html.escape(h["title"])}</a></li>'
            for h in headings
        )
        toc_html = f'<nav class="toc"><h2>Table of Contents</h2><ul>{items}</ul></nav>'

    css = (
        f"@page {{ size: {page_size}; margin: 18mm; }}\n"
        "body { font-family: system-ui, -apple-system, 'Segoe UI', 'PingFang SC', sans-serif; "
        "line-height: 1.65; color: #1f2937; max-width: 820px; margin: 0 auto; padding: 24px; }\n"
        "h1, h2, h3 { color: #111827; border-bottom: 1px solid #e5e7eb; padding-bottom: 4px; }\n"
        "pre { background: #f3f4f6; padding: 12px; border-radius: 6px; overflow-x: auto; }\n"
        "code { background: #f3f4f6; padding: 1px 4px; border-radius: 4px; font-size: 0.92em; }\n"
        "blockquote { border-left: 4px solid #3b82f6; margin: 12px 0; padding: 6px 14px; color: #374151; }\n"
        "table { border-collapse: collapse; width: 100%; margin: 12px 0; }\n"
        "th, td { border: 1px solid #d1d5db; padding: 8px 10px; text-align: left; }\n"
        "th { background: #f9fafb; }\n"
        ".toc { background: #f8fafc; border: 1px solid #e2e8f0; padding: 12px 16px; border-radius: 6px; margin-bottom: 20px; }\n"
        ".toc ul { list-style: none; padding-left: 0; margin: 0; }\n"
        ".toc-lvl-2 { padding-left: 14px; } .toc-lvl-3 { padding-left: 28px; }\n"
        "@media print { body { max-width: none; padding: 0; } .toc { break-inside: avoid; } pre, table { break-inside: avoid; } }"
    )
    html_doc = (
        "<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"utf-8\">\n"
        f"<title>{html.escape(title)}</title>\n<style>\n{css}\n</style>\n</head>\n<body>\n"
        f"{toc_html}\n<main>\n{body_html}\n</main>\n</body>\n</html>\n"
    )
    return {
        "title": title,
        "page_size": page_size,
        "heading_count": len(headings),
        "self_contained": True,
        "html": html_doc,
    }


def _split_slide_outline(args: dict[str, Any]) -> dict[str, Any]:
    markdown = args.get("markdown")
    if not isinstance(markdown, str):
        raise ValueError("'markdown' must be a string")
    split_level = int(args.get("split_level", 2))
    if not (1 <= split_level <= 4):
        raise ValueError("'split_level' must be between 1 and 4")
    max_bullets = int(args.get("max_bullets_per_slide", 6))
    if not (1 <= max_bullets <= 12):
        raise ValueError("'max_bullets_per_slide' must be between 1 and 12")

    slides: list[dict[str, Any]] = []
    cur_title = "Overview"
    cur_lines: list[str] = []
    in_fence = False

    def _flush() -> None:
        if not cur_lines and not slides:
            return
        bullets: list[str] = []
        notes: list[str] = []
        code_blocks = 0
        fenced = False
        for raw in cur_lines:
            s = raw.strip()
            if _FENCE_RE.match(s):
                if not fenced:
                    code_blocks += 1
                fenced = not fenced
                continue
            if fenced or not s:
                continue
            if s.startswith(">"):
                notes.append(s.lstrip(">").strip())
                continue
            lm = _LIST_RE.match(raw)
            if lm:
                bullets.append(lm.group(3).strip())
            elif not _HEADING_RE.match(raw):
                bullets.append(s)
        slides.append(
            {
                "index": len(slides) + 1,
                "title": cur_title,
                "bullets": bullets[:max_bullets],
                "speaker_notes": " ".join(notes),
                "code_block_count": code_blocks,
                "truncated_bullets": max(0, len(bullets) - max_bullets),
            }
        )

    for line in markdown.splitlines():
        if _FENCE_RE.match(line.strip()):
            in_fence = not in_fence
            cur_lines.append(line)
            continue
        hm = None if in_fence else _HEADING_RE.match(line)
        if hm and len(hm.group(1)) <= split_level:
            _flush()
            cur_title = hm.group(2).strip()
            cur_lines = []
        else:
            cur_lines.append(line)
    _flush()

    slide_md_parts = []
    for slide in slides:
        part = [f"## Slide {slide['index']}: {slide['title']}"]
        for b in slide["bullets"]:
            part.append(f"- {b}")
        if slide["speaker_notes"]:
            part.append(f"> Note: {slide['speaker_notes']}")
        slide_md_parts.append("\n".join(part))

    return {
        "slide_count": len(slides),
        "split_level": split_level,
        "slides": slides,
        "slides_markdown": "\n\n---\n\n".join(slide_md_parts),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a structured ok/result or ok/error envelope."""
    args = arguments if isinstance(arguments, dict) else {}
    dispatch = {
        "build_outline": _build_outline,
        "render_print_html": _render_print_html,
        "split_slide_outline": _split_slide_outline,
    }
    handler = dispatch.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        return {"ok": True, "result": handler(args)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="SuperAI md-doc-outline plugin CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, args_obj)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
