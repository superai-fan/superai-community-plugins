"""Logo Clearspace, Aspect & Monochrome QA.

Clean-room pure Python 3.12 stdlib SVG logo auditor checking viewBox aspect
integrity, clearspace exclusion boxes, minimum display sizes, and light/dark
monochrome variant generation.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from typing import Any

PLUGIN_ID = "superai-brand-logo-grid"

SVG_NS = "http://www.w3.org/2000/svg"
KEEP_KEYWORDS: frozenset[str] = frozenset({"none", "transparent", "inherit"})
UNSAFE_TAGS: frozenset[str] = frozenset({"script", "foreignobject", "iframe"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_logo_svg",
        "description": "Audit an SVG logo mark for viewBox, aspect ratio, color complexity, unsafe tags, and title accessibility.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "svg": {"type": "string"},
                "clearspace_ratio": {"type": "number", "description": "Fraction of logo height used as clearspace unit (default 0.5)."},
            },
            "required": ["svg"],
        },
    },
    {
        "name": "compute_clearspace_spec",
        "description": "Compute clearspace exclusion margins, protected outer bounding box, and minimum pixel height.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {"type": "number"},
                "height": {"type": "number"},
                "unit_ratio": {"type": "number", "description": "Clearspace unit relative to logo height (0.15-1.5, default 0.5)."},
            },
            "required": ["width", "height"],
        },
    },
    {
        "name": "make_monochrome_variant",
        "description": "Convert an SVG logo's fill and stroke colors into a monochrome variant (#0f172a, #ffffff, or currentColor).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "svg": {"type": "string"},
                "ink": {"type": "string", "description": "Target monochrome color (default 'currentColor')."},
            },
            "required": ["svg"],
        },
    },
    {
        "name": "render_clearspace_svg",
        "description": "Render a standalone zero-CDN SVG diagram illustrating a logo box and its clearspace exclusion frame.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {"type": "number"},
                "height": {"type": "number"},
                "unit_ratio": {"type": "number"},
                "label": {"type": "string"},
            },
            "required": ["width", "height"],
        },
    },
]


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[1].lower() if "}" in tag else tag.lower()


def _parse_svg_safe(svg_text: str) -> ET.Element:
    if not isinstance(svg_text, str) or not svg_text.strip():
        raise ValueError("svg must be a non-empty string.")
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


def _parse_viewbox(raw: str | None) -> tuple[float, float, float, float] | None:
    if not raw:
        return None
    parts = [p for p in re.split(r"[\s,]+", raw.strip()) if p]
    if len(parts) != 4:
        return None
    try:
        vals = tuple(float(p) for p in parts)
    except ValueError:
        return None
    return (vals[0], vals[1], vals[2], vals[3])


def compute_clearspace_spec(
    width: float,
    height: float,
    unit_ratio: float = 0.5,
) -> dict[str, Any]:
    """Calculate clearspace padding, exclusion box, and recommended minimum pixel height."""
    if width <= 0.0 or height <= 0.0:
        raise ValueError("width and height must be positive.")
    if not (0.15 <= unit_ratio <= 1.5):
        raise ValueError("unit_ratio must be between 0.15 and 1.5.")
    aspect = width / height
    pad = height * unit_ratio
    total_w = width + 2.0 * pad
    total_h = height + 2.0 * pad
    orientation = "square" if abs(aspect - 1.0) <= 0.1 else ("horizontal" if aspect > 1.0 else "vertical")
    min_height_px = 20 if orientation == "square" else (24 if orientation == "horizontal" else 36)
    min_width_px = round(min_height_px * aspect, 1)
    return {
        "logo_size": {"width": round(width, 2), "height": round(height, 2)},
        "aspect_ratio": round(aspect, 3),
        "orientation": orientation,
        "clearspace_unit": round(pad, 2),
        "unit_ratio": unit_ratio,
        "exclusion_box": {"width": round(total_w, 2), "height": round(total_h, 2)},
        "recommended_min_px": {"width": min_width_px, "height": min_height_px},
    }


def audit_logo_svg(svg: str, clearspace_ratio: float = 0.5) -> dict[str, Any]:
    """Inspect an SVG logo mark for viewBox integrity, color count, safety, and accessibility."""
    root = _parse_svg_safe(svg)
    findings: list[dict[str, str]] = []
    vb = _parse_viewbox(root.attrib.get("viewBox"))
    if vb is None:
        findings.append({"code": "missing_viewbox", "severity": "error", "message": "Logo SVG must define a valid 4-number viewBox for responsive scaling."})
        clearspace = None
    else:
        _, _, w, h = vb
        if w <= 0.0 or h <= 0.0:
            findings.append({"code": "invalid_viewbox", "severity": "error", "message": "viewBox width and height must be positive."})
            clearspace = None
        else:
            clearspace = compute_clearspace_spec(w, h, unit_ratio=clearspace_ratio)

    colors: set[str] = set()
    has_title = False
    has_text = False
    for elem in root.iter():
        tag = _local_tag(elem.tag)
        if tag in UNSAFE_TAGS:
            findings.append({"code": "unsafe_tag", "severity": "error", "message": f"Disallowed element <{tag}> found in logo SVG."})
        if tag == "title" and (elem.text or "").strip():
            has_title = True
        if tag == "text":
            has_text = True
        for attr in ("fill", "stroke"):
            val = elem.attrib.get(attr)
            if val and val.strip().lower() not in KEEP_KEYWORDS and not val.strip().lower().startswith("url("):
                colors.add(val.strip().lower())

    if has_text:
        findings.append({"code": "live_text_node", "severity": "warning", "message": "Logo contains live <text>; outline wordmark glyphs to paths for consistent cross-OS rendering."})
    if len(colors) > 4:
        findings.append({"code": "high_color_count", "severity": "info", "message": f"Logo uses {len(colors)} distinct colors; prepare a 1-color monochrome fallback."})
    if not has_title and not root.attrib.get("aria-label"):
        findings.append({"code": "missing_a11y_title", "severity": "warning", "message": "Add <title> or aria-label for accessible brand mark identification."})

    penalties = {"error": 25, "warning": 10, "info": 4}
    score = max(0, 100 - sum(penalties.get(item["severity"], 0) for item in findings))
    return {
        "score": score,
        "passed": all(f["severity"] != "error" for f in findings) and score >= 70,
        "distinct_color_count": len(colors),
        "colors": sorted(colors),
        "has_title": has_title,
        "clearspace": clearspace,
        "findings": findings,
    }


def make_monochrome_variant(svg: str, ink: str = "currentColor") -> dict[str, Any]:
    """Generate a single-color monochrome SVG variant."""
    clean_ink = ink.strip()
    if not clean_ink:
        raise ValueError("ink must be a non-empty color value.")
    root = _parse_svg_safe(svg)
    changed = 0
    for elem in root.iter():
        for attr in ("fill", "stroke", "stop-color"):
            val = elem.attrib.get(attr)
            if not val:
                continue
            low = val.strip().lower()
            if low in KEEP_KEYWORDS or low.startswith("url("):
                continue
            elem.set(attr, clean_ink)
            changed += 1
    ET.register_namespace("", SVG_NS)
    rendered = ET.tostring(root, encoding="unicode")
    return {
        "ink": clean_ink,
        "attributes_updated": changed,
        "svg": rendered,
    }


def render_clearspace_svg(
    width: float,
    height: float,
    unit_ratio: float = 0.5,
    label: str = "LOGO",
) -> dict[str, Any]:
    """Render a standalone zero-CDN SVG diagram depicting logo clearspace rules."""
    spec = compute_clearspace_spec(width, height, unit_ratio=unit_ratio)
    pad = spec["clearspace_unit"]
    ext_w = spec["exclusion_box"]["width"]
    ext_h = spec["exclusion_box"]["height"]
    safe_label = html.escape(label.strip() or "LOGO")
    canvas_w = round(ext_w + 40.0, 1)
    canvas_h = round(ext_h + 40.0, 1)
    ox, oy = 20.0, 20.0
    lx, ly = ox + pad, oy + pad

    svg = (
        f'<svg xmlns="{SVG_NS}" width="{canvas_w:g}" height="{canvas_h:g}" '
        f'viewBox="0 0 {canvas_w:g} {canvas_h:g}">'
        f'<rect width="{canvas_w:g}" height="{canvas_h:g}" fill="#f8fafc"/>'
        f'<rect x="{ox:g}" y="{oy:g}" width="{ext_w:g}" height="{ext_h:g}" '
        f'fill="#eff6ff" stroke="#2563eb" stroke-width="1.5" stroke-dasharray="5 4"/>'
        f'<rect x="{lx:g}" y="{ly:g}" width="{width:g}" height="{height:g}" '
        f'rx="4" fill="#0f172a"/>'
        f'<text x="{lx + width / 2.0:.1f}" y="{ly + height / 2.0 + 4:.1f}" '
        f'text-anchor="middle" fill="#ffffff" font-family="system-ui, sans-serif" '
        f'font-size="12" font-weight="700">{safe_label}</text>'
        f'<text x="{canvas_w / 2.0:.1f}" y="{canvas_h - 6:.1f}" text-anchor="middle" '
        f'fill="#334155" font-family="system-ui, sans-serif" font-size="10">'
        f'Clearspace: {pad:g}px ({unit_ratio:g}x height)</text>'
        "</svg>"
    )
    return {"clearspace": spec, "svg": svg}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "audit_logo_svg":
            data = audit_logo_svg(
                svg=args["svg"],
                clearspace_ratio=float(args.get("clearspace_ratio", 0.5)),
            )
        elif name == "compute_clearspace_spec":
            data = compute_clearspace_spec(
                width=float(args["width"]),
                height=float(args["height"]),
                unit_ratio=float(args.get("unit_ratio", 0.5)),
            )
        elif name == "make_monochrome_variant":
            data = make_monochrome_variant(
                svg=args["svg"],
                ink=args.get("ink", "currentColor"),
            )
        elif name == "render_clearspace_svg":
            data = render_clearspace_svg(
                width=float(args["width"]),
                height=float(args["height"]),
                unit_ratio=float(args.get("unit_ratio", 0.5)),
                label=args.get("label", "LOGO"),
            )
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Logo Clearspace, Aspect & Monochrome QA CLI")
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
