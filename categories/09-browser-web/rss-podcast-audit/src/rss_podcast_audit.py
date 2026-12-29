"""Pure-stdlib podcast RSS/iTunes XML feed parser and directory-readiness auditor."""

from __future__ import annotations

import argparse
from collections import Counter
from email.utils import parsedate_to_datetime
import json
import re
import sys
from typing import Any
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

PLUGIN_ID = "superai-rss-podcast-audit"

_UNSAFE_XML_RE = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)
_DURATION_HMS_RE = re.compile(r"^(\d+):([0-5]?\d):([0-5]?\d)$")
_DURATION_MS_RE = re.compile(r"^(\d+):([0-5]?\d)$")
_DURATION_SEC_RE = re.compile(r"^\d+$")
_AUDIO_TYPES: frozenset[str] = frozenset({
    "audio/mpeg", "audio/mp3", "audio/x-m4a", "audio/mp4",
    "audio/aac", "audio/ogg", "audio/wav", "video/mp4",
})
_VALID_EXPLICIT: frozenset[str] = frozenset({"true", "false", "yes", "no", "clean", "explicit"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_podcast_feed",
        "description": "Safely parse a podcast RSS 2.0 / iTunes XML feed into show metadata and episodes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml": {"type": "string"},
            },
            "required": ["xml"],
        },
    },
    {
        "name": "audit_podcast_feed",
        "description": "Audit a podcast RSS feed for directory readiness, enclosures, duration, GUIDs, artwork, and explicit flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml": {"type": "string"},
            },
            "required": ["xml"],
        },
    },
    {
        "name": "validate_episode_enclosures",
        "description": "Validate enclosure url, byte length, and audio MIME type across all podcast episodes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml": {"type": "string"},
            },
            "required": ["xml"],
        },
    },
    {
        "name": "summarize_podcast_stats",
        "description": "Compute total episode count, runtime, average duration, and total enclosure bytes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "xml": {"type": "string"},
            },
            "required": ["xml"],
        },
    },
    {
        "name": "parse_duration_seconds",
        "description": "Parse an itunes:duration string (HH:MM:SS, MM:SS, or seconds) into total seconds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": "string"},
            },
            "required": ["value"],
        },
    },
]


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if "}" in tag else tag.lower()


def _is_itunes(tag: str) -> bool:
    return "itunes" in tag.lower()


def _safe_root(xml_text: str) -> ET.Element:
    if not isinstance(xml_text, str) or not xml_text.strip():
        raise ValueError("xml must be a non-empty string")
    if _UNSAFE_XML_RE.search(xml_text):
        raise ValueError("XML DOCTYPE/ENTITY declarations are rejected for safety")
    try:
        root = ET.fromstring(xml_text.lstrip("\ufeff").strip())
    except ET.ParseError as exc:
        raise ValueError(f"Malformed podcast XML: {exc}") from exc
    if _local(root.tag) != "rss":
        raise ValueError("Podcast feed root element must be <rss>")
    return root


def _is_https_url(url: str) -> bool:
    sp = urlsplit(url.strip())
    return sp.scheme in ("http", "https") and bool(sp.netloc)


def parse_duration_seconds(value: str) -> dict[str, Any]:
    """Parse HH:MM:SS, MM:SS, or integer seconds string into seconds."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("value must be a non-empty duration string")
    s = value.strip()
    m_hms = _DURATION_HMS_RE.match(s)
    if m_hms:
        h, m, sec = map(int, m_hms.groups())
        total = h * 3600 + m * 60 + sec
        return {"raw": s, "valid": True, "seconds": total, "minutes": round(total / 60.0, 2)}
    m_ms = _DURATION_MS_RE.match(s)
    if m_ms:
        m, sec = map(int, m_ms.groups())
        total = m * 60 + sec
        return {"raw": s, "valid": True, "seconds": total, "minutes": round(total / 60.0, 2)}
    if _DURATION_SEC_RE.match(s):
        total = int(s)
        return {"raw": s, "valid": True, "seconds": total, "minutes": round(total / 60.0, 2)}
    return {"raw": s, "valid": False, "seconds": None, "minutes": None}


def _extract_channel(root: ET.Element) -> ET.Element:
    for child in root:
        if _local(child.tag) == "channel":
            return child
    raise ValueError("RSS feed missing <channel> element")


def parse_podcast_feed(xml: str) -> dict[str, Any]:
    """Parse podcast RSS/iTunes XML into normalized show and episode records."""
    root = _safe_root(xml)
    ch = _extract_channel(root)

    show: dict[str, Any] = {
        "title": "",
        "description": "",
        "link": "",
        "language": "",
        "author": "",
        "explicit": None,
        "image_url": "",
        "categories": [],
    }
    episodes: list[dict[str, Any]] = []

    for el in ch:
        name = _local(el.tag)
        txt = (el.text or "").strip()
        if name == "title":
            show["title"] = txt
        elif name == "description":
            show["description"] = txt
        elif name == "link":
            show["link"] = txt
        elif name == "language":
            show["language"] = txt
        elif name == "author" and _is_itunes(el.tag):
            show["author"] = txt
        elif name == "explicit" and _is_itunes(el.tag):
            show["explicit"] = txt
        elif name == "image":
            if _is_itunes(el.tag):
                show["image_url"] = (el.attrib.get("href") or "").strip()
            else:
                for sub in el:
                    if _local(sub.tag) == "url" and not show["image_url"]:
                        show["image_url"] = (sub.text or "").strip()
        elif name == "category" and _is_itunes(el.tag):
            cat = (el.attrib.get("text") or txt).strip()
            if cat:
                show["categories"].append(cat)
        elif name == "item":
            ep: dict[str, Any] = {
                "title": "",
                "guid": "",
                "pub_date": "",
                "duration_raw": "",
                "duration_seconds": None,
                "duration_valid": True,
                "explicit": None,
                "enclosure": None,
            }
            for sub in el:
                sname = _local(sub.tag)
                stxt = (sub.text or "").strip()
                if sname == "title":
                    ep["title"] = stxt
                elif sname == "guid":
                    ep["guid"] = stxt
                elif sname == "pubdate":
                    ep["pub_date"] = stxt
                elif sname == "duration" and _is_itunes(sub.tag):
                    ep["duration_raw"] = stxt
                    parsed_d = parse_duration_seconds(stxt) if stxt else {"valid": False, "seconds": None}
                    ep["duration_valid"] = bool(parsed_d["valid"])
                    ep["duration_seconds"] = parsed_d["seconds"]
                elif sname == "explicit" and _is_itunes(sub.tag):
                    ep["explicit"] = stxt
                elif sname == "enclosure":
                    len_raw = (sub.attrib.get("length") or "").strip()
                    try:
                        byte_len = int(len_raw)
                    except ValueError:
                        byte_len = None
                    ep["enclosure"] = {
                        "url": (sub.attrib.get("url") or "").strip(),
                        "type": (sub.attrib.get("type") or "").strip().lower(),
                        "length_raw": len_raw,
                        "length_bytes": byte_len,
                    }
            episodes.append(ep)

    return {
        "show": show,
        "episode_count": len(episodes),
        "episodes": episodes,
    }


def validate_episode_enclosures(xml: str) -> dict[str, Any]:
    """Validate audio enclosure URL, length, and MIME type across episodes."""
    parsed = parse_podcast_feed(xml)
    issues: list[dict[str, Any]] = []
    valid_count = 0

    for idx, ep in enumerate(parsed["episodes"]):
        enc = ep["enclosure"]
        ep_label = ep["title"] or f"episode[{idx}]"
        if not enc:
            issues.append({"episode": ep_label, "severity": "error", "code": "missing_enclosure", "message": "Episode missing <enclosure> element"})
            continue
        ok = True
        if not enc["url"] or not _is_https_url(enc["url"]):
            ok = False
            issues.append({"episode": ep_label, "severity": "error", "code": "invalid_enclosure_url", "message": f"Invalid enclosure URL '{enc['url']}'"})
        elif enc["url"].startswith("http://"):
            issues.append({"episode": ep_label, "severity": "warning", "code": "insecure_enclosure_url", "message": "Prefer HTTPS for podcast audio enclosure URLs"})
        if enc["type"] not in _AUDIO_TYPES:
            ok = False
            issues.append({"episode": ep_label, "severity": "warning", "code": "unusual_enclosure_type", "message": f"Unexpected enclosure MIME type '{enc['type']}'"})
        if enc["length_bytes"] is None or enc["length_bytes"] <= 0:
            ok = False
            issues.append({"episode": ep_label, "severity": "error", "code": "invalid_enclosure_length", "message": f"Enclosure length must be positive integer bytes (got '{enc['length_raw']}')"})
        if ok:
            valid_count += 1

    return {
        "episode_count": parsed["episode_count"],
        "valid_enclosure_count": valid_count,
        "issue_count": len(issues),
        "issues": issues,
    }


def audit_podcast_feed(xml: str) -> dict[str, Any]:
    """Run full podcast directory-readiness audit."""
    parsed = parse_podcast_feed(xml)
    show = parsed["show"]
    findings: list[dict[str, str]] = []

    for req_field in ("title", "description", "language", "author", "image_url"):
        if not show[req_field]:
            sev = "error" if req_field in ("title", "description", "image_url") else "warning"
            findings.append({"severity": sev, "code": f"missing_show_{req_field}", "message": f"Show is missing required field '{req_field}'"})
    if show["image_url"] and not show["image_url"].startswith("https://"):
        findings.append({"severity": "warning", "code": "insecure_artwork_url", "message": "Artwork image URL should use HTTPS"})
    if not show["categories"]:
        findings.append({"severity": "warning", "code": "missing_category", "message": "Show should declare at least one <itunes:category>"})
    if show["explicit"] is None:
        findings.append({"severity": "warning", "code": "missing_explicit_flag", "message": "Show should declare <itunes:explicit>"})
    elif show["explicit"].lower() not in _VALID_EXPLICIT:
        findings.append({"severity": "error", "code": "invalid_explicit_flag", "message": f"Invalid <itunes:explicit> value '{show['explicit']}'"})

    guid_counts: Counter[str] = Counter()
    for idx, ep in enumerate(parsed["episodes"]):
        label = ep["title"] or f"item[{idx}]"
        if not ep["guid"]:
            findings.append({"severity": "warning", "code": "missing_guid", "message": f"Episode '{label}' missing <guid>"})
        else:
            guid_counts[ep["guid"]] += 1
        if not ep["duration_raw"]:
            findings.append({"severity": "warning", "code": "missing_duration", "message": f"Episode '{label}' missing <itunes:duration>"})
        elif not ep["duration_valid"]:
            findings.append({"severity": "error", "code": "invalid_duration", "message": f"Episode '{label}' has invalid duration '{ep['duration_raw']}'"})
        if ep["pub_date"]:
            try:
                parsedate_to_datetime(ep["pub_date"])
            except (TypeError, ValueError):
                findings.append({"severity": "error", "code": "invalid_pub_date", "message": f"Episode '{label}' has invalid RFC 2822 pubDate '{ep['pub_date']}'"})

    for g, cnt in sorted(guid_counts.items()):
        if cnt > 1:
            findings.append({"severity": "error", "code": "duplicate_guid", "message": f"Duplicate episode GUID '{g}' ({cnt}x)"})

    enc_report = validate_episode_enclosures(xml)
    for issue in enc_report["issues"]:
        findings.append({"severity": issue["severity"], "code": issue["code"], "message": issue["message"]})

    weights = {"error": 18, "warning": 6}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    ready = not any(f["severity"] == "error" for f in findings)
    return {
        "directory_ready": ready,
        "episode_count": parsed["episode_count"],
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
    }


def summarize_podcast_stats(xml: str) -> dict[str, Any]:
    """Summarize total runtime, average duration, and enclosure byte totals."""
    parsed = parse_podcast_feed(xml)
    durations = [ep["duration_seconds"] for ep in parsed["episodes"] if ep["duration_seconds"] is not None]
    sizes = [ep["enclosure"]["length_bytes"] for ep in parsed["episodes"] if ep["enclosure"] and ep["enclosure"]["length_bytes"]]
    total_sec = sum(durations)
    return {
        "show_title": parsed["show"]["title"],
        "episode_count": parsed["episode_count"],
        "total_duration_seconds": total_sec,
        "total_duration_minutes": round(total_sec / 60.0, 2),
        "avg_duration_seconds": round(total_sec / len(durations), 2) if durations else 0.0,
        "total_audio_bytes": sum(sizes),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "parse_podcast_feed":
            res = parse_podcast_feed(args["xml"])
        elif tool_name == "audit_podcast_feed":
            res = audit_podcast_feed(args["xml"])
        elif tool_name == "validate_episode_enclosures":
            res = validate_episode_enclosures(args["xml"])
        elif tool_name == "summarize_podcast_stats":
            res = summarize_podcast_stats(args["xml"])
        elif tool_name == "parse_duration_seconds":
            res = parse_duration_seconds(args["value"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline podcast RSS feed auditor")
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
