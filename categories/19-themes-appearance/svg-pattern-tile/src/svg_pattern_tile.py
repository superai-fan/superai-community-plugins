"""Pure-stdlib accessible SVG <pattern> hatch, crosshatch, dot, stripe, and chevron generator."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-svg-pattern-tile"

PATTERN_TYPES: dict[str, str] = {
    "diagonal": "45-degree parallel hatching lines; ideal for secondary bar series.",
    "crosshatch": "Intersecting orthogonal diagonal hatch; visually dense for baseline/alert regions.",
    "dots": "Staggered circular stipple dots; soft texture suited for map polygons.",
    "stripes_h": "Crisp horizontal stripes; pairs distinctly with vertical stripes.",
    "stripes_v": "Crisp vertical stripes; strong directional contrast for column charts.",
    "chevron": "Repeating zig-zag chevron wave; high distinctiveness in monochrome print.",
}

CVD_PALETTE = ("#0072b2", "#d55e00", "#009e73", "#cc79a7", "#e69f00", "#334155")
_PATTERN_ORDER = tuple(PATTERN_TYPES.keys())

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_pattern_def",
        "description": "Generate a reusable SVG <pattern> definition (diagonal, crosshatch, dots, stripes_h, stripes_v, chevron).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern_type": {"type": "string", "enum": list(_PATTERN_ORDER), "default": "diagonal"},
                "pattern_id": {"type": "string", "default": "sai-pat-diagonal"},
                "size": {"type": "integer", "default": 12},
                "fg_color": {"type": "string", "default": "#ffffff"},
                "bg_color": {"type": "string", "default": "#0072b2"},
                "stroke_width": {"type": "number", "default": 2.0},
                "rotation": {"type": "number", "default": 0.0},
                "opacity": {"type": "number", "default": 0.55},
            },
        },
    },
    {
        "name": "generate_pattern_sheet",
        "description": "Generate a reusable SVG <defs> sheet mapping series names to distinct CVD-safe color+pattern pairs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "series": {"type": "array", "items": {"type": "string"}},
                "palette": {"type": "array", "items": {"type": "string"}},
                "size": {"type": "integer", "default": 10},
            },
            "required": ["series"],
        },
    },
    {
        "name": "render_pattern_preview",
        "description": "Render a standalone zero-CDN SVG swatch sheet previewing pattern fills side by side.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "series": {"type": "array", "items": {"type": "string"}},
                "palette": {"type": "array", "items": {"type": "string"}},
                "swatch_width": {"type": "integer", "default": 110},
                "swatch_height": {"type": "integer", "default": 72},
            },
            "required": ["series"],
        },
    },
    {
        "name": "list_pattern_types",
        "description": "List available CVD-safe texture pattern types and visual usage tips.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _validate_hex(color: str) -> str:
    cleaned = str(color).strip().lower()
    if re.fullmatch(r"#[0-9a-f]{3}", cleaned):
        return f"#{cleaned[1]*2}{cleaned[2]*2}{cleaned[3]*2}"
    if re.fullmatch(r"#[0-9a-f]{6}", cleaned):
        return cleaned
    raise ValueError(f"Invalid hex color: {color!r}")


def _safe_id(raw: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(raw).strip()).strip("-").lower()
    if not cleaned:
        raise ValueError("pattern_id must contain alphanumeric characters.")
    if cleaned[0].isdigit():
        cleaned = f"p-{cleaned}"
    return cleaned


def list_pattern_types() -> dict[str, Any]:
    """List supported SVG hatch/pattern geometries."""
    return {
        "count": len(PATTERN_TYPES),
        "patterns": [{"type": k, "description": v} for k, v in PATTERN_TYPES.items()],
    }


def generate_pattern_def(
    pattern_type: str = "diagonal",
    pattern_id: str = "sai-pat-diagonal",
    size: int = 12,
    fg_color: str = "#ffffff",
    bg_color: str = "#0072b2",
    stroke_width: float = 2.0,
    rotation: float = 0.0,
    opacity: float = 0.55,
) -> dict[str, Any]:
    """Build a single reusable SVG <pattern> element."""
    key = pattern_type.strip().lower()
    if key not in PATTERN_TYPES:
        raise ValueError(f"Unsupported pattern_type {pattern_type!r}; choose from {_PATTERN_ORDER}.")
    if size < 4 or size > 64:
        raise ValueError("size must be between 4 and 64.")
    if stroke_width <= 0 or stroke_width > size:
        raise ValueError("stroke_width must be > 0 and <= size.")
    if not (0.05 <= opacity <= 1.0):
        raise ValueError("opacity must be between 0.05 and 1.0.")

    pid = _safe_id(pattern_id)
    fg = _validate_hex(fg_color)
    bg = _validate_hex(bg_color)
    sw = f"{stroke_width:g}"
    op = f"{round(opacity, 2):g}"
    half = size / 2.0
    qtr = size / 4.0

    if key == "diagonal":
        inner = (
            f'<path d="M0,{size} L{size},0 M-{qtr:g},{qtr:g} L{qtr:g},-{qtr:g} '
            f'M{size - qtr:g},{size + qtr:g} L{size + qtr:g},{size - qtr:g}" '
            f'stroke="{fg}" stroke-width="{sw}" stroke-opacity="{op}"/>'
        )
    elif key == "crosshatch":
        inner = (
            f'<path d="M0,{size} L{size},0 M0,0 L{size},{size}" '
            f'stroke="{fg}" stroke-width="{sw}" stroke-opacity="{op}"/>'
        )
    elif key == "dots":
        r = max(1.0, min(size * 0.22, stroke_width * 0.95))
        inner = (
            f'<circle cx="{qtr:g}" cy="{qtr:g}" r="{r:.2f}" fill="{fg}" fill-opacity="{op}"/>'
            f'<circle cx="{size - qtr:g}" cy="{size - qtr:g}" r="{r:.2f}" fill="{fg}" fill-opacity="{op}"/>'
        )
    elif key == "stripes_h":
        inner = f'<line x1="0" y1="{half:g}" x2="{size}" y2="{half:g}" stroke="{fg}" stroke-width="{sw}" stroke-opacity="{op}"/>'
    elif key == "stripes_v":
        inner = f'<line x1="{half:g}" y1="0" x2="{half:g}" y2="{size}" stroke="{fg}" stroke-width="{sw}" stroke-opacity="{op}"/>'
    else:
        inner = (
            f'<path d="M0,{half:g} L{half:g},{qtr:g} L{size},{half:g} '
            f'M0,{size} L{half:g},{size - qtr:g} L{size},{size}" '
            f'fill="none" stroke="{fg}" stroke-width="{sw}" stroke-opacity="{op}"/>'
        )

    transform = f' patternTransform="rotate({rotation:g})"' if abs(rotation) > 0.001 else ""
    pattern_xml = (
        f'<pattern id="{pid}" width="{size}" height="{size}" patternUnits="userSpaceOnUse"{transform}>'
        f'<rect width="{size}" height="{size}" fill="{bg}"/>'
        f"{inner}</pattern>"
    )
    return {
        "plugin_id": PLUGIN_ID,
        "pattern_id": pid,
        "pattern_type": key,
        "fill_ref": f"url(#{pid})",
        "bg_color": bg,
        "fg_color": fg,
        "pattern_xml": pattern_xml,
    }


def generate_pattern_sheet(
    series: list[str],
    palette: list[str] | None = None,
    size: int = 10,
) -> dict[str, Any]:
    """Generate a reusable <defs> block pairing series labels with CVD-safe patterns."""
    if not isinstance(series, list) or not series:
        raise ValueError("series must be a non-empty list.")
    colors = [_validate_hex(c) for c in palette] if palette else list(CVD_PALETTE)
    defs_parts: list[str] = []
    entries: list[dict[str, str]] = []
    for idx, raw_name in enumerate(series):
        label = str(raw_name).strip()
        if not label:
            raise ValueError("Series names must be non-empty.")
        p_type = _PATTERN_ORDER[idx % len(_PATTERN_ORDER)]
        bg = colors[idx % len(colors)]
        pid = _safe_id(f"pat-{idx}-{label}")
        item = generate_pattern_def(
            pattern_type=p_type,
            pattern_id=pid,
            size=size,
            fg_color="#ffffff",
            bg_color=bg,
            stroke_width=1.8,
            opacity=0.6,
        )
        defs_parts.append(item["pattern_xml"])
        entries.append({
            "series": label,
            "pattern_id": item["pattern_id"],
            "pattern_type": p_type,
            "bg_color": bg,
            "fill_ref": item["fill_ref"],
        })
    return {
        "count": len(entries),
        "entries": entries,
        "defs_xml": "<defs>" + "".join(defs_parts) + "</defs>",
    }


def render_pattern_preview(
    series: list[str],
    palette: list[str] | None = None,
    swatch_width: int = 110,
    swatch_height: int = 72,
) -> dict[str, Any]:
    """Render a standalone zero-CDN SVG preview card showing pattern fills side by side."""
    if swatch_width < 40 or swatch_height < 32:
        raise ValueError("swatch_width must be >= 40 and swatch_height >= 32.")
    sheet = generate_pattern_sheet(series=series, palette=palette, size=10)
    gap = 14
    pad = 16
    total_w = pad * 2 + sheet["count"] * swatch_width + max(0, sheet["count"] - 1) * gap
    total_h = pad * 2 + swatch_height + 28
    rects: list[str] = []
    for idx, entry in enumerate(sheet["entries"]):
        x = pad + idx * (swatch_width + gap)
        label = html.escape(entry["series"])
        rects.append(
            f'<rect x="{x}" y="{pad}" width="{swatch_width}" height="{swatch_height}" rx="8" '
            f'fill="{entry["fill_ref"]}" stroke="#334155" stroke-width="1"/>'
            f'<text x="{x + swatch_width / 2:g}" y="{pad + swatch_height + 18}" '
            f'text-anchor="middle" font-family="system-ui,sans-serif" font-size="12" fill="#1e293b">{label}</text>'
        )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total_w} {total_h}" '
        f'width="{total_w}" height="{total_h}" role="img" aria-label="SVG Pattern Fill Preview">'
        f"<title>SVG Pattern Fill Preview</title>"
        f"{sheet['defs_xml']}"
        f'<rect width="{total_w}" height="{total_h}" rx="10" fill="#f8fafc"/>'
        + "".join(rects)
        + "</svg>"
    )
    return {
        "count": sheet["count"],
        "width": total_w,
        "height": total_h,
        "entries": sheet["entries"],
        "svg": svg,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for svg-pattern-tile."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "generate_pattern_def":
        return generate_pattern_def(
            pattern_type=args.get("pattern_type", "diagonal"),
            pattern_id=args.get("pattern_id", "sai-pat-diagonal"),
            size=int(args.get("size", 12)),
            fg_color=args.get("fg_color", "#ffffff"),
            bg_color=args.get("bg_color", "#0072b2"),
            stroke_width=float(args.get("stroke_width", 2.0)),
            rotation=float(args.get("rotation", 0.0)),
            opacity=float(args.get("opacity", 0.55)),
        )
    if name == "generate_pattern_sheet":
        return generate_pattern_sheet(
            series=args["series"],
            palette=args.get("palette"),
            size=int(args.get("size", 10)),
        )
    if name == "render_pattern_preview":
        return render_pattern_preview(
            series=args["series"],
            palette=args.get("palette"),
            swatch_width=int(args.get("swatch_width", 110)),
            swatch_height=int(args.get("swatch_height", 72)),
        )
    if name == "list_pattern_types":
        return list_pattern_types()
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Accessible SVG hatch & pattern fill generator CLI")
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
