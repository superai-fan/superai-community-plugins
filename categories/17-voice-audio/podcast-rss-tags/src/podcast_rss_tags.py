"""Offline podcast RSS XML auditor for Apple iTunes and Podcasting 2.0 namespace tags."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

PLUGIN_ID = "superai-podcast-rss-tags"

_APPLE_CATEGORIES = {
    "Arts", "Business", "Comedy", "Education", "Fiction", "Government",
    "History", "Health & Fitness", "Kids & Family", "Leisure", "Music",
    "News", "Religion & Spirituality", "Science", "Society & Culture",
    "Sports", "Technology", "True Crime", "TV & Film",
}

_VALID_EXPLICIT = {"true", "false", "yes", "no", "clean", "explicit"}
_VALID_SHOW_TYPES = {"episodic", "serial"}
_VALID_EPISODE_TYPES = {"full", "trailer", "bonus"}
_VALID_TRANSCRIPT_MIMES = {
    "text/plain", "text/html", "text/vtt", "application/srt",
    "application/x-subrip", "application/json",
}
_PODCAST20_CHANNEL_TAGS = ("locked", "guid", "funding", "person", "txt")
_PODCAST20_ITEM_TAGS = ("transcript", "chapters", "soundbite", "person")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_podcast_rss_tags",
        "description": "Validate podcast RSS XML against Apple iTunes and Podcasting 2.0 namespace tag conventions offline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml_content": {"type": "string"},
                "require_https": {"type": "boolean", "default": True},
            },
            "required": ["xml_content"],
        },
    },
    {
        "name": "validate_itunes_categories",
        "description": "Check <itunes:category> top-level labels against Apple Podcasts standard taxonomy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml_content": {"type": "string"},
            },
            "required": ["xml_content"],
        },
    },
    {
        "name": "score_podcast20_adoption",
        "description": "Score adoption of Podcasting 2.0 tags (locked, guid, transcript, chapters, funding, person, soundbite).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml_content": {"type": "string"},
            },
            "required": ["xml_content"],
        },
    },
    {
        "name": "extract_namespace_summary",
        "description": "Extract normalized channel and episode iTunes/Podcast-2.0 namespace tags as JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml_content": {"type": "string"},
            },
            "required": ["xml_content"],
        },
    },
]


def _local_name(tag: str) -> str:
    return tag.split("}", 1)[1].lower() if "}" in tag else tag.lower()


def _ns_hint(tag: str) -> str:
    if not tag.startswith("{"):
        return ""
    ns_uri = tag[1:].split("}", 1)[0].lower()
    if "itunes" in ns_uri:
        return "itunes"
    if "podcastindex" in ns_uri:
        return "podcast"
    return ns_uri


def _parse_safe_channel(xml_content: str) -> tuple[ET.Element, ET.Element]:
    if not isinstance(xml_content, str) or not xml_content.strip():
        raise ValueError("xml_content must be a non-empty string.")
    if re.search(r"<!\s*(DOCTYPE|ENTITY)\b", xml_content, flags=re.IGNORECASE):
        raise ValueError("Unsafe XML declaration (DOCTYPE/ENTITY) is forbidden.")
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid XML: {exc}") from exc
    channel = None
    for child in root:
        if _local_name(child.tag) == "channel":
            channel = child
            break
    if channel is None:
        raise ValueError("Missing RSS <channel> element.")
    return root, channel


def _find_ns_text(parent: ET.Element, ns_key: str, local: str) -> str:
    target = local.lower()
    for child in parent:
        if _local_name(child.tag) == target:
            ns = _ns_hint(child.tag)
            if ns == ns_key or (ns_key == "itunes" and "itunes" in child.tag.lower()):
                return (child.text or "").strip()
    return ""


def _find_ns_elements(parent: ET.Element, ns_key: str, local: str) -> list[ET.Element]:
    target = local.lower()
    out: list[ET.Element] = []
    for child in parent:
        if _local_name(child.tag) == target:
            ns = _ns_hint(child.tag)
            if ns == ns_key or ns == "":
                out.append(child)
    return out


def _is_valid_https_url(url: str, require_https: bool) -> bool:
    if not url:
        return False
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
        return False
    return (parts.scheme.lower() == "https") if require_https else True


def validate_itunes_categories(xml_content: str) -> dict[str, Any]:
    """Validate <itunes:category> top-level labels against Apple taxonomy."""
    _, channel = _parse_safe_channel(xml_content)
    found: list[dict[str, Any]] = []
    invalid: list[str] = []

    for el in _find_ns_elements(channel, "itunes", "category"):
        cat_name = (el.attrib.get("text") or "").strip()
        subs = [
            (sub.attrib.get("text") or "").strip()
            for sub in el
            if _local_name(sub.tag) == "category" and (sub.attrib.get("text") or "").strip()
        ]
        is_valid = cat_name in _APPLE_CATEGORIES
        if not is_valid:
            invalid.append(cat_name or "(empty)")
        found.append({"category": cat_name, "subcategories": subs, "valid_top_level": is_valid})

    return {
        "category_count": len(found),
        "valid_count": sum(1 for c in found if c["valid_top_level"]),
        "invalid_categories": invalid,
        "all_valid": len(found) > 0 and len(invalid) == 0,
        "categories": found,
    }


def extract_namespace_summary(xml_content: str) -> dict[str, Any]:
    """Extract normalized channel and episode iTunes/Podcast-2.0 metadata."""
    _, channel = _parse_safe_channel(xml_content)
    title = ""
    for ch in channel:
        if _local_name(ch.tag) == "title" and ch.text:
            title = ch.text.strip()
            break
    cats = validate_itunes_categories(xml_content)["categories"]
    img_els = _find_ns_elements(channel, "itunes", "image")
    artwork_url = (img_els[0].attrib.get("href") or "").strip() if img_els else ""
    episodes: list[dict[str, Any]] = []
    for ch in channel:
        if _local_name(ch.tag) != "item":
            continue
        ep_title = ""
        for sub in ch:
            if _local_name(sub.tag) == "title" and sub.text:
                ep_title = sub.text.strip()
                break
        transcripts = [
            {"url": (t.attrib.get("url") or "").strip(), "type": (t.attrib.get("type") or "").strip()}
            for t in _find_ns_elements(ch, "podcast", "transcript")
        ]
        episodes.append(
            {
                "title": ep_title,
                "explicit": _find_ns_text(ch, "itunes", "explicit"),
                "episode_type": _find_ns_text(ch, "itunes", "episodeType"),
                "season": _find_ns_text(ch, "itunes", "season"),
                "episode": _find_ns_text(ch, "itunes", "episode"),
                "transcript_count": len(transcripts),
                "has_chapters": len(_find_ns_elements(ch, "podcast", "chapters")) > 0,
            }
        )
    return {
        "channel_title": title,
        "itunes_explicit": _find_ns_text(channel, "itunes", "explicit"),
        "itunes_type": _find_ns_text(channel, "itunes", "type"),
        "itunes_author": _find_ns_text(channel, "itunes", "author"),
        "itunes_artwork_url": artwork_url,
        "podcast_locked": _find_ns_text(channel, "podcast", "locked"),
        "podcast_guid": _find_ns_text(channel, "podcast", "guid"),
        "categories": cats,
        "episode_count": len(episodes),
        "episodes": episodes,
    }


def score_podcast20_adoption(xml_content: str) -> dict[str, Any]:
    """Score adoption of modern Podcasting 2.0 namespace tags."""
    _, channel = _parse_safe_channel(xml_content)
    present_channel = [t for t in _PODCAST20_CHANNEL_TAGS if len(_find_ns_elements(channel, "podcast", t)) > 0]
    items = [ch for ch in channel if _local_name(ch.tag) == "item"]
    item_coverage: dict[str, int] = {t: 0 for t in _PODCAST20_ITEM_TAGS}
    for item in items:
        for t in _PODCAST20_ITEM_TAGS:
            if len(_find_ns_elements(item, "podcast", t)) > 0:
                item_coverage[t] += 1

    channel_score = (len(present_channel) / len(_PODCAST20_CHANNEL_TAGS)) * 50.0
    if items:
        item_score = (sum(v / len(items) for v in item_coverage.values()) / len(_PODCAST20_ITEM_TAGS)) * 50.0
    else:
        item_score = 0.0
    total = round(channel_score + item_score, 1)
    missing_channel = [t for t in _PODCAST20_CHANNEL_TAGS if t not in present_channel]
    return {
        "adoption_score": total,
        "episode_count": len(items),
        "present_channel_tags": present_channel,
        "missing_channel_tags": missing_channel,
        "item_tag_counts": item_coverage,
    }


def audit_podcast_rss_tags(xml_content: str, require_https: bool = True) -> dict[str, Any]:
    """Audit Apple iTunes and Podcasting 2.0 tags across channel and episodes."""
    _, channel = _parse_safe_channel(xml_content)
    issues: list[dict[str, Any]] = []

    def add_issue(scope: str, severity: str, code: str, detail: str) -> None:
        issues.append({"scope": scope, "severity": severity, "code": code, "detail": detail})

    cat_report = validate_itunes_categories(xml_content)
    if cat_report["category_count"] == 0:
        add_issue("channel", "error", "missing_itunes_category", "At least one <itunes:category> is required.")
    elif cat_report["invalid_categories"]:
        add_issue("channel", "warning", "non_standard_category", f"Unknown: {cat_report['invalid_categories']}")

    explicit = _find_ns_text(channel, "itunes", "explicit").lower()
    if not explicit:
        add_issue("channel", "error", "missing_itunes_explicit", "Channel is missing <itunes:explicit>.")
    elif explicit not in _VALID_EXPLICIT:
        add_issue("channel", "error", "invalid_itunes_explicit", f"Invalid explicit value: {explicit}")

    show_type = _find_ns_text(channel, "itunes", "type").lower()
    if show_type and show_type not in _VALID_SHOW_TYPES:
        add_issue("channel", "warning", "invalid_itunes_type", f"Unexpected <itunes:type>: {show_type}")

    img_els = _find_ns_elements(channel, "itunes", "image")
    if not img_els:
        add_issue("channel", "warning", "missing_itunes_image", "Missing <itunes:image href='...'>.")
    else:
        href = (img_els[0].attrib.get("href") or "").strip()
        if not _is_valid_https_url(href, require_https):
            add_issue("channel", "warning", "invalid_artwork_url", f"Artwork URL failed validation: {href}")

    locked = _find_ns_text(channel, "podcast", "locked").lower()
    if locked and locked not in {"yes", "no"}:
        add_issue("channel", "warning", "invalid_podcast_locked", f"Expected yes/no, got {locked}")

    pguid = _find_ns_text(channel, "podcast", "guid")
    if pguid and not re.match(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", pguid):
        add_issue("channel", "warning", "invalid_podcast_guid", f"GUID is not UUID-formatted: {pguid}")

    item_count = 0
    for ch in channel:
        if _local_name(ch.tag) != "item":
            continue
        item_count += 1
        scope = f"item[{item_count}]"
        ep_type = _find_ns_text(ch, "itunes", "episodeType").lower()
        if ep_type and ep_type not in _VALID_EPISODE_TYPES:
            add_issue(scope, "warning", "invalid_episode_type", f"Unexpected episodeType: {ep_type}")
        ep_exp = _find_ns_text(ch, "itunes", "explicit").lower()
        if ep_exp and ep_exp not in _VALID_EXPLICIT:
            add_issue(scope, "error", "invalid_item_explicit", f"Invalid item explicit flag: {ep_exp}")
        for num_tag in ("season", "episode"):
            val = _find_ns_text(ch, "itunes", num_tag)
            if val and (not val.isdigit() or int(val) < 1):
                add_issue(scope, "warning", f"invalid_{num_tag}_number", f"Expected positive integer: {val}")
        for tr in _find_ns_elements(ch, "podcast", "transcript"):
            t_url = (tr.attrib.get("url") or "").strip()
            t_mime = (tr.attrib.get("type") or "").strip().lower()
            if not _is_valid_https_url(t_url, require_https):
                add_issue(scope, "warning", "invalid_transcript_url", f"Transcript URL failed check: {t_url}")
            if not t_mime or t_mime not in _VALID_TRANSCRIPT_MIMES:
                add_issue(scope, "warning", "invalid_transcript_mime", f"Unexpected transcript MIME: {t_mime}")
        for ch_el in _find_ns_elements(ch, "podcast", "chapters"):
            c_url = (ch_el.attrib.get("url") or "").strip()
            if not _is_valid_https_url(c_url, require_https):
                add_issue(scope, "warning", "invalid_chapters_url", f"Chapters URL failed check: {c_url}")

    err_count = sum(1 for i in issues if i["severity"] == "error")
    warn_count = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "episode_count": item_count,
        "error_count": err_count,
        "warning_count": warn_count,
        "passed": err_count == 0,
        "issues": issues,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "audit_podcast_rss_tags":
        return audit_podcast_rss_tags(**args)
    if name == "validate_itunes_categories":
        return validate_itunes_categories(**args)
    if name == "score_podcast20_adoption":
        return score_podcast20_adoption(**args)
    if name == "extract_namespace_summary":
        return extract_namespace_summary(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Podcast Namespace Tag QA CLI")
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
