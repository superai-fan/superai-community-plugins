"""Offline podcast RSS XML snapshot differ and regression gate."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

PLUGIN_ID = "superai-podcast-rss-diff"

_CHANNEL_FIELDS = ("title", "link", "description", "language", "explicit", "author")
_EPISODE_FIELDS = ("title", "pubdate", "duration", "enclosure_url", "enclosure_length", "enclosure_type")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "diff_podcast_feeds",
        "description": "Compare two podcast RSS XML snapshots across channel metadata and episode entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_xml": {"type": "string"},
                "new_xml": {"type": "string"},
            },
            "required": ["old_xml", "new_xml"],
        },
    },
    {
        "name": "detect_guid_mutations",
        "description": "Detect episodes whose GUID changed while their normalized enclosure URL or title stayed identical.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_xml": {"type": "string"},
                "new_xml": {"type": "string"},
            },
            "required": ["old_xml", "new_xml"],
        },
    },
    {
        "name": "check_feed_regressions",
        "description": "Run a pass/fail regression gate checking for removed episodes, GUID mutations, broken enclosures, HTTP downgrades, and missing metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_xml": {"type": "string"},
                "new_xml": {"type": "string"},
                "allow_removals": {"type": "boolean", "default": False},
            },
            "required": ["old_xml", "new_xml"],
        },
    },
    {
        "name": "render_feed_diff_markdown",
        "description": "Render a structured Markdown summary of podcast RSS snapshot changes and regressions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_xml": {"type": "string"},
                "new_xml": {"type": "string"},
            },
            "required": ["old_xml", "new_xml"],
        },
    },
]


def _local(tag: str) -> str:
    return tag.split("}", 1)[1].lower() if "}" in tag else tag.lower()


def _child_text(parent: ET.Element, name: str) -> str:
    target = name.lower()
    for ch in parent:
        if _local(ch.tag) == target and ch.text:
            return ch.text.strip()
    return ""


def _child_el(parent: ET.Element, name: str) -> ET.Element | None:
    target = name.lower()
    for ch in parent:
        if _local(ch.tag) == target:
            return ch
    return None


def _norm_url(url: str) -> str:
    trimmed = url.strip()
    if not trimmed:
        return ""
    p = urlsplit(trimmed)
    return f"{p.scheme.lower()}://{p.netloc.lower()}{p.path}"


def _parse_duration_sec(raw: str) -> int:
    text = raw.strip()
    if not text:
        return 0
    if text.isdigit():
        return int(text)
    parts = text.split(":")
    if 2 <= len(parts) <= 3 and all(p.isdigit() for p in parts):
        nums = [int(p) for p in parts]
        return nums[0] * 60 + nums[1] if len(nums) == 2 else nums[0] * 3600 + nums[1] * 60 + nums[2]
    return 0


def _parse_feed_snapshot(xml_content: str, label: str) -> dict[str, Any]:
    if not isinstance(xml_content, str) or not xml_content.strip():
        raise ValueError(f"{label} must be a non-empty XML string.")
    if re.search(r"<!\s*(DOCTYPE|ENTITY)\b", xml_content, flags=re.IGNORECASE):
        raise ValueError(f"{label} contains forbidden DOCTYPE/ENTITY declaration.")
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as exc:
        raise ValueError(f"{label} contains invalid XML: {exc}") from exc
    channel = _child_el(root, "channel")
    if channel is None:
        raise ValueError(f"{label} is missing an RSS <channel> element.")

    meta = {field: _child_text(channel, field) for field in _CHANNEL_FIELDS}
    episodes: dict[str, dict[str, Any]] = {}
    ordered: list[dict[str, Any]] = []
    for child in channel:
        if _local(child.tag) != "item":
            continue
        title = _child_text(child, "title")
        guid = _child_text(child, "guid")
        pubdate = _child_text(child, "pubDate")
        dur_raw = _child_text(child, "duration")
        enc = _child_el(child, "enclosure")
        enc_url = (enc.attrib.get("url") or "").strip() if enc is not None else ""
        enc_len = (enc.attrib.get("length") or "").strip() if enc is not None else ""
        enc_type = (enc.attrib.get("type") or "").strip().lower() if enc is not None else ""
        key = guid or _norm_url(enc_url) or title
        ep = {
            "key": key,
            "guid": guid,
            "title": title,
            "pubdate": pubdate,
            "duration": dur_raw,
            "duration_sec": _parse_duration_sec(dur_raw),
            "enclosure_url": enc_url,
            "enclosure_url_norm": _norm_url(enc_url),
            "enclosure_length": enc_len,
            "enclosure_type": enc_type,
        }
        episodes[key] = ep
        ordered.append(ep)

    return {"channel": meta, "episodes": episodes, "ordered_episodes": ordered}


def diff_podcast_feeds(old_xml: str, new_xml: str) -> dict[str, Any]:
    """Compare two podcast RSS XML snapshots across channel metadata and episodes."""
    old_feed = _parse_feed_snapshot(old_xml, "old_xml")
    new_feed = _parse_feed_snapshot(new_xml, "new_xml")

    channel_changes: list[dict[str, str]] = []
    for field in _CHANNEL_FIELDS:
        ov = old_feed["channel"][field]
        nv = new_feed["channel"][field]
        if ov != nv:
            channel_changes.append({"field": field, "old": ov, "new": nv})

    old_eps = old_feed["episodes"]
    new_eps = new_feed["episodes"]
    added_keys = [k for k in new_eps if k not in old_eps]
    removed_keys = [k for k in old_eps if k not in new_eps]
    shared_keys = [k for k in new_eps if k in old_eps]

    modified: list[dict[str, Any]] = []
    for key in shared_keys:
        oep = old_eps[key]
        nep = new_eps[key]
        field_diffs: list[dict[str, str]] = []
        for field in _EPISODE_FIELDS:
            if oep[field] != nep[field]:
                field_diffs.append({"field": field, "old": oep[field], "new": nep[field]})
        if field_diffs:
            modified.append({"key": key, "title": nep["title"], "changes": field_diffs})

    return {
        "old_episode_count": len(old_eps),
        "new_episode_count": len(new_eps),
        "channel_changes": channel_changes,
        "added_count": len(added_keys),
        "removed_count": len(removed_keys),
        "modified_count": len(modified),
        "added_episodes": [{"key": k, "title": new_eps[k]["title"]} for k in added_keys],
        "removed_episodes": [{"key": k, "title": old_eps[k]["title"]} for k in removed_keys],
        "modified_episodes": modified,
    }


def detect_guid_mutations(old_xml: str, new_xml: str) -> dict[str, Any]:
    """Detect episodes whose GUID changed while their enclosure URL or title matched."""
    old_feed = _parse_feed_snapshot(old_xml, "old_xml")
    new_feed = _parse_feed_snapshot(new_xml, "new_xml")

    new_by_url = {ep["enclosure_url_norm"]: ep for ep in new_feed["ordered_episodes"] if ep["enclosure_url_norm"]}
    new_by_title = {ep["title"].lower(): ep for ep in new_feed["ordered_episodes"] if ep["title"]}
    new_guids = {ep["guid"] for ep in new_feed["ordered_episodes"] if ep["guid"]}

    mutations: list[dict[str, str]] = []
    for oep in old_feed["ordered_episodes"]:
        old_guid = oep["guid"]
        if not old_guid or old_guid in new_guids:
            continue
        match = None
        match_by = ""
        if oep["enclosure_url_norm"] and oep["enclosure_url_norm"] in new_by_url:
            match = new_by_url[oep["enclosure_url_norm"]]
            match_by = "enclosure_url"
        elif oep["title"] and oep["title"].lower() in new_by_title:
            match = new_by_title[oep["title"].lower()]
            match_by = "title"
        if match and match["guid"] and match["guid"] != old_guid:
            mutations.append(
                {
                    "title": oep["title"],
                    "matched_by": match_by,
                    "old_guid": old_guid,
                    "new_guid": match["guid"],
                }
            )
    return {
        "mutation_count": len(mutations),
        "mutations": mutations,
    }


def check_feed_regressions(
    old_xml: str,
    new_xml: str,
    allow_removals: bool = False,
) -> dict[str, Any]:
    """Run a pass/fail regression gate comparing two podcast RSS XML snapshots."""
    old_feed = _parse_feed_snapshot(old_xml, "old_xml")
    new_feed = _parse_feed_snapshot(new_xml, "new_xml")
    diff = diff_podcast_feeds(old_xml, new_xml)
    mut = detect_guid_mutations(old_xml, new_xml)

    findings: list[dict[str, str]] = []
    if diff["removed_count"] > 0 and not allow_removals:
        for rem in diff["removed_episodes"]:
            findings.append({"severity": "error", "code": "episode_removed", "detail": rem["title"] or rem["key"]})
    for m in mut["mutations"]:
        findings.append({"severity": "error", "code": "guid_mutated", "detail": f"{m['title']}: {m['old_guid']} -> {m['new_guid']}"})

    for chg in diff["channel_changes"]:
        if chg["old"] and not chg["new"]:
            findings.append({"severity": "warning", "code": "channel_field_cleared", "detail": chg["field"]})

    old_eps = old_feed["episodes"]
    new_eps = new_feed["episodes"]
    for key in set(old_eps) & set(new_eps):
        oep, nep = old_eps[key], new_eps[key]
        if oep["enclosure_url"] and not nep["enclosure_url"]:
            findings.append({"severity": "error", "code": "enclosure_dropped", "detail": nep["title"]})
        elif oep["enclosure_url"].lower().startswith("https://") and nep["enclosure_url"].lower().startswith("http://"):
            findings.append({"severity": "error", "code": "https_downgrade", "detail": nep["title"]})
        if oep["duration_sec"] > 0 and nep["duration_sec"] == 0:
            findings.append({"severity": "warning", "code": "duration_lost", "detail": nep["title"]})

    err_count = sum(1 for f in findings if f["severity"] == "error")
    warn_count = sum(1 for f in findings if f["severity"] == "warning")
    return {
        "passed": err_count == 0,
        "error_count": err_count,
        "warning_count": warn_count,
        "added_count": diff["added_count"],
        "removed_count": diff["removed_count"],
        "modified_count": diff["modified_count"],
        "findings": findings,
    }


def render_feed_diff_markdown(old_xml: str, new_xml: str) -> dict[str, Any]:
    """Render podcast RSS diff and regression gate results as Markdown."""
    diff = diff_podcast_feeds(old_xml, new_xml)
    gate = check_feed_regressions(old_xml, new_xml)
    status = "PASS" if gate["passed"] else "FAIL"
    lines = [
        f"# Podcast RSS Snapshot Diff — {status}",
        "",
        f"- Episodes: {diff['old_episode_count']} -> {diff['new_episode_count']} (+{diff['added_count']} / -{diff['removed_count']} / ~{diff['modified_count']})",
        f"- Regressions: {gate['error_count']} errors, {gate['warning_count']} warnings",
        "",
    ]
    if diff["channel_changes"]:
        lines.append("## Channel Changes")
        for c in diff["channel_changes"]:
            lines.append(f"- `{c['field']}`: `{c['old']}` -> `{c['new']}`")
        lines.append("")
    if gate["findings"]:
        lines.append("## Regression Findings")
        for f in gate["findings"]:
            lines.append(f"- [{f['severity'].upper()}] `{f['code']}`: {f['detail']}")
    else:
        lines.append("No regressions detected.")
    return {"passed": gate["passed"], "markdown": "\n".join(lines) + "\n"}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object.")
    if name == "diff_podcast_feeds":
        return diff_podcast_feeds(**args)
    if name == "detect_guid_mutations":
        return detect_guid_mutations(**args)
    if name == "check_feed_regressions":
        return check_feed_regressions(**args)
    if name == "render_feed_diff_markdown":
        return render_feed_diff_markdown(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Podcast RSS Snapshot Diff & Regression CLI")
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
