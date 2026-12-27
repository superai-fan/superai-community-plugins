"""Offline multi-show podcast RSS XML aggregator, deduplicator, and enclosure QA."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime
import json
import re
import sys
from typing import Any
from urllib.parse import urlsplit, urlunsplit
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape, quoteattr

PLUGIN_ID = "superai-podcast-rss-merge"

_ALLOWED_AUDIO_MIMES = {
    "audio/mpeg",
    "audio/mp4",
    "audio/x-m4a",
    "audio/aac",
    "audio/ogg",
    "audio/opus",
    "audio/wav",
    "audio/x-wav",
    "audio/flac",
}

_RFC2606_SUFFIXES = (".example", ".invalid", ".localhost", ".test")
_RFC2606_DOMAINS = {"example.com", "example.net", "example.org"}
_ITUNES_NS = "http://www.itunes.com/dtds/podcast-1.0.dtd"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "merge_podcast_feeds",
        "description": "Merge multiple podcast RSS XML feeds into one chronological master RSS 2.0 feed with show-prefix tagging and GUID/enclosure deduplication.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "feeds": {
                    "type": "array",
                    "description": "List of feed objects containing xml_content and optional show_name.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "show_name": {"type": "string"},
                            "xml_content": {"type": "string"},
                        },
                        "required": ["xml_content"],
                    },
                },
                "master_title": {"type": "string", "default": "Merged Podcast Feed"},
                "master_link": {"type": "string", "default": "https://example.org/podcast"},
                "master_description": {
                    "type": "string",
                    "default": "Chronological multi-show podcast feed.",
                },
                "master_language": {"type": "string", "default": "en"},
                "prefix_titles": {"type": "boolean", "default": True},
                "dedupe_by": {
                    "type": "string",
                    "enum": ["guid_or_url", "guid", "url", "none"],
                    "default": "guid_or_url",
                },
                "max_items": {"type": "integer", "minimum": 1, "default": 500},
            },
            "required": ["feeds"],
        },
    },
    {
        "name": "dedupe_feed_episodes",
        "description": "Detect and remove duplicate episodes across multiple podcast RSS feeds by GUID or normalized enclosure URL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "feeds": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "show_name": {"type": "string"},
                            "xml_content": {"type": "string"},
                        },
                        "required": ["xml_content"],
                    },
                },
                "strategy": {
                    "type": "string",
                    "enum": ["guid_or_url", "guid", "url"],
                    "default": "guid_or_url",
                },
            },
            "required": ["feeds"],
        },
    },
    {
        "name": "summarize_multi_feed_stats",
        "description": "Summarize per-show episode counts, total duration, duplicate counts, and publication date ranges across podcast feeds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "feeds": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "show_name": {"type": "string"},
                            "xml_content": {"type": "string"},
                        },
                        "required": ["xml_content"],
                    },
                },
            },
            "required": ["feeds"],
        },
    },
    {
        "name": "audit_enclosure_links",
        "description": "Validate podcast episode enclosure URLs, MIME types, and byte lengths across all feeds without making network calls.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "feeds": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "show_name": {"type": "string"},
                            "xml_content": {"type": "string"},
                        },
                        "required": ["xml_content"],
                    },
                },
                "require_https": {"type": "boolean", "default": True},
                "require_rfc2606_only": {"type": "boolean", "default": False},
            },
            "required": ["feeds"],
        },
    },
]


def _local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1].lower()
    return tag.lower()


def _child_text(parent: ET.Element, target_names: tuple[str, ...]) -> str:
    names = {n.lower() for n in target_names}
    for child in parent:
        if _local_tag(child.tag) in names and child.text is not None:
            text = child.text.strip()
            if text:
                return text
    return ""


def _child_element(parent: ET.Element, target_name: str) -> ET.Element | None:
    target = target_name.lower()
    for child in parent:
        if _local_tag(child.tag) == target:
            return child
    return None


def _reject_unsafe_xml(xml_content: str) -> None:
    if not isinstance(xml_content, str) or not xml_content.strip():
        raise ValueError("xml_content must be a non-empty string.")
    if re.search(r"<!\s*(DOCTYPE|ENTITY)\b", xml_content, flags=re.IGNORECASE):
        raise ValueError("Unsafe XML declaration (DOCTYPE/ENTITY) is forbidden.")


def _parse_pubdate(raw: str) -> datetime | None:
    text = raw.strip()
    if not text:
        return None
    try:
        dt = parsedate_to_datetime(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (TypeError, ValueError):
        pass
    iso_candidate = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        dt = datetime.fromisoformat(iso_candidate)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _parse_duration_seconds(raw: str) -> int:
    text = raw.strip()
    if not text:
        return 0
    if text.isdigit():
        return int(text)
    parts = text.split(":")
    if all(p.isdigit() for p in parts) and 2 <= len(parts) <= 3:
        nums = [int(p) for p in parts]
        if len(nums) == 2:
            return nums[0] * 60 + nums[1]
        return nums[0] * 3600 + nums[1] * 60 + nums[2]
    return 0


def _format_duration_hms(total_seconds: int) -> str:
    sec = max(0, int(total_seconds))
    hours, rem = divmod(sec, 3600)
    minutes, seconds = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def _normalize_url(raw_url: str) -> str:
    trimmed = raw_url.strip()
    if not trimmed:
        return ""
    parsed = urlsplit(trimmed)
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path
    return urlunsplit((scheme, netloc, path, "", ""))


def _is_rfc2606_host(hostname: str) -> bool:
    host = (hostname or "").lower().rstrip(".")
    if host in _RFC2606_DOMAINS:
        return True
    return any(host.endswith(suffix) for suffix in _RFC2606_SUFFIXES)


def _parse_single_feed(feed_obj: dict[str, Any], index: int) -> dict[str, Any]:
    if not isinstance(feed_obj, dict):
        raise ValueError(f"feeds[{index}] must be an object.")
    xml_content = feed_obj.get("xml_content", "")
    _reject_unsafe_xml(xml_content)
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as exc:
        raise ValueError(f"feeds[{index}] contains invalid XML: {exc}") from exc

    channel = _child_element(root, "channel")
    if channel is None:
        raise ValueError(f"feeds[{index}] is missing an RSS <channel> element.")

    feed_title = _child_text(channel, ("title",)) or f"Show {index + 1}"
    show_override = str(feed_obj.get("show_name") or "").strip()
    show_name = show_override or feed_title
    feed_link = _child_text(channel, ("link",))
    episodes: list[dict[str, Any]] = []

    for child in channel:
        if _local_tag(child.tag) != "item":
            continue
        title = _child_text(child, ("title",)) or "(Untitled Episode)"
        guid = _child_text(child, ("guid",))
        link = _child_text(child, ("link",))
        description = _child_text(child, ("description", "summary"))
        pubdate_raw = _child_text(child, ("pubDate", "published"))
        pubdate_dt = _parse_pubdate(pubdate_raw)
        duration_raw = _child_text(child, ("duration",))
        duration_sec = _parse_duration_seconds(duration_raw)
        enclosure_el = _child_element(child, "enclosure")
        enclosure_url = ""
        enclosure_type = ""
        enclosure_length = ""
        if enclosure_el is not None:
            enclosure_url = (enclosure_el.attrib.get("url") or "").strip()
            enclosure_type = (enclosure_el.attrib.get("type") or "").strip().lower()
            enclosure_length = (enclosure_el.attrib.get("length") or "").strip()
        episodes.append(
            {
                "show_name": show_name,
                "feed_index": index,
                "title": title,
                "guid": guid,
                "link": link,
                "description": description,
                "pubdate_raw": pubdate_raw,
                "pubdate_dt": pubdate_dt,
                "pubdate_iso": pubdate_dt.isoformat() if pubdate_dt else "",
                "duration_seconds": duration_sec,
                "enclosure_url": enclosure_url,
                "enclosure_url_norm": _normalize_url(enclosure_url),
                "enclosure_type": enclosure_type,
                "enclosure_length": enclosure_length,
            }
        )

    return {
        "show_name": show_name,
        "feed_title": feed_title,
        "feed_link": feed_link,
        "feed_index": index,
        "episodes": episodes,
    }


def _parse_feeds(feeds: Any) -> list[dict[str, Any]]:
    if not isinstance(feeds, list):
        raise ValueError("feeds must be a list of feed objects.")
    return [_parse_single_feed(item, idx) for idx, item in enumerate(feeds)]


def _dedupe_episodes(
    episodes: list[dict[str, Any]],
    strategy: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if strategy not in {"guid_or_url", "guid", "url", "none"}:
        raise ValueError(f"Unsupported dedupe strategy: {strategy}")
    if strategy == "none":
        return list(episodes), []

    seen_guids: dict[str, dict[str, Any]] = {}
    seen_urls: dict[str, dict[str, Any]] = {}
    kept: list[dict[str, Any]] = []
    duplicates: list[dict[str, Any]] = []

    for ep in episodes:
        guid_key = ep["guid"].strip().lower()
        url_key = ep["enclosure_url_norm"]
        reason = ""
        matched_show = ""
        if strategy in {"guid_or_url", "guid"} and guid_key:
            if guid_key in seen_guids:
                reason = "duplicate_guid"
                matched_show = seen_guids[guid_key]["show_name"]
        if not reason and strategy in {"guid_or_url", "url"} and url_key:
            if url_key in seen_urls:
                reason = "duplicate_enclosure_url"
                matched_show = seen_urls[url_key]["show_name"]
        if reason:
            duplicates.append(
                {
                    "reason": reason,
                    "show_name": ep["show_name"],
                    "title": ep["title"],
                    "guid": ep["guid"],
                    "enclosure_url": ep["enclosure_url"],
                    "matched_show": matched_show,
                }
            )
            continue
        if guid_key:
            seen_guids[guid_key] = ep
        if url_key:
            seen_urls[url_key] = ep
        kept.append(ep)

    return kept, duplicates


def _sort_episodes_newest_first(episodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def sort_key(ep: dict[str, Any]) -> tuple[int, float, int]:
        dt = ep["pubdate_dt"]
        if dt is None:
            return (0, 0.0, -ep["feed_index"])
        return (1, dt.timestamp(), -ep["feed_index"])

    return sorted(episodes, key=sort_key, reverse=True)


def _format_tagged_title(show_name: str, title: str, prefix_titles: bool) -> str:
    if not prefix_titles:
        return title
    prefix = f"[{show_name}]"
    if title.startswith(prefix):
        return title
    return f"{prefix} {title}"


def _build_master_rss_xml(
    episodes: list[dict[str, Any]],
    master_title: str,
    master_link: str,
    master_description: str,
    master_language: str,
    prefix_titles: bool,
) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<rss version="2.0" xmlns:itunes="{_ITUNES_NS}">',
        "  <channel>",
        f"    <title>{escape(master_title)}</title>",
        f"    <link>{escape(master_link)}</link>",
        f"    <description>{escape(master_description)}</description>",
        f"    <language>{escape(master_language)}</language>",
    ]
    for ep in episodes:
        item_title = _format_tagged_title(ep["show_name"], ep["title"], prefix_titles)
        lines.append("    <item>")
        lines.append(f"      <title>{escape(item_title)}</title>")
        if ep["link"]:
            lines.append(f"      <link>{escape(ep['link'])}</link>")
        if ep["description"]:
            lines.append(f"      <description>{escape(ep['description'])}</description>")
        guid_val = ep["guid"] or ep["enclosure_url_norm"] or item_title
        lines.append(f'      <guid isPermaLink="false">{escape(guid_val)}</guid>')
        if ep["pubdate_dt"] is not None:
            lines.append(f"      <pubDate>{escape(format_datetime(ep['pubdate_dt'], usegmt=True))}</pubDate>")
        elif ep["pubdate_raw"]:
            lines.append(f"      <pubDate>{escape(ep['pubdate_raw'])}</pubDate>")
        if ep["duration_seconds"] > 0:
            lines.append(f"      <itunes:duration>{ep['duration_seconds']}</itunes:duration>")
        if ep["enclosure_url"]:
            length_attr = ep["enclosure_length"] if ep["enclosure_length"].isdigit() else "0"
            mime_attr = ep["enclosure_type"] or "audio/mpeg"
            lines.append(
                "      <enclosure "
                f"url={quoteattr(ep['enclosure_url'])} "
                f"length={quoteattr(length_attr)} "
                f"type={quoteattr(mime_attr)} />"
            )
        lines.append("    </item>")
    lines.append("  </channel>")
    lines.append("</rss>")
    return "\n".join(lines) + "\n"


def _strip_dt(ep: dict[str, Any]) -> dict[str, Any]:
    return {
        "show_name": ep["show_name"],
        "title": ep["title"],
        "guid": ep["guid"],
        "enclosure_url": ep["enclosure_url"],
        "enclosure_type": ep["enclosure_type"],
        "enclosure_length": ep["enclosure_length"],
        "pubdate_iso": ep["pubdate_iso"],
        "duration_seconds": ep["duration_seconds"],
    }


def merge_podcast_feeds(
    feeds: list[dict[str, Any]],
    master_title: str = "Merged Podcast Feed",
    master_link: str = "https://example.org/podcast",
    master_description: str = "Chronological multi-show podcast feed.",
    master_language: str = "en",
    prefix_titles: bool = True,
    dedupe_by: str = "guid_or_url",
    max_items: int = 500,
) -> dict[str, Any]:
    """Merge multiple podcast RSS XML feeds chronologically with prefixing and dedup."""
    if not isinstance(max_items, int) or max_items < 1:
        raise ValueError("max_items must be a positive integer.")
    parsed_feeds = _parse_feeds(feeds)
    all_episodes = [ep for feed in parsed_feeds for ep in feed["episodes"]]
    sorted_all = _sort_episodes_newest_first(all_episodes)
    kept, duplicates = _dedupe_episodes(sorted_all, dedupe_by)
    truncated = len(kept) > max_items
    final_items = kept[:max_items]
    merged_xml = _build_master_rss_xml(
        episodes=final_items,
        master_title=master_title,
        master_link=master_link,
        master_description=master_description,
        master_language=master_language,
        prefix_titles=prefix_titles,
    )
    return {
        "feed_count": len(parsed_feeds),
        "input_episode_count": len(all_episodes),
        "merged_episode_count": len(final_items),
        "duplicate_count": len(duplicates),
        "truncated": truncated,
        "duplicates": duplicates,
        "episodes": [
            {
                **_strip_dt(ep),
                "merged_title": _format_tagged_title(ep["show_name"], ep["title"], prefix_titles),
            }
            for ep in final_items
        ],
        "merged_xml": merged_xml,
    }


def dedupe_feed_episodes(
    feeds: list[dict[str, Any]],
    strategy: str = "guid_or_url",
) -> dict[str, Any]:
    """Find and remove duplicate episodes across feeds by GUID or enclosure URL."""
    if strategy not in {"guid_or_url", "guid", "url"}:
        raise ValueError(f"Unsupported dedupe strategy: {strategy}")
    parsed_feeds = _parse_feeds(feeds)
    all_episodes = [ep for feed in parsed_feeds for ep in feed["episodes"]]
    kept, duplicates = _dedupe_episodes(all_episodes, strategy)
    return {
        "strategy": strategy,
        "total_scanned": len(all_episodes),
        "unique_count": len(kept),
        "duplicate_count": len(duplicates),
        "duplicates": duplicates,
        "kept_episodes": [_strip_dt(ep) for ep in kept],
    }


def summarize_multi_feed_stats(feeds: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize per-show episode counts, durations, duplicates, and date spans."""
    parsed_feeds = _parse_feeds(feeds)
    all_episodes = [ep for feed in parsed_feeds for ep in feed["episodes"]]
    _, duplicates = _dedupe_episodes(all_episodes, "guid_or_url")

    per_show: list[dict[str, Any]] = []
    total_duration = 0
    for feed in parsed_feeds:
        eps = feed["episodes"]
        show_dur = sum(ep["duration_seconds"] for ep in eps)
        total_duration += show_dur
        dated = sorted(ep["pubdate_dt"] for ep in eps if ep["pubdate_dt"] is not None)
        per_show.append(
            {
                "show_name": feed["show_name"],
                "episode_count": len(eps),
                "total_duration_seconds": show_dur,
                "total_duration_hms": _format_duration_hms(show_dur),
                "earliest_pubdate": dated[0].isoformat() if dated else "",
                "latest_pubdate": dated[-1].isoformat() if dated else "",
                "with_enclosure_count": sum(1 for ep in eps if ep["enclosure_url"]),
            }
        )

    all_dates = sorted(ep["pubdate_dt"] for ep in all_episodes if ep["pubdate_dt"] is not None)
    return {
        "feed_count": len(parsed_feeds),
        "total_episodes": len(all_episodes),
        "unique_episodes": len(all_episodes) - len(duplicates),
        "duplicate_count": len(duplicates),
        "total_duration_seconds": total_duration,
        "total_duration_hms": _format_duration_hms(total_duration),
        "earliest_pubdate": all_dates[0].isoformat() if all_dates else "",
        "latest_pubdate": all_dates[-1].isoformat() if all_dates else "",
        "shows": per_show,
    }


def audit_enclosure_links(
    feeds: list[dict[str, Any]],
    require_https: bool = True,
    require_rfc2606_only: bool = False,
) -> dict[str, Any]:
    """Validate enclosure URLs, MIME types, and lengths across all input feeds."""
    parsed_feeds = _parse_feeds(feeds)
    issues: list[dict[str, Any]] = []
    checked = 0
    valid = 0

    for feed in parsed_feeds:
        for ep in feed["episodes"]:
            checked += 1
            ep_issues: list[str] = []
            url = ep["enclosure_url"]
            mime = ep["enclosure_type"]
            length_raw = ep["enclosure_length"]

            if not url:
                ep_issues.append("missing_enclosure_url")
            else:
                parts = urlsplit(url)
                scheme = parts.scheme.lower()
                if scheme not in {"http", "https"} or not parts.netloc:
                    ep_issues.append("invalid_enclosure_url")
                elif require_https and scheme != "https":
                    ep_issues.append("insecure_http_enclosure")
                if require_rfc2606_only and parts.hostname and not _is_rfc2606_host(parts.hostname):
                    ep_issues.append("non_rfc2606_host")

            if not mime:
                ep_issues.append("missing_mime_type")
            elif mime not in _ALLOWED_AUDIO_MIMES:
                ep_issues.append("unexpected_mime_type")

            if not length_raw:
                ep_issues.append("missing_length")
            elif not length_raw.isdigit() or int(length_raw) <= 0:
                ep_issues.append("invalid_length")

            if ep_issues:
                issues.append(
                    {
                        "show_name": ep["show_name"],
                        "title": ep["title"],
                        "enclosure_url": url,
                        "codes": ep_issues,
                    }
                )
            else:
                valid += 1

    return {
        "episodes_checked": checked,
        "valid_count": valid,
        "issue_count": len(issues),
        "all_valid": len(issues) == 0,
        "issues": issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "merge_podcast_feeds":
        return merge_podcast_feeds(**args)
    if name == "dedupe_feed_episodes":
        return dedupe_feed_episodes(**args)
    if name == "summarize_multi_feed_stats":
        return summarize_multi_feed_stats(**args)
    if name == "audit_enclosure_links":
        return audit_enclosure_links(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Show Podcast Feed Aggregator & QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        arg_obj = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arg_obj)
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
