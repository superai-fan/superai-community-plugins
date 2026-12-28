"""Icon Library Zero-JS Contact Sheet HTML.

Clean-room pure Python 3.12 stdlib generator compiling SVG icon dictionaries
into zero-CDN, zero-JS light/dark HTML contact sheets with viewBox, byte size,
primitive count, and stroke metadata.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
import xml.etree.ElementTree as ET
from typing import Any

PLUGIN_ID = "superai-svg-icon-preview"

SVG_NS = "http://www.w3.org/2000/svg"
SHAPE_TAGS: frozenset[str] = frozenset({"path", "circle", "rect", "line", "polyline", "polygon", "ellipse"})
UNSAFE_TAGS: frozenset[str] = frozenset({"script", "foreignobject", "iframe"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "summarize_icon_library",
        "description": "Summarize named SVG icons with viewBox, byte size, primitive count, and stroke metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "icons": {"type": "object", "additionalProperties": {"type": "string"}},
            },
            "required": ["icons"],
        },
    },
    {
        "name": "render_contact_sheet_html",
        "description": "Build a zero-CDN, zero-JS HTML contact sheet displaying icons on both light and dark surfaces.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "icons": {"type": "object", "additionalProperties": {"type": "string"}},
                "title": {"type": "string"},
                "icon_px": {"type": "integer", "description": "Preview icon display size in px (16-64, default 28)."},
                "include_dark_row": {"type": "boolean", "description": "Show dark-surface contrast strip (default true)."},
            },
            "required": ["icons"],
        },
    },
    {
        "name": "render_catalog_markdown",
        "description": "Export a Markdown catalog table describing icon names, viewBoxes, primitives, strokes, and byte weights.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "icons": {"type": "object", "additionalProperties": {"type": "string"}},
                "title": {"type": "string"},
            },
            "required": ["icons"],
        },
    },
    {
        "name": "filter_icons_by_tag",
        "description": "Filter a named SVG icon dict by substring or prefix token.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "icons": {"type": "object", "additionalProperties": {"type": "string"}},
                "query": {"type": "string"},
            },
            "required": ["icons", "query"],
        },
    },
]


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[1].lower() if "}" in tag else tag.lower()


def _parse_and_sanitize(svg_text: str) -> ET.Element:
    if not isinstance(svg_text, str) or not svg_text.strip():
        raise ValueError("SVG markup must be a non-empty string.")
    low = svg_text.lower()
    if "<!doctype" in low or "<!entity" in low:
        raise ValueError("DTD and entity declarations are disallowed.")
    try:
        root = ET.fromstring(svg_text.strip())
    except ET.ParseError as exc:
        raise ValueError(f"Invalid SVG XML: {exc}") from exc
    if _local_tag(root.tag) != "svg":
        raise ValueError(f"Expected <svg> root, got <{_local_tag(root.tag)}>.")

    def _strip_unsafe(node: ET.Element) -> ET.Element:
        clean_attrs = {k: v for k, v in node.attrib.items() if not k.lower().startswith("on")}
        copy = ET.Element(_local_tag(node.tag), clean_attrs)
        copy.text = node.text
        copy.tail = node.tail
        for child in node:
            if _local_tag(child.tag) in UNSAFE_TAGS:
                continue
            copy.append(_strip_unsafe(child))
        return copy

    sanitized = _strip_unsafe(root)
    sanitized.set("xmlns", SVG_NS)
    return sanitized


def _inspect_icon(name: str, svg_text: str) -> dict[str, Any]:
    root = _parse_and_sanitize(svg_text)
    primitives = 0
    stroke_widths: set[str] = set()
    linecaps: set[str] = set()
    for elem in root.iter():
        if _local_tag(elem.tag) in SHAPE_TAGS:
            primitives += 1
        sw = elem.attrib.get("stroke-width")
        if sw:
            stroke_widths.add(sw.strip())
        lc = elem.attrib.get("stroke-linecap")
        if lc:
            linecaps.add(lc.strip().lower())

    ET.register_namespace("", SVG_NS)
    safe_svg = ET.tostring(root, encoding="unicode")
    return {
        "name": name,
        "viewBox": root.attrib.get("viewBox", "unspecified"),
        "bytes": len(safe_svg.encode("utf-8")),
        "primitives": primitives,
        "stroke_widths": sorted(stroke_widths),
        "linecaps": sorted(linecaps),
        "safe_svg": safe_svg,
    }


def summarize_icon_library(icons: dict[str, str]) -> dict[str, Any]:
    """Summarize metadata across all named SVG icons."""
    if not isinstance(icons, dict) or not icons:
        raise ValueError("icons must be a non-empty mapping of name -> SVG.")
    items: list[dict[str, Any]] = []
    total_bytes = 0
    unique_vbs: set[str] = set()
    for name in sorted(icons.keys()):
        info = _inspect_icon(name, icons[name])
        total_bytes += info["bytes"]
        unique_vbs.add(info["viewBox"])
        items.append({k: v for k, v in info.items() if k != "safe_svg"})
    return {
        "icon_count": len(items),
        "total_bytes": total_bytes,
        "average_bytes": round(total_bytes / len(items), 1),
        "unique_viewboxes": sorted(unique_vbs),
        "icons": items,
    }


def render_contact_sheet_html(
    icons: dict[str, str],
    title: str = "SVG Icon Library",
    icon_px: int = 28,
    include_dark_row: bool = True,
) -> dict[str, Any]:
    """Render a zero-CDN, zero-JS HTML contact sheet with light and dark swatches."""
    if not isinstance(icons, dict) or not icons:
        raise ValueError("icons must be a non-empty mapping of name -> SVG.")
    if not (16 <= icon_px <= 64):
        raise ValueError("icon_px must be between 16 and 64.")

    safe_title = html.escape(title.strip() or "SVG Icon Library")
    cards: list[str] = []
    total_bytes = 0
    for name in sorted(icons.keys()):
        info = _inspect_icon(name, icons[name])
        total_bytes += info["bytes"]
        stroke_txt = ",".join(info["stroke_widths"]) if info["stroke_widths"] else "-"
        meta_line = f"{html.escape(info['viewBox'])} | {info['bytes']}B | {info['primitives']}p | sw:{html.escape(stroke_txt)}"
        dark_cell = (
            f'<div class="preview dark">{info["safe_svg"]}</div>'
            if include_dark_row
            else ""
        )
        cards.append(
            '<article class="card">'
            '<div class="row">'
            f'<div class="preview light">{info["safe_svg"]}</div>'
            f"{dark_cell}"
            "</div>"
            f'<div class="name">{html.escape(name)}</div>'
            f'<div class="meta">{meta_line}</div>'
            "</article>"
        )

    doc = "\n".join([
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '  <meta charset="utf-8" />',
        f"  <title>{safe_title}</title>",
        "  <style>",
        "    body { font-family: system-ui, sans-serif; margin: 24px; background: #f1f5f9; color: #0f172a; }",
        "    header { margin-bottom: 18px; }",
        "    .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 12px; }",
        "    .card { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 10px; padding: 12px; display: grid; gap: 8px; }",
        "    .row { display: flex; gap: 8px; }",
        "    .preview { flex: 1; display: grid; place-items: center; padding: 12px; border-radius: 6px; }",
        f"    .preview svg {{ width: {icon_px}px; height: {icon_px}px; }}",
        "    .preview.light { background: #f8fafc; color: #0f172a; border: 1px solid #e2e8f0; }",
        "    .preview.dark { background: #0f172a; color: #f8fafc; border: 1px solid #334155; }",
        "    .name { font-weight: 600; font-size: 13px; }",
        "    .meta { font-size: 11px; color: #475569; font-family: ui-monospace, monospace; }",
        "  </style>",
        "</head>",
        "<body>",
        f"  <header><h1>{safe_title}</h1><p>{len(cards)} icons | {total_bytes} total bytes | zero-JS offline sheet</p></header>",
        f'  <main class="grid">{"".join(cards)}</main>',
        "</body>",
        "</html>",
    ])
    return {
        "icon_count": len(cards),
        "total_icon_bytes": total_bytes,
        "html_bytes": len(doc.encode("utf-8")),
        "html": doc,
    }


def render_catalog_markdown(icons: dict[str, str], title: str = "SVG Icon Catalog") -> dict[str, Any]:
    """Export a Markdown summary table of all icons in the library."""
    summary = summarize_icon_library(icons)
    lines = [
        f"# {title.strip() or 'SVG Icon Catalog'}",
        "",
        f"- **Icons**: {summary['icon_count']}",
        f"- **Total Bytes**: {summary['total_bytes']}",
        f"- **ViewBoxes**: {', '.join(summary['unique_viewboxes'])}",
        "",
        "| Name | viewBox | Primitives | Stroke Width | Bytes |",
        "| --- | --- | --- | --- | --- |",
    ]
    for item in summary["icons"]:
        sw = ",".join(item["stroke_widths"]) if item["stroke_widths"] else "-"
        lines.append(f"| `{item['name']}` | `{item['viewBox']}` | {item['primitives']} | `{sw}` | {item['bytes']} |")
    return {
        "icon_count": summary["icon_count"],
        "markdown": "\n".join(lines),
    }


def filter_icons_by_tag(icons: dict[str, str], query: str) -> dict[str, Any]:
    """Filter an icon dictionary by case-insensitive substring query."""
    if not isinstance(icons, dict) or not icons:
        raise ValueError("icons must be a non-empty mapping.")
    q = query.strip().lower()
    if not q:
        raise ValueError("query must be a non-empty string.")
    matched = {k: v for k, v in icons.items() if q in k.lower()}
    return {
        "query": query,
        "match_count": len(matched),
        "matched_names": sorted(matched.keys()),
        "icons": matched,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "summarize_icon_library":
            data = summarize_icon_library(icons=args["icons"])
        elif name == "render_contact_sheet_html":
            data = render_contact_sheet_html(
                icons=args["icons"],
                title=args.get("title", "SVG Icon Library"),
                icon_px=int(args.get("icon_px", 28)),
                include_dark_row=bool(args.get("include_dark_row", True)),
            )
        elif name == "render_catalog_markdown":
            data = render_catalog_markdown(icons=args["icons"], title=args.get("title", "SVG Icon Catalog"))
        elif name == "filter_icons_by_tag":
            data = filter_icons_by_tag(icons=args["icons"], query=args["query"])
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Icon Library Zero-JS Contact Sheet HTML CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}), file=sys.stderr)
        return 2
    if not isinstance(arguments, dict):
        print(json.dumps({"ok": False, "error": "--args must be a JSON object."}), file=sys.stderr)
        return 2

    response = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(response, indent=2, ensure_ascii=False))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
