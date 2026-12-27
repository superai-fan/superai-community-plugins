"""Keep-a-Changelog to Atom/JSON Feed Engine (变更日志转 Atom 与 JSON Feed 编译器).

Pure Python 3.12 standard-library plugin providing:
- Keep-a-Changelog Markdown parsing
- Valid Atom 1.0 XML generation with RFC 3339 timestamps
- Valid JSON Feed 1.1 generation with HTML and plain-text bodies
- Per-release and global category statistics summarization
"""

from __future__ import annotations

import argparse
from collections import Counter
import html
import json
import re
import sys
from typing import Any
import xml.etree.ElementTree as ET

PLUGIN_ID = "superai-changelog-rss-gen"

_DEFAULT_HOME_URL = "https://releases.example.com"
_CANONICAL_CATS = ("Added", "Changed", "Deprecated", "Removed", "Fixed", "Security")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_changelog_releases",
        "description": "Parse Keep-a-Changelog Markdown into structured releases and categories.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "include_unreleased": {"type": "boolean", "default": False},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "render_atom_feed",
        "description": "Compile Keep-a-Changelog Markdown into a valid Atom 1.0 XML feed.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "feed_title": {"type": "string", "default": "Product Releases"},
                "home_url": {"type": "string", "default": _DEFAULT_HOME_URL},
                "author_name": {"type": "string", "default": "Release Team"},
                "max_entries": {"type": "integer", "default": 20},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "render_json_feed",
        "description": "Compile Keep-a-Changelog Markdown into a JSON Feed 1.1 document.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "feed_title": {"type": "string", "default": "Product Releases"},
                "home_url": {"type": "string", "default": _DEFAULT_HOME_URL},
                "author_name": {"type": "string", "default": "Release Team"},
                "max_entries": {"type": "integer", "default": 20},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "summarize_changelog_stats",
        "description": "Compute per-release and global entry counts across changelog categories.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
]


def _safe_base_url(raw: str | None) -> str:
    cand = (raw or "").strip()
    if cand.startswith(("https://", "http://")):
        return cand.rstrip("/")
    return _DEFAULT_HOME_URL


def _to_rfc3339(raw_date: str) -> str:
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", raw_date.strip())
    if m:
        return f"{m.group(1)}T00:00:00Z"
    return "2026-01-01T00:00:00Z"


def _slug(version: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "-", version.strip().lower()).strip("-") or "release"


def parse_changelog_releases(
    markdown: str,
    include_unreleased: bool = False,
) -> dict[str, Any]:
    """Parse Keep-a-Changelog Markdown into structured release dictionaries."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")

    releases: list[dict[str, Any]] = []
    cur_rel: dict[str, Any] | None = None
    cur_cat: str | None = None

    for raw in markdown.replace("\r\n", "\n").splitlines():
        s = raw.strip()
        m_rel = re.match(r"^##\s+\[?([^\]\s]+)\]?(?:\s*[-–—]\s*(\S+))?", s)
        if m_rel:
            ver = m_rel.group(1).strip()
            dt = (m_rel.group(2) or "").strip()
            cur_rel = {"version": ver, "date": dt, "categories": {}}
            if include_unreleased or ver.lower() != "unreleased":
                releases.append(cur_rel)
            else:
                cur_rel = None
            cur_cat = None
            continue
        if cur_rel is None:
            continue
        m_cat = re.match(r"^###\s+(.+?)\s*$", s)
        if m_cat:
            c = m_cat.group(1).strip()
            canon = next((x for x in _CANONICAL_CATS if x.lower() == c.lower()), c)
            cur_cat = canon
            cur_rel["categories"].setdefault(cur_cat, [])
            continue
        m_item = re.match(r"^[-*+]\s+(.+)$", s)
        if m_item:
            ck = cur_cat or "Changed"
            cur_rel["categories"].setdefault(ck, []).append(m_item.group(1).strip())

    return {
        "release_count": len(releases),
        "releases": releases,
    }


def _release_to_text_and_html(rel: dict[str, Any]) -> tuple[str, str]:
    txt_parts: list[str] = []
    html_parts: list[str] = []
    for cat, items in rel["categories"].items():
        if not items:
            continue
        txt_parts.append(f"{cat}:")
        html_parts.append(f"<h3>{html.escape(cat)}</h3><ul>")
        for it in items:
            txt_parts.append(f"- {it}")
            html_parts.append(f"<li>{html.escape(it)}</li>")
        html_parts.append("</ul>")
    return "\n".join(txt_parts), "".join(html_parts)


def render_atom_feed(
    markdown: str,
    feed_title: str = "Product Releases",
    home_url: str = _DEFAULT_HOME_URL,
    author_name: str = "Release Team",
    max_entries: int = 20,
) -> dict[str, Any]:
    """Compile Keep-a-Changelog Markdown into a valid Atom 1.0 XML feed."""
    if max_entries <= 0:
        raise ValueError("max_entries must be positive")
    base = _safe_base_url(home_url)
    parsed = parse_changelog_releases(markdown, include_unreleased=False)
    releases = parsed["releases"][:max_entries]

    ns = "http://www.w3.org/2005/Atom"
    ET.register_namespace("", ns)
    feed = ET.Element(f"{{{ns}}}feed")

    ET.SubElement(feed, f"{{{ns}}}id").text = f"{base}/feed.atom"
    ET.SubElement(feed, f"{{{ns}}}title").text = feed_title
    latest_ts = _to_rfc3339(releases[0]["date"]) if releases else "2026-01-01T00:00:00Z"
    ET.SubElement(feed, f"{{{ns}}}updated").text = latest_ts
    ET.SubElement(feed, f"{{{ns}}}link", {"rel": "alternate", "href": base})
    ET.SubElement(feed, f"{{{ns}}}link", {"rel": "self", "href": f"{base}/feed.atom"})
    author = ET.SubElement(feed, f"{{{ns}}}author")
    ET.SubElement(author, f"{{{ns}}}name").text = author_name

    for rel in releases:
        ver = rel["version"]
        entry_url = f"{base}/releases/{_slug(ver)}"
        _, body_html = _release_to_text_and_html(rel)
        entry = ET.SubElement(feed, f"{{{ns}}}entry")
        ET.SubElement(entry, f"{{{ns}}}id").text = entry_url
        ET.SubElement(entry, f"{{{ns}}}title").text = f"{feed_title} v{ver.lstrip('vV')}"
        ET.SubElement(entry, f"{{{ns}}}updated").text = _to_rfc3339(rel["date"])
        ET.SubElement(entry, f"{{{ns}}}link", {"rel": "alternate", "href": entry_url})
        content_el = ET.SubElement(entry, f"{{{ns}}}content", {"type": "html"})
        content_el.text = body_html

    xml_str = '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(feed, encoding="unicode")
    return {
        "content_type": "application/atom+xml",
        "entry_count": len(releases),
        "xml_bytes": len(xml_str.encode("utf-8")),
        "xml": xml_str,
    }


def render_json_feed(
    markdown: str,
    feed_title: str = "Product Releases",
    home_url: str = _DEFAULT_HOME_URL,
    author_name: str = "Release Team",
    max_entries: int = 20,
) -> dict[str, Any]:
    """Compile Keep-a-Changelog Markdown into a valid JSON Feed 1.1 payload."""
    if max_entries <= 0:
        raise ValueError("max_entries must be positive")
    base = _safe_base_url(home_url)
    parsed = parse_changelog_releases(markdown, include_unreleased=False)
    releases = parsed["releases"][:max_entries]

    items: list[dict[str, Any]] = []
    for rel in releases:
        ver = rel["version"]
        entry_url = f"{base}/releases/{_slug(ver)}"
        body_txt, body_html = _release_to_text_and_html(rel)
        items.append(
            {
                "id": entry_url,
                "url": entry_url,
                "title": f"{feed_title} v{ver.lstrip('vV')}",
                "content_text": body_txt,
                "content_html": body_html,
                "date_published": _to_rfc3339(rel["date"]),
                "tags": sorted(rel["categories"].keys()),
                "authors": [{"name": author_name}],
            }
        )

    feed_obj = {
        "version": "https://jsonfeed.org/version/1.1",
        "title": feed_title,
        "home_page_url": base,
        "feed_url": f"{base}/feed.json",
        "authors": [{"name": author_name}],
        "items": items,
    }
    return {
        "content_type": "application/feed+json",
        "entry_count": len(items),
        "feed": feed_obj,
        "json": json.dumps(feed_obj, ensure_ascii=False, indent=2),
    }


def summarize_changelog_stats(markdown: str) -> dict[str, Any]:
    """Compute per-release and global entry counts across changelog categories."""
    parsed = parse_changelog_releases(markdown, include_unreleased=True)
    global_counts: Counter[str] = Counter()
    per_release: list[dict[str, Any]] = []

    for rel in parsed["releases"]:
        cat_counts = {k: len(v) for k, v in rel["categories"].items()}
        for k, cnt in cat_counts.items():
            global_counts[k] += cnt
        per_release.append(
            {
                "version": rel["version"],
                "date": rel["date"],
                "total_entries": sum(cat_counts.values()),
                "categories": cat_counts,
            }
        )

    return {
        "release_count": len(per_release),
        "total_entries": sum(global_counts.values()),
        "category_totals": dict(global_counts),
        "releases": per_release,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "parse_changelog_releases":
        return parse_changelog_releases(
            markdown=args.get("markdown", ""),
            include_unreleased=bool(args.get("include_unreleased", False)),
        )
    if name == "render_atom_feed":
        return render_atom_feed(
            markdown=args.get("markdown", ""),
            feed_title=args.get("feed_title", "Product Releases"),
            home_url=args.get("home_url", _DEFAULT_HOME_URL),
            author_name=args.get("author_name", "Release Team"),
            max_entries=int(args.get("max_entries", 20)),
        )
    if name == "render_json_feed":
        return render_json_feed(
            markdown=args.get("markdown", ""),
            feed_title=args.get("feed_title", "Product Releases"),
            home_url=args.get("home_url", _DEFAULT_HOME_URL),
            author_name=args.get("author_name", "Release Team"),
            max_entries=int(args.get("max_entries", 20)),
        )
    if name == "summarize_changelog_stats":
        return summarize_changelog_stats(markdown=args.get("markdown", ""))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Keep-a-Changelog to Atom/JSON Feed Engine CLI")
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
