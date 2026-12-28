"""HTML Heading Tree & Skip-Link Injector (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from html.parser import HTMLParser
from typing import Any

PLUGIN_ID = "superai-html-outline-toc"

HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_heading_outline",
        "description": (
            "Extract HTML h1..h6 headings into both a flat sequence and a nested outline "
            "tree with deterministic unique slug IDs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML document or fragment."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_heading_hierarchy",
        "description": (
            "Audit HTML headings for missing/multiple H1 elements, skipped levels "
            "(e.g. h2 to h4), empty headings, and duplicate IDs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML document or fragment."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "generate_toc_nav_html",
        "description": (
            "Generate clean zero-CDN accessible <nav aria-label='Table of contents'> "
            "nested ordered-list markup from HTML headings."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML document or fragment."},
                "nav_label": {"type": "string", "description": "ARIA label for nav (default 'Table of contents')."},
                "min_level": {"type": "integer", "description": "Minimum heading level to include (default 2)."},
                "max_level": {"type": "integer", "description": "Maximum heading level to include (default 4)."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "inject_skip_link",
        "description": (
            "Inject a keyboard-accessible skip-to-main anchor link into HTML markup "
            "and wire it to the document main landmark id."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML document or fragment."},
                "target_id": {"type": "string", "description": "Anchor target id (default 'main-content')."},
                "label": {"type": "string", "description": "Link label (default 'Skip to main content')."},
            },
            "required": ["html"],
        },
    },
]


def _slugify(text: str, used: dict[str, int], fallback: str) -> str:
    base = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "-", text.lower()).strip("-") or fallback
    count = used.get(base, 0) + 1
    used[base] = count
    return base if count == 1 else f"{base}-{count}"


class _HeadingParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.headings: list[dict[str, Any]] = []
        self._cur_tag: str | None = None
        self._cur_id = ""
        self._cur_line = 1
        self._cur_parts: list[str] = []
        self.all_ids: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        amap = {k.lower(): ("" if v is None else str(v).strip()) for k, v in attrs}
        if amap.get("id"):
            self.all_ids.append(amap["id"])
        if t in HEADING_TAGS and self._cur_tag is None:
            self._cur_tag = t
            self._cur_id = amap.get("id", "")
            self._cur_line, _ = self.getpos()
            self._cur_parts = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if self._cur_tag == t:
            txt = " ".join("".join(self._cur_parts).split())
            self.headings.append({
                "level": int(t[1]),
                "tag": t,
                "explicit_id": self._cur_id,
                "text": txt,
                "line": self._cur_line,
            })
            self._cur_tag = None

    def handle_data(self, data: str) -> None:
        if self._cur_tag is not None:
            self._cur_parts.append(data)


def _build_tree(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    root: dict[str, Any] = {"level": 0, "children": []}
    stack = [root]
    for item in items:
        node = {
            "level": item["level"],
            "id": item["id"],
            "text": item["text"],
            "line": item["line"],
            "children": [],
        }
        while len(stack) > 1 and stack[-1]["level"] >= node["level"]:
            stack.pop()
        stack[-1]["children"].append(node)
        stack.append(node)
    return root["children"]


def extract_heading_outline(html_markup: str) -> dict[str, Any]:
    """Extract flat headings and nested outline tree from HTML."""
    if not isinstance(html_markup, str):
        raise ValueError("html must be a string.")
    parser = _HeadingParser()
    parser.feed(html_markup)
    parser.close()

    used: dict[str, int] = {}
    flat: list[dict[str, Any]] = []
    for idx, h in enumerate(parser.headings):
        hid = h["explicit_id"] if h["explicit_id"] else _slugify(h["text"], used, f"section-{idx + 1}")
        if h["explicit_id"]:
            used[h["explicit_id"]] = used.get(h["explicit_id"], 0) + 1
        flat.append({
            "level": h["level"],
            "tag": h["tag"],
            "id": hid,
            "explicit_id": h["explicit_id"],
            "text": h["text"],
            "line": h["line"],
        })
    return {
        "plugin_id": PLUGIN_ID,
        "count": len(flat),
        "headings": flat,
        "tree": _build_tree(flat),
    }


def _issue(rule: str, severity: str, line: int, tag: str, message: str, fix: str) -> dict[str, Any]:
    return {"rule": rule, "severity": severity, "line": line, "tag": tag, "message": message, "fix": fix}


def audit_heading_hierarchy(html_markup: str) -> dict[str, Any]:
    """Audit heading hierarchy for H1 discipline, skipped levels, and empty headings."""
    outline = extract_heading_outline(html_markup)
    headings = outline["headings"]
    issues: list[dict[str, Any]] = []

    h1s = [h for h in headings if h["level"] == 1]
    if len(h1s) == 0:
        issues.append(_issue("missing-h1", "error", 1, "document", "Document has no <h1> heading.", "Add one concise <h1> identifying the page topic."))
    elif len(h1s) > 1:
        issues.append(_issue("multiple-h1", "warning", h1s[1]["line"], "h1", f"Found {len(h1s)} <h1> elements.", "Keep one primary <h1> per document and use <h2> for major sections."))

    prev_level: int | None = None
    seen_ids: dict[str, int] = {}
    for h in headings:
        if not h["text"]:
            issues.append(_issue("empty-heading", "error", h["line"], h["tag"], f"Empty <{h['tag']}> element found.", "Add descriptive text or remove the empty heading."))
        if prev_level is not None and h["level"] > prev_level + 1:
            issues.append(_issue(
                "skipped-heading-level", "warning", h["line"], h["tag"],
                f"Heading jumps from <h{prev_level}> to <h{h['level']}>.",
                f"Use <h{prev_level + 1}> to preserve a logical outline.",
            ))
        if h["explicit_id"]:
            seen_ids[h["explicit_id"]] = seen_ids.get(h["explicit_id"], 0) + 1
            if seen_ids[h["explicit_id"]] > 1:
                issues.append(_issue(
                    "duplicate-heading-id", "error", h["line"], h["tag"],
                    f"Duplicate heading id='{h['explicit_id']}'.",
                    "Make every heading anchor id unique.",
                ))
        prev_level = h["level"]

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    score = round(max(0.0, 100.0 - errors * 18 - warnings * 6), 1)
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "heading_count": len(headings),
            "h1_count": len(h1s),
            "errors": errors,
            "warnings": warnings,
            "score": score,
            "passed": errors == 0,
        },
        "issues": issues,
    }


def _render_list(nodes: list[dict[str, Any]]) -> str:
    if not nodes:
        return ""
    items: list[str] = []
    for n in nodes:
        link = f'<a href="#{html.escape(n["id"], quote=True)}">{html.escape(n["text"])}</a>'
        sub = _render_list(n["children"])
        items.append(f"<li>{link}{sub}</li>")
    return "<ol>" + "".join(items) + "</ol>"


def generate_toc_nav_html(
    html_markup: str,
    nav_label: str = "Table of contents",
    min_level: int = 2,
    max_level: int = 4,
) -> dict[str, Any]:
    """Generate clean zero-CDN accessible <nav> TOC markup."""
    if min_level < 1 or max_level > 6 or min_level > max_level:
        raise ValueError("min_level/max_level must satisfy 1 <= min_level <= max_level <= 6.")
    outline = extract_heading_outline(html_markup)
    filtered = [h for h in outline["headings"] if min_level <= h["level"] <= max_level and h["text"]]
    tree = _build_tree(filtered)
    ol_html = _render_list(tree)
    nav_html = (
        f'<nav class="toc-nav" aria-label="{html.escape(nav_label)}">'
        f'{ol_html}</nav>'
    )
    return {
        "plugin_id": PLUGIN_ID,
        "entry_count": len(filtered),
        "html": nav_html,
    }


def inject_skip_link(
    html_markup: str,
    target_id: str = "main-content",
    label: str = "Skip to main content",
) -> dict[str, Any]:
    """Inject a skip-to-main anchor and ensure the target id exists on <main>."""
    if not isinstance(html_markup, str):
        raise ValueError("html must be a string.")
    safe_id = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in str(target_id).strip()) or "main-content"
    skip_css = (
        '<style>.skip-link{position:absolute;left:-9999px;top:0;z-index:999;'
        'padding:8px 14px;background:#0f172a;color:#ffffff;text-decoration:none;}'
        '.skip-link:focus{left:8px;top:8px;}</style>'
    )
    anchor = f'<a class="skip-link" href="#{safe_id}">{html.escape(str(label))}</a>'

    updated = html_markup
    already_present = f'href="#{safe_id}"' in updated and "skip-link" in updated
    target_updated = False

    if f'id="{safe_id}"' not in updated and f"id='{safe_id}'" not in updated:
        main_match = re.search(r"<main(\b[^>]*)>", updated, re.IGNORECASE)
        if main_match:
            existing_attrs = main_match.group(1)
            replacement = f'<main{existing_attrs} id="{safe_id}" tabindex="-1">'
            updated = updated[: main_match.start()] + replacement + updated[main_match.end() :]
            target_updated = True

    if not already_present:
        body_match = re.search(r"<body\b[^>]*>", updated, re.IGNORECASE)
        if body_match:
            pos = body_match.end()
            updated = updated[:pos] + "\n" + skip_css + anchor + updated[pos:]
        else:
            updated = skip_css + anchor + "\n" + updated

    return {
        "plugin_id": PLUGIN_ID,
        "target_id": safe_id,
        "skip_link_injected": not already_present,
        "main_id_added": target_updated,
        "html": updated,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "extract_heading_outline":
        return extract_heading_outline(args.get("html", ""))
    if name == "audit_heading_hierarchy":
        return audit_heading_hierarchy(args.get("html", ""))
    if name == "generate_toc_nav_html":
        return generate_toc_nav_html(
            html_markup=args.get("html", ""),
            nav_label=str(args.get("nav_label", "Table of contents")),
            min_level=int(args.get("min_level", 2)),
            max_level=int(args.get("max_level", 4)),
        )
    if name == "inject_skip_link":
        return inject_skip_link(
            html_markup=args.get("html", ""),
            target_id=str(args.get("target_id", "main-content")),
            label=str(args.get("label", "Skip to main content")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="HTML Heading Tree & Skip-Link Injector CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        print(json.dumps(handle_tool_call(parsed.tool, payload), ensure_ascii=False, indent=2))
        return 0

    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
