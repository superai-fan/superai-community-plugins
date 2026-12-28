"""Pure-stdlib safe XML SVG color extractor, palette swapper, and hardcoded-color linter."""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from typing import Any

PLUGIN_ID = "superai-svg-color-recolor"

_COLOR_ATTRS = frozenset({"fill", "stroke", "stop-color", "flood-color", "lighting-color"})
_UNSAFE_TAGS = frozenset({"script", "foreignobject", "iframe", "object", "embed"})
_NAMED_HEX = {
    "white": "#ffffff",
    "black": "#000000",
    "red": "#ff0000",
    "green": "#008000",
    "blue": "#0000ff",
    "gray": "#808080",
    "grey": "#808080",
    "silver": "#c0c0c0",
    "navy": "#000080",
    "teal": "#008080",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_svg_colors",
        "description": "Safely parse XML SVG and return normalized unique colors with usage counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "svg": {"type": "string", "description": "Raw XML SVG markup."},
            },
            "required": ["svg"],
        },
    },
    {
        "name": "recolor_svg",
        "description": "Swap hardcoded SVG colors using a hex mapping table across attributes and inline styles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "svg": {"type": "string"},
                "color_map": {"type": "object", "description": "Map of source hex/name to target color string."},
            },
            "required": ["svg", "color_map"],
        },
    },
    {
        "name": "generate_theme_variants",
        "description": "Emit light, dark, mono, and brand variants from a single source XML SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "svg": {"type": "string"},
                "brand_hex": {"type": "string", "default": "#4f46e5"},
                "dark_ink": {"type": "string", "default": "#e2e8f0"},
                "light_ink": {"type": "string", "default": "#0f172a"},
            },
            "required": ["svg"],
        },
    },
    {
        "name": "lint_svg_hardcoded_colors",
        "description": "Flag hardcoded SVG color literals that hinder currentColor or theme-variable reuse.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "svg": {"type": "string"},
                "max_unique_colors": {"type": "integer", "default": 4},
            },
            "required": ["svg"],
        },
    },
]


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1].lower() if "}" in tag else tag.lower()


def _parse_and_sanitize_svg(svg: str) -> ET.Element:
    if not isinstance(svg, str) or not svg.strip():
        raise ValueError("Parameter 'svg' must be a non-empty string.")
    low = svg.lower()
    if "<!doctype" in low or "<!entity" in low:
        raise ValueError("SVG DTD/entity declarations are forbidden for security.")
    try:
        root = ET.fromstring(svg.strip())
    except ET.ParseError as exc:
        raise ValueError(f"Invalid SVG XML: {exc}") from exc
    if _local_tag(root.tag) != "svg":
        raise ValueError("Root XML element must be <svg>.")

    # Remove unsafe nested elements and inline event handlers
    def _clean(parent: ET.Element) -> None:
        to_drop = [child for child in list(parent) if _local_tag(child.tag) in _UNSAFE_TAGS]
        for child in to_drop:
            parent.remove(child)
        for attr in [k for k in parent.attrib if k.lower().startswith("on")]:
            del parent.attrib[attr]
        for child in list(parent):
            _clean(child)

    _clean(root)
    return root


def _normalize_color_token(raw: str) -> str | None:
    token = raw.strip().lower()
    if not token or token in {"none", "transparent", "currentcolor", "inherit"} or token.startswith("url("):
        return None
    if token in _NAMED_HEX:
        return _NAMED_HEX[token]
    if re.fullmatch(r"#[0-9a-f]{3}", token):
        return f"#{token[1]*2}{token[2]*2}{token[3]*2}"
    if re.fullmatch(r"#[0-9a-f]{6}", token):
        return token
    rgb_m = re.fullmatch(r"rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)", token)
    if rgb_m:
        r, g, b = (max(0, min(255, int(v))) for v in rgb_m.groups())
        return f"#{r:02x}{g:02x}{b:02x}"
    return None


def _relative_luminance(hex_color: str) -> float:
    r = int(hex_color[1:3], 16) / 255.0
    g = int(hex_color[3:5], 16) / 255.0
    b = int(hex_color[5:7], 16) / 255.0
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _serialize_svg(root: ET.Element) -> str:
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    return ET.tostring(root, encoding="unicode")


def extract_svg_colors(svg: str) -> dict[str, Any]:
    """Extract normalized hex color literals and counts from an SVG document."""
    root = _parse_and_sanitize_svg(svg)
    counts: dict[str, int] = {}
    has_current_color = False

    for elem in root.iter():
        for attr_name, attr_val in elem.attrib.items():
            low_attr = attr_name.lower()
            if low_attr in _COLOR_ATTRS:
                if attr_val.strip().lower() == "currentcolor":
                    has_current_color = True
                    continue
                norm = _normalize_color_token(attr_val)
                if norm:
                    counts[norm] = counts.get(norm, 0) + 1
            elif low_attr == "style":
                for decl in attr_val.split(";"):
                    if ":" not in decl:
                        continue
                    prop, val = decl.split(":", 1)
                    if prop.strip().lower() in _COLOR_ATTRS:
                        if val.strip().lower() == "currentcolor":
                            has_current_color = True
                            continue
                        norm = _normalize_color_token(val)
                        if norm:
                            counts[norm] = counts.get(norm, 0) + 1
    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return {
        "unique_count": len(ordered),
        "total_occurrences": sum(counts.values()),
        "has_current_color": has_current_color,
        "colors": [{"hex": c, "count": n, "luminance": round(_relative_luminance(c), 4)} for c, n in ordered],
    }


def recolor_svg(svg: str, color_map: dict[str, str]) -> dict[str, Any]:
    """Apply a source-to-target color map across SVG color attributes and inline styles."""
    if not isinstance(color_map, dict) or not color_map:
        raise ValueError("color_map must be a non-empty JSON object.")
    norm_map: dict[str, str] = {}
    for src, dst in color_map.items():
        ns = _normalize_color_token(str(src))
        if ns is None:
            raise ValueError(f"Invalid source color in color_map: {src!r}")
        dst_clean = str(dst).strip()
        if not dst_clean:
            raise ValueError(f"Empty target color for {src!r}")
        norm_map[ns] = dst_clean

    root = _parse_and_sanitize_svg(svg)
    replacements = 0
    for elem in root.iter():
        for attr_name in list(elem.attrib):
            low_attr = attr_name.lower()
            val = elem.attrib[attr_name]
            if low_attr in _COLOR_ATTRS:
                norm = _normalize_color_token(val)
                if norm and norm in norm_map:
                    elem.attrib[attr_name] = norm_map[norm]
                    replacements += 1
            elif low_attr == "style":
                parts: list[str] = []
                changed_style = False
                for decl in val.split(";"):
                    if not decl.strip():
                        continue
                    if ":" not in decl:
                        parts.append(decl.strip())
                        continue
                    prop, sval = decl.split(":", 1)
                    if prop.strip().lower() in _COLOR_ATTRS:
                        norm = _normalize_color_token(sval)
                        if norm and norm in norm_map:
                            parts.append(f"{prop.strip()}:{norm_map[norm]}")
                            replacements += 1
                            changed_style = True
                            continue
                    parts.append(f"{prop.strip()}:{sval.strip()}")
                if changed_style:
                    elem.attrib[attr_name] = ";".join(parts)
    return {
        "plugin_id": PLUGIN_ID,
        "replacement_count": replacements,
        "svg": _serialize_svg(root),
    }


def generate_theme_variants(
    svg: str,
    brand_hex: str = "#4f46e5",
    dark_ink: str = "#e2e8f0",
    light_ink: str = "#0f172a",
) -> dict[str, Any]:
    """Generate light, dark, mono, and brand variants from one source SVG."""
    brand = _normalize_color_token(brand_hex)
    d_ink = _normalize_color_token(dark_ink)
    l_ink = _normalize_color_token(light_ink)
    if not brand or not d_ink or not l_ink:
        raise ValueError("brand_hex, dark_ink, and light_ink must be valid hex colors.")

    extracted = extract_svg_colors(svg)
    light_map: dict[str, str] = {}
    dark_map: dict[str, str] = {}
    mono_map: dict[str, str] = {}
    brand_map: dict[str, str] = {}

    for item in extracted["colors"]:
        c = item["hex"]
        lum = item["luminance"]
        if lum < 0.25:
            light_map[c] = l_ink
            dark_map[c] = d_ink
            mono_map[c] = "currentColor"
            brand_map[c] = brand
        elif lum > 0.85:
            light_map[c] = "#ffffff"
            dark_map[c] = "#1e293b"
            mono_map[c] = "none"
            brand_map[c] = "#eef2ff"
        else:
            light_map[c] = c
            dark_map[c] = c
            mono_map[c] = "currentColor"
            brand_map[c] = brand

    base_out = _serialize_svg(_parse_and_sanitize_svg(svg))
    return {
        "source_color_count": extracted["unique_count"],
        "variants": {
            "light": recolor_svg(svg, light_map)["svg"] if light_map else base_out,
            "dark": recolor_svg(svg, dark_map)["svg"] if dark_map else base_out,
            "mono": recolor_svg(svg, mono_map)["svg"] if mono_map else base_out,
            "brand": recolor_svg(svg, brand_map)["svg"] if brand_map else base_out,
        },
    }


def lint_svg_hardcoded_colors(svg: str, max_unique_colors: int = 4) -> dict[str, Any]:
    """Flag hardcoded colors inside SVG icons/illustrations for themeability."""
    if max_unique_colors < 1:
        raise ValueError("max_unique_colors must be >= 1.")
    extracted = extract_svg_colors(svg)
    findings: list[dict[str, Any]] = []
    if extracted["total_occurrences"] > 0 and not extracted["has_current_color"]:
        findings.append({
            "severity": "warning",
            "code": "no_current_color",
            "message": "SVG uses hardcoded colors only; consider currentColor for theme-aware icons.",
        })
    if extracted["unique_count"] > max_unique_colors:
        findings.append({
            "severity": "warning",
            "code": "too_many_unique_colors",
            "message": f"SVG contains {extracted['unique_count']} unique colors (> {max_unique_colors}).",
        })
    for entry in extracted["colors"]:
        if entry["hex"] in {"#000000", "#ffffff"}:
            findings.append({
                "severity": "info",
                "code": "extreme_hardcoded_color",
                "hex": entry["hex"],
                "message": f"Hardcoded {entry['hex']} may vanish in opposite light/dark theme.",
            })
    return {
        "theme_ready": len(findings) == 0,
        "unique_colors": extracted["unique_count"],
        "has_current_color": extracted["has_current_color"],
        "findings": findings,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for svg-color-recolor."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "extract_svg_colors":
        return extract_svg_colors(svg=args["svg"])
    if name == "recolor_svg":
        return recolor_svg(svg=args["svg"], color_map=args["color_map"])
    if name == "generate_theme_variants":
        return generate_theme_variants(
            svg=args["svg"],
            brand_hex=args.get("brand_hex", "#4f46e5"),
            dark_ink=args.get("dark_ink", "#e2e8f0"),
            light_ink=args.get("light_ink", "#0f172a"),
        )
    if name == "lint_svg_hardcoded_colors":
        return lint_svg_hardcoded_colors(
            svg=args["svg"],
            max_unique_colors=int(args.get("max_unique_colors", 4)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-theme SVG palette swapper & linter CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON and exit.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
