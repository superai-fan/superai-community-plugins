"""Multi-Vendor Status Feed Aggregator (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any
import xml.etree.ElementTree as ET

PLUGIN_ID = "superai-status-rss-parse"

STATUS_RANK = {
    "major_outage": 4,
    "partial_outage": 3,
    "degraded": 2,
    "maintenance": 1,
    "resolved": 0,
    "unknown": 1,
}


def _strip_ns(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1].lower()
    return tag.lower()


def _child_text(elem: ET.Element, *names: str) -> str:
    targets = {n.lower() for n in names}
    for child in elem:
        if _strip_ns(child.tag) in targets:
            if child.text and child.text.strip():
                return html.unescape(child.text.strip())
            href = child.attrib.get("href", "").strip()
            if href:
                return href
    return ""


def _plain_snippet(text: str, limit: int = 200) -> str:
    cleaned = " ".join(text.replace("<", " <").split())
    out: list[str] = []
    in_tag = False
    for ch in cleaned:
        if ch == "<":
            in_tag = True
            continue
        if ch == ">":
            in_tag = False
            continue
        if not in_tag:
            out.append(ch)
    compact = " ".join("".join(out).split())
    return compact[:limit]


def _classify_status(title: str, body: str) -> str:
    low = f"{title} {body}".lower()
    if any(k in low for k in ("resolved", "completed", "operational", "recovered", "restored")):
        return "resolved"
    if any(k in low for k in ("major outage", "complete outage", "critical outage", "service down")):
        return "major_outage"
    if any(k in low for k in ("partial outage", "outage", "interruption")):
        return "partial_outage"
    if any(k in low for k in ("degraded", "elevated latency", "slow", "error rate", "investigating")):
        return "degraded"
    if any(k in low for k in ("maintenance", "scheduled upgrade", "window")):
        return "maintenance"
    return "unknown"


def parse_status_feed(
    vendor: str,
    xml_text: str,
) -> dict[str, Any]:
    """Parse an RSS 2.0 or Atom status-feed XML document into normalized entries."""
    vendor_name = str(vendor).strip()
    if not vendor_name:
        raise ValueError("vendor cannot be empty.")
    raw = str(xml_text or "").strip()
    if not raw:
        raise ValueError("xml_text cannot be empty.")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid XML feed for vendor '{vendor_name}': {exc}") from exc

    root_tag = _strip_ns(root.tag)
    entries: list[dict[str, Any]] = []
    feed_format = "unknown"

    if root_tag == "rss":
        feed_format = "rss2"
        items = [el for el in root.iter() if _strip_ns(el.tag) == "item"]
        for idx, item in enumerate(items):
            title = _child_text(item, "title")
            desc = _child_text(item, "description")
            guid = _child_text(item, "guid") or f"{vendor_name}-rss-{idx + 1}"
            link = _child_text(item, "link")
            pub = _child_text(item, "pubdate")
            status = _classify_status(title, desc)
            entries.append(
                {
                    "vendor": vendor_name,
                    "incident_id": guid,
                    "title": title or "(untitled)",
                    "status": status,
                    "link": link,
                    "published": pub,
                    "summary": _plain_snippet(desc),
                }
            )
    elif root_tag == "feed":
        feed_format = "atom"
        items = [el for el in root.iter() if _strip_ns(el.tag) == "entry"]
        for idx, item in enumerate(items):
            title = _child_text(item, "title")
            body = _child_text(item, "summary", "content")
            eid = _child_text(item, "id") or f"{vendor_name}-atom-{idx + 1}"
            link = _child_text(item, "link")
            updated = _child_text(item, "updated", "published")
            status = _classify_status(title, body)
            entries.append(
                {
                    "vendor": vendor_name,
                    "incident_id": eid,
                    "title": title or "(untitled)",
                    "status": status,
                    "link": link,
                    "published": updated,
                    "summary": _plain_snippet(body),
                }
            )
    else:
        raise ValueError(f"Unsupported feed root element '<{root_tag}>'; expected rss or feed.")

    return {
        "vendor": vendor_name,
        "format": feed_format,
        "entry_count": len(entries),
        "entries": entries,
    }


def aggregate_vendor_feeds(
    feeds: list[dict[str, str]],
) -> dict[str, Any]:
    """Parse, merge, and deduplicate incidents across multiple vendor status feeds."""
    if not isinstance(feeds, list) or not feeds:
        raise ValueError("feeds must be a non-empty list.")
    deduped: dict[tuple[str, str], dict[str, Any]] = {}
    duplicates_dropped = 0
    vendor_worst: dict[str, str] = {}

    for feed in feeds:
        vendor = str(feed.get("vendor", "")).strip()
        xml_text = str(feed.get("xml_text", ""))
        parsed = parse_status_feed(vendor, xml_text)
        vendor_worst.setdefault(vendor, "operational")
        for entry in parsed["entries"]:
            key = (vendor.lower(), entry["incident_id"])
            if key in deduped:
                duplicates_dropped += 1
                existing = deduped[key]
                if entry["published"] >= existing["published"]:
                    deduped[key] = entry
                continue
            deduped[key] = entry

    all_entries = sorted(
        deduped.values(),
        key=lambda e: (-STATUS_RANK.get(e["status"], 0), e["vendor"], e["incident_id"]),
    )
    for entry in all_entries:
        v = entry["vendor"]
        cur = vendor_worst.get(v, "operational")
        if entry["status"] != "resolved":
            if cur == "operational" or STATUS_RANK.get(entry["status"], 0) > STATUS_RANK.get(cur, 0):
                vendor_worst[v] = entry["status"]

    return {
        "vendor_count": len(vendor_worst),
        "unique_incident_count": len(all_entries),
        "duplicates_dropped": duplicates_dropped,
        "vendor_health": vendor_worst,
        "incidents": all_entries,
    }


def filter_active_incidents(
    incidents: list[dict[str, Any]],
) -> dict[str, Any]:
    """Filter incident entries down to active (non-resolved) events."""
    active = [i for i in incidents if str(i.get("status", "")).lower() != "resolved"]
    active.sort(key=lambda e: (-STATUS_RANK.get(str(e.get("status", "")).lower(), 0), str(e.get("vendor", ""))))
    return {
        "total_input": len(incidents),
        "active_count": len(active),
        "active_incidents": active,
    }


def render_status_board_md(
    feeds: list[dict[str, str]],
    title: str = "Vendor Status Board",
) -> dict[str, Any]:
    """Render a consolidated Markdown multi-vendor status board."""
    agg = aggregate_vendor_feeds(feeds)
    active = filter_active_incidents(agg["incidents"])
    lines = [
        f"# {title}",
        "",
        f"- **Vendors Tracked**: {agg['vendor_count']}",
        f"- **Unique Incidents**: {agg['unique_incident_count']} ({active['active_count']} active)",
        f"- **Duplicates Dropped**: {agg['duplicates_dropped']}",
        "",
        "## Vendor Health",
        "",
        "| Vendor | Status |",
        "| --- | --- |",
    ]
    for vendor, status in sorted(agg["vendor_health"].items()):
        lines.append(f"| {vendor} | `{status}` |")

    lines.extend(["", "## Active Incidents", ""])
    if not active["active_incidents"]:
        lines.append("- All monitored vendors report operational status.")
    else:
        for inc in active["active_incidents"]:
            link_txt = f" ([link]({inc['link']}))" if inc.get("link") else ""
            lines.append(f"- **[{inc['status'].upper()}]** `{inc['vendor']}` — {inc['title']}{link_txt}")

    return {
        "title": title,
        "active_count": active["active_count"],
        "markdown": "\n".join(lines),
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_status_feed",
        "description": "Parse an RSS 2.0 or Atom XML vendor status feed into normalized incident records.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vendor": {"type": "string"},
                "xml_text": {"type": "string"},
            },
            "required": ["vendor", "xml_text"],
        },
    },
    {
        "name": "aggregate_vendor_feeds",
        "description": "Merge multiple vendor RSS/Atom status feeds, deduplicating incident IDs and computing health.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "feeds": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["feeds"],
        },
    },
    {
        "name": "filter_active_incidents",
        "description": "Filter out resolved incidents to isolate active vendor degradations and outages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "incidents": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["incidents"],
        },
    },
    {
        "name": "render_status_board_md",
        "description": "Render a consolidated Markdown multi-vendor status board from RSS/Atom feeds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "feeds": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Vendor Status Board"},
            },
            "required": ["feeds"],
        },
    },
]

TOOL_HANDLERS = {
    "parse_status_feed": parse_status_feed,
    "aggregate_vendor_feeds": aggregate_vendor_feeds,
    "filter_active_incidents": filter_active_incidents,
    "render_status_board_md": render_status_board_md,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": f"Unknown tool: {name}"}
    try:
        result = TOOL_HANDLERS[name](**(arguments or {}))
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Vendor Status Feed Aggregator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    output = handle_tool_call(args.tool, parsed_args)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
