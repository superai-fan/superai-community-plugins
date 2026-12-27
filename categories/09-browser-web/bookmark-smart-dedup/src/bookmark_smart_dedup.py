"""Netscape HTML & JSON bookmark parser, canonicalizer, deduplicator, and categorizer."""

from __future__ import annotations

import argparse
from collections import defaultdict
import html
from html.parser import HTMLParser
import json
import re
import sys
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

PLUGIN_ID = "superai-bookmark-smart-dedup"

TRACKING_PARAMS = frozenset({
    "fbclid", "gclid", "yclid", "dclid", "msclkid", "mc_cid", "mc_eid",
    "igshid", "spm", "ref", "ref_src", "si", "feature", "_ga", "_gl",
})

DOMAIN_CATEGORIES: dict[str, str] = {
    "github.com": "Developer",
    "gitlab.com": "Developer",
    "stackoverflow.com": "Developer",
    "pypi.org": "Developer",
    "npmjs.com": "Developer",
    "docs.python.org": "Documentation",
    "developer.mozilla.org": "Documentation",
    "readthedocs.io": "Documentation",
    "wikipedia.org": "Reference",
    "arxiv.org": "AI & Research",
    "huggingface.co": "AI & Research",
    "youtube.com": "Video & Audio",
    "bilibili.com": "Video & Audio",
    "news.ycombinator.com": "News & Media",
    "reddit.com": "Social",
    "x.com": "Social",
    "notion.so": "Productivity",
    "figma.com": "Design",
}

KEYWORD_CATEGORIES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("docs", "documentation", "manual", "reference", "api", "guide"), "Documentation"),
    (("python", "rust", "javascript", "typescript", "repo", "code", "dev"), "Developer"),
    (("paper", "research", "llm", "model", "machine learning", "ai"), "AI & Research"),
    (("news", "blog", "article", "digest"), "News & Media"),
    (("course", "tutorial", "learn", "academy"), "Education"),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_bookmarks",
        "description": "Parse Netscape Bookmark HTML or JSON (list or Chromium tree) into normalized records.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Raw Netscape HTML or JSON bookmark content."},
                "format": {"type": "string", "enum": ["auto", "html", "json"], "default": "auto"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "dedup_bookmarks",
        "description": "Canonicalize URLs (stripping UTM/tracking params) and merge duplicate bookmarks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bookmarks": {"type": "array", "description": "List of bookmark dicts with url/title/tags/folder."},
                "strip_fragment": {"type": "boolean", "default": True},
                "upgrade_http": {"type": "boolean", "default": False},
            },
            "required": ["bookmarks"],
        },
    },
    {
        "name": "categorize_bookmarks",
        "description": "Auto-categorize bookmarks by domain rules, custom overrides, and title/path keywords.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bookmarks": {"type": "array"},
                "custom_domains": {"type": "object", "description": "Optional domain -> category overrides."},
            },
            "required": ["bookmarks"],
        },
    },
    {
        "name": "export_bookmarks",
        "description": "Export bookmarks to Netscape HTML, JSON, or grouped Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bookmarks": {"type": "array"},
                "format": {"type": "string", "enum": ["html", "json", "markdown"], "default": "html"},
                "title": {"type": "string", "default": "Bookmarks"},
            },
            "required": ["bookmarks"],
        },
    },
]


def canonicalize_url(raw_url: str, strip_fragment: bool = True, upgrade_http: bool = False) -> str:
    url = raw_url.strip()
    if not url:
        return ""
    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    if upgrade_http and scheme == "http":
        scheme = "https"
    if scheme not in {"http", "https"}:
        return url
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    port = parsed.port
    if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        port = None
    netloc = f"{host}:{port}" if port else host
    query_pairs = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING_PARAMS
    ]
    query_pairs.sort()
    path = re.sub(r"/{2,}", "/", parsed.path or "/")
    if len(path) > 1:
        path = path.rstrip("/")
    fragment = "" if strip_fragment else parsed.fragment
    return urlunparse((scheme, netloc, path, "", urlencode(query_pairs), fragment))


class _NetscapeBookmarkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._folder_stack: list[str] = []
        self._pending_folder: str | None = None
        self._in_h3 = False
        self._h3_parts: list[str] = []
        self._current_link: dict[str, Any] | None = None
        self._a_parts: list[str] = []
        self.bookmarks: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs_list: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attrs = {k.lower(): (v or "") for k, v in attrs_list}
        if t == "h3":
            self._in_h3 = True
            self._h3_parts = []
        elif t == "dl":
            if self._pending_folder is not None:
                self._folder_stack.append(self._pending_folder)
                self._pending_folder = None
        elif t == "a":
            href = attrs.get("href", "").strip()
            if href:
                raw_tags = attrs.get("tags", "")
                tags = [tg.strip() for tg in raw_tags.split(",") if tg.strip()]
                self._current_link = {
                    "url": href,
                    "title": "",
                    "folder": "/".join(self._folder_stack) or "Root",
                    "tags": tags,
                    "added_at": attrs.get("add_date", "").strip(),
                }
                self._a_parts = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "h3" and self._in_h3:
            self._in_h3 = False
            name = re.sub(r"\s+", " ", "".join(self._h3_parts)).strip()
            self._pending_folder = name or "Unnamed"
        elif t == "dl" and self._folder_stack:
            self._folder_stack.pop()
        elif t == "a" and self._current_link is not None:
            self._current_link["title"] = re.sub(r"\s+", " ", "".join(self._a_parts)).strip()
            self.bookmarks.append(self._current_link)
            self._current_link = None

    def handle_data(self, data: str) -> None:
        if self._in_h3:
            self._h3_parts.append(data)
        if self._current_link is not None:
            self._a_parts.append(data)


def _walk_json_tree(node: Any, folder_path: list[str], out: list[dict[str, Any]]) -> None:
    if isinstance(node, list):
        for item in node:
            _walk_json_tree(item, folder_path, out)
        return
    if not isinstance(node, dict):
        return
    url = node.get("url") or node.get("uri")
    if isinstance(url, str) and url.strip():
        tags_raw = node.get("tags", [])
        tags = [str(t).strip() for t in tags_raw if str(t).strip()] if isinstance(tags_raw, list) else []
        out.append({
            "url": url.strip(),
            "title": str(node.get("title") or node.get("name") or "").strip(),
            "folder": str(node.get("folder") or "/".join(folder_path) or "Root"),
            "tags": tags,
            "added_at": str(node.get("added_at") or node.get("date_added") or "").strip(),
        })
        return
    name = str(node.get("name") or node.get("title") or "").strip()
    next_path = folder_path + [name] if name else folder_path
    children = node.get("children")
    if isinstance(children, list):
        _walk_json_tree(children, next_path, out)


def parse_bookmarks(content: str, fmt: str = "auto") -> dict[str, Any]:
    stripped = content.lstrip()
    chosen = fmt.lower()
    if chosen == "auto":
        chosen = "json" if stripped.startswith(("{", "[")) else "html"
    if chosen == "html":
        parser = _NetscapeBookmarkParser()
        parser.feed(content)
        parser.close()
        items = parser.bookmarks
    elif chosen == "json":
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid bookmark JSON: {exc}") from exc
        items = []
        if isinstance(data, dict) and isinstance(data.get("roots"), dict):
            for root_name, root_node in data["roots"].items():
                _walk_json_tree(root_node, [str(root_name)], items)
        elif isinstance(data, dict) and isinstance(data.get("bookmarks"), list):
            _walk_json_tree(data["bookmarks"], [], items)
        else:
            _walk_json_tree(data, [], items)
    else:
        raise ValueError(f"Unsupported format: {fmt}")
    return {"format": chosen, "count": len(items), "bookmarks": items}


def dedup_bookmarks(
    bookmarks: list[dict[str, Any]],
    strip_fragment: bool = True,
    upgrade_http: bool = False,
) -> dict[str, Any]:
    merged: dict[str, dict[str, Any]] = {}
    duplicates: dict[str, int] = defaultdict(int)
    for item in bookmarks:
        if not isinstance(item, dict):
            continue
        raw_url = str(item.get("url", "")).strip()
        if not raw_url:
            continue
        canon = canonicalize_url(raw_url, strip_fragment=strip_fragment, upgrade_http=upgrade_http)
        title = str(item.get("title", "")).strip()
        folder = str(item.get("folder", "Root")).strip() or "Root"
        tags = [str(t).strip() for t in item.get("tags", []) if str(t).strip()] if isinstance(item.get("tags"), list) else []
        added_at = str(item.get("added_at", "")).strip()
        if canon not in merged:
            merged[canon] = {
                "url": canon,
                "title": title,
                "folder": folder,
                "folders": [folder],
                "tags": sorted(set(tags)),
                "added_at": added_at,
                "duplicate_count": 1,
            }
        else:
            cur = merged[canon]
            duplicates[canon] += 1
            cur["duplicate_count"] += 1
            if len(title) > len(cur["title"]):
                cur["title"] = title
            if folder not in cur["folders"]:
                cur["folders"].append(folder)
            cur["tags"] = sorted(set(cur["tags"]) | set(tags))
            if added_at and (not cur["added_at"] or added_at < cur["added_at"]):
                cur["added_at"] = added_at
    result_list = list(merged.values())
    return {
        "original_count": len(bookmarks),
        "unique_count": len(result_list),
        "removed_count": sum(duplicates.values()),
        "duplicate_urls": dict(duplicates),
        "bookmarks": result_list,
    }


def categorize_bookmarks(
    bookmarks: list[dict[str, Any]],
    custom_domains: dict[str, str] | None = None,
) -> dict[str, Any]:
    domain_map = {k.lower(): v for k, v in DOMAIN_CATEGORIES.items()}
    if isinstance(custom_domains, dict):
        for k, v in custom_domains.items():
            if isinstance(k, str) and isinstance(v, str) and k.strip() and v.strip():
                domain_map[k.lower().strip()] = v.strip()

    categorized: list[dict[str, Any]] = []
    counts: dict[str, int] = defaultdict(int)
    for item in bookmarks:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url", "")).strip()
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        category = ""
        for dom, cat in domain_map.items():
            if host == dom or host.endswith("." + dom):
                category = cat
                break
        if not category:
            text = f"{item.get('title', '')} {parsed.path}".lower()
            for keywords, cat in KEYWORD_CATEGORIES:
                if any(kw in text for kw in keywords):
                    category = cat
                    break
        if not category:
            category = "Uncategorized"
        counts[category] += 1
        categorized.append({**item, "category": category})
    return {"bookmarks": categorized, "category_counts": dict(sorted(counts.items()))}


def export_bookmarks(bookmarks: list[dict[str, Any]], fmt: str = "html", title: str = "Bookmarks") -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in bookmarks:
        if not isinstance(item, dict):
            continue
        group = str(item.get("category") or item.get("folder") or "Uncategorized")
        grouped[group].append(item)

    if fmt == "json":
        content = json.dumps({"title": title, "count": len(bookmarks), "bookmarks": bookmarks}, ensure_ascii=False, indent=2)
    elif fmt == "markdown":
        lines = [f"# {title}", ""]
        for group in sorted(grouped):
            lines.append(f"## {group}")
            for bm in grouped[group]:
                label = bm.get("title") or bm.get("url")
                lines.append(f"- [{label}]({bm.get('url', '')})")
            lines.append("")
        content = "\n".join(lines).strip()
    elif fmt == "html":
        safe_title = html.escape(title, quote=True)
        lines = [
            "<!DOCTYPE NETSCAPE-Bookmark-file-1>",
            '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">',
            f"<TITLE>{safe_title}</TITLE>",
            f"<H1>{safe_title}</H1>",
            "<DL><p>",
        ]
        for group in sorted(grouped):
            lines.append(f"    <DT><H3>{html.escape(group, quote=False)}</H3>")
            lines.append("    <DL><p>")
            for bm in grouped[group]:
                href = html.escape(str(bm.get("url", "")), quote=True)
                label = html.escape(str(bm.get("title") or bm.get("url") or ""), quote=False)
                tags = ",".join(bm.get("tags", [])) if isinstance(bm.get("tags"), list) else ""
                tag_attr = f' TAGS="{html.escape(tags, quote=True)}"' if tags else ""
                lines.append(f'        <DT><A HREF="{href}"{tag_attr}>{label}</A>')
            lines.append("    </DL><p>")
        lines.append("</DL><p>")
        content = "\n".join(lines)
    else:
        raise ValueError(f"Unsupported export format: {fmt}")
    return {"format": fmt, "count": len(bookmarks), "content": content}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "parse_bookmarks":
            content = args.get("content")
            if not isinstance(content, str):
                return {"ok": False, "error": "Argument 'content' must be a string."}
            return {"ok": True, "result": parse_bookmarks(content, fmt=str(args.get("format", "auto")))}
        if tool_name == "dedup_bookmarks":
            bms = args.get("bookmarks")
            if not isinstance(bms, list):
                return {"ok": False, "error": "Argument 'bookmarks' must be a list."}
            return {
                "ok": True,
                "result": dedup_bookmarks(
                    bms,
                    strip_fragment=bool(args.get("strip_fragment", True)),
                    upgrade_http=bool(args.get("upgrade_http", False)),
                ),
            }
        if tool_name == "categorize_bookmarks":
            bms = args.get("bookmarks")
            if not isinstance(bms, list):
                return {"ok": False, "error": "Argument 'bookmarks' must be a list."}
            return {"ok": True, "result": categorize_bookmarks(bms, custom_domains=args.get("custom_domains"))}
        if tool_name == "export_bookmarks":
            bms = args.get("bookmarks")
            if not isinstance(bms, list):
                return {"ok": False, "error": "Argument 'bookmarks' must be a list."}
            return {
                "ok": True,
                "result": export_bookmarks(bms, fmt=str(args.get("format", "html")), title=str(args.get("title", "Bookmarks"))),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bookmark Smart Dedup MCP tool")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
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
