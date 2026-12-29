"""Seamless Geometric SVG Background Forge.

Clean-room pure Python 3.12 stdlib generator for tileable geometric SVG
backgrounds, URL-safe CSS data-URI snippets, alpha-composited contrast audits,
and zero-CDN HTML previews.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-svg-pattern-forge"

PATTERN_TYPES: dict[str, str] = {
    "dots": "Uniform polka/matrix dot grid.",
    "grid": "Orthogonal hairline coordinate grid.",
    "crosshatch": "Dual diagonal intersecting crosshatch lines.",
    "diagonal_stripes": "Seamless 45-degree repeating stripes.",
    "chevron": "Repeating geometric zigzag chevron wave.",
    "isometric": "Isometric triangular lattice suitable for technical canvases.",
    "waves": "Soft sinusoidal repeating horizontal waves.",
    "diamonds": "Rotated square diamond trellis.",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_pattern",
        "description": "Generate a seamless geometric SVG tile, CSS background-image data-URI rule, and contrast telemetry.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "enum": list(PATTERN_TYPES.keys())},
                "size": {"type": "integer", "description": "Tile size in px (8-160, default 24)."},
                "stroke_width": {"type": "number", "description": "Stroke width or dot radius scale (0.5-12, default 1.2)."},
                "foreground": {"type": "string", "description": "Pattern stroke/fill hex color."},
                "background": {"type": "string", "description": "Surface background hex color."},
                "opacity": {"type": "number", "description": "Pattern ink opacity in (0, 1] (default 0.14)."},
                "rotation_deg": {"type": "number", "description": "Optional pattern rotation in degrees."},
            },
            "required": ["pattern"],
        },
    },
    {
        "name": "audit_pattern_contrast",
        "description": "Compute alpha-composited ink-over-background WCAG contrast and subtlety band for background readability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "foreground": {"type": "string"},
                "background": {"type": "string"},
                "opacity": {"type": "number"},
            },
            "required": ["foreground", "background"],
        },
    },
    {
        "name": "render_preview_html",
        "description": "Build a self-contained zero-CDN HTML preview document showcasing the generated SVG pattern.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "enum": list(PATTERN_TYPES.keys())},
                "size": {"type": "integer"},
                "stroke_width": {"type": "number"},
                "foreground": {"type": "string"},
                "background": {"type": "string"},
                "opacity": {"type": "number"},
                "title": {"type": "string"},
            },
            "required": ["pattern"],
        },
    },
    {
        "name": "list_pattern_types",
        "description": "List supported seamless SVG pattern types and recommended defaults.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _parse_hex(color: str) -> tuple[int, int, int]:
    if not isinstance(color, str):
        raise ValueError("Color must be a hex string.")
    raw = color.strip()
    if raw.startswith("#"):
        raw = raw[1:]
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6:
        raise ValueError(f"Invalid hex color: {color!r}")
    try:
        return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))
    except ValueError as exc:
        raise ValueError(f"Invalid hex digits in color: {color!r}") from exc


def _rgb_to_hex(r: float, g: float, b: float) -> str:
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, int(round(c)))) for c in (r, g, b)))


def _luminance(hex_color: str) -> float:
    chans: list[float] = []
    for raw in _parse_hex(hex_color):
        s = raw / 255.0
        chans.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * chans[0] + 0.7152 * chans[1] + 0.0722 * chans[2]


def _contrast_ratio(fg: str, bg: str) -> float:
    l1, l2 = _luminance(fg), _luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def _encode_svg_data_uri(svg: str) -> str:
    compact = " ".join(svg.strip().split())
    replacements = (
        ("%", "%25"),
        ("#", "%23"),
        ("<", "%3C"),
        (">", "%3E"),
        ('"', "'"),
    )
    for src, dst in replacements:
        compact = compact.replace(src, dst)
    return f"data:image/svg+xml,{compact}"


def audit_pattern_contrast(
    foreground: str,
    background: str,
    opacity: float = 0.14,
) -> dict[str, Any]:
    """Audit effective alpha-composited contrast between pattern ink and canvas."""
    if not (0.0 < opacity <= 1.0):
        raise ValueError("opacity must be in (0.0, 1.0].")
    fr, fg, fb = _parse_hex(foreground)
    br, bg, bb = _parse_hex(background)
    comp_hex = _rgb_to_hex(
        fr * opacity + br * (1.0 - opacity),
        fg * opacity + bg * (1.0 - opacity),
        fb * opacity + bb * (1.0 - opacity),
    )
    effective_ratio = _contrast_ratio(comp_hex, _rgb_to_hex(br, bg, bb))
    if effective_ratio <= 1.25:
        band = "subtle"
        note = "Low visual noise; ideal behind body text and dense UI panels."
    elif effective_ratio <= 1.9:
        band = "balanced"
        note = "Crisp texture suitable for cards, hero banners, and slide backdrops."
    else:
        band = "bold"
        note = "High-contrast pattern; lower opacity below 0.2 when placing small text on top."

    return {
        "foreground": _rgb_to_hex(fr, fg, fb),
        "background": _rgb_to_hex(br, bg, bb),
        "opacity": round(opacity, 3),
        "composited_ink": comp_hex,
        "effective_contrast_ratio": round(effective_ratio, 3),
        "subtlety_band": band,
        "recommendation": note,
    }


def _pattern_inner_markup(
    pattern: str,
    width: int,
    height: int,
    stroke_width: float,
    fg: str,
    opacity: float,
) -> str:
    op = f"{opacity:.3f}".rstrip("0").rstrip(".")
    sw = f"{stroke_width:g}"
    half_w = width / 2.0
    half_h = height / 2.0

    if pattern == "dots":
        r = f"{max(0.6, stroke_width):g}"
        return f'<circle cx="{half_w:g}" cy="{half_h:g}" r="{r}" fill="{fg}" fill-opacity="{op}"/>'
    if pattern == "grid":
        return (
            f'<path d="M {width} 0 L 0 0 0 {height}" fill="none" stroke="{fg}" '
            f'stroke-opacity="{op}" stroke-width="{sw}"/>'
        )
    if pattern == "crosshatch":
        return (
            f'<path d="M 0 {height} L {width} 0 M 0 0 L {width} {height}" '
            f'fill="none" stroke="{fg}" stroke-opacity="{op}" stroke-width="{sw}"/>'
        )
    if pattern == "diagonal_stripes":
        return (
            f'<path d="M -{half_w:g} {half_h:g} L {half_w:g} -{half_h:g} '
            f'M 0 {height} L {width} 0 M {half_w:g} {height + half_h:g} L {width + half_w:g} {half_h:g}" '
            f'fill="none" stroke="{fg}" stroke-opacity="{op}" stroke-width="{sw}"/>'
        )
    if pattern == "chevron":
        return (
            f'<path d="M 0 {half_h:g} L {half_w:g} 0 L {width} {half_h:g} '
            f'M 0 {height} L {half_w:g} {half_h:g} L {width} {height}" '
            f'fill="none" stroke="{fg}" stroke-opacity="{op}" stroke-width="{sw}" stroke-linecap="square"/>'
        )
    if pattern == "isometric":
        return (
            f'<path d="M 0 {half_h:g} L {width} {half_h:g} '
            f'M {half_w:g} 0 L {width} {height} M {half_w:g} 0 L 0 {height}" '
            f'fill="none" stroke="{fg}" stroke-opacity="{op}" stroke-width="{sw}"/>'
        )
    if pattern == "waves":
        return (
            f'<path d="M 0 {half_h:g} Q {width * 0.25:g} 0 {half_w:g} {half_h:g} '
            f'T {width} {half_h:g}" fill="none" stroke="{fg}" '
            f'stroke-opacity="{op}" stroke-width="{sw}"/>'
        )
    # diamonds
    return (
        f'<polygon points="{half_w:g},0 {width},{half_h:g} {half_w:g},{height} 0,{half_h:g}" '
        f'fill="none" stroke="{fg}" stroke-opacity="{op}" stroke-width="{sw}"/>'
    )


def generate_pattern(
    pattern: str,
    size: int = 24,
    stroke_width: float = 1.2,
    foreground: str = "#334155",
    background: str = "#f8fafc",
    opacity: float = 0.14,
    rotation_deg: float = 0.0,
) -> dict[str, Any]:
    """Generate a seamless geometric SVG pattern tile and CSS data-URI snippet."""
    key = pattern.strip().lower()
    if key not in PATTERN_TYPES:
        raise ValueError(f"Unknown pattern: {pattern!r}. Choose from {list(PATTERN_TYPES)}.")
    if size < 8 or size > 160:
        raise ValueError("size must be between 8 and 160.")
    if stroke_width < 0.5 or stroke_width > 12.0:
        raise ValueError("stroke_width must be between 0.5 and 12.0.")
    contrast = audit_pattern_contrast(foreground, background, opacity)
    fg = contrast["foreground"]
    bg = contrast["background"]

    width = int(size)
    height = int(round(size * 0.866)) if key == "isometric" else int(size)
    inner = _pattern_inner_markup(key, width, height, stroke_width, fg, opacity)
    if abs(rotation_deg) > 1e-6:
        inner = f'<g transform="rotate({rotation_deg:g} {width / 2.0:g} {height / 2.0:g})">{inner}</g>'

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">{inner}</svg>'
    )
    data_uri = _encode_svg_data_uri(svg)
    css = "\n".join([
        ".pattern-surface {",
        f"  background-color: {bg};",
        f'  background-image: url("{data_uri}");',
        f"  background-size: {width}px {height}px;",
        "  background-repeat: repeat;",
        "}",
    ])
    return {
        "pattern": key,
        "tile_px": {"width": width, "height": height},
        "svg_bytes": len(svg.encode("utf-8")),
        "svg": svg,
        "data_uri": data_uri,
        "css": css,
        "contrast": contrast,
    }


def render_preview_html(
    pattern: str,
    size: int = 24,
    stroke_width: float = 1.2,
    foreground: str = "#334155",
    background: str = "#f8fafc",
    opacity: float = 0.14,
    title: str = "SVG Pattern Preview",
) -> dict[str, Any]:
    """Generate a self-contained zero-CDN HTML preview document for a pattern."""
    generated = generate_pattern(
        pattern=pattern,
        size=size,
        stroke_width=stroke_width,
        foreground=foreground,
        background=background,
        opacity=opacity,
    )
    safe_title = html.escape(title.strip() or "SVG Pattern Preview")
    doc = "\n".join([
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '  <meta charset="utf-8" />',
        f"  <title>{safe_title}</title>",
        "  <style>",
        "    body { margin: 0; font-family: system-ui, sans-serif; }",
        f"    {generated['css']}",
        "    .preview-box { min-height: 280px; display: grid; place-items: center; padding: 32px; }",
        "    .card { background: #ffffff; color: #0f172a; padding: 20px 28px; border-radius: 12px; border: 1px solid #cbd5e1; }",
        "  </style>",
        "</head>",
        "<body>",
        '  <main class="pattern-surface preview-box">',
        '    <div class="card">',
        f"      <h1>{safe_title}</h1>",
        f"      <p>Pattern: <strong>{html.escape(generated['pattern'])}</strong> | "
        f"Tile: {generated['tile_px']['width']}x{generated['tile_px']['height']}px | "
        f"Band: {generated['contrast']['subtlety_band']}</p>",
        "    </div>",
        "  </main>",
        "</body>",
        "</html>",
    ])
    return {
        "pattern": generated["pattern"],
        "byte_length": len(doc.encode("utf-8")),
        "html": doc,
    }


def list_pattern_types() -> dict[str, Any]:
    """Return available pattern generators and default options."""
    return {
        "patterns": PATTERN_TYPES,
        "defaults": {
            "size": 24,
            "stroke_width": 1.2,
            "foreground": "#334155",
            "background": "#f8fafc",
            "opacity": 0.14,
        },
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "generate_pattern":
            data = generate_pattern(
                pattern=args["pattern"],
                size=int(args.get("size", 24)),
                stroke_width=float(args.get("stroke_width", 1.2)),
                foreground=args.get("foreground", "#334155"),
                background=args.get("background", "#f8fafc"),
                opacity=float(args.get("opacity", 0.14)),
                rotation_deg=float(args.get("rotation_deg", 0.0)),
            )
        elif name == "audit_pattern_contrast":
            data = audit_pattern_contrast(
                foreground=args["foreground"],
                background=args["background"],
                opacity=float(args.get("opacity", 0.14)),
            )
        elif name == "render_preview_html":
            data = render_preview_html(
                pattern=args["pattern"],
                size=int(args.get("size", 24)),
                stroke_width=float(args.get("stroke_width", 1.2)),
                foreground=args.get("foreground", "#334155"),
                background=args.get("background", "#f8fafc"),
                opacity=float(args.get("opacity", 0.14)),
                title=args.get("title", "SVG Pattern Preview"),
            )
        elif name == "list_pattern_types":
            data = list_pattern_types()
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seamless Geometric SVG Background Forge CLI")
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
