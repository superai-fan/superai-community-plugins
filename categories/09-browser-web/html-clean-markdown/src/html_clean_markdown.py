"""HTML-to-clean-Markdown converter using Python 3.12 stdlib html.parser."""

from __future__ import annotations

import argparse
import html
from html.parser import HTMLParser
import json
import re
import sys
from typing import Any
from urllib.parse import urljoin, urlparse

PLUGIN_ID = "superai-html-clean-markdown"

SKIP_TAGS = frozenset({
    "script", "style", "noscript", "svg", "iframe", "canvas",
    "nav", "footer", "aside", "form", "button", "select", "option",
    "template", "object", "embed",
})
VOID_TAGS = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
})
SAFE_HTML_TAGS = frozenset({
    "article", "main", "section", "div", "p", "br", "hr",
    "h1", "h2", "h3", "h4", "h5", "h6",
    "ul", "ol", "li", "blockquote", "pre", "code",
    "strong", "b", "em", "i", "del", "s", "a", "img",
    "table", "thead", "tbody", "tfoot", "tr", "th", "td", "caption",
})
SAFE_HTML_ATTRS = frozenset({"href", "src", "alt", "title", "colspan", "rowspan", "lang"})
NOISE_TOKEN_RE = re.compile(
    r"(?:^|[-_\s])(?:ad|ads|advert|advertisement|banner|cookie|cookies|"
    r"sidebar|breadcrumb|social-share|share-bar|popup|modal|newsletter|"
    r"sponsor|sponsored|promo|widget)(?:$|[-_\s])",
    re.IGNORECASE,
)
LANG_CLASS_RE = re.compile(r"\b(?:language|lang)-([a-zA-Z0-9_+-]+)\b")
SAFE_SCHEMES = frozenset({"http", "https", "mailto"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "html_to_markdown",
        "description": "Convert HTML into clean Markdown while stripping scripts, styles, nav, and ads.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "Raw HTML content to convert."},
                "base_url": {"type": "string", "description": "Optional base URL for resolving relative links/images."},
                "strip_header": {"type": "boolean", "description": "Also strip <header> elements.", "default": False},
                "include_images": {"type": "boolean", "description": "Include image markdown syntax.", "default": True},
                "include_metadata": {"type": "boolean", "description": "Include extracted page metadata.", "default": True},
            },
            "required": ["html"],
        },
    },
    {
        "name": "extract_metadata",
        "description": "Extract title, description, author, canonical URL, OpenGraph fields, and heading outline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "Raw HTML document."},
                "base_url": {"type": "string", "description": "Optional base URL for resolving canonical/og:image."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "strip_html_noise",
        "description": "Return sanitized semantic HTML with scripts, styles, navigation, and ad blocks removed.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "Raw HTML content."},
                "strip_header": {"type": "boolean", "description": "Also strip <header> elements.", "default": False},
            },
            "required": ["html"],
        },
    },
]


def _is_noise_attrs(attrs: dict[str, str]) -> bool:
    role = attrs.get("role", "").lower()
    if role in {"navigation", "banner", "contentinfo", "complementary", "dialog"}:
        return True
    if attrs.get("aria-hidden", "").lower() == "true":
        return True
    for key in ("id", "class"):
        val = attrs.get(key, "")
        if val and NOISE_TOKEN_RE.search(val):
            return True
    return False


def _sanitize_url(raw_url: str, base_url: str | None = None) -> str:
    url = raw_url.strip()
    if not url:
        return ""
    if url.startswith("#"):
        return url
    resolved = urljoin(base_url, url) if base_url else url
    parsed = urlparse(resolved)
    if parsed.scheme and parsed.scheme.lower() not in SAFE_SCHEMES:
        return ""
    return resolved


def _escape_md_cell(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip()).replace("|", "\\|")


class _MetadataParser(HTMLParser):
    def __init__(self, base_url: str | None = None) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.lang: str = ""
        self.title_parts: list[str] = []
        self._in_title = False
        self._skip_depth = 0
        self._heading_level: int | None = None
        self._heading_parts: list[str] = []
        self.headings: list[dict[str, Any]] = []
        self.description: str = ""
        self.author: str = ""
        self.keywords: list[str] = []
        self.canonical: str = ""
        self.opengraph: dict[str, str] = {}
        self.meta_extra: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs_list: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attrs = {k.lower(): (v or "") for k, v in attrs_list}
        if t == "html" and not self.lang:
            self.lang = attrs.get("lang", "").strip()
        if t in {"script", "style", "noscript"}:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if t == "title":
            self._in_title = True
        elif t == "meta":
            name = attrs.get("name", "").lower().strip()
            prop = attrs.get("property", "").lower().strip()
            content = attrs.get("content", "").strip()
            if not content:
                return
            if name == "description" and not self.description:
                self.description = content
            elif name == "author" and not self.author:
                self.author = content
            elif name == "keywords":
                self.keywords = [k.strip() for k in content.split(",") if k.strip()]
            elif prop.startswith("og:"):
                val = _sanitize_url(content, self.base_url) if prop in {"og:url", "og:image"} else content
                if val:
                    self.opengraph[prop] = val
            elif name:
                self.meta_extra[name] = content
        elif t == "link" and "canonical" in attrs.get("rel", "").lower().split():
            href = _sanitize_url(attrs.get("href", ""), self.base_url)
            if href:
                self.canonical = href
        elif t in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self._heading_level = int(t[1])
            self._heading_parts = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in {"script", "style", "noscript"} and self._skip_depth:
            self._skip_depth -= 1
            return
        if t == "title":
            self._in_title = False
        elif t in {"h1", "h2", "h3", "h4", "h5", "h6"} and self._heading_level == int(t[1]):
            text = re.sub(r"\s+", " ", "".join(self._heading_parts)).strip()
            if text:
                self.headings.append({"level": self._heading_level, "text": text})
            self._heading_level = None
            self._heading_parts = []

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        if self._in_title:
            self.title_parts.append(data)
        if self._heading_level is not None:
            self._heading_parts.append(data)

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": re.sub(r"\s+", " ", "".join(self.title_parts)).strip(),
            "lang": self.lang,
            "description": self.description,
            "author": self.author,
            "keywords": self.keywords,
            "canonical": self.canonical,
            "opengraph": self.opengraph,
            "headings": self.headings,
        }


class _MarkdownConverter(HTMLParser):
    def __init__(
        self,
        base_url: str | None = None,
        strip_header: bool = False,
        include_images: bool = True,
    ) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.strip_tags = set(SKIP_TAGS)
        if strip_header:
            self.strip_tags.add("header")
        self.include_images = include_images
        self._skip_stack: list[str] = []
        self._out: list[str] = []
        self._list_stack: list[dict[str, Any]] = []
        self._in_pre = False
        self._in_code = False
        self._code_lang = ""
        self._blockquote_depth = 0
        self._link_stack: list[str] = []
        self._in_table = False
        self._table_rows: list[list[str]] = []
        self._current_row: list[str] | None = None
        self._current_cell: list[str] | None = None
        self._in_head = False
        self.link_count = 0
        self.image_count = 0

    def _emit(self, text: str) -> None:
        if self._current_cell is not None:
            self._current_cell.append(text)
        else:
            self._out.append(text)

    def _ensure_blank_line(self) -> None:
        if not self._out:
            return
        tail = "".join(self._out[-3:])
        if tail.endswith("\n\n"):
            return
        if tail.endswith("\n"):
            self._out.append("\n")
        else:
            self._out.append("\n\n")

    def _prefix_newline(self) -> None:
        if self._blockquote_depth:
            self._emit("\n" + "> " * self._blockquote_depth)
        else:
            self._emit("\n")

    def handle_starttag(self, tag: str, attrs_list: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attrs = {k.lower(): (v or "") for k, v in attrs_list}
        if t == "head":
            self._in_head = True
            return
        if self._in_head:
            return
        if self._skip_stack:
            if t not in VOID_TAGS:
                self._skip_stack.append(t)
            return
        if t in self.strip_tags or _is_noise_attrs(attrs):
            if t not in VOID_TAGS:
                self._skip_stack.append(t)
            return

        if t in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self._ensure_blank_line()
            self._emit("#" * int(t[1]) + " ")
        elif t == "p":
            if self._list_stack:
                self._emit(" ")
            else:
                self._ensure_blank_line()
                if self._blockquote_depth:
                    self._emit("> " * self._blockquote_depth)
        elif t == "br":
            self._emit("  \n" if not self._in_pre else "\n")
        elif t == "hr":
            self._ensure_blank_line()
            self._emit("---\n\n")
        elif t == "blockquote":
            self._blockquote_depth += 1
            self._ensure_blank_line()
        elif t in {"ul", "ol"}:
            if not self._list_stack:
                self._ensure_blank_line()
            else:
                self._emit("\n")
            self._list_stack.append({"type": t, "count": 0})
        elif t == "li":
            if not self._list_stack:
                self._list_stack.append({"type": "ul", "count": 0})
            top = self._list_stack[-1]
            top["count"] += 1
            indent = "  " * (len(self._list_stack) - 1)
            marker = f"{top['count']}. " if top["type"] == "ol" else "- "
            if self._out and not self._out[-1].endswith("\n"):
                self._emit("\n")
            self._emit(indent + marker)
        elif t in {"strong", "b"}:
            self._emit("**")
        elif t in {"em", "i"}:
            self._emit("*")
        elif t in {"del", "s"}:
            self._emit("~~")
        elif t == "pre":
            self._in_pre = True
            self._code_lang = ""
            self._ensure_blank_line()
        elif t == "code":
            if self._in_pre:
                m = LANG_CLASS_RE.search(attrs.get("class", ""))
                self._code_lang = m.group(1) if m else ""
                self._emit(f"```{self._code_lang}\n")
            else:
                self._in_code = True
                self._emit("`")
        elif t == "a":
            href = _sanitize_url(attrs.get("href", ""), self.base_url)
            self._link_stack.append(href)
            if href:
                self._emit("[")
                self.link_count += 1
        elif t == "img" and self.include_images:
            src = _sanitize_url(attrs.get("src", ""), self.base_url)
            alt = re.sub(r"\s+", " ", attrs.get("alt", "")).strip()
            if src:
                self._emit(f"![{alt}]({src})")
                self.image_count += 1
        elif t == "table":
            self._in_table = True
            self._table_rows = []
            self._ensure_blank_line()
        elif t == "tr" and self._in_table:
            self._current_row = []
        elif t in {"th", "td"} and self._current_row is not None:
            self._current_cell = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "head":
            self._in_head = False
            return
        if self._in_head:
            return
        if self._skip_stack:
            if t == self._skip_stack[-1]:
                self._skip_stack.pop()
            elif t in self._skip_stack:
                while self._skip_stack and self._skip_stack.pop() != t:
                    continue
            return

        if t in {"h1", "h2", "h3", "h4", "h5", "h6", "p"}:
            if not self._list_stack:
                self._emit("\n\n")
        elif t == "blockquote":
            self._blockquote_depth = max(0, self._blockquote_depth - 1)
            self._ensure_blank_line()
        elif t in {"ul", "ol"}:
            if self._list_stack:
                self._list_stack.pop()
            if not self._list_stack:
                self._emit("\n\n")
        elif t in {"strong", "b"}:
            self._emit("**")
        elif t in {"em", "i"}:
            self._emit("*")
        elif t in {"del", "s"}:
            self._emit("~~")
        elif t == "code":
            if self._in_pre:
                raw = "".join(self._out[-1:]) if self._out else ""
                if raw and not raw.endswith("\n"):
                    self._emit("\n")
                self._emit("```")
                self._code_lang = ""
            elif self._in_code:
                self._in_code = False
                self._emit("`")
        elif t == "pre":
            if self._out and not "".join(self._out[-2:]).endswith("```"):
                if not self._out[-1].endswith("\n"):
                    self._emit("\n")
                self._emit("```")
            self._in_pre = False
            self._emit("\n\n")
        elif t == "a" and self._link_stack:
            href = self._link_stack.pop()
            if href:
                self._emit(f"]({href})")
        elif t in {"th", "td"} and self._current_cell is not None and self._current_row is not None:
            self._current_row.append(_escape_md_cell("".join(self._current_cell)))
            self._current_cell = None
        elif t == "tr" and self._current_row is not None:
            if any(cell for cell in self._current_row):
                self._table_rows.append(self._current_row)
            self._current_row = None
        elif t == "table" and self._in_table:
            self._flush_table()
            self._in_table = False

    def _flush_table(self) -> None:
        if not self._table_rows:
            return
        cols = max(len(r) for r in self._table_rows)
        norm = [r + [""] * (cols - len(r)) for r in self._table_rows]
        lines = [
            "| " + " | ".join(norm[0]) + " |",
            "| " + " | ".join("---" for _ in range(cols)) + " |",
        ]
        for row in norm[1:]:
            lines.append("| " + " | ".join(row) + " |")
        self._out.append("\n".join(lines) + "\n\n")
        self._table_rows = []

    def handle_data(self, data: str) -> None:
        if self._in_head or self._skip_stack:
            return
        if self._in_pre:
            self._emit(data)
            return
        normalized = re.sub(r"\s+", " ", data)
        if normalized == " " and (not self._out or self._out[-1].endswith(("\n", " "))):
            return
        self._emit(normalized)

    def get_markdown(self) -> str:
        raw = "".join(self._out)
        lines = [line.rstrip() if not line.startswith("```") else line for line in raw.splitlines()]
        cleaned = "\n".join(lines)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
        return cleaned


class _NoiseStripper(HTMLParser):
    def __init__(self, strip_header: bool = False) -> None:
        super().__init__(convert_charrefs=True)
        self.strip_tags = set(SKIP_TAGS)
        if strip_header:
            self.strip_tags.add("header")
        self._skip_stack: list[str] = []
        self._out: list[str] = []
        self.removed_blocks = 0

    def handle_starttag(self, tag: str, attrs_list: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attrs = {k.lower(): (v or "") for k, v in attrs_list}
        if self._skip_stack:
            if t not in VOID_TAGS:
                self._skip_stack.append(t)
            return
        if t in self.strip_tags or _is_noise_attrs(attrs):
            self.removed_blocks += 1
            if t not in VOID_TAGS:
                self._skip_stack.append(t)
            return
        if t not in SAFE_HTML_TAGS:
            return
        safe_attrs: list[str] = []
        for k, v in attrs.items():
            if k not in SAFE_HTML_ATTRS:
                continue
            if k in {"href", "src"}:
                clean_url = _sanitize_url(v)
                if not clean_url:
                    continue
                v = clean_url
            safe_attrs.append(f'{k}="{html.escape(v, quote=True)}"')
        attr_str = (" " + " ".join(safe_attrs)) if safe_attrs else ""
        self._out.append(f"<{t}{attr_str}>")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if self._skip_stack:
            if t == self._skip_stack[-1]:
                self._skip_stack.pop()
            elif t in self._skip_stack:
                while self._skip_stack and self._skip_stack.pop() != t:
                    continue
            return
        if t in SAFE_HTML_TAGS and t not in VOID_TAGS:
            self._out.append(f"</{t}>")

    def handle_data(self, data: str) -> None:
        if not self._skip_stack:
            self._out.append(html.escape(data, quote=False))

    def get_html(self) -> str:
        return re.sub(r"\n{3,}", "\n\n", "".join(self._out)).strip()


def extract_metadata(raw_html: str, base_url: str | None = None) -> dict[str, Any]:
    parser = _MetadataParser(base_url=base_url)
    parser.feed(raw_html)
    parser.close()
    return parser.to_dict()


def html_to_markdown(
    raw_html: str,
    base_url: str | None = None,
    strip_header: bool = False,
    include_images: bool = True,
    include_metadata: bool = True,
) -> dict[str, Any]:
    conv = _MarkdownConverter(
        base_url=base_url,
        strip_header=strip_header,
        include_images=include_images,
    )
    conv.feed(raw_html)
    conv.close()
    markdown = conv.get_markdown()
    words = len(re.findall(r"\S+", markdown))
    result: dict[str, Any] = {
        "markdown": markdown,
        "stats": {
            "char_count": len(markdown),
            "word_count": words,
            "link_count": conv.link_count,
            "image_count": conv.image_count,
        },
    }
    if include_metadata:
        result["metadata"] = extract_metadata(raw_html, base_url=base_url)
    return result


def strip_html_noise(raw_html: str, strip_header: bool = False) -> dict[str, Any]:
    stripper = _NoiseStripper(strip_header=strip_header)
    stripper.feed(raw_html)
    stripper.close()
    return {
        "clean_html": stripper.get_html(),
        "removed_blocks": stripper.removed_blocks,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    raw_html = args.get("html")
    if not isinstance(raw_html, str):
        return {"ok": False, "error": "Argument 'html' must be a string."}

    if tool_name == "html_to_markdown":
        base_url = args.get("base_url")
        if base_url is not None and not isinstance(base_url, str):
            return {"ok": False, "error": "Argument 'base_url' must be a string."}
        return {
            "ok": True,
            "result": html_to_markdown(
                raw_html=raw_html,
                base_url=base_url,
                strip_header=bool(args.get("strip_header", False)),
                include_images=bool(args.get("include_images", True)),
                include_metadata=bool(args.get("include_metadata", True)),
            ),
        }
    if tool_name == "extract_metadata":
        base_url = args.get("base_url")
        if base_url is not None and not isinstance(base_url, str):
            return {"ok": False, "error": "Argument 'base_url' must be a string."}
        return {"ok": True, "result": extract_metadata(raw_html, base_url=base_url)}
    if tool_name == "strip_html_noise":
        return {
            "ok": True,
            "result": strip_html_noise(raw_html, strip_header=bool(args.get("strip_header", False))),
        }
    return {"ok": False, "error": f"Unknown tool: {tool_name}"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="HTML Clean Markdown MCP tool")
    parser.add_argument("--list-tools", action="store_true", help="List available tool schemas")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help(sys.stderr)
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}), file=sys.stderr)
        return 1
    res = handle_tool(args.tool, parsed_args)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
