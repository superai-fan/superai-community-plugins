"""Article HTML to Clean Print-Reader View (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import sys
from html.parser import HTMLParser
from typing import Any

PLUGIN_ID = "superai-html-clean-print"

DROP_SUBTREE_TAGS = {"script", "style", "noscript", "nav", "aside", "footer", "form", "iframe", "object", "embed", "svg"}
ALLOWED_TAGS = {
    "article", "section", "main", "h1", "h2", "h3", "h4", "h5", "h6",
    "p", "br", "hr", "ul", "ol", "li", "dl", "dt", "dd",
    "blockquote", "pre", "code", "em", "strong", "b", "i", "small", "mark",
    "a", "figure", "figcaption", "img",
    "table", "caption", "thead", "tbody", "tfoot", "tr", "th", "td",
}
VOID_TAGS = {"br", "hr", "img"}
ALLOWED_ATTRS = {
    "a": {"href", "title"},
    "img": {"src", "alt", "width", "height"},
    "th": {"scope", "colspan", "rowspan"},
    "td": {"colspan", "rowspan"},
}
BOILERPLATE_HINTS = ("cookie-banner", "newsletter", "sidebar", "promo-box", "ad-slot", "share-bar")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "sanitize_article_html",
        "description": (
            "Strip scripts, styles, navs, asides, ads, inline styles, and unsafe links "
            "from article HTML while preserving clean semantic structure."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "Raw article HTML markup."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "extract_article_stats",
        "description": (
            "Compute word count, reading time estimate, heading count, code-block count, "
            "and link count from HTML article markup."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML article markup."},
                "wpm": {"type": "integer", "description": "Reading speed words per minute (default 220)."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "render_reader_print_html",
        "description": (
            "Compile raw article HTML into a clean zero-CDN standalone reader and "
            "print-ready HTML document with @media print typography and pagination rules."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "Raw article HTML markup."},
                "title": {"type": "string", "description": "Article document title."},
                "byline": {"type": "string", "description": "Optional author or date line."},
                "show_url_on_print": {"type": "boolean", "description": "Append link URLs in print CSS."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "extract_plain_text",
        "description": (
            "Convert raw article HTML into clean plain text paragraphs with boilerplate stripped."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "Raw article HTML markup."},
            },
            "required": ["html"],
        },
    },
]


def _is_safe_url(url: str) -> bool:
    low = url.strip().lower().replace(" ", "")
    if not low:
        return False
    if low.startswith(("http://", "https://", "/", "#")):
        return True
    if ":" not in low.split("/", 1)[0]:
        return True
    return False


def _is_boilerplate_container(tag: str, attrs: dict[str, str]) -> bool:
    if tag in DROP_SUBTREE_TAGS:
        return True
    blob = f"{attrs.get('id', '')} {attrs.get('class', '')}".lower()
    return any(tok in blob for tok in BOILERPLATE_HINTS)


class _ArticleSanitizer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.drop_stack: list[str] = []
        self.open_allowed: list[str] = []
        self.dropped_tags = 0
        self.stripped_attrs = 0
        self.headings = 0
        self.code_blocks = 0
        self.links = 0

    def _clean_attrs(self, tag: str, attrs: list[tuple[str, str | None]]) -> str:
        allowed = ALLOWED_ATTRS.get(tag, set())
        parts: list[str] = []
        for k, v in attrs:
            key = k.lower()
            val = "" if v is None else str(v).strip()
            if key not in allowed:
                self.stripped_attrs += 1
                continue
            if key in {"href", "src"} and not _is_safe_url(val):
                self.stripped_attrs += 1
                continue
            parts.append(f' {key}="{html.escape(val, quote=True)}"')
        return "".join(parts)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        amap = {k.lower(): ("" if v is None else str(v)) for k, v in attrs}
        if self.drop_stack:
            if t not in VOID_TAGS:
                self.drop_stack.append(t)
            return
        if _is_boilerplate_container(t, amap):
            self.dropped_tags += 1
            if t not in VOID_TAGS:
                self.drop_stack.append(t)
            return
        if t not in ALLOWED_TAGS:
            self.stripped_attrs += len(attrs)
            return
        if t in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self.headings += 1
        elif t == "pre":
            self.code_blocks += 1
        elif t == "a":
            self.links += 1
        attr_str = self._clean_attrs(t, attrs)
        self.out.append(f"<{t}{attr_str}>")
        if t not in VOID_TAGS:
            self.open_allowed.append(t)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if self.drop_stack or t not in ALLOWED_TAGS:
            return
        attr_str = self._clean_attrs(t, attrs)
        self.out.append(f"<{t}{attr_str}>")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if self.drop_stack:
            if t in self.drop_stack:
                while self.drop_stack:
                    popped = self.drop_stack.pop()
                    if popped == t:
                        break
            return
        if t in self.open_allowed:
            while self.open_allowed:
                popped = self.open_allowed.pop()
                self.out.append(f"</{popped}>")
                if popped == t:
                    break

    def handle_data(self, data: str) -> None:
        if self.drop_stack:
            return
        if data:
            self.out.append(html.escape(data, quote=False))

    def finish(self) -> str:
        while self.open_allowed:
            self.out.append(f"</{self.open_allowed.pop()}>")
        return "".join(self.out).strip()


def sanitize_article_html(html_markup: str) -> dict[str, Any]:
    """Sanitize raw article HTML keeping only clean semantic content."""
    if not isinstance(html_markup, str):
        raise ValueError("html must be a string.")
    san = _ArticleSanitizer()
    san.feed(html_markup)
    san.close()
    cleaned = san.finish()
    return {
        "plugin_id": PLUGIN_ID,
        "dropped_blocks": san.dropped_tags,
        "stripped_attrs": san.stripped_attrs,
        "heading_count": san.headings,
        "code_block_count": san.code_blocks,
        "link_count": san.links,
        "html": cleaned,
    }


class _PlainTextExtractor(HTMLParser):
    BLOCK_TAGS = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "pre", "tr", "br"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in self.BLOCK_TAGS:
            self.chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in self.BLOCK_TAGS:
            self.chunks.append("\n")

    def handle_data(self, data: str) -> None:
        self.chunks.append(data)

    def text(self) -> str:
        raw = "".join(self.chunks)
        lines = [" ".join(ln.split()) for ln in raw.splitlines()]
        return "\n\n".join(ln for ln in lines if ln)


def extract_plain_text(html_markup: str) -> dict[str, Any]:
    """Sanitize HTML and extract clean plain-text paragraphs."""
    san = sanitize_article_html(html_markup)
    ext = _PlainTextExtractor()
    ext.feed(san["html"])
    ext.close()
    plain = ext.text()
    return {
        "plugin_id": PLUGIN_ID,
        "char_count": len(plain),
        "text": plain,
    }


def extract_article_stats(html_markup: str, wpm: int = 220) -> dict[str, Any]:
    """Compute reading time and structural statistics for article HTML."""
    if wpm <= 0:
        raise ValueError("wpm must be positive.")
    san = sanitize_article_html(html_markup)
    plain = extract_plain_text(html_markup)["text"]
    latin_words = len([w for w in plain.split() if any(ord(c) < 128 and c.isalnum() for c in w)])
    cjk_chars = sum(1 for c in plain if "\u4e00" <= c <= "\u9fff")
    total_units = latin_words + max(0, (cjk_chars + 1) // 2)
    reading_min = max(1, int(round(total_units / float(wpm)))) if total_units > 0 else 0
    return {
        "plugin_id": PLUGIN_ID,
        "word_units": total_units,
        "reading_minutes": reading_min,
        "heading_count": san["heading_count"],
        "code_block_count": san["code_block_count"],
        "link_count": san["link_count"],
        "dropped_blocks": san["dropped_blocks"],
    }


def render_reader_print_html(
    html_markup: str,
    title: str = "Article",
    byline: str = "",
    show_url_on_print: bool = True,
) -> dict[str, Any]:
    """Compile raw HTML into a clean zero-CDN print-ready reader document."""
    san = sanitize_article_html(html_markup)
    stats = extract_article_stats(html_markup)
    print_link_rule = 'a[href^="http"]::after{content:" (" attr(href) ")";font-size:0.85em;color:#475569;}' if show_url_on_print else ""
    css = (
        "body{margin:0;padding:24px;background:#ffffff;color:#111827;font-family:Georgia,'Times New Roman',serif;line-height:1.68;font-size:17px;}"
        ".reader{max-width:68ch;margin:0 auto;}"
        ".reader-meta{font-family:system-ui,sans-serif;font-size:13px;color:#4b5563;margin:0 0 20px;padding-bottom:12px;border-bottom:1px solid #e5e7eb;}"
        "h1,h2,h3{font-family:system-ui,sans-serif;line-height:1.25;break-after:avoid;}"
        "pre,blockquote,table,figure{break-inside:avoid;}"
        "pre{background:#f3f4f6;padding:12px;border-radius:6px;overflow-x:auto;font-size:14px;}"
        "blockquote{border-left:3px solid #9ca3af;margin:16px 0;padding:4px 16px;color:#374151;}"
        "table{width:100%;border-collapse:collapse;font-size:14px;}"
        "th,td{border:1px solid #d1d5db;padding:6px 8px;text-align:left;}"
        "img{max-width:100%;height:auto;}"
        f"@media print{{body{{padding:0;font-size:11pt;}}.reader{{max-width:none;}}{print_link_rule}}}"
    )
    meta_bits = []
    if byline.strip():
        meta_bits.append(html.escape(byline.strip()))
    if stats["reading_minutes"] > 0:
        meta_bits.append(f'{stats["reading_minutes"]} min read')
    meta_html = f'<p class="reader-meta">{" &middot; ".join(meta_bits)}</p>' if meta_bits else ""
    doc = (
        f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{html.escape(str(title))}</title>'
        f'<style>{css}</style></head>'
        f'<body><div class="reader">{meta_html}{san["html"]}</div></body></html>'
    )
    return {
        "plugin_id": PLUGIN_ID,
        "dropped_blocks": san["dropped_blocks"],
        "stats": stats,
        "html": doc,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "sanitize_article_html":
        return sanitize_article_html(args.get("html", ""))
    if name == "extract_article_stats":
        return extract_article_stats(args.get("html", ""), wpm=int(args.get("wpm", 220)))
    if name == "render_reader_print_html":
        return render_reader_print_html(
            html_markup=args.get("html", ""),
            title=str(args.get("title", "Article")),
            byline=str(args.get("byline", "")),
            show_url_on_print=bool(args.get("show_url_on_print", True)),
        )
    if name == "extract_plain_text":
        return extract_plain_text(args.get("html", ""))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="Article HTML to Clean Print-Reader View CLI")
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
