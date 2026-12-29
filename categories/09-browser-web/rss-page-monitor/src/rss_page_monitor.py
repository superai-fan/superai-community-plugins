"""Offline RSS 2.0 / Atom XML feed parser and HTML/text page diff monitor."""

from __future__ import annotations

import argparse
from collections.abc import Callable
import difflib
import hashlib
from html.parser import HTMLParser
import json
import re
import sys
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
import xml.etree.ElementTree as ET

PLUGIN_ID = "superai-rss-page-monitor"

ATOM_NS = "{http://www.w3.org/2005/Atom}"
UNSAFE_XML_RE = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)
TRACKING_PARAMS = frozenset({
    "fbclid", "gclid", "yclid", "mc_cid", "mc_eid", "msclkid", "ref", "ref_src",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_feed",
        "description": "Parse an RSS 2.0 or Atom XML string into normalized feed metadata and entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml": {"type": "string", "description": "Raw RSS 2.0 or Atom XML content."},
            },
            "required": ["xml"],
        },
    },
    {
        "name": "filter_and_dedup_entries",
        "description": "Deduplicate entries and filter by include/exclude keywords, seen IDs, and max limit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "description": "List of normalized feed entry dicts."},
                "include_keywords": {"type": "array", "items": {"type": "string"}},
                "exclude_keywords": {"type": "array", "items": {"type": "string"}},
                "seen_ids": {"type": "array", "items": {"type": "string"}},
                "max_entries": {"type": "integer", "minimum": 1},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "diff_page_content",
        "description": "Compare previous and current HTML/text pages via SHA-256 hash and unified diff.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "previous": {"type": "string", "description": "Previous HTML or text content."},
                "current": {"type": "string", "description": "Current HTML or text content."},
                "previous_hash": {"type": "string", "description": "Optional prior SHA-256 digest when previous text is omitted."},
                "is_html": {"type": "boolean", "default": True},
                "context_lines": {"type": "integer", "default": 2, "minimum": 0},
            },
            "required": ["current"],
        },
    },
    {
        "name": "compute_content_hash",
        "description": "Extract normalized visible text from HTML/text and compute its SHA-256 digest.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "is_html": {"type": "boolean", "default": True},
            },
            "required": ["content"],
        },
    },
]


class _VisibleTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip = 0
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in {"script", "style", "noscript"}:
            self._skip += 1
        elif t in {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in {"script", "style", "noscript"} and self._skip:
            self._skip -= 1
        elif t in {"p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self._parts.append(data)

    def get_text(self) -> str:
        raw = "".join(self._parts)
        lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in raw.splitlines()]
        return "\n".join(ln for ln in lines if ln)


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _canonical_link(raw_url: str) -> str:
    url = raw_url.strip()
    if not url:
        return ""
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return url
    filtered = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING_PARAMS
    ]
    filtered.sort()
    path = parsed.path.rstrip("/") or "/"
    return urlunparse((
        parsed.scheme.lower(),
        parsed.netloc.lower(),
        path,
        parsed.params,
        urlencode(filtered),
        "",
    ))


def _normalize_text(content: str, is_html: bool = True) -> str:
    if not is_html:
        lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in content.splitlines()]
        return "\n".join(ln for ln in lines if ln)
    parser = _VisibleTextExtractor()
    parser.feed(content)
    parser.close()
    return parser.get_text()


def _child_text(elem: ET.Element, *names: str) -> str:
    wanted = set(names)
    for child in elem:
        if _strip_ns(child.tag) in wanted and child.text:
            return child.text.strip()
    return ""


def parse_feed(xml_text: str) -> dict[str, Any]:
    if not xml_text.strip():
        raise ValueError("Feed XML is empty.")
    if UNSAFE_XML_RE.search(xml_text):
        raise ValueError("Unsafe XML DOCTYPE or ENTITY declaration rejected.")
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid feed XML: {exc}") from exc

    root_name = _strip_ns(root.tag).lower()
    if root_name == "rss":
        channel = next((c for c in root if _strip_ns(c.tag).lower() == "channel"), None)
        if channel is None:
            raise ValueError("RSS feed missing <channel> element.")
        entries: list[dict[str, Any]] = []
        for item in channel:
            if _strip_ns(item.tag).lower() != "item":
                continue
            guid = _child_text(item, "guid")
            link = _child_text(item, "link")
            title = _child_text(item, "title")
            summary = _child_text(item, "description")
            published = _child_text(item, "pubDate", "date")
            author = _child_text(item, "author", "creator")
            cats = [c.text.strip() for c in item if _strip_ns(c.tag) == "category" and c.text and c.text.strip()]
            entry_id = guid or _canonical_link(link) or hashlib.sha256(title.encode("utf-8")).hexdigest()[:16]
            entries.append({
                "id": entry_id,
                "title": title,
                "link": link,
                "canonical_link": _canonical_link(link),
                "summary": _normalize_text(summary, is_html="<" in summary),
                "author": author,
                "published": published,
                "categories": cats,
            })
        return {
            "format": "rss2",
            "title": _child_text(channel, "title"),
            "link": _child_text(channel, "link"),
            "description": _child_text(channel, "description"),
            "entry_count": len(entries),
            "entries": entries,
        }

    if root_name == "feed":
        entries = []
        for item in root:
            if _strip_ns(item.tag).lower() != "entry":
                continue
            entry_id = _child_text(item, "id")
            title = _child_text(item, "title")
            summary = _child_text(item, "summary", "content")
            published = _child_text(item, "updated", "published")
            link = ""
            for child in item:
                if _strip_ns(child.tag) == "link":
                    href = child.attrib.get("href", "").strip()
                    rel = child.attrib.get("rel", "alternate").lower()
                    if href and (rel == "alternate" or not link):
                        link = href
            author = ""
            for child in item:
                if _strip_ns(child.tag) == "author":
                    author = _child_text(child, "name") or (child.text or "").strip()
                    break
            cats = [
                c.attrib.get("term", "").strip() or (c.text or "").strip()
                for c in item
                if _strip_ns(c.tag) == "category"
            ]
            cats = [c for c in cats if c]
            resolved_id = entry_id or _canonical_link(link) or hashlib.sha256(title.encode("utf-8")).hexdigest()[:16]
            entries.append({
                "id": resolved_id,
                "title": title,
                "link": link,
                "canonical_link": _canonical_link(link),
                "summary": _normalize_text(summary, is_html="<" in summary),
                "author": author,
                "published": published,
                "categories": cats,
            })
        feed_link = ""
        for child in root:
            if _strip_ns(child.tag) == "link":
                feed_link = child.attrib.get("href", "").strip()
                if feed_link:
                    break
        return {
            "format": "atom",
            "title": _child_text(root, "title"),
            "link": feed_link,
            "description": _child_text(root, "subtitle"),
            "entry_count": len(entries),
            "entries": entries,
        }

    raise ValueError(f"Unsupported feed root tag: <{root_name}>")


def filter_and_dedup_entries(
    entries: list[dict[str, Any]],
    include_keywords: list[str] | None = None,
    exclude_keywords: list[str] | None = None,
    seen_ids: list[str] | None = None,
    max_entries: int | None = None,
) -> dict[str, Any]:
    inc = [k.lower().strip() for k in (include_keywords or []) if isinstance(k, str) and k.strip()]
    exc = [k.lower().strip() for k in (exclude_keywords or []) if isinstance(k, str) and k.strip()]
    seen_keys: set[str] = {s.strip() for s in (seen_ids or []) if isinstance(s, str) and s.strip()}
    seen_links: set[str] = set()
    seen_titles: set[str] = set()
    kept: list[dict[str, Any]] = []
    deduped = 0
    filtered_out = 0

    for entry in entries:
        if not isinstance(entry, dict):
            continue
        eid = str(entry.get("id", "")).strip()
        link = _canonical_link(str(entry.get("link", "")))
        title_norm = re.sub(r"\s+", " ", str(entry.get("title", "")).lower()).strip()

        if (eid and eid in seen_keys) or (link and link in seen_links) or (title_norm and title_norm in seen_titles):
            deduped += 1
            continue

        haystack = " ".join([
            str(entry.get("title", "")),
            str(entry.get("summary", "")),
            " ".join(str(c) for c in entry.get("categories", [])),
        ]).lower()
        if inc and not any(k in haystack for k in inc):
            filtered_out += 1
            continue
        if exc and any(k in haystack for k in exc):
            filtered_out += 1
            continue

        if eid:
            seen_keys.add(eid)
        if link:
            seen_links.add(link)
        if title_norm:
            seen_titles.add(title_norm)
        kept.append(entry)
        if max_entries is not None and len(kept) >= max_entries:
            break

    return {
        "entries": kept,
        "kept_count": len(kept),
        "deduped_count": deduped,
        "filtered_out_count": filtered_out,
        "seen_ids": sorted(seen_keys),
    }


def compute_content_hash(content: str, is_html: bool = True) -> dict[str, Any]:
    text = _normalize_text(content, is_html=is_html)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return {
        "sha256": digest,
        "line_count": len(text.splitlines()) if text else 0,
        "char_count": len(text),
        "normalized_text": text,
    }


def diff_page_content(
    current: str,
    previous: str | None = None,
    previous_hash: str | None = None,
    is_html: bool = True,
    context_lines: int = 2,
) -> dict[str, Any]:
    cur_info = compute_content_hash(current, is_html=is_html)
    if previous is None:
        changed = (previous_hash != cur_info["sha256"]) if previous_hash else True
        return {
            "changed": changed,
            "previous_hash": previous_hash or "",
            "current_hash": cur_info["sha256"],
            "added_lines": cur_info["line_count"] if changed else 0,
            "removed_lines": 0,
            "change_ratio": 1.0 if changed else 0.0,
            "unified_diff": "",
        }

    prev_info = compute_content_hash(previous, is_html=is_html)
    changed = prev_info["sha256"] != cur_info["sha256"]
    prev_lines = prev_info["normalized_text"].splitlines()
    cur_lines = cur_info["normalized_text"].splitlines()
    diff_lines = list(difflib.unified_diff(
        prev_lines, cur_lines, fromfile="previous", tofile="current",
        lineterm="", n=max(0, context_lines),
    ))
    added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
    ratio = round(1.0 - difflib.SequenceMatcher(None, prev_lines, cur_lines).ratio(), 4)
    return {
        "changed": changed,
        "previous_hash": prev_info["sha256"],
        "current_hash": cur_info["sha256"],
        "added_lines": added,
        "removed_lines": removed,
        "change_ratio": ratio,
        "unified_diff": "\n".join(diff_lines),
    }


class PageMonitor:
    """Offline-first monitor accepting a caller-supplied fetcher callback."""

    def __init__(self, fetcher: Callable[[str], str] | None = None) -> None:
        self._fetcher = fetcher
        self._snapshots: dict[str, dict[str, str]] = {}

    def check_page(self, url: str, is_html: bool = True) -> dict[str, Any]:
        if self._fetcher is None:
            raise RuntimeError("No fetcher callback configured.")
        content = self._fetcher(url)
        prior = self._snapshots.get(url)
        diff = diff_page_content(
            current=content,
            previous=prior["text"] if prior else None,
            previous_hash=prior["hash"] if prior else None,
            is_html=is_html,
        )
        self._snapshots[url] = {
            "hash": diff["current_hash"],
            "text": _normalize_text(content, is_html=is_html),
        }
        return {"url": url, **diff}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "parse_feed":
            xml_text = args.get("xml")
            if not isinstance(xml_text, str):
                return {"ok": False, "error": "Argument 'xml' must be a string."}
            return {"ok": True, "result": parse_feed(xml_text)}
        if tool_name == "filter_and_dedup_entries":
            entries = args.get("entries")
            if not isinstance(entries, list):
                return {"ok": False, "error": "Argument 'entries' must be a list."}
            max_e = args.get("max_entries")
            if max_e is not None and (not isinstance(max_e, int) or max_e < 1):
                return {"ok": False, "error": "Argument 'max_entries' must be a positive integer."}
            return {
                "ok": True,
                "result": filter_and_dedup_entries(
                    entries=entries,
                    include_keywords=args.get("include_keywords"),
                    exclude_keywords=args.get("exclude_keywords"),
                    seen_ids=args.get("seen_ids"),
                    max_entries=max_e,
                ),
            }
        if tool_name == "diff_page_content":
            current = args.get("current")
            if not isinstance(current, str):
                return {"ok": False, "error": "Argument 'current' must be a string."}
            previous = args.get("previous")
            if previous is not None and not isinstance(previous, str):
                return {"ok": False, "error": "Argument 'previous' must be a string."}
            return {
                "ok": True,
                "result": diff_page_content(
                    current=current,
                    previous=previous,
                    previous_hash=args.get("previous_hash"),
                    is_html=bool(args.get("is_html", True)),
                    context_lines=int(args.get("context_lines", 2)),
                ),
            }
        if tool_name == "compute_content_hash":
            content = args.get("content")
            if not isinstance(content, str):
                return {"ok": False, "error": "Argument 'content' must be a string."}
            return {"ok": True, "result": compute_content_hash(content, is_html=bool(args.get("is_html", True)))}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RSS Page Monitor MCP tool")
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
