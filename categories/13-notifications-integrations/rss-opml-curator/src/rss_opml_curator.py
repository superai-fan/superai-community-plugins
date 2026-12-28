"""OPML Feed List Validator, Deduper & Merger (superai-rss-opml-curator).

Pure Python 3.12 standard-library module built on xml.etree.ElementTree for
offline OPML parsing, hygiene auditing, multi-list merging/deduplication, and
clean OPML 2.0 XML / Markdown directory export.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any
import xml.etree.ElementTree as ET

PLUGIN_ID = "superai-rss-opml-curator"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_opml_feeds",
        "description": "Parse OPML 2.0 XML text into normalized feed entries with folder categories.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "opml_xml": {"type": "string"},
            },
            "required": ["opml_xml"],
        },
    },
    {
        "name": "audit_opml_hygiene",
        "description": "Audit OPML XML for duplicate feed URLs, insecure http:// links, invalid schemes, and missing titles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "opml_xml": {"type": "string"},
            },
            "required": ["opml_xml"],
        },
    },
    {
        "name": "merge_opml_lists",
        "description": "Merge and deduplicate multiple OPML documents into a unified categorized feed tree.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "opml_docs": {"type": "array", "items": {"type": "string"}},
                "title": {"type": "string", "default": "Merged Feeds"},
            },
            "required": ["opml_docs"],
        },
    },
    {
        "name": "export_opml_and_markdown",
        "description": "Export normalized feed entries as clean OPML 2.0 XML and a Markdown directory.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "feeds": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Curated Feeds"},
            },
            "required": ["feeds"],
        },
    },
]


def _norm_feed_url(url: str) -> str:
    return str(url or "").strip().rstrip("/").lower()


def _parse_xml_root(opml_xml: str) -> ET.Element:
    text = str(opml_xml or "").strip()
    if not text:
        raise ValueError("opml_xml must be non-empty")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid OPML XML: {exc}") from exc
    if root.tag.lower() != "opml":
        raise ValueError(f"Expected <opml> root element, got <{root.tag}>")
    return root


def parse_opml_feeds(opml_xml: str) -> dict[str, Any]:
    """Parse OPML 2.0 XML into normalized folder and feed entries."""
    root = _parse_xml_root(opml_xml)
    body = root.find("body")
    if body is None:
        raise ValueError("OPML document missing <body> element")

    feeds: list[dict[str, str]] = []
    folders: set[str] = set()

    def _walk(elem: ET.Element, folder: str) -> None:
        for child in elem.findall("outline"):
            xml_url = (child.attrib.get("xmlUrl") or child.attrib.get("xmlurl") or "").strip()
            html_url = (child.attrib.get("htmlUrl") or child.attrib.get("htmlurl") or "").strip()
            label = (child.attrib.get("text") or child.attrib.get("title") or "").strip()
            if xml_url:
                cat = folder or "General"
                folders.add(cat)
                feeds.append(
                    {
                        "title": label,
                        "xml_url": xml_url,
                        "html_url": html_url,
                        "folder": cat,
                        "type": child.attrib.get("type", "rss").strip() or "rss",
                    }
                )
            else:
                next_folder = label or folder or "General"
                if next_folder:
                    folders.add(next_folder)
                _walk(child, next_folder)

    _walk(body, "")
    return {
        "feed_count": len(feeds),
        "folder_count": len(folders),
        "folders": sorted(folders),
        "feeds": feeds,
    }


def audit_opml_hygiene(opml_xml: str) -> dict[str, Any]:
    """Audit OPML XML for duplicates, insecure http:// links, and missing titles."""
    parsed = parse_opml_feeds(opml_xml)
    seen: set[str] = set()
    duplicates: list[str] = []
    insecure_http: list[str] = []
    invalid_scheme: list[str] = []
    missing_title: list[str] = []

    for item in parsed["feeds"]:
        url = item["xml_url"]
        norm = _norm_feed_url(url)
        if norm in seen:
            duplicates.append(url)
        else:
            seen.add(norm)
        low = url.lower()
        if low.startswith("http://"):
            insecure_http.append(url)
        elif not low.startswith("https://"):
            invalid_scheme.append(url)
        if not item["title"]:
            missing_title.append(url)

    issue_count = len(duplicates) + len(insecure_http) + len(invalid_scheme) + len(missing_title)
    return {
        "valid": len(invalid_scheme) == 0,
        "feed_count": parsed["feed_count"],
        "unique_feed_count": len(seen),
        "issue_count": issue_count,
        "duplicates": duplicates,
        "insecure_http": insecure_http,
        "invalid_scheme": invalid_scheme,
        "missing_title": missing_title,
    }


def export_opml_and_markdown(
    feeds: list[dict[str, Any]],
    title: str = "Curated Feeds",
) -> dict[str, Any]:
    """Export normalized feed entries as OPML 2.0 XML and Markdown."""
    if not isinstance(feeds, list):
        raise ValueError("feeds must be a list")

    grouped: dict[str, list[dict[str, str]]] = {}
    for raw in feeds:
        if not isinstance(raw, dict):
            continue
        folder = str(raw.get("folder", "General")).strip() or "General"
        xml_url = str(raw.get("xml_url", "")).strip()
        if not xml_url:
            continue
        grouped.setdefault(folder, []).append(
            {
                "title": str(raw.get("title", "")).strip() or xml_url,
                "xml_url": xml_url,
                "html_url": str(raw.get("html_url", "")).strip(),
                "type": str(raw.get("type", "rss")).strip() or "rss",
            }
        )

    opml = ET.Element("opml", {"version": "2.0"})
    head = ET.SubElement(opml, "head")
    ET.SubElement(head, "title").text = str(title).strip() or "Curated Feeds"
    body = ET.SubElement(opml, "body")

    md = [f"# {title}", ""]
    total = 0
    for folder in sorted(grouped.keys()):
        cat_el = ET.SubElement(body, "outline", {"text": folder, "title": folder})
        md.append(f"## {folder}")
        for item in sorted(grouped[folder], key=lambda r: r["title"].lower()):
            attrs = {
                "type": item["type"],
                "text": item["title"],
                "title": item["title"],
                "xmlUrl": item["xml_url"],
            }
            if item["html_url"]:
                attrs["htmlUrl"] = item["html_url"]
            ET.SubElement(cat_el, "outline", attrs)
            md.append(f"- [{item['title']}]({item['xml_url']})")
            total += 1
        md.append("")

    opml_xml = ET.tostring(opml, encoding="unicode", xml_declaration=True)
    return {
        "feed_count": total,
        "folder_count": len(grouped),
        "opml_xml": opml_xml,
        "markdown": "\n".join(md),
    }


def merge_opml_lists(
    opml_docs: list[str],
    title: str = "Merged Feeds",
) -> dict[str, Any]:
    """Merge and deduplicate multiple OPML documents into a unified tree."""
    if not isinstance(opml_docs, list):
        raise ValueError("opml_docs must be a list")

    by_url: dict[str, dict[str, str]] = {}
    input_total = 0
    duplicates_removed = 0

    for doc in opml_docs:
        if not str(doc or "").strip():
            continue
        parsed = parse_opml_feeds(str(doc))
        input_total += parsed["feed_count"]
        for item in parsed["feeds"]:
            key = _norm_feed_url(item["xml_url"])
            if key in by_url:
                duplicates_removed += 1
                existing = by_url[key]
                if not existing["title"] and item["title"]:
                    existing["title"] = item["title"]
                if existing["folder"] == "General" and item["folder"] != "General":
                    existing["folder"] = item["folder"]
                continue
            by_url[key] = dict(item)

    merged_list = list(by_url.values())
    exported = export_opml_and_markdown(merged_list, title=title)
    return {
        "input_doc_count": len(opml_docs),
        "input_feed_count": input_total,
        "merged_feed_count": len(merged_list),
        "duplicates_removed": duplicates_removed,
        "folder_count": exported["folder_count"],
        "feeds": merged_list,
        "opml_xml": exported["opml_xml"],
        "markdown": exported["markdown"],
    }


TOOL_HANDLERS = {
    "parse_opml_feeds": parse_opml_feeds,
    "audit_opml_hygiene": audit_opml_hygiene,
    "merge_opml_lists": merge_opml_lists,
    "export_opml_and_markdown": export_opml_and_markdown,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OPML Feed List Validator, Deduper & Merger CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
