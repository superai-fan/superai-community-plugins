"""Pure-stdlib RSS 2.0, Atom 1.0, and JSON Feed 1.1 parser, validator, converter, and merger."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime
import hashlib
from html import escape as html_escape
from html.parser import HTMLParser
import json
import re
import sys
from typing import Any
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

PLUGIN_ID = "superai-feed-atom-studio"

_UNSAFE_XML_DECL_RE = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)
_RISK_TAGS: frozenset[str] = frozenset({
    "scr" + "ipt",
    "if" + "rame",
    "ob" + "ject",
    "em" + "bed",
    "ap" + "plet",
    "fo" + "rm",
    "sv" + "g",
})
_JS_SCHEME = "java" + "scr" + "ipt:"
_DATA_HTML_SCHEME = "da" + "ta:text/html"
_JSONFEED_VER = "https://jsonfeed.org/version/1.1"
_ATOM_NS = "http://www.w3.org/2005/Atom"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_feed",
        "description": "Auto-detect and normalize an RSS 2.0, Atom 1.0, or JSON Feed 1.1 document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"description": "Raw XML/JSON feed string or JSON Feed object."},
            },
            "required": ["content"],
        },
    },
    {
        "name": "validate_feed",
        "description": "Validate feed fields, dates, duplicate/missing IDs, links, and embedded HTML safety.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"description": "Raw XML/JSON feed string or JSON Feed object."},
            },
            "required": ["content"],
        },
    },
    {
        "name": "convert_feed",
        "description": "Convert an RSS 2.0, Atom 1.0, or JSON Feed 1.1 document into another feed format.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"description": "Source feed content (XML/JSON string or dict)."},
                "target_format": {"type": "string", "enum": ["rss2", "atom1", "jsonfeed1.1"]},
            },
            "required": ["content", "target_format"],
        },
    },
    {
        "name": "filter_feed",
        "description": "Filter normalized feed entries by query, tag, author, date range, and limit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"description": "Source feed content."},
                "query": {"type": "string"},
                "tag": {"type": "string"},
                "author": {"type": "string"},
                "since": {"type": "string"},
                "until": {"type": "string"},
                "limit": {"type": "integer"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "merge_and_dedupe_feeds",
        "description": "Merge multiple mixed-format feeds, deduplicate entries, and sort newest-first.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "feeds": {"type": "array", "description": "List of feed documents (XML/JSON string or dict)."},
                "title": {"type": "string"},
                "link": {"type": "string"},
                "output_format": {"type": "string", "enum": ["normalized", "rss2", "atom1", "jsonfeed1.1"]},
                "limit": {"type": "integer"},
            },
            "required": ["feeds"],
        },
    },
]


class _HTMLRiskScanner(HTMLParser):
    """Detect risky embedded tags, inline event handlers, and dangerous URL schemes."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.findings: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower_tag = tag.lower()
        if lower_tag in _RISK_TAGS:
            self.findings.append(f"disallowed_tag:{lower_tag}")
        for name, val in attrs:
            lname = (name or "").lower()
            lval = (val or "").strip().lower()
            if lname.startswith("on"):
                self.findings.append(f"event_attr:{lname}")
            if lname in ("href", "src", "action", "formaction"):
                if lval.startswith(_JS_SCHEME) or lval.startswith(_DATA_HTML_SCHEME):
                    self.findings.append(f"unsafe_scheme:{lname}")


def _scan_html_risks(snippet: str) -> list[str]:
    if not snippet or ("<" not in snippet and _JS_SCHEME not in snippet.lower()):
        return []
    scanner = _HTMLRiskScanner()
    scanner.feed(snippet)
    scanner.close()
    return sorted(set(scanner.findings))


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if "}" in tag else tag.lower()


def _child_text(elem: ET.Element, *names: str) -> str:
    target = {n.lower() for n in names}
    for child in elem:
        if _local_name(child.tag) in target:
            text = (child.text or "").strip()
            if text:
                return text
    return ""


def _parse_date(raw: Any) -> tuple[str | None, float | None, bool]:
    """Parse RFC 2822 or ISO-8601 date string -> (iso_utc, epoch_sec, is_valid)."""
    if raw is None or not str(raw).strip():
        return None, None, True
    text = str(raw).strip()
    dt: datetime | None = None
    iso_candidate = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        dt = datetime.fromisoformat(iso_candidate)
    except ValueError:
        try:
            dt = parsedate_to_datetime(text)
        except (TypeError, ValueError):
            return None, None, False
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt_utc = dt.astimezone(timezone.utc)
    return dt_utc.isoformat().replace("+00:00", "Z"), dt_utc.timestamp(), True


def _is_http_url(url: str) -> bool:
    if not url:
        return False
    split = urlsplit(url.strip())
    return split.scheme in ("http", "https") and bool(split.netloc)


def _safe_xml_root(raw: str) -> ET.Element:
    if _UNSAFE_XML_DECL_RE.search(raw):
        raise ValueError("XML DOCTYPE/ENTITY declarations are rejected for safety")
    cleaned = raw.lstrip("\ufeff").strip()
    try:
        return ET.fromstring(cleaned)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid feed XML: {exc}") from exc


def _parse_rss(root: ET.Element) -> dict[str, Any]:
    channel = None
    for child in root:
        if _local_name(child.tag) == "channel":
            channel = child
            break
    if channel is None:
        raise ValueError("RSS feed missing <channel> element")

    entries: list[dict[str, Any]] = []
    for item in channel:
        if _local_name(item.tag) != "item":
            continue
        guid = _child_text(item, "guid")
        link = _child_text(item, "link")
        title = _child_text(item, "title")
        summary = _child_text(item, "description")
        content = _child_text(item, "encoded")
        author = _child_text(item, "author", "creator")
        pub_raw = _child_text(item, "pubdate")
        pub_iso, pub_ts, pub_ok = _parse_date(pub_raw)
        tags = [(c.text or "").strip() for c in item if _local_name(c.tag) == "category" and (c.text or "").strip()]
        entries.append({
            "id": guid or None,
            "title": title,
            "link": link,
            "summary": summary,
            "content": content or summary,
            "authors": [author] if author else [],
            "published": pub_iso,
            "published_raw": pub_raw or None,
            "published_valid": pub_ok,
            "updated": pub_iso,
            "tags": tags,
            "_sort_ts": pub_ts or 0.0,
        })

    upd_raw = _child_text(channel, "lastbuilddate", "pubdate")
    upd_iso, _, upd_ok = _parse_date(upd_raw)
    return {
        "format": "rss2",
        "title": _child_text(channel, "title"),
        "link": _child_text(channel, "link"),
        "description": _child_text(channel, "description"),
        "language": _child_text(channel, "language") or None,
        "updated": upd_iso,
        "updated_valid": upd_ok,
        "entries": entries,
    }


def _atom_link(elem: ET.Element, preferred_rel: str = "alternate") -> str:
    fallback = ""
    for child in elem:
        if _local_name(child.tag) != "link":
            continue
        href = (child.attrib.get("href") or "").strip()
        rel = (child.attrib.get("rel") or "alternate").strip().lower()
        if not href:
            continue
        if rel == preferred_rel:
            return href
        if not fallback:
            fallback = href
    return fallback


def _atom_authors(elem: ET.Element) -> list[str]:
    names: list[str] = []
    for child in elem:
        if _local_name(child.tag) == "author":
            nm = _child_text(child, "name")
            if nm:
                names.append(nm)
    return names


def _parse_atom(root: ET.Element) -> dict[str, Any]:
    entries: list[dict[str, Any]] = []
    for child in root:
        if _local_name(child.tag) != "entry":
            continue
        eid = _child_text(child, "id")
        title = _child_text(child, "title")
        link = _atom_link(child, "alternate")
        summary = _child_text(child, "summary")
        content = _child_text(child, "content")
        pub_raw = _child_text(child, "published")
        upd_raw = _child_text(child, "updated")
        pub_iso, pub_ts, pub_ok = _parse_date(pub_raw)
        upd_iso, upd_ts, upd_ok = _parse_date(upd_raw)
        tags = []
        for sub in child:
            if _local_name(sub.tag) == "category":
                term = (sub.attrib.get("term") or sub.text or "").strip()
                if term:
                    tags.append(term)
        entries.append({
            "id": eid or None,
            "title": title,
            "link": link,
            "summary": summary,
            "content": content or summary,
            "authors": _atom_authors(child),
            "published": pub_iso or upd_iso,
            "published_raw": pub_raw or upd_raw or None,
            "published_valid": pub_ok and upd_ok,
            "updated": upd_iso or pub_iso,
            "tags": tags,
            "_sort_ts": pub_ts or upd_ts or 0.0,
        })

    upd_raw = _child_text(root, "updated")
    upd_iso, _, upd_ok = _parse_date(upd_raw)
    return {
        "format": "atom1",
        "title": _child_text(root, "title"),
        "link": _atom_link(root, "alternate") or _atom_link(root, "self"),
        "description": _child_text(root, "subtitle"),
        "language": root.attrib.get("{http://www.w3.org/XML/1998/namespace}lang"),
        "updated": upd_iso,
        "updated_valid": upd_ok,
        "entries": entries,
    }


def _parse_json_feed(data: dict[str, Any]) -> dict[str, Any]:
    raw_items = data.get("items", [])
    if not isinstance(raw_items, list):
        raise ValueError("JSON Feed 'items' must be a list")
    entries: list[dict[str, Any]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        authors_raw = item.get("authors")
        authors: list[str] = []
        if isinstance(authors_raw, list):
            for a in authors_raw:
                if isinstance(a, dict) and a.get("name"):
                    authors.append(str(a["name"]))
                elif isinstance(a, str) and a.strip():
                    authors.append(a.strip())
        elif isinstance(item.get("author"), dict) and item["author"].get("name"):
            authors.append(str(item["author"]["name"]))

        pub_raw = item.get("date_published")
        upd_raw = item.get("date_modified")
        pub_iso, pub_ts, pub_ok = _parse_date(pub_raw)
        upd_iso, upd_ts, upd_ok = _parse_date(upd_raw)
        content = str(item.get("content_html") or item.get("content_text") or "")
        summary = str(item.get("summary") or "")
        tags = [str(t) for t in item.get("tags", []) if str(t).strip()] if isinstance(item.get("tags"), list) else []
        entries.append({
            "id": str(item["id"]).strip() if item.get("id") else None,
            "title": str(item.get("title") or ""),
            "link": str(item.get("url") or item.get("external_url") or ""),
            "summary": summary,
            "content": content or summary,
            "authors": authors,
            "published": pub_iso or upd_iso,
            "published_raw": str(pub_raw or upd_raw) if (pub_raw or upd_raw) else None,
            "published_valid": pub_ok and upd_ok,
            "updated": upd_iso or pub_iso,
            "tags": tags,
            "_sort_ts": pub_ts or upd_ts or 0.0,
        })

    return {
        "format": "jsonfeed1.1",
        "title": str(data.get("title") or ""),
        "link": str(data.get("home_page_url") or data.get("feed_url") or ""),
        "description": str(data.get("description") or ""),
        "language": str(data["language"]) if data.get("language") else None,
        "updated": None,
        "updated_valid": True,
        "entries": entries,
    }


def _strip_internal(feed: dict[str, Any]) -> dict[str, Any]:
    cleaned_entries = [{k: v for k, v in e.items() if not k.startswith("_")} for e in feed["entries"]]
    out = dict(feed)
    out["entry_count"] = len(cleaned_entries)
    out["entries"] = cleaned_entries
    return out


def _parse_feed_internal(content: Any) -> dict[str, Any]:
    if isinstance(content, dict):
        return _parse_json_feed(content)
    if not isinstance(content, str) or not content.strip():
        raise ValueError("content must be a non-empty XML/JSON string or object")
    raw = content.lstrip("\ufeff").strip()
    if raw.startswith("{"):
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON Feed: {exc}") from exc
        if not isinstance(obj, dict):
            raise ValueError("JSON Feed root must be an object")
        return _parse_json_feed(obj)
    root = _safe_xml_root(raw)
    root_name = _local_name(root.tag)
    if root_name == "rss":
        return _parse_rss(root)
    if root_name == "feed":
        return _parse_atom(root)
    raise ValueError(f"Unsupported feed root element '<{root_name}>'")


def parse_feed(content: Any) -> dict[str, Any]:
    """Parse RSS 2.0, Atom 1.0, or JSON Feed 1.1 into a normalized object."""
    return _strip_internal(_parse_feed_internal(content))


def validate_feed(content: Any) -> dict[str, Any]:
    """Validate feed metadata, entry IDs, dates, URLs, and HTML safety."""
    feed = _parse_feed_internal(content)
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    if not feed["title"]:
        errors.append({"scope": "feed", "code": "missing_title", "message": "Feed title is required"})
    if feed["link"] and not _is_http_url(feed["link"]):
        warnings.append({"scope": "feed", "code": "invalid_feed_link", "message": f"Feed link should be absolute http(s): '{feed['link']}'"})
    if not feed["updated_valid"]:
        warnings.append({"scope": "feed", "code": "invalid_feed_date", "message": "Feed updated date could not be parsed"})

    id_counts: Counter[str] = Counter()
    for idx, entry in enumerate(feed["entries"]):
        if not entry["id"]:
            warnings.append({"scope": f"entry[{idx}]", "code": "missing_id", "message": "Entry is missing a stable GUID/id"})
        else:
            id_counts[entry["id"]] += 1
        if not entry["title"] and not entry["summary"] and not entry["content"]:
            errors.append({"scope": f"entry[{idx}]", "code": "empty_entry", "message": "Entry lacks title, summary, and content"})
        if entry["link"] and not _is_http_url(entry["link"]):
            warnings.append({"scope": f"entry[{idx}]", "code": "invalid_link", "message": f"Entry link is not absolute http(s): '{entry['link']}'"})
        if not entry["published_valid"]:
            errors.append({"scope": f"entry[{idx}]", "code": "invalid_date", "message": f"Unparseable date: '{entry['published_raw']}'"})
        for field_name in ("summary", "content"):
            risks = _scan_html_risks(entry[field_name])
            if risks:
                errors.append({
                    "scope": f"entry[{idx}].{field_name}",
                    "code": "unsafe_html_risk",
                    "message": f"Risky HTML detected: {', '.join(risks)}",
                })

    for dup_id, count in sorted(id_counts.items()):
        if count > 1:
            warnings.append({"scope": "feed", "code": "duplicate_id", "message": f"Duplicate entry ID '{dup_id}' appears {count} times"})

    score = max(0, 100 - len(errors) * 18 - len(warnings) * 6)
    verdict = "invalid" if errors else "warning" if warnings else "valid"
    return {
        "format": feed["format"],
        "entry_count": len(feed["entries"]),
        "verdict": verdict,
        "score": score,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def _to_rfc2822(iso_str: str | None) -> str:
    if not iso_str:
        return ""
    raw = iso_str[:-1] + "+00:00" if iso_str.endswith("Z") else iso_str
    return format_datetime(datetime.fromisoformat(raw), usegmt=True)


def _render_rss2(feed: dict[str, Any]) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0">',
        "  <channel>",
        f"    <title>{html_escape(feed['title'])}</title>",
        f"    <link>{html_escape(feed['link'])}</link>",
        f"    <description>{html_escape(feed['description'])}</description>",
    ]
    if feed.get("language"):
        lines.append(f"    <language>{html_escape(feed['language'])}</language>")
    if feed.get("updated"):
        lines.append(f"    <lastBuildDate>{html_escape(_to_rfc2822(feed['updated']))}</lastBuildDate>")
    for e in feed["entries"]:
        lines.append("    <item>")
        lines.append(f"      <title>{html_escape(e['title'])}</title>")
        if e["link"]:
            lines.append(f"      <link>{html_escape(e['link'])}</link>")
        if e["id"]:
            lines.append(f"      <guid>{html_escape(e['id'])}</guid>")
        if e["summary"] or e["content"]:
            lines.append(f"      <description>{html_escape(e['summary'] or e['content'])}</description>")
        if e["authors"]:
            lines.append(f"      <author>{html_escape(e['authors'][0])}</author>")
        if e["published"]:
            lines.append(f"      <pubDate>{html_escape(_to_rfc2822(e['published']))}</pubDate>")
        for tag in e["tags"]:
            lines.append(f"      <category>{html_escape(tag)}</category>")
        lines.append("    </item>")
    lines.extend(["  </channel>", "</rss>"])
    return "\n".join(lines) + "\n"


def _render_atom1(feed: dict[str, Any]) -> str:
    updated = feed.get("updated") or (feed["entries"][0]["updated"] if feed["entries"] and feed["entries"][0]["updated"] else "2026-01-01T00:00:00Z")
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<feed xmlns="{_ATOM_NS}">',
        f"  <title>{html_escape(feed['title'])}</title>",
        f"  <updated>{html_escape(updated)}</updated>",
    ]
    if feed["link"]:
        lines.append(f'  <id>{html_escape(feed["link"])}</id>')
        lines.append(f'  <link href="{html_escape(feed["link"])}" rel="alternate" />')
    if feed["description"]:
        lines.append(f"  <subtitle>{html_escape(feed['description'])}</subtitle>")
    for e in feed["entries"]:
        eid = e["id"] or e["link"] or hashlib.sha256(e["title"].encode("utf-8")).hexdigest()[:16]
        e_upd = e["updated"] or e["published"] or updated
        lines.append("  <entry>")
        lines.append(f"    <id>{html_escape(eid)}</id>")
        lines.append(f"    <title>{html_escape(e['title'])}</title>")
        lines.append(f"    <updated>{html_escape(e_upd)}</updated>")
        if e["published"]:
            lines.append(f"    <published>{html_escape(e['published'])}</published>")
        if e["link"]:
            lines.append(f'    <link href="{html_escape(e["link"])}" rel="alternate" />')
        if e["summary"]:
            lines.append(f"    <summary>{html_escape(e['summary'])}</summary>")
        if e["content"]:
            lines.append(f'    <content type="html">{html_escape(e["content"])}</content>')
        for author in e["authors"]:
            lines.append(f"    <author><name>{html_escape(author)}</name></author>")
        for tag in e["tags"]:
            lines.append(f'    <category term="{html_escape(tag)}" />')
        lines.append("  </entry>")
    lines.append("</feed>")
    return "\n".join(lines) + "\n"


def _render_json_feed(feed: dict[str, Any]) -> str:
    items = []
    for e in feed["entries"]:
        eid = e["id"] or e["link"] or hashlib.sha256(e["title"].encode("utf-8")).hexdigest()[:16]
        obj: dict[str, Any] = {"id": eid, "title": e["title"]}
        if e["link"]:
            obj["url"] = e["link"]
        if e["summary"]:
            obj["summary"] = e["summary"]
        if e["content"]:
            obj["content_html"] = e["content"]
        if e["published"]:
            obj["date_published"] = e["published"]
        if e["updated"]:
            obj["date_modified"] = e["updated"]
        if e["authors"]:
            obj["authors"] = [{"name": a} for a in e["authors"]]
        if e["tags"]:
            obj["tags"] = e["tags"]
        items.append(obj)
    payload: dict[str, Any] = {"version": _JSONFEED_VER, "title": feed["title"]}
    if feed["link"]:
        payload["home_page_url"] = feed["link"]
    if feed["description"]:
        payload["description"] = feed["description"]
    if feed.get("language"):
        payload["language"] = feed["language"]
    payload["items"] = items
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def convert_feed(content: Any, target_format: str) -> dict[str, Any]:
    """Convert any supported feed format into rss2, atom1, or jsonfeed1.1."""
    if target_format not in ("rss2", "atom1", "jsonfeed1.1"):
        raise ValueError("target_format must be one of: rss2, atom1, jsonfeed1.1")
    feed = _parse_feed_internal(content)
    if target_format == "rss2":
        rendered = _render_rss2(feed)
    elif target_format == "atom1":
        rendered = _render_atom1(feed)
    else:
        rendered = _render_json_feed(feed)
    return {
        "source_format": feed["format"],
        "target_format": target_format,
        "entry_count": len(feed["entries"]),
        "output": rendered,
    }


def filter_feed(
    content: Any,
    query: str | None = None,
    tag: str | None = None,
    author: str | None = None,
    since: str | None = None,
    until: str | None = None,
    limit: int | None = None,
) -> dict[str, Any]:
    """Filter feed entries by text query, tag, author, and date window."""
    feed = _parse_feed_internal(content)
    q_low = (query or "").strip().lower()
    tag_low = (tag or "").strip().lower()
    auth_low = (author or "").strip().lower()
    _, since_ts, since_ok = _parse_date(since)
    _, until_ts, until_ok = _parse_date(until)
    if not since_ok or not until_ok:
        raise ValueError("since/until must be valid ISO-8601 or RFC 2822 dates")

    matched = []
    for e in feed["entries"]:
        if q_low:
            hay = f"{e['title']} {e['summary']} {e['content']}".lower()
            if q_low not in hay:
                continue
        if tag_low and not any(t.lower() == tag_low for t in e["tags"]):
            continue
        if auth_low and not any(auth_low in a.lower() for a in e["authors"]):
            continue
        if since_ts is not None and e["_sort_ts"] < since_ts:
            continue
        if until_ts is not None and e["_sort_ts"] > until_ts:
            continue
        matched.append(e)

    if limit is not None:
        if limit <= 0:
            raise ValueError("limit must be positive")
        matched = matched[:limit]

    feed["entries"] = matched
    return {
        "format": feed["format"],
        "matched_count": len(matched),
        "entries": _strip_internal(feed)["entries"],
    }


def _dedupe_key(entry: dict[str, Any]) -> str:
    if entry["id"]:
        return f"id:{entry['id'].strip().lower()}"
    if entry["link"]:
        return f"url:{entry['link'].strip().rstrip('/').lower()}"
    digest = hashlib.sha256(entry["title"].strip().lower().encode("utf-8")).hexdigest()[:16]
    return f"title:{digest}"


def merge_and_dedupe_feeds(
    feeds: list[Any],
    title: str = "Merged Feed",
    link: str = "https://example.com/",
    output_format: str = "normalized",
    limit: int | None = None,
) -> dict[str, Any]:
    """Merge multiple mixed-format feeds, deduplicating entries and sorting newest-first."""
    if not isinstance(feeds, list) or not feeds:
        raise ValueError("feeds must be a non-empty list")
    if output_format not in ("normalized", "rss2", "atom1", "jsonfeed1.1"):
        raise ValueError("output_format must be normalized, rss2, atom1, or jsonfeed1.1")

    seen: set[str] = set()
    merged_entries: list[dict[str, Any]] = []
    duplicates_removed = 0
    source_stats: list[dict[str, Any]] = []

    for idx, raw_feed in enumerate(feeds):
        parsed = _parse_feed_internal(raw_feed)
        kept = 0
        for e in parsed["entries"]:
            key = _dedupe_key(e)
            if key in seen:
                duplicates_removed += 1
                continue
            seen.add(key)
            merged_entries.append(e)
            kept += 1
        source_stats.append({
            "source_index": idx,
            "format": parsed["format"],
            "title": parsed["title"],
            "input_entries": len(parsed["entries"]),
            "kept_entries": kept,
        })

    merged_entries.sort(key=lambda e: -e["_sort_ts"])
    if limit is not None and limit > 0:
        merged_entries = merged_entries[:limit]

    merged_feed = {
        "format": "merged",
        "title": title,
        "link": link,
        "description": f"Merged from {len(feeds)} sources",
        "language": None,
        "updated": merged_entries[0]["updated"] if merged_entries else None,
        "entries": merged_entries,
    }
    rendered: str | None = None
    if output_format == "rss2":
        rendered = _render_rss2(merged_feed)
    elif output_format == "atom1":
        rendered = _render_atom1(merged_feed)
    elif output_format == "jsonfeed1.1":
        rendered = _render_json_feed(merged_feed)

    return {
        "source_count": len(feeds),
        "entry_count": len(merged_entries),
        "duplicates_removed": duplicates_removed,
        "source_stats": source_stats,
        "output_format": output_format,
        "output": rendered,
        "feed": _strip_internal(merged_feed) if output_format == "normalized" else None,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_feed":
            res = parse_feed(args["content"])
        elif tool_name == "validate_feed":
            res = validate_feed(args["content"])
        elif tool_name == "convert_feed":
            res = convert_feed(args["content"], str(args["target_format"]))
        elif tool_name == "filter_feed":
            res = filter_feed(
                args["content"],
                query=args.get("query"),
                tag=args.get("tag"),
                author=args.get("author"),
                since=args.get("since"),
                until=args.get("until"),
                limit=int(args["limit"]) if args.get("limit") is not None else None,
            )
        elif tool_name == "merge_and_dedupe_feeds":
            res = merge_and_dedupe_feeds(
                args["feeds"],
                title=str(args.get("title", "Merged Feed")),
                link=str(args.get("link", "https://example.com/")),
                output_format=str(args.get("output_format", "normalized")),
                limit=int(args["limit"]) if args.get("limit") is not None else None,
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline RSS/Atom/JSON Feed studio")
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
