"""Zero-Dep SVG Path & Attribute Sanitizer.

Clean-room pure Python 3.12 stdlib SVG optimizer stripping editor metadata,
empty <g> wrappers, redundant default attributes, event handlers, and unsafe
tags while rounding path coordinates and checking viewBox integrity.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from typing import Any

PLUGIN_ID = "superai-icon-svg-cleanup"

SVG_NS = "http://www.w3.org/2000/svg"
DROP_TAGS: frozenset[str] = frozenset({"metadata", "script", "foreignobject", "iframe"})
DROP_ATTRS: frozenset[str] = frozenset({"data-name", "xml:space", "version", "enable-background"})
REDUNDANT_DEFAULTS: dict[str, frozenset[str]] = {
    "opacity": frozenset({"1", "1.0"}),
    "fill-opacity": frozenset({"1", "1.0"}),
    "stroke-opacity": frozenset({"1", "1.0"}),
    "transform": frozenset({""}),
    "style": frozenset({""}),
}
NUMERIC_ATTRS: frozenset[str] = frozenset({
    "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "width", "height", "stroke-width",
})
EDITOR_NS_KEYWORDS: tuple[str, ...] = ("inkscape", "sodipodi", "sketch", "adobe", "serif.com", "figma")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "cleanup_svg",
        "description": "Sanitize and optimize an SVG string by stripping metadata, empty <g>, redundant defaults, and rounding path decimals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "svg": {"type": "string", "description": "Raw SVG XML markup."},
                "precision": {"type": "integer", "description": "Decimal precision for path/geometry rounding (0-4, default 2)."},
                "strip_title": {"type": "boolean", "description": "Strip <title> tags (default false to preserve accessibility)."},
            },
            "required": ["svg"],
        },
    },
    {
        "name": "cleanup_svg_batch",
        "description": "Optimize a mapping of named SVG icons and summarize cumulative byte savings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "icons": {"type": "object", "additionalProperties": {"type": "string"}},
                "precision": {"type": "integer"},
            },
            "required": ["icons"],
        },
    },
    {
        "name": "round_path_data",
        "description": "Round floating-point numbers inside an SVG path d attribute to a specified decimal precision.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "d": {"type": "string"},
                "precision": {"type": "integer"},
            },
            "required": ["d"],
        },
    },
    {
        "name": "inspect_svg_bloat",
        "description": "Audit an SVG string for comments, editor metadata, empty <g> wrappers, unsafe elements, and missing viewBox.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "svg": {"type": "string"},
            },
            "required": ["svg"],
        },
    },
]


def _local_name(name: str) -> str:
    return name.split("}", 1)[1] if "}" in name else name


def _is_editor_attr(attr_name: str) -> bool:
    low = attr_name.lower()
    if low.startswith("on"):
        return True
    if low in DROP_ATTRS:
        return True
    if any(tok in low for tok in EDITOR_NS_KEYWORDS):
        return True
    if "}" in attr_name:
        ns_part = attr_name.split("}", 1)[0].lstrip("{").lower()
        if ns_part != SVG_NS and "xlink" not in ns_part:
            return True
    return False


def _fmt_num(val: float, precision: int) -> str:
    rounded = round(val, precision)
    if abs(rounded) < 10 ** (-(precision + 1)):
        rounded = 0.0
    if precision == 0:
        return str(int(rounded))
    text = f"{rounded:.{precision}f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def _round_numbers_in_text(text: str, precision: int) -> str:
    def _sub(match: re.Match[str]) -> str:
        return _fmt_num(float(match.group(0)), precision)

    return re.sub(r"-?\d+\.\d+", _sub, text)


def round_path_data(d: str, precision: int = 2) -> dict[str, Any]:
    """Round floating-point numbers in an SVG path 'd' attribute."""
    if not isinstance(d, str) or not d.strip():
        raise ValueError("d must be a non-empty string.")
    if not (0 <= precision <= 4):
        raise ValueError("precision must be between 0 and 4.")
    compact = " ".join(d.strip().split())
    rounded = _round_numbers_in_text(compact, precision)
    rounded = re.sub(r"\s*,\s*", ",", rounded)
    return {
        "precision": precision,
        "bytes_before": len(d.encode("utf-8")),
        "bytes_after": len(rounded.encode("utf-8")),
        "d": rounded,
    }


def _parse_svg_safe(svg_text: str) -> ET.Element:
    if not isinstance(svg_text, str) or not svg_text.strip():
        raise ValueError("svg must be a non-empty string.")
    low = svg_text.lower()
    if "<!doctype" in low or "<!entity" in low:
        raise ValueError("DTD and entity declarations are disallowed.")
    without_comments = re.sub(r"<!--.*?-->", "", svg_text, flags=re.S).strip()
    try:
        root = ET.fromstring(without_comments)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid SVG XML: {exc}") from exc
    if _local_name(root.tag).lower() != "svg":
        raise ValueError(f"Root element must be <svg>, got <{_local_name(root.tag)}>.")
    return root


def _clean_element(
    elem: ET.Element,
    precision: int,
    strip_title: bool,
    stats: dict[str, int],
) -> ET.Element | None:
    tag = _local_name(elem.tag)
    low_tag = tag.lower()
    if low_tag in DROP_TAGS:
        stats["dropped_tags"] += 1
        return None
    if strip_title and low_tag == "title":
        stats["dropped_tags"] += 1
        return None
    if any(tok in elem.tag.lower() for tok in EDITOR_NS_KEYWORDS):
        stats["dropped_tags"] += 1
        return None

    clean_attrs: dict[str, str] = {}
    for attr_k, attr_v in elem.attrib.items():
        if _is_editor_attr(attr_k):
            stats["dropped_attrs"] += 1
            continue
        short_k = _local_name(attr_k)
        if short_k.lower() in REDUNDANT_DEFAULTS and attr_v.strip().lower() in REDUNDANT_DEFAULTS[short_k.lower()]:
            stats["dropped_attrs"] += 1
            continue
        if short_k == "d" and low_tag == "path":
            clean_v = round_path_data(attr_v, precision=precision)["d"]
        elif short_k == "points":
            clean_v = _round_numbers_in_text(attr_v.strip(), precision)
        elif short_k.lower() in NUMERIC_ATTRS:
            clean_v = _round_numbers_in_text(attr_v.strip(), precision)
        else:
            clean_v = attr_v.strip()
        clean_attrs[short_k] = clean_v

    new_el = ET.Element(tag, clean_attrs)
    if elem.text and elem.text.strip():
        new_el.text = elem.text.strip()

    for child in elem:
        cleaned_child = _clean_element(child, precision, strip_title, stats)
        if cleaned_child is not None:
            new_el.append(cleaned_child)

    if low_tag == "g" and len(new_el) == 0 and not (new_el.text and new_el.text.strip()):
        stats["dropped_empty_groups"] += 1
        return None
    return new_el


def cleanup_svg(
    svg: str,
    precision: int = 2,
    strip_title: bool = False,
) -> dict[str, Any]:
    """Sanitize and optimize a single SVG icon markup string."""
    if not (0 <= precision <= 4):
        raise ValueError("precision must be between 0 and 4.")
    raw_bytes = len(svg.encode("utf-8"))
    comment_count = len(re.findall(r"<!--.*?-->", svg, flags=re.S))
    root = _parse_svg_safe(svg)

    stats = {
        "dropped_comments": comment_count,
        "dropped_tags": 0,
        "dropped_attrs": 0,
        "dropped_empty_groups": 0,
    }
    cleaned_root = _clean_element(root, precision=precision, strip_title=strip_title, stats=stats)
    if cleaned_root is None:
        raise ValueError("SVG cleanup produced empty root.")
    cleaned_root.set("xmlns", SVG_NS)

    has_viewbox = bool(cleaned_root.attrib.get("viewBox"))
    ET.register_namespace("", SVG_NS)
    rendered = ET.tostring(cleaned_root, encoding="unicode")
    out_bytes = len(rendered.encode("utf-8"))
    saved = raw_bytes - out_bytes
    pct = round((saved / raw_bytes) * 100.0, 2) if raw_bytes else 0.0

    return {
        "precision": precision,
        "has_viewbox": has_viewbox,
        "bytes_before": raw_bytes,
        "bytes_after": out_bytes,
        "bytes_saved": saved,
        "saved_pct": pct,
        "stats": stats,
        "svg": rendered,
    }


def cleanup_svg_batch(icons: dict[str, str], precision: int = 2) -> dict[str, Any]:
    """Batch-clean multiple named SVG icons and summarize total savings."""
    if not isinstance(icons, dict) or not icons:
        raise ValueError("icons must be a non-empty mapping of name -> SVG.")
    results: dict[str, dict[str, Any]] = {}
    before_total = 0
    after_total = 0
    for name, svg in icons.items():
        res = cleanup_svg(svg, precision=precision)
        results[name] = res
        before_total += res["bytes_before"]
        after_total += res["bytes_after"]
    pct = round(((before_total - after_total) / before_total) * 100.0, 2) if before_total else 0.0
    return {
        "icon_count": len(results),
        "total_bytes_before": before_total,
        "total_bytes_after": after_total,
        "total_saved_pct": pct,
        "icons": results,
    }


def inspect_svg_bloat(svg: str) -> dict[str, Any]:
    """Inspect an SVG for comments, editor metadata, empty <g>, unsafe tags, and viewBox status."""
    comments = len(re.findall(r"<!--.*?-->", svg, flags=re.S))
    root = _parse_svg_safe(svg)
    unsafe_tags = 0
    metadata_tags = 0
    empty_groups = 0
    editor_attrs = 0
    for elem in root.iter():
        low_tag = _local_name(elem.tag).lower()
        if low_tag in ("script", "foreignobject", "iframe"):
            unsafe_tags += 1
        elif low_tag == "metadata":
            metadata_tags += 1
        if low_tag == "g" and len(elem) == 0:
            empty_groups += 1
        for k in elem.attrib:
            if _is_editor_attr(k):
                editor_attrs += 1
    return {
        "bytes": len(svg.encode("utf-8")),
        "has_viewbox": bool(root.attrib.get("viewBox")),
        "comments": comments,
        "unsafe_tags": unsafe_tags,
        "metadata_tags": metadata_tags,
        "empty_groups": empty_groups,
        "editor_attrs": editor_attrs,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "cleanup_svg":
            data = cleanup_svg(
                svg=args["svg"],
                precision=int(args.get("precision", 2)),
                strip_title=bool(args.get("strip_title", False)),
            )
        elif name == "cleanup_svg_batch":
            data = cleanup_svg_batch(icons=args["icons"], precision=int(args.get("precision", 2)))
        elif name == "round_path_data":
            data = round_path_data(d=args["d"], precision=int(args.get("precision", 2)))
        elif name == "inspect_svg_bloat":
            data = inspect_svg_bloat(svg=args["svg"])
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Zero-Dep SVG Path & Attribute Sanitizer CLI")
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
