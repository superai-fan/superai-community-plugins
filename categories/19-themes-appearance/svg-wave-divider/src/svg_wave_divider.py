"""Pure-stdlib deterministic cubic-Bezier SVG wave divider and organic blob generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import random
import re
import sys
from typing import Any

PLUGIN_ID = "superai-svg-wave-divider"

SUPPORTED_STYLES = ("wave", "curve", "tilt", "peaks")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_wave_divider",
        "description": "Generate a deterministic cubic-Bezier SVG section divider (wave, curve, tilt, or peaks).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "style": {"type": "string", "enum": list(SUPPORTED_STYLES), "default": "wave"},
                "width": {"type": "integer", "default": 1440},
                "height": {"type": "integer", "default": 160},
                "amplitude": {"type": "number", "default": 0.45},
                "frequency": {"type": "integer", "default": 3},
                "phase": {"type": "number", "default": 0.0},
                "fill_color": {"type": "string", "default": "#4f46e5"},
                "bg_color": {"type": "string", "default": "none"},
                "flip_x": {"type": "boolean", "default": False},
                "flip_y": {"type": "boolean", "default": False},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "generate_layered_waves",
        "description": "Generate multi-layer stacked SVG wave transitions with custom brand palettes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {"type": "integer", "default": 1440},
                "height": {"type": "integer", "default": 220},
                "layers": {"type": "integer", "default": 3},
                "palette": {"type": "array", "items": {"type": "string"}},
                "frequency": {"type": "integer", "default": 2},
                "bg_color": {"type": "string", "default": "none"},
                "flip_y": {"type": "boolean", "default": False},
                "seed": {"type": "integer", "default": 7},
            },
        },
    },
    {
        "name": "generate_organic_blob",
        "description": "Generate a deterministic smooth closed organic SVG blob via Catmull-Rom cubic Bezier curves.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "size": {"type": "integer", "default": 400},
                "points": {"type": "integer", "default": 8},
                "irregularity": {"type": "number", "default": 0.28},
                "palette": {"type": "array", "items": {"type": "string"}},
                "gradient_angle": {"type": "number", "default": 135.0},
                "seed": {"type": "integer", "default": 19},
                "stroke_color": {"type": "string", "default": "none"},
                "stroke_width": {"type": "number", "default": 0.0},
            },
        },
    },
    {
        "name": "export_divider_css",
        "description": "Export a zero-CDN CSS data-URI background-image and mask-image snippet for an SVG divider.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "class_name": {"type": "string", "default": "section-wave"},
                "style": {"type": "string", "enum": list(SUPPORTED_STYLES), "default": "wave"},
                "width": {"type": "integer", "default": 1440},
                "height": {"type": "integer", "default": 140},
                "fill_color": {"type": "string", "default": "#4f46e5"},
                "flip_y": {"type": "boolean", "default": False},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
]


def _validate_hex(color: str, allow_none: bool = False) -> str:
    if not isinstance(color, str):
        raise ValueError("Color must be a string.")
    cleaned = color.strip().lower()
    if allow_none and cleaned in {"none", "transparent"}:
        return "none"
    if re.fullmatch(r"#[0-9a-f]{3}", cleaned):
        return f"#{cleaned[1]*2}{cleaned[2]*2}{cleaned[3]*2}"
    if re.fullmatch(r"#[0-9a-f]{6}", cleaned):
        return cleaned
    raise ValueError(f"Invalid hex color: {color!r}")


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    norm = _validate_hex(color)
    return (int(norm[1:3], 16), int(norm[3:5], 16), int(norm[5:7], 16))


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{max(0, min(255, rgb[0])):02x}{max(0, min(255, rgb[1])):02x}{max(0, min(255, rgb[2])):02x}"


def _blend_hex(hex_a: str, hex_b: str, t: float) -> str:
    ra, ga, ba = _hex_to_rgb(hex_a)
    rb, gb, bb = _hex_to_rgb(hex_b)
    ratio = max(0.0, min(1.0, t))
    return _rgb_to_hex((
        int(round(ra + (rb - ra) * ratio)),
        int(round(ga + (gb - ga) * ratio)),
        int(round(ba + (bb - ba) * ratio)),
    ))


def _fmt(val: float) -> str:
    rounded = round(val, 2)
    if abs(rounded) < 0.005:
        return "0"
    text = f"{rounded:.2f}".rstrip("0").rstrip(".")
    return text


def _encode_svg_data_uri(svg: str) -> str:
    compact = re.sub(r"\s+", " ", svg).strip()
    replacements = (
        ("%", "%25"),
        ("#", "%23"),
        ("<", "%3C"),
        (">", "%3E"),
        ('"', "'"),
        ("{", "%7B"),
        ("}", "%7D"),
        (" ", "%20"),
    )
    encoded = compact
    for src, dst in replacements:
        encoded = encoded.replace(src, dst)
    return f"data:image/svg+xml;charset=utf-8,{encoded}"


def _catmull_rom_open_path(points: list[tuple[float, float]], width: int, height: int, tension: float = 0.25) -> str:
    if len(points) < 2:
        raise ValueError("Need at least 2 control points for wave path.")
    cmds = [f"M{_fmt(points[0][0])},{_fmt(points[0][1])}"]
    n = len(points)
    for i in range(n - 1):
        p0 = points[i - 1] if i > 0 else points[i]
        p1 = points[i]
        p2 = points[i + 1]
        p3 = points[i + 2] if i + 2 < n else points[i + 1]
        c1x = p1[0] + (p2[0] - p0[0]) * tension
        c1y = p1[1] + (p2[1] - p0[1]) * tension
        c2x = p2[0] - (p3[0] - p1[0]) * tension
        c2y = p2[1] - (p3[1] - p1[1]) * tension
        cmds.append(f"C{_fmt(c1x)},{_fmt(c1y)} {_fmt(c2x)},{_fmt(c2y)} {_fmt(p2[0])},{_fmt(p2[1])}")
    cmds.append(f"L{width},{height} L0,{height} Z")
    return " ".join(cmds)


def _catmull_rom_closed_path(points: list[tuple[float, float]], factor: float = 1.0 / 6.0) -> str:
    n = len(points)
    if n < 3:
        raise ValueError("Need at least 3 control points for a closed blob.")
    cmds = [f"M{_fmt(points[0][0])},{_fmt(points[0][1])}"]
    for i in range(n):
        p0 = points[(i - 1) % n]
        p1 = points[i]
        p2 = points[(i + 1) % n]
        p3 = points[(i + 2) % n]
        c1x = p1[0] + (p2[0] - p0[0]) * factor
        c1y = p1[1] + (p2[1] - p0[1]) * factor
        c2x = p2[0] - (p3[0] - p1[0]) * factor
        c2y = p2[1] - (p3[1] - p1[1]) * factor
        cmds.append(f"C{_fmt(c1x)},{_fmt(c1y)} {_fmt(c2x)},{_fmt(c2y)} {_fmt(p2[0])},{_fmt(p2[1])}")
    cmds.append("Z")
    return " ".join(cmds)


def _build_wave_points(
    style: str,
    width: int,
    height: int,
    amplitude: float,
    frequency: int,
    phase: float,
    seed: int,
) -> list[tuple[float, float]]:
    rng = random.Random(seed)
    mid_y = height * 0.52
    amp_px = height * max(0.05, min(0.48, amplitude))
    if style == "wave":
        segments = max(4, frequency * 4)
        pts: list[tuple[float, float]] = []
        for idx in range(segments + 1):
            t = idx / segments
            x = t * width
            jitter = rng.uniform(-0.08, 0.08) * amp_px if 0 < idx < segments else 0.0
            y = mid_y + math.sin(t * frequency * 2.0 * math.pi + phase) * amp_px + jitter
            y = max(4.0, min(height - 4.0, y))
            pts.append((x, y))
        return pts
    if style == "curve":
        edge_y = mid_y - amp_px * 0.45
        peak_y = min(height - 6.0, mid_y + amp_px * 0.85)
        offset = math.sin(phase) * width * 0.12
        return [
            (0.0, edge_y),
            (width * 0.28 + offset * 0.4, (edge_y + peak_y) * 0.52),
            (width * 0.5 + offset, peak_y),
            (width * 0.72 + offset * 0.4, (edge_y + peak_y) * 0.52),
            (float(width), edge_y),
        ]
    if style == "tilt":
        left_y = max(6.0, mid_y - amp_px * 0.75)
        right_y = min(height - 6.0, mid_y + amp_px * 0.75)
        return [(0.0, left_y), (float(width), right_y)]
    if style == "peaks":
        segments = max(2, frequency * 2)
        pts = []
        for idx in range(segments + 1):
            t = idx / segments
            x = t * width
            base = -amp_px * 0.65 if idx % 2 == 0 else amp_px * 0.65
            jitter = rng.uniform(-0.18, 0.18) * amp_px if 0 < idx < segments else 0.0
            y = max(6.0, min(height - 6.0, mid_y + base + jitter))
            pts.append((x, y))
        return pts
    raise ValueError(f"Unsupported wave style: {style!r}")


def _transform_attr(width: int, height: int, flip_x: bool, flip_y: bool) -> str:
    if not flip_x and not flip_y:
        return ""
    sx = -1 if flip_x else 1
    sy = -1 if flip_y else 1
    tx = width if flip_x else 0
    ty = height if flip_y else 0
    return f' transform="translate({tx},{ty}) scale({sx},{sy})"'


def generate_wave_divider(
    style: str = "wave",
    width: int = 1440,
    height: int = 160,
    amplitude: float = 0.45,
    frequency: int = 3,
    phase: float = 0.0,
    fill_color: str = "#4f46e5",
    bg_color: str = "none",
    flip_x: bool = False,
    flip_y: bool = False,
    seed: int = 42,
) -> dict[str, Any]:
    """Generate a single-layer deterministic SVG section divider."""
    if style not in SUPPORTED_STYLES:
        raise ValueError(f"style must be one of {SUPPORTED_STYLES}, got {style!r}")
    if width < 64 or height < 24:
        raise ValueError("width must be >= 64 and height must be >= 24.")
    if frequency < 1 or frequency > 16:
        raise ValueError("frequency must be between 1 and 16.")
    fill_hex = _validate_hex(fill_color)
    bg_hex = _validate_hex(bg_color, allow_none=True)
    pts = _build_wave_points(style, width, height, amplitude, frequency, phase, seed)
    if style in {"tilt", "peaks"}:
        segs = [f"M{_fmt(pts[0][0])},{_fmt(pts[0][1])}"]
        segs.extend(f"L{_fmt(px)},{_fmt(py)}" for px, py in pts[1:])
        segs.append(f"L{width},{height} L0,{height} Z")
        path_d = " ".join(segs)
    else:
        path_d = _catmull_rom_open_path(pts, width, height)

    bg_rect = "" if bg_hex == "none" else f'<rect width="{width}" height="{height}" fill="{bg_hex}"/>'
    transform = _transform_attr(width, height, flip_x, flip_y)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" preserveAspectRatio="none" role="img" aria-hidden="true">'
        f"{bg_rect}"
        f'<g{transform}><path d="{path_d}" fill="{fill_hex}"/></g>'
        f"</svg>"
    )
    return {
        "plugin_id": PLUGIN_ID,
        "style": style,
        "width": width,
        "height": height,
        "fill_color": fill_hex,
        "point_count": len(pts),
        "path_d": path_d,
        "svg": svg,
    }


def generate_layered_waves(
    width: int = 1440,
    height: int = 220,
    layers: int = 3,
    palette: list[str] | None = None,
    frequency: int = 2,
    bg_color: str = "none",
    flip_y: bool = False,
    seed: int = 7,
) -> dict[str, Any]:
    """Generate a multi-layer stacked SVG wave transition with custom brand colors."""
    if layers < 2 or layers > 7:
        raise ValueError("layers must be between 2 and 7.")
    if width < 64 or height < 48:
        raise ValueError("width must be >= 64 and height must be >= 48.")
    bg_hex = _validate_hex(bg_color, allow_none=True)
    if palette and len(palette) > 0:
        valid_pal = [_validate_hex(c) for c in palette]
    else:
        valid_pal = ["#312e81", "#4f46e5", "#818cf8"]

    layer_colors: list[str] = []
    if len(valid_pal) == 1:
        base = valid_pal[0]
        for idx in range(layers):
            layer_colors.append(_blend_hex(base, "#ffffff", idx * 0.22))
    else:
        for idx in range(layers):
            pos = idx / max(1, layers - 1) * (len(valid_pal) - 1)
            lo = int(math.floor(pos))
            hi = min(len(valid_pal) - 1, lo + 1)
            layer_colors.append(_blend_hex(valid_pal[lo], valid_pal[hi], pos - lo))

    paths: list[str] = []
    layer_meta: list[dict[str, Any]] = []
    for idx in range(layers):
        t = idx / max(1, layers - 1)
        band_top = height * (0.14 + 0.42 * t)
        band_height = max(24, int(round(height - band_top)))
        pts = _build_wave_points(
            style="wave",
            width=width,
            height=band_height,
            amplitude=0.38 - 0.04 * idx,
            frequency=frequency + (idx % 2),
            phase=idx * 1.15,
            seed=seed + idx * 17,
        )
        shifted = [(px, py + (height - band_height)) for px, py in pts]
        path_d = _catmull_rom_open_path(shifted, width, height)
        opacity = round(0.45 + 0.55 * t, 2)
        color = layer_colors[idx]
        paths.append(f'<path d="{path_d}" fill="{color}" fill-opacity="{opacity}"/>')
        layer_meta.append({"index": idx, "color": color, "opacity": opacity})

    bg_rect = "" if bg_hex == "none" else f'<rect width="{width}" height="{height}" fill="{bg_hex}"/>'
    transform = _transform_attr(width, height, False, flip_y)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" preserveAspectRatio="none" role="img" aria-hidden="true">'
        f"{bg_rect}<g{transform}>" + "".join(paths) + "</g></svg>"
    )
    return {
        "plugin_id": PLUGIN_ID,
        "width": width,
        "height": height,
        "layer_count": layers,
        "layers": layer_meta,
        "svg": svg,
    }


def generate_organic_blob(
    size: int = 400,
    points: int = 8,
    irregularity: float = 0.28,
    palette: list[str] | None = None,
    gradient_angle: float = 135.0,
    seed: int = 19,
    stroke_color: str = "none",
    stroke_width: float = 0.0,
) -> dict[str, Any]:
    """Synthesize a smooth closed organic SVG blob from seeded radial anchors."""
    if size < 64:
        raise ValueError("size must be >= 64.")
    if points < 4 or points > 20:
        raise ValueError("points must be between 4 and 20.")
    if not (0.0 <= irregularity <= 0.55):
        raise ValueError("irregularity must be between 0.0 and 0.55.")
    stroke_hex = _validate_hex(stroke_color, allow_none=True)
    pal = [_validate_hex(c) for c in (palette or ["#6366f1", "#06b6d4"])]
    rng = random.Random(seed)
    center = size / 2.0
    base_radius = size * 0.36
    anchors: list[tuple[float, float]] = []
    for idx in range(points):
        angle = (2.0 * math.pi * idx) / points
        radial_scale = 1.0 + rng.uniform(-irregularity, irregularity)
        radius = base_radius * radial_scale
        anchors.append((center + math.cos(angle) * radius, center + math.sin(angle) * radius))

    path_d = _catmull_rom_closed_path(anchors)
    defs = ""
    if len(pal) >= 2:
        rad = math.radians(gradient_angle)
        x1 = 50.0 - math.cos(rad) * 50.0
        y1 = 50.0 - math.sin(rad) * 50.0
        x2 = 50.0 + math.cos(rad) * 50.0
        y2 = 50.0 + math.sin(rad) * 50.0
        grad_id = f"blob-grad-{seed}"
        stops: list[str] = []
        for idx, color in enumerate(pal):
            pct = int(round((idx / (len(pal) - 1)) * 100))
            stops.append(f'<stop offset="{pct}%" stop-color="{color}"/>')
        defs = (
            f'<defs><linearGradient id="{html.escape(grad_id)}" x1="{_fmt(x1)}%" y1="{_fmt(y1)}%" '
            f'x2="{_fmt(x2)}%" y2="{_fmt(y2)}%">' + "".join(stops) + "</linearGradient></defs>"
        )
        fill_attr = f"url(#{grad_id})"
    else:
        fill_attr = pal[0]

    stroke_attr = ""
    if stroke_hex != "none" and stroke_width > 0:
        stroke_attr = f' stroke="{stroke_hex}" stroke-width="{_fmt(stroke_width)}"'
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
        f'width="{size}" height="{size}" role="img" aria-hidden="true">'
        f'{defs}<path d="{path_d}" fill="{fill_attr}"{stroke_attr}/></svg>'
    )
    return {
        "plugin_id": PLUGIN_ID,
        "size": size,
        "points": points,
        "seed": seed,
        "palette": pal,
        "path_d": path_d,
        "svg": svg,
    }


def export_divider_css(
    class_name: str = "section-wave",
    style: str = "wave",
    width: int = 1440,
    height: int = 140,
    fill_color: str = "#4f46e5",
    flip_y: bool = False,
    seed: int = 42,
) -> dict[str, Any]:
    """Build zero-CDN CSS background-image and mask-image rules for a generated wave divider."""
    safe_cls = re.sub(r"[^a-zA-Z0-9_-]", "-", class_name.strip()).strip("-") or "section-wave"
    wave = generate_wave_divider(
        style=style,
        width=width,
        height=height,
        fill_color=fill_color,
        flip_y=flip_y,
        seed=seed,
    )
    data_uri = _encode_svg_data_uri(wave["svg"])
    css = (
        f".{safe_cls} {{\n"
        f"  width: 100%;\n"
        f"  height: {height}px;\n"
        f"  background-repeat: no-repeat;\n"
        f"  background-size: 100% 100%;\n"
        f'  background-image: url("{data_uri}");\n'
        f"}}\n\n"
        f".{safe_cls}--mask {{\n"
        f"  width: 100%;\n"
        f"  height: {height}px;\n"
        f"  background-color: currentColor;\n"
        f'  mask: url("{data_uri}") no-repeat center / 100% 100%;\n'
        f'  -webkit-mask: url("{data_uri}") no-repeat center / 100% 100%;\n'
        f"}}"
    )
    return {
        "class_name": safe_cls,
        "data_uri": data_uri,
        "css": css,
        "byte_length": len(wave["svg"].encode("utf-8")),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for svg-wave-divider."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "generate_wave_divider":
        return generate_wave_divider(
            style=args.get("style", "wave"),
            width=int(args.get("width", 1440)),
            height=int(args.get("height", 160)),
            amplitude=float(args.get("amplitude", 0.45)),
            frequency=int(args.get("frequency", 3)),
            phase=float(args.get("phase", 0.0)),
            fill_color=args.get("fill_color", "#4f46e5"),
            bg_color=args.get("bg_color", "none"),
            flip_x=bool(args.get("flip_x", False)),
            flip_y=bool(args.get("flip_y", False)),
            seed=int(args.get("seed", 42)),
        )
    if name == "generate_layered_waves":
        return generate_layered_waves(
            width=int(args.get("width", 1440)),
            height=int(args.get("height", 220)),
            layers=int(args.get("layers", 3)),
            palette=args.get("palette"),
            frequency=int(args.get("frequency", 2)),
            bg_color=args.get("bg_color", "none"),
            flip_y=bool(args.get("flip_y", False)),
            seed=int(args.get("seed", 7)),
        )
    if name == "generate_organic_blob":
        return generate_organic_blob(
            size=int(args.get("size", 400)),
            points=int(args.get("points", 8)),
            irregularity=float(args.get("irregularity", 0.28)),
            palette=args.get("palette"),
            gradient_angle=float(args.get("gradient_angle", 135.0)),
            seed=int(args.get("seed", 19)),
            stroke_color=args.get("stroke_color", "none"),
            stroke_width=float(args.get("stroke_width", 0.0)),
        )
    if name == "export_divider_css":
        return export_divider_css(
            class_name=args.get("class_name", "section-wave"),
            style=args.get("style", "wave"),
            width=int(args.get("width", 1440)),
            height=int(args.get("height", 140)),
            fill_color=args.get("fill_color", "#4f46e5"),
            flip_y=bool(args.get("flip_y", False)),
            seed=int(args.get("seed", 42)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Smooth SVG section wave & organic blob generator CLI")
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
