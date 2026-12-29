"""SVG Icon Sprite Sheet & Symbol Compiler.

Clean-room pure Python 3.12 stdlib compiler merging standalone SVG icons into
a single <svg><symbol id="..."></symbol></svg> sprite sheet with safe internal
ID prefixing, viewBox preservation, manifest JSON, and zero-CDN previews.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from typing import Any

PLUGIN_ID = "superai-svg-sprite-pack"

SVG_NS = "http://www.w3.org/2000/svg"
DISALLOWED_TAGS: frozenset[str] = frozenset({"script", "foreignobject", "iframe"})
KEEP_COLOR_KEYWORDS: frozenset[str] = frozenset({"none", "currentcolor", "transparent", "inherit"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compile_sprite",
        "description": "Merge standalone SVG icons into a single <svg><symbol> sprite sheet with ID prefixing and manifest.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "icons": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                    "description": "Map of icon name -> standalone SVG XML markup.",
                },
                "prefix": {"type": "string", "description": "Prefix prepended to each symbol ID (default 'icon-')."},
                "convert_current_color": {"type": "boolean", "description": "Normalize hardcoded fill/stroke colors to currentColor."},
            },
            "required": ["icons"],
        },
    },
    {
        "name": "list_sprite_symbols",
        "description": "Inspect an existing SVG sprite sheet and list symbol IDs, viewBoxes, and duplicate warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sprite_svg": {"type": "string"},
            },
            "required": ["sprite_svg"],
        },
    },
    {
        "name": "build_usage_snippets",
        "description": "Generate copy-ready <svg><use href='#...'/></svg> markup snippets for a list of symbol IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "symbol_ids": {"type": "array", "items": {"type": "string"}},
                "size": {"type": "integer", "description": "Rendered width/height in px (default 24)."},
                "external_file": {"type": "string", "description": "Optional external sprite filename prefix."},
            },
            "required": ["symbol_ids"],
        },
    },
    {
        "name": "render_sprite_gallery",
        "description": "Compile icons into a self-contained zero-CDN HTML gallery displaying every symbol.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "icons": {"type": "object", "additionalProperties": {"type": "string"}},
                "prefix": {"type": "string"},
                "title": {"type": "string"},
            },
            "required": ["icons"],
        },
    },
]


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[1].lower() if "}" in tag else tag.lower()


def _parse_svg_safe(svg_text: str) -> ET.Element:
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
        raise ValueError(f"Expected <svg> root element, got <{_local_tag(root.tag)}>.")
    return root


def _sanitize_slug(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", name.strip().lower()).strip("-")
    if not cleaned:
        raise ValueError(f"Icon name cannot be empty after sanitization: {name!r}")
    return cleaned


def _strip_ns(elem: ET.Element) -> ET.Element:
    copy = ET.Element(_local_tag(elem.tag), dict(elem.attrib))
    copy.text = elem.text
    copy.tail = elem.tail
    for child in elem:
        if _local_tag(child.tag) in DISALLOWED_TAGS:
            continue
        copy.append(_strip_ns(child))
    return copy


def _resolve_viewbox(root: ET.Element) -> str:
    vb = root.attrib.get("viewBox")
    if vb and len(re.split(r"[\s,]+", vb.strip())) == 4:
        return " ".join(re.split(r"[\s,]+", vb.strip()))
    w = (root.attrib.get("width") or "24").strip().lower().removesuffix("px")
    h = (root.attrib.get("height") or "24").strip().lower().removesuffix("px")
    return f"0 0 {w} {h}"


def _prefix_internal_ids(symbol: ET.Element, sym_id: str) -> int:
    id_map: dict[str, str] = {}
    for elem in symbol.iter():
        if elem is symbol:
            continue
        old_id = elem.attrib.get("id")
        if old_id:
            new_id = f"{sym_id}__{old_id}"
            id_map[old_id] = new_id
            elem.set("id", new_id)
    if not id_map:
        return 0
    for elem in symbol.iter():
        for attr, val in list(elem.attrib.items()):
            updated = val
            for old_id, new_id in id_map.items():
                updated = updated.replace(f"url(#{old_id})", f"url(#{new_id})")
                if attr.endswith("href") and val == f"#{old_id}":
                    updated = f"#{new_id}"
            if updated != val:
                elem.set(attr, updated)
    return len(id_map)


def _normalize_colors(symbol: ET.Element) -> int:
    replaced = 0
    for elem in symbol.iter():
        for attr in ("fill", "stroke"):
            val = elem.attrib.get(attr)
            if not val:
                continue
            low = val.strip().lower()
            if low in KEEP_COLOR_KEYWORDS or low.startswith("url("):
                continue
            elem.set(attr, "currentColor")
            replaced += 1
    return replaced


def compile_sprite(
    icons: dict[str, str],
    prefix: str = "icon-",
    convert_current_color: bool = False,
) -> dict[str, Any]:
    """Merge standalone SVG icons into a single <svg><symbol> sprite sheet."""
    if not isinstance(icons, dict) or not icons:
        raise ValueError("icons must be a non-empty mapping of name -> SVG text.")

    ET.register_namespace("", SVG_NS)
    sprite_root = ET.Element("svg", {"xmlns": SVG_NS, "style": "display:none", "aria-hidden": "true"})
    manifest: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    raw_bytes = 0

    for raw_name in sorted(icons.keys()):
        svg_text = icons[raw_name]
        raw_bytes += len(svg_text.encode("utf-8"))
        root = _parse_svg_safe(svg_text)
        sym_id = f"{prefix}{_sanitize_slug(raw_name)}"
        if sym_id in seen_ids:
            raise ValueError(f"Duplicate sanitized symbol id detected: {sym_id!r}")
        seen_ids.add(sym_id)

        vb = _resolve_viewbox(root)
        sym_attrs: dict[str, str] = {"id": sym_id, "viewBox": vb}
        for passthrough in ("fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin"):
            if passthrough in root.attrib:
                sym_attrs[passthrough] = root.attrib[passthrough]

        symbol = ET.Element("symbol", sym_attrs)
        for child in root:
            if _local_tag(child.tag) in DISALLOWED_TAGS:
                continue
            symbol.append(_strip_ns(child))

        prefixed_count = _prefix_internal_ids(symbol, sym_id)
        color_changes = _normalize_colors(symbol) if convert_current_color else 0
        sprite_root.append(symbol)
        manifest.append({
            "name": raw_name,
            "symbol_id": sym_id,
            "viewBox": vb,
            "prefixed_internal_ids": prefixed_count,
            "colors_normalized": color_changes,
        })

    rendered = ET.tostring(sprite_root, encoding="unicode")
    sprite_bytes = len(rendered.encode("utf-8"))
    return {
        "symbol_count": len(manifest),
        "raw_total_bytes": raw_bytes,
        "sprite_bytes": sprite_bytes,
        "manifest": manifest,
        "sprite_svg": rendered,
    }


def list_sprite_symbols(sprite_svg: str) -> dict[str, Any]:
    """Parse an SVG sprite sheet and report symbol metadata and duplicate IDs."""
    root = _parse_svg_safe(sprite_svg)
    symbols: list[dict[str, Any]] = []
    counts: dict[str, int] = {}
    for elem in root.iter():
        if _local_tag(elem.tag) == "symbol":
            sid = elem.attrib.get("id", "")
            if sid:
                counts[sid] = counts.get(sid, 0) + 1
            symbols.append({
                "id": sid,
                "viewBox": elem.attrib.get("viewBox"),
                "child_count": len(list(elem)),
            })
    duplicates = sorted(k for k, v in counts.items() if v > 1)
    return {
        "symbol_count": len(symbols),
        "duplicate_ids": duplicates,
        "symbols": symbols,
    }


def build_usage_snippets(
    symbol_ids: list[str],
    size: int = 24,
    external_file: str = "",
) -> dict[str, Any]:
    """Emit <svg><use href='...'/></svg> usage snippets for symbol IDs."""
    if not isinstance(symbol_ids, list) or not symbol_ids:
        raise ValueError("symbol_ids must be a non-empty list.")
    if size < 8 or size > 256:
        raise ValueError("size must be between 8 and 256.")
    snippets: dict[str, str] = {}
    prefix_path = external_file.strip()
    for sid in symbol_ids:
        clean_id = sid.strip().lstrip("#")
        href = f"{prefix_path}#{clean_id}" if prefix_path else f"#{clean_id}"
        snippets[clean_id] = (
            f'<svg width="{size}" height="{size}" aria-hidden="true">'
            f'<use href="{html.escape(href, quote=True)}"/></svg>'
        )
    return {"count": len(snippets), "size": size, "snippets": snippets}


def render_sprite_gallery(
    icons: dict[str, str],
    prefix: str = "icon-",
    title: str = "SVG Sprite Gallery",
) -> dict[str, Any]:
    """Render a self-contained zero-CDN HTML gallery showing every compiled symbol."""
    compiled = compile_sprite(icons, prefix=prefix)
    safe_title = html.escape(title.strip() or "SVG Sprite Gallery")
    cards: list[str] = []
    for item in compiled["manifest"]:
        sid = item["symbol_id"]
        cards.append(
            '<div class="tile">'
            f'<svg width="28" height="28" aria-hidden="true"><use href="#{html.escape(sid, quote=True)}"/></svg>'
            f"<code>{html.escape(sid)}</code>"
            "</div>"
        )
    doc = "\n".join([
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '  <meta charset="utf-8" />',
        f"  <title>{safe_title}</title>",
        "  <style>",
        "    body { font-family: system-ui, sans-serif; margin: 24px; background: #f8fafc; color: #0f172a; }",
        "    .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 12px; }",
        "    .tile { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 10px; padding: 14px; display: grid; place-items: center; gap: 8px; }",
        "    code { font-size: 11px; color: #475569; }",
        "  </style>",
        "</head>",
        "<body>",
        f"  {compiled['sprite_svg']}",
        f"  <h1>{safe_title} ({compiled['symbol_count']} symbols)</h1>",
        f'  <div class="grid">{"".join(cards)}</div>',
        "</body>",
        "</html>",
    ])
    return {
        "symbol_count": compiled["symbol_count"],
        "byte_length": len(doc.encode("utf-8")),
        "html": doc,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "compile_sprite":
            data = compile_sprite(
                icons=args["icons"],
                prefix=args.get("prefix", "icon-"),
                convert_current_color=bool(args.get("convert_current_color", False)),
            )
        elif name == "list_sprite_symbols":
            data = list_sprite_symbols(sprite_svg=args["sprite_svg"])
        elif name == "build_usage_snippets":
            data = build_usage_snippets(
                symbol_ids=args["symbol_ids"],
                size=int(args.get("size", 24)),
                external_file=args.get("external_file", ""),
            )
        elif name == "render_sprite_gallery":
            data = render_sprite_gallery(
                icons=args["icons"],
                prefix=args.get("prefix", "icon-"),
                title=args.get("title", "SVG Sprite Gallery"),
            )
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SVG Icon Sprite Sheet & Symbol Compiler CLI")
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
