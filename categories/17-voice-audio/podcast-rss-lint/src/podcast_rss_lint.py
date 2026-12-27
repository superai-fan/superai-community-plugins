"""Offline Podcast RSS & Episode Feed Auditor using only Python 3.12 stdlib."""

from __future__ import annotations

import argparse
import email.utils
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from typing import Any

PLUGIN_ID = "superai-podcast-rss-lint"

ITUNES_NS = "http://www.itunes.com/dtds/podcast-1.0.dtd"
PODCAST_NS = "https://podcastindex.org/namespace/1.0"
ATOM_NS = "http://www.w3.org/2005/Atom"

VALID_AUDIO_MIME = {
    "audio/mpeg",
    "audio/mp4",
    "audio/x-m4a",
    "audio/aac",
    "audio/ogg",
    "audio/opus",
    "audio/wav",
    "audio/flac",
}

VALID_EXPLICIT = {"true", "false", "yes", "no", "clean", "explicit"}
VALID_EPISODE_TYPES = {"full", "trailer", "bonus"}
UNSAFE_HTML_TAGS = ("script", "iframe", "object", "embed", "form", "style")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_podcast_rss",
        "description": "Audit a podcast RSS 2.0 XML feed offline for metadata, GUID, enclosure, duration, and chapter issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml_content": {"type": "string", "description": "Raw RSS XML string."},
                "require_https": {"type": "boolean", "default": True},
                "min_description_chars": {"type": "integer", "default": 20},
                "max_title_chars": {"type": "integer", "default": 120},
            },
            "required": ["xml_content"],
        },
    },
    {
        "name": "extract_episodes",
        "description": "Extract normalized episode records and show-notes chapter timestamps from RSS XML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml_content": {"type": "string"},
            },
            "required": ["xml_content"],
        },
    },
    {
        "name": "lint_show_notes",
        "description": "Lint podcast episode show notes for length, HTTPS links, unsafe HTML, and chapter timestamp order.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "show_notes": {"type": "string"},
                "duration_sec": {"type": "integer"},
                "min_chars": {"type": "integer", "default": 40},
                "max_chars": {"type": "integer", "default": 4000},
                "require_https": {"type": "boolean", "default": True},
            },
            "required": ["show_notes"],
        },
    },
    {
        "name": "generate_podcast_rss",
        "description": "Generate an XML-escaped RSS 2.0 podcast feed with iTunes metadata and episodes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "link": {"type": "string"},
                "description": {"type": "string"},
                "language": {"type": "string", "default": "en"},
                "author": {"type": "string", "default": ""},
                "category": {"type": "string", "default": "Technology"},
                "image_url": {"type": "string", "default": ""},
                "explicit": {"type": "boolean", "default": False},
                "owner_name": {"type": "string", "default": ""},
                "owner_email": {"type": "string", "default": ""},
                "episodes": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["title", "link", "description"],
        },
    },
]


def _local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def _find_text(elem: ET.Element, *tag_names: str) -> str:
    for name in tag_names:
        child = elem.find(name)
        if child is not None and child.text:
            return child.text.strip()
    return ""


def _parse_duration_seconds(raw: str) -> int | None:
    text = raw.strip()
    if not text:
        return None
    if re.fullmatch(r"\d+", text):
        return int(text)
    parts = text.split(":")
    if len(parts) == 2 and all(p.isdigit() for p in parts):
        mins, secs = int(parts[0]), int(parts[1])
        if secs >= 60:
            return None
        return mins * 60 + secs
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        hours, mins, secs = int(parts[0]), int(parts[1]), int(parts[2])
        if mins >= 60 or secs >= 60:
            return None
        return hours * 3600 + mins * 60 + secs
    return None


def _format_duration_hhmmss(seconds: int) -> str:
    safe = max(0, int(seconds))
    hours, rem = divmod(safe, 3600)
    mins, secs = divmod(rem, 60)
    return f"{hours:02d}:{mins:02d}:{secs:02d}"


def _extract_chapters_from_text(text: str) -> list[dict[str, Any]]:
    plain = html.unescape(re.sub(r"<[^>]+>", "\n", text))
    chapters: list[dict[str, Any]] = []
    line_pat = r"^\s*(?:[-*]\s*)?[\[(]?(\d{1,2}:\d{2}(?::\d{2})?)[\])]?\s+(.+?)\s*$"
    for raw_line in plain.splitlines():
        hit = re.match(line_pat, raw_line)
        if not hit:
            continue
        sec = _parse_duration_seconds(hit.group(1))
        title = hit.group(2).strip(" -|")
        if sec is None or not title:
            continue
        chapters.append({"timestamp": hit.group(1), "start_sec": sec, "title": title})
    return chapters


def _strip_html(text: str) -> str:
    no_tags = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(no_tags)).strip()


def _valid_rfc2822(date_str: str) -> bool:
    try:
        parsed = email.utils.parsedate_to_datetime(date_str)
    except (TypeError, ValueError, IndexError):
        return False
    return parsed is not None


def _parse_rss_channel(xml_content: str) -> ET.Element:
    if not isinstance(xml_content, str) or not xml_content.strip():
        raise ValueError("xml_content must be a non-empty XML string.")
    raw = xml_content.lstrip("\ufeff")
    if "<!DOCTYPE" in raw.upper() or "<!ENTITY" in raw.upper():
        raise ValueError("DOCTYPE/ENTITY declarations are rejected for offline safety.")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid RSS XML: {exc}") from exc
    if _local_tag(root.tag).lower() != "rss":
        raise ValueError(f"Expected <rss> root element, got <{_local_tag(root.tag)}>.")
    channel = root.find("channel")
    if channel is None:
        raise ValueError("Missing <channel> element inside <rss>.")
    return channel


def lint_show_notes(
    show_notes: str,
    duration_sec: int | None = None,
    min_chars: int = 40,
    max_chars: int = 4000,
    require_https: bool = True,
) -> dict[str, Any]:
    """Check podcast show notes for length, unsafe HTML, URL scheme, and chapter ordering."""
    if not isinstance(show_notes, str):
        raise ValueError("show_notes must be a string.")
    issues: list[dict[str, str]] = []
    plain = _strip_html(show_notes)
    char_count = len(plain)

    if char_count < min_chars:
        issues.append({"severity": "warning", "code": "notes_too_short", "detail": f"chars={char_count}<{min_chars}"})
    if char_count > max_chars:
        issues.append({"severity": "warning", "code": "notes_too_long", "detail": f"chars={char_count}>{max_chars}"})

    for bad_tag in UNSAFE_HTML_TAGS:
        if re.search(rf"<\s*{bad_tag}\b", show_notes, flags=re.IGNORECASE):
            issues.append({"severity": "error", "code": "unsafe_html_tag", "detail": f"<{bad_tag}>"})

    urls = re.findall(r"https?://[^\s\"'<>)]+", show_notes, flags=re.IGNORECASE)
    for url in urls:
        if require_https and url.lower().startswith("http://"):
            issues.append({"severity": "warning", "code": "insecure_link", "detail": url})

    chapters = _extract_chapters_from_text(show_notes)
    prev_sec = -1
    for ch in chapters:
        if ch["start_sec"] < prev_sec:
            issues.append(
                {"severity": "error", "code": "chapter_out_of_order", "detail": ch["timestamp"]}
            )
        if duration_sec is not None and ch["start_sec"] > duration_sec:
            issues.append(
                {
                    "severity": "error",
                    "code": "chapter_past_duration",
                    "detail": f"{ch['timestamp']}>{_format_duration_hhmmss(duration_sec)}",
                }
            )
        prev_sec = ch["start_sec"]

    return {
        "plain_char_count": char_count,
        "link_count": len(urls),
        "chapter_count": len(chapters),
        "chapters": chapters,
        "issue_count": len(issues),
        "passed": not any(i["severity"] == "error" for i in issues),
        "issues": issues,
    }


def extract_episodes(xml_content: str) -> dict[str, Any]:
    """Extract normalized episode entries and inline chapters from podcast RSS XML."""
    channel = _parse_rss_channel(xml_content)
    episodes: list[dict[str, Any]] = []
    for idx, item in enumerate(channel.findall("item"), start=1):
        title = _find_text(item, "title")
        guid_elem = item.find("guid")
        guid = guid_elem.text.strip() if guid_elem is not None and guid_elem.text else ""
        pub_date = _find_text(item, "pubDate")
        dur_raw = _find_text(item, f"{{{ITUNES_NS}}}duration")
        dur_sec = _parse_duration_seconds(dur_raw) if dur_raw else None
        desc = _find_text(item, "description", f"{{{ITUNES_NS}}}summary")
        ep_type = _find_text(item, f"{{{ITUNES_NS}}}episodeType").lower() or "full"
        enclosure_elem = item.find("enclosure")
        enclosure = (
            {
                "url": enclosure_elem.attrib.get("url", "").strip(),
                "length": enclosure_elem.attrib.get("length", "").strip(),
                "type": enclosure_elem.attrib.get("type", "").strip(),
            }
            if enclosure_elem is not None
            else None
        )
        chapters_elem = item.find(f"{{{PODCAST_NS}}}chapters")
        chapters_url = chapters_elem.attrib.get("url", "").strip() if chapters_elem is not None else ""
        inline_chapters = _extract_chapters_from_text(desc)
        episodes.append(
            {
                "index": idx,
                "title": title,
                "guid": guid,
                "pub_date": pub_date,
                "duration_raw": dur_raw,
                "duration_sec": dur_sec,
                "episode_type": ep_type,
                "enclosure": enclosure,
                "chapters_url": chapters_url,
                "inline_chapters": inline_chapters,
                "description_chars": len(_strip_html(desc)),
            }
        )
    return {
        "channel_title": _find_text(channel, "title"),
        "episode_count": len(episodes),
        "total_duration_sec": sum(ep["duration_sec"] or 0 for ep in episodes),
        "episodes": episodes,
    }


def audit_podcast_rss(
    xml_content: str,
    require_https: bool = True,
    min_description_chars: int = 20,
    max_title_chars: int = 120,
) -> dict[str, Any]:
    """Validate podcast RSS metadata, GUIDs, enclosures, durations, and show notes."""
    channel = _parse_rss_channel(xml_content)
    issues: list[dict[str, str]] = []

    def add_issue(severity: str, code: str, detail: str, scope: str = "channel") -> None:
        issues.append({"scope": scope, "severity": severity, "code": code, "detail": detail})

    title = _find_text(channel, "title")
    link = _find_text(channel, "link")
    description = _find_text(channel, "description")
    language = _find_text(channel, "language")
    author = _find_text(channel, f"{{{ITUNES_NS}}}author")
    explicit = _find_text(channel, f"{{{ITUNES_NS}}}explicit").lower()
    image_elem = channel.find(f"{{{ITUNES_NS}}}image")
    image_href = image_elem.attrib.get("href", "").strip() if image_elem is not None else ""
    category_elem = channel.find(f"{{{ITUNES_NS}}}category")

    if not title:
        add_issue("error", "missing_channel_title", "Channel <title> is required.")
    elif len(title) > max_title_chars:
        add_issue("warning", "channel_title_long", f"len={len(title)}>{max_title_chars}")

    if not link:
        add_issue("error", "missing_channel_link", "Channel <link> is required.")
    elif require_https and link.lower().startswith("http://"):
        add_issue("warning", "insecure_channel_link", link)

    if len(_strip_html(description)) < min_description_chars:
        add_issue("warning", "short_channel_description", f"len={len(_strip_html(description))}")
    if not language:
        add_issue("error", "missing_language", "Channel <language> is required.")
    if not author:
        add_issue("warning", "missing_itunes_author", "Missing <itunes:author>.")
    if explicit and explicit not in VALID_EXPLICIT:
        add_issue("error", "invalid_explicit", f"value={explicit}")
    elif not explicit:
        add_issue("warning", "missing_explicit", "Missing <itunes:explicit>.")
    if not image_href:
        add_issue("error", "missing_cover_art", "Missing <itunes:image href=...>")
    elif require_https and image_href.lower().startswith("http://"):
        add_issue("warning", "insecure_cover_art", image_href)
    if category_elem is None or not category_elem.attrib.get("text", "").strip():
        add_issue("warning", "missing_itunes_category", "Missing <itunes:category text=...>")

    items = channel.findall("item")
    if not items:
        add_issue("warning", "no_episodes", "Feed contains zero <item> episodes.")

    seen_guids: set[str] = set()
    for idx, item in enumerate(items, start=1):
        scope = f"episode:{idx}"
        ep_title = _find_text(item, "title")
        if not ep_title:
            add_issue("error", "missing_episode_title", "Episode missing <title>.", scope)
        guid_elem = item.find("guid")
        guid = guid_elem.text.strip() if guid_elem is not None and guid_elem.text else ""
        if not guid:
            add_issue("error", "missing_guid", "Episode missing <guid>.", scope)
        elif guid in seen_guids:
            add_issue("error", "duplicate_guid", f"Duplicate guid={guid}", scope)
        else:
            seen_guids.add(guid)

        pub_date = _find_text(item, "pubDate")
        if pub_date and not _valid_rfc2822(pub_date):
            add_issue("error", "invalid_pubdate", pub_date, scope)

        ep_type = _find_text(item, f"{{{ITUNES_NS}}}episodeType").lower()
        if ep_type and ep_type not in VALID_EPISODE_TYPES:
            add_issue("warning", "invalid_episode_type", ep_type, scope)

        enclosure = item.find("enclosure")
        if enclosure is None:
            add_issue("error", "missing_enclosure", "Episode missing <enclosure>.", scope)
        else:
            enc_url = enclosure.attrib.get("url", "").strip()
            enc_len = enclosure.attrib.get("length", "").strip()
            enc_type = enclosure.attrib.get("type", "").strip().lower()
            if not enc_url:
                add_issue("error", "missing_enclosure_url", "Enclosure missing url attribute.", scope)
            elif require_https and enc_url.lower().startswith("http://"):
                add_issue("warning", "insecure_enclosure_url", enc_url, scope)
            if not enc_len.isdigit() or int(enc_len) <= 0:
                add_issue("error", "invalid_enclosure_length", f"length={enc_len}", scope)
            if enc_type not in VALID_AUDIO_MIME:
                add_issue("warning", "unexpected_enclosure_type", f"type={enc_type}", scope)

        dur_raw = _find_text(item, f"{{{ITUNES_NS}}}duration")
        dur_sec = _parse_duration_seconds(dur_raw) if dur_raw else None
        if not dur_raw:
            add_issue("warning", "missing_duration", "Missing <itunes:duration>.", scope)
        elif dur_sec is None or dur_sec <= 0:
            add_issue("error", "invalid_duration", f"duration={dur_raw}", scope)

        chapters_elem = item.find(f"{{{PODCAST_NS}}}chapters")
        if chapters_elem is not None:
            ch_url = chapters_elem.attrib.get("url", "").strip()
            if require_https and ch_url.lower().startswith("http://"):
                add_issue("warning", "insecure_chapters_url", ch_url, scope)

        desc = _find_text(item, "description", f"{{{ITUNES_NS}}}summary")
        if desc:
            notes_res = lint_show_notes(
                desc,
                duration_sec=dur_sec,
                min_chars=min_description_chars,
                require_https=require_https,
            )
            for ni in notes_res["issues"]:
                add_issue(ni["severity"], ni["code"], ni["detail"], scope)

    error_count = sum(1 for i in issues if i["severity"] == "error")
    warning_count = sum(1 for i in issues if i["severity"] == "warning")
    score = max(0, 100 - error_count * 15 - warning_count * 4)

    return {
        "channel_title": title,
        "episode_count": len(items),
        "unique_guid_count": len(seen_guids),
        "error_count": error_count,
        "warning_count": warning_count,
        "readiness_score": score,
        "passed": error_count == 0,
        "issues": issues,
    }


def generate_podcast_rss(
    title: str,
    link: str,
    description: str,
    language: str = "en",
    author: str = "",
    category: str = "Technology",
    image_url: str = "",
    explicit: bool = False,
    owner_name: str = "",
    owner_email: str = "",
    episodes: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate a valid, XML-escaped RSS 2.0 podcast feed string."""
    ET.register_namespace("itunes", ITUNES_NS)
    ET.register_namespace("podcast", PODCAST_NS)
    ET.register_namespace("atom", ATOM_NS)

    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = title
    ET.SubElement(channel, "link").text = link
    ET.SubElement(channel, "description").text = description
    ET.SubElement(channel, "language").text = language
    if author:
        ET.SubElement(channel, f"{{{ITUNES_NS}}}author").text = author
    ET.SubElement(channel, f"{{{ITUNES_NS}}}explicit").text = "true" if explicit else "false"
    if category:
        ET.SubElement(channel, f"{{{ITUNES_NS}}}category", {"text": category})
    if image_url:
        ET.SubElement(channel, f"{{{ITUNES_NS}}}image", {"href": image_url})
    if owner_name or owner_email:
        owner = ET.SubElement(channel, f"{{{ITUNES_NS}}}owner")
        if owner_name:
            ET.SubElement(owner, f"{{{ITUNES_NS}}}name").text = owner_name
        if owner_email:
            ET.SubElement(owner, f"{{{ITUNES_NS}}}email").text = owner_email

    ep_list = episodes or []
    for ep in ep_list:
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = str(ep["title"])
        guid = ET.SubElement(item, "guid", {"isPermaLink": "false"})
        guid.text = str(ep["guid"])
        if ep.get("description"):
            ET.SubElement(item, "description").text = str(ep["description"])
        if ep.get("pub_date"):
            ET.SubElement(item, "pubDate").text = str(ep["pub_date"])
        ET.SubElement(
            item,
            "enclosure",
            {
                "url": str(ep["enclosure_url"]),
                "length": str(int(ep["enclosure_length"])),
                "type": str(ep.get("enclosure_type", "audio/mpeg")),
            },
        )
        if ep.get("duration") is not None:
            ET.SubElement(item, f"{{{ITUNES_NS}}}duration").text = str(ep["duration"])
        if ep.get("chapters_url"):
            ET.SubElement(
                item,
                f"{{{PODCAST_NS}}}chapters",
                {"url": str(ep["chapters_url"]), "type": "application/json+chapters"},
            )

    xml_str = '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(rss, encoding="unicode")
    return {"episode_count": len(ep_list), "xml": xml_str}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for podcast-rss-lint."""
    args = arguments or {}
    if name == "audit_podcast_rss":
        return audit_podcast_rss(**args)
    if name == "extract_episodes":
        return extract_episodes(**args)
    if name == "lint_show_notes":
        return lint_show_notes(**args)
    if name == "generate_podcast_rss":
        return generate_podcast_rss(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Podcast RSS & Episode Feed Auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(parsed.args)
    result = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
