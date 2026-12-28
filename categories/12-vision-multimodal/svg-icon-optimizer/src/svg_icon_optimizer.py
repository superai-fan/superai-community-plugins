"""Pure-Python 3.12 stdlib SVG sanitizer, normalizer, & optimizer."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any
import xml.etree.ElementTree as ET

PLUGIN_ID = "superai-svg-icon-optimizer"
_SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", _SVG_NS)

_BLOCKED_TAGS = frozenset({"script", "foreignobject", "iframe", "object", "embed", "metadata", "title", "desc"})
_LINK_ATTRS = frozenset({"href", "src"})
_FLOAT_RE = re.compile(r"-?\d+\.\d+")
_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_DTD_RE = re.compile(r"<!DOCTYPE[^>]*>|<!ENTITY[^>]*>", re.IGNORECASE | re.DOTALL)
_DECL_RE = re.compile(r"<\?xml[^>]*\?>", re.IGNORECASE)
_NUM_ATTR_RE = re.compile(r"^\s*([0-9.]+)\s*(?:px)?\s*$")
_UNSAFE_SCHEMES = ("http://", "https://", "//", "javascript:", "vbscript:", "data:")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "optimize_svg",
        "description": "Sanitize and optimize an SVG icon: strip unsafe tags/handlers/external links, round coordinates, normalize viewBox, and minify.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "svg": {"type": "string", "description": "Raw SVG markup string."},
                "precision": {"type": "integer", "description": "Decimal places for coordinate rounding (0..6, default 2)."},
                "remove_comments": {"type": "boolean", "description": "Strip XML comments (default true)."},
            },
            "required": ["svg"],
            "additionalProperties": False,
        },
    },
    {
        "name": "audit_svg",
        "description": "Audit an SVG string for unsafe tags, event handler attributes, external links, and viewBox metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "svg": {"type": "string", "description": "Raw SVG markup string."}
            },
            "required": ["svg"],
            "additionalProperties": False,
        },
    },
]


def _local_name(tag_or_attr: str) -> str:
    return tag_or_attr.split("}", 1)[-1].lower() if "}" in tag_or_attr else tag_or_attr.lower()


def _parse_svg_root(svg: str) -> ET.Element:
    if not isinstance(svg, str) or not svg.strip():
        raise ValueError("SVG input must be a non-empty string")
    if _DTD_RE.search(svg):
        raise ValueError("SVG containing DOCTYPE or ENTITY declarations is rejected")
    cleaned = _DECL_RE.sub("", _COMMENT_RE.sub("", svg)).strip()
    root = ET.fromstring(cleaned)
    if _local_name(root.tag) != "svg":
        raise ValueError("Root element must be <svg>")
    return root


def _round_numbers_in_attr(value: str, precision: int) -> str:
    def _repl(match: re.Match[str]) -> str:
        num = round(float(match.group(0)), precision)
        if precision == 0:
            return str(int(num))
        formatted = f"{num:.{precision}f}".rstrip("0").rstrip(".")
        return "0" if formatted == "-0" else formatted

    return _FLOAT_RE.sub(_repl, value)


def _is_external_or_unsafe_ref(value: str) -> bool:
    v = value.strip().lower()
    if not v or v.startswith("#"):
        return False
    return v.startswith(_UNSAFE_SCHEMES)


def _strip_empty_groups(node: ET.Element) -> None:
    for child in list(node):
        _strip_empty_groups(child)
        if _local_name(child.tag) == "g" and len(child) == 0 and not (child.text and child.text.strip()):
            node.remove(child)


def audit_svg(svg: str) -> dict[str, Any]:
    root = _parse_svg_root(svg)
    unsafe_tags: list[str] = []
    event_handlers: list[str] = []
    external_links: list[str] = []
    has_viewbox = "viewBox" in root.attrib

    for elem in root.iter():
        ltag = _local_name(elem.tag)
        if ltag in _BLOCKED_TAGS:
            unsafe_tags.append(ltag)
        for attr_name, attr_val in elem.attrib.items():
            lattr = _local_name(attr_name)
            if lattr.startswith("on"):
                event_handlers.append(lattr)
            if lattr in _LINK_ATTRS and _is_external_or_unsafe_ref(attr_val):
                external_links.append(attr_val)

    return {
        "safe": not (unsafe_tags or event_handlers or external_links),
        "unsafe_tags": sorted(set(unsafe_tags)),
        "event_handlers": sorted(set(event_handlers)),
        "external_links": external_links,
        "has_viewbox": has_viewbox,
        "element_count": sum(1 for _ in root.iter()),
        "bytes": len(svg.encode("utf-8")),
    }


def _sanitize_element(node: ET.Element, precision: int, stats: dict[str, int]) -> None:
    for child in list(node):
        if _local_name(child.tag) in _BLOCKED_TAGS:
            node.remove(child)
            stats["removed_tags"] += 1
            continue
        _sanitize_element(child, precision, stats)

    for attr_name in list(node.attrib.keys()):
        lattr = _local_name(attr_name)
        val = node.attrib[attr_name]
        if lattr.startswith("on"):
            del node.attrib[attr_name]
            stats["removed_attrs"] += 1
            continue
        if lattr in _LINK_ATTRS and _is_external_or_unsafe_ref(val):
            del node.attrib[attr_name]
            stats["removed_links"] += 1
            continue
        if lattr in {"d", "points", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "width", "height", "viewbox", "stroke-width"}:
            new_val = _round_numbers_in_attr(val.strip(), precision)
            if new_val != val:
                node.attrib[attr_name] = new_val
                stats["rounded_attrs"] += 1
        else:
            node.attrib[attr_name] = re.sub(r"\s+", " ", val).strip()

    if node.text is not None:
        node.text = re.sub(r"\s+", " ", node.text).strip() or None
    if node.tail is not None:
        node.tail = None


def optimize_svg(svg: str, *, precision: int = 2, remove_comments: bool = True) -> dict[str, Any]:
    if not (0 <= precision <= 6):
        raise ValueError("precision must be between 0 and 6")
    orig_bytes = len(svg.encode("utf-8"))
    source = _COMMENT_RE.sub("", svg) if remove_comments else svg
    root = _parse_svg_root(source)

    stats = {"removed_tags": 0, "removed_attrs": 0, "removed_links": 0, "rounded_attrs": 0}
    _sanitize_element(root, precision, stats)
    _strip_empty_groups(root)

    # Normalize viewBox from width/height if absent
    if "viewBox" not in root.attrib:
        wm = _NUM_ATTR_RE.match(root.attrib.get("width", ""))
        hm = _NUM_ATTR_RE.match(root.attrib.get("height", ""))
        if wm and hm:
            w_val = _round_numbers_in_attr(wm.group(1), precision)
            h_val = _round_numbers_in_attr(hm.group(1), precision)
            root.attrib["viewBox"] = f"0 0 {w_val} {h_val}"
    else:
        vb = re.sub(r"[,\s]+", " ", root.attrib["viewBox"].strip())
        root.attrib["viewBox"] = _round_numbers_in_attr(vb, precision)

    if not root.tag.startswith("{"):
        root.attrib.setdefault("xmlns", _SVG_NS)

    out_svg = ET.tostring(root, encoding="unicode", short_empty_elements=True)
    out_svg = re.sub(r">\s+<", "><", out_svg).strip()
    opt_bytes = len(out_svg.encode("utf-8"))
    saved = orig_bytes - opt_bytes
    pct = round((saved / orig_bytes) * 100.0, 2) if orig_bytes else 0.0

    return {
        "svg": out_svg,
        "original_bytes": orig_bytes,
        "optimized_bytes": opt_bytes,
        "saved_bytes": saved,
        "savings_pct": pct,
        "stats": stats,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    try:
        if tool_name == "optimize_svg":
            return {
                "ok": True,
                "result": optimize_svg(
                    args["svg"],
                    precision=int(args.get("precision", 2)),
                    remove_comments=bool(args.get("remove_comments", True)),
                ),
            }
        if tool_name == "audit_svg":
            return {"ok": True, "result": audit_svg(args["svg"])}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, ValueError, TypeError, ET.ParseError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI SVG Icon Optimizer CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Either --list-tools or --tool is required")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    result = handle_tool(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
