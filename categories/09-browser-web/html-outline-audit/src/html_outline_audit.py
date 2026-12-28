"""Pure-stdlib HTML5 document semantics, landmark, and heading-hierarchy auditor."""

from __future__ import annotations

import argparse
from collections import Counter
from html.parser import HTMLParser
import json
import sys
from typing import Any

PLUGIN_ID = "superai-html-outline-audit"

_HEADING_TAGS: frozenset[str] = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})
_LANDMARK_TAGS: frozenset[str] = frozenset({"main", "nav", "header", "footer", "aside", "article", "section"})
_REDUNDANT_ALT_PREFIXES: tuple[str, ...] = ("image of ", "picture of ", "photo of ", "graphic of ")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_outline",
        "description": "Extract headings (h1-h6), nested outline tree, landmarks, language, and title from HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_heading_hierarchy",
        "description": "Audit HTML heading hierarchy for missing/multiple h1, empty headings, and skipped levels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_html_semantics",
        "description": "Run full HTML5 semantics audit covering lang, title, landmarks, headings, image alts, and duplicate IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "audit_image_alts",
        "description": "Inspect all <img> elements for missing, decorative, overly long, or redundant alt attributes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "render_outline_markdown",
        "description": "Render an HTML document heading hierarchy as a nested Markdown outline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
            },
            "required": ["html"],
        },
    },
]


class _OutlineParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.html_lang: str | None = None
        self.title_parts: list[str] = []
        self.headings: list[dict[str, Any]] = []
        self.landmarks: Counter[str] = Counter()
        self.aria_landmarks: Counter[str] = Counter()
        self.images: list[dict[str, Any]] = []
        self.ids: list[str] = []
        self.tables_without_caption = 0
        self.has_viewport = False
        self._in_title = False
        self._active_heading: dict[str, Any] | None = None
        self._active_table = False
        self._table_has_caption = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lt = tag.lower()
        amap = {k.lower(): v for k, v in attrs if k}
        el_id = (amap.get("id") or "").strip()
        if el_id:
            self.ids.append(el_id)

        if lt == "html":
            self.html_lang = (amap.get("lang") or "").strip() or None
        elif lt == "title":
            self._in_title = True
        elif lt == "meta":
            if (amap.get("name") or "").strip().lower() == "viewport":
                self.has_viewport = True
        elif lt in _HEADING_TAGS:
            entry = {"level": int(lt[1]), "tag": lt, "id": el_id or None, "text_parts": []}
            self.headings.append(entry)
            self._active_heading = entry
        elif lt in _LANDMARK_TAGS:
            self.landmarks[lt] += 1
        elif lt == "img":
            self.images.append({
                "src": (amap.get("src") or "").strip(),
                "has_alt_attr": "alt" in amap,
                "alt": (amap.get("alt") or "").strip() if amap.get("alt") is not None else None,
                "role": (amap.get("role") or "").strip().lower(),
            })
        elif lt == "table":
            self._active_table = True
            self._table_has_caption = False
        elif lt == "caption" and self._active_table:
            self._table_has_caption = True

        role = (amap.get("role") or "").strip().lower()
        if role in ("main", "navigation", "banner", "contentinfo", "complementary"):
            self.aria_landmarks[role] += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        lt = tag.lower()
        if lt == "title":
            self._in_title = False
        elif lt in _HEADING_TAGS:
            self._active_heading = None
        elif lt == "table" and self._active_table:
            if not self._table_has_caption:
                self.tables_without_caption += 1
            self._active_table = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
        if self._active_heading is not None:
            self._active_heading["text_parts"].append(data)


def _build_heading_tree(headings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    root: list[dict[str, Any]] = []
    stack: list[dict[str, Any]] = []
    for h in headings:
        node = {"level": h["level"], "text": h["text"], "id": h["id"], "children": []}
        while stack and stack[-1]["level"] >= node["level"]:
            stack.pop()
        if stack:
            stack[-1]["children"].append(node)
        else:
            root.append(node)
        stack.append(node)
    return root


def _parse_doc(html: str) -> _OutlineParser:
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    parser = _OutlineParser()
    parser.feed(html)
    parser.close()
    return parser


def extract_outline(html: str) -> dict[str, Any]:
    """Extract document metadata, landmarks, and heading outline tree."""
    p = _parse_doc(html)
    headings = [
        {"level": h["level"], "tag": h["tag"], "id": h["id"], "text": " ".join(" ".join(h["text_parts"]).split())}
        for h in p.headings
    ]
    return {
        "lang": p.html_lang,
        "title": " ".join("".join(p.title_parts).split()),
        "has_viewport": p.has_viewport,
        "heading_count": len(headings),
        "headings": headings,
        "tree": _build_heading_tree(headings),
        "landmarks": dict(sorted(p.landmarks.items())),
        "aria_landmarks": dict(sorted(p.aria_landmarks.items())),
        "duplicate_ids": sorted(k for k, c in Counter(p.ids).items() if c > 1),
    }


def audit_heading_hierarchy(html: str) -> dict[str, Any]:
    """Audit heading structure for h1 uniqueness, empty headings, and skipped levels."""
    outline = extract_outline(html)
    headings = outline["headings"]
    issues: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    h1_count = sum(1 for h in headings if h["level"] == 1)

    if h1_count == 0:
        issues.append({"severity": "error", "code": "missing_h1", "message": "Document is missing a primary <h1> heading"})
    elif h1_count > 1:
        issues.append({"severity": "warning", "code": "multiple_h1", "message": f"Found {h1_count} <h1> headings; prefer a single primary <h1>"})

    prev_level: int | None = None
    for idx, h in enumerate(headings):
        if not h["text"]:
            issues.append({"severity": "error", "code": "empty_heading", "message": f"Empty <{h['tag']}> at index {idx}"})
        if prev_level is not None and h["level"] > prev_level + 1:
            skipped.append({"index": idx, "from_level": prev_level, "to_level": h["level"], "text": h["text"]})
            issues.append({
                "severity": "warning",
                "code": "skipped_heading_level",
                "message": f"Heading jumps from <h{prev_level}> to <h{h['level']}> ('{h['text'][:40]}')",
            })
        prev_level = h["level"]

    return {
        "heading_count": len(headings),
        "h1_count": h1_count,
        "skipped_levels": skipped,
        "issue_count": len(issues),
        "issues": issues,
    }


def audit_image_alts(html: str) -> dict[str, Any]:
    """Inspect all <img> elements for alt-text quality."""
    p = _parse_doc(html)
    issues: list[dict[str, str]] = []
    decorative_count = 0
    missing_count = 0

    for img in p.images:
        if not img["has_alt_attr"]:
            missing_count += 1
            issues.append({"severity": "error", "code": "missing_alt", "src": img["src"], "message": "Image is missing an alt attribute"})
        elif img["alt"] == "":
            decorative_count += 1
        else:
            alt = img["alt"] or ""
            low = alt.lower()
            if any(low.startswith(pref) for pref in _REDUNDANT_ALT_PREFIXES):
                issues.append({"severity": "info", "code": "redundant_alt_prefix", "src": img["src"], "message": f"Avoid redundant prefix in alt text: '{alt[:40]}'"})
            if len(alt) > 125:
                issues.append({"severity": "warning", "code": "long_alt_text", "src": img["src"], "message": f"Alt text is long ({len(alt)} chars; keep concise)"})

    return {
        "image_count": len(p.images),
        "missing_alt_count": missing_count,
        "decorative_count": decorative_count,
        "issue_count": len(issues),
        "issues": issues,
    }


def audit_html_semantics(html: str) -> dict[str, Any]:
    """Run comprehensive HTML5 semantics, landmark, heading, and image alt audit."""
    p = _parse_doc(html)
    outline = extract_outline(html)
    heading_audit = audit_heading_hierarchy(html)
    alt_audit = audit_image_alts(html)
    findings: list[dict[str, str]] = []

    if not outline["lang"]:
        findings.append({"severity": "error", "code": "missing_html_lang", "message": "Missing lang attribute on <html> element"})
    if not outline["title"]:
        findings.append({"severity": "error", "code": "missing_title", "message": "Missing <title> element"})
    if not outline["has_viewport"]:
        findings.append({"severity": "info", "code": "missing_viewport", "message": "Consider adding <meta name='viewport' ...>"})

    main_count = p.landmarks["main"] + p.aria_landmarks["main"]
    if main_count == 0:
        findings.append({"severity": "warning", "code": "missing_main_landmark", "message": "Document lacks a <main> landmark"})
    elif main_count > 1:
        findings.append({"severity": "error", "code": "multiple_main_landmarks", "message": f"Found {main_count} main landmarks; only one should exist"})
    if p.landmarks["nav"] == 0 and p.aria_landmarks["navigation"] == 0:
        findings.append({"severity": "info", "code": "missing_nav_landmark", "message": "Consider wrapping site navigation in <nav>"})
    if p.landmarks["header"] == 0 and p.aria_landmarks["banner"] == 0:
        findings.append({"severity": "info", "code": "missing_header_landmark", "message": "Consider using <header> for banner content"})
    if p.landmarks["footer"] == 0 and p.aria_landmarks["contentinfo"] == 0:
        findings.append({"severity": "info", "code": "missing_footer_landmark", "message": "Consider using <footer> for page footer"})

    for dup in outline["duplicate_ids"]:
        findings.append({"severity": "error", "code": "duplicate_id", "message": f"Duplicate element id '{dup}'"})
    if p.tables_without_caption > 0:
        findings.append({"severity": "info", "code": "table_missing_caption", "message": f"{p.tables_without_caption} table(s) lack a <caption>"})

    findings.extend(heading_audit["issues"])
    findings.extend(alt_audit["issues"])

    weights = {"error": 18, "warning": 8, "info": 2}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
        "outline": outline,
        "heading_audit": heading_audit,
        "image_audit": alt_audit,
    }


def render_outline_markdown(html: str) -> dict[str, Any]:
    """Render the extracted heading hierarchy as a nested Markdown list."""
    outline = extract_outline(html)
    lines: list[str] = []
    for h in outline["headings"]:
        indent = "  " * max(0, h["level"] - 1)
        label = h["text"] or "(empty heading)"
        suffix = f" (`#{h['id']}`)" if h["id"] else ""
        lines.append(f"{indent}- H{h['level']}: {label}{suffix}")
    return {
        "heading_count": outline["heading_count"],
        "markdown": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "extract_outline":
            res = extract_outline(args["html"])
        elif tool_name == "audit_heading_hierarchy":
            res = audit_heading_hierarchy(args["html"])
        elif tool_name == "audit_html_semantics":
            res = audit_html_semantics(args["html"])
        elif tool_name == "audit_image_alts":
            res = audit_image_alts(args["html"])
        elif tool_name == "render_outline_markdown":
            res = render_outline_markdown(args["html"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline HTML5 outline and semantics auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
