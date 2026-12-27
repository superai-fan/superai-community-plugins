"""Pure-Python 3.12 stdlib color converter, WCAG contrast checker, & palette lab."""

from __future__ import annotations

import argparse
import colorsys
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-palette-color-lab"

_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_RGB_RE = re.compile(r"^rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)$", re.IGNORECASE)
_HSL_RE = re.compile(r"^hsl\(\s*([0-9.]+)\s*,\s*([0-9.]+)%\s*,\s*([0-9.]+)%\s*\)$", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "convert_color",
        "description": "Convert a color string (HEX, rgb(), hsl()) to HEX, RGB, HSL, luminance, and approximate OKLCH.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "color": {"type": "string", "description": "Input color string, e.g. #2563eb or rgb(37,99,235)."}
            },
            "required": ["color"],
            "additionalProperties": False,
        },
    },
    {
        "name": "check_contrast",
        "description": "Compute WCAG 2.1 contrast ratio and AA/AAA compliance between two colors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "foreground": {"type": "string", "description": "Foreground/text color."},
                "background": {"type": "string", "description": "Background color."},
            },
            "required": ["foreground", "background"],
            "additionalProperties": False,
        },
    },
    {
        "name": "generate_palette",
        "description": "Generate a harmonic palette and export CSS custom properties and an SVG swatch strip.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base": {"type": "string", "description": "Base color."},
                "harmony": {
                    "type": "string",
                    "description": "Scheme: complementary, analogous, triadic, split_complementary, or monochrome.",
                },
                "prefix": {"type": "string", "description": "CSS variable prefix (default: color)."},
            },
            "required": ["base"],
            "additionalProperties": False,
        },
    },
]


def _clamp_u8(val: float) -> int:
    return max(0, min(255, int(round(val))))


def parse_color_rgb(spec: str) -> tuple[int, int, int]:
    s = str(spec).strip()
    mh = _HEX_RE.match(s)
    if mh:
        h = mh.group(1)
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    mr = _RGB_RE.match(s)
    if mr:
        vals = tuple(int(g) for g in mr.groups())
        if any(v > 255 for v in vals):
            raise ValueError(f"RGB channel out of range 0..255: {spec!r}")
        return vals  # type: ignore[return-value]
    ml = _HSL_RE.match(s)
    if ml:
        h = (float(ml.group(1)) % 360.0) / 360.0
        sat = max(0.0, min(100.0, float(ml.group(2)))) / 100.0
        lit = max(0.0, min(100.0, float(ml.group(3)))) / 100.0
        r, g, b = colorsys.hls_to_rgb(h, lit, sat)
        return _clamp_u8(r * 255), _clamp_u8(g * 255), _clamp_u8(b * 255)
    raise ValueError(f"Unsupported color format: {spec!r}")


def _srgb_to_linear(channel: int) -> float:
    c = channel / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(rgb: tuple[int, int, int]) -> float:
    r, g, b = (_srgb_to_linear(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _rgb_to_oklch(rgb: tuple[int, int, int]) -> dict[str, float]:
    r, g, b = (_srgb_to_linear(c) for c in rgb)
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = math.copysign(abs(l) ** (1 / 3), l), math.copysign(abs(m) ** (1 / 3), m), math.copysign(abs(s) ** (1 / 3), s)
    ok_l = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    ok_a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    ok_b = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    chroma = math.hypot(ok_a, ok_b)
    hue = (math.degrees(math.atan2(ok_b, ok_a)) + 360.0) % 360.0
    return {"L": round(ok_l, 4), "C": round(chroma, 4), "H": round(hue, 2)}


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def _rgb_to_hsl(rgb: tuple[int, int, int]) -> dict[str, float]:
    h, l, s = colorsys.rgb_to_hls(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
    return {"h": round(h * 360.0, 2), "s": round(s * 100.0, 2), "l": round(l * 100.0, 2)}


def convert_color(color: str) -> dict[str, Any]:
    rgb = parse_color_rgb(color)
    hsl = _rgb_to_hsl(rgb)
    return {
        "hex": _rgb_to_hex(rgb),
        "rgb": {"r": rgb[0], "g": rgb[1], "b": rgb[2]},
        "hsl": hsl,
        "oklch": _rgb_to_oklch(rgb),
        "luminance": round(relative_luminance(rgb), 4),
    }


def check_contrast(foreground: str, background: str) -> dict[str, Any]:
    fg = parse_color_rgb(foreground)
    bg = parse_color_rgb(background)
    l1 = relative_luminance(fg)
    l2 = relative_luminance(bg)
    lighter, darker = (l1, l2) if l1 >= l2 else (l2, l1)
    ratio = (lighter + 0.05) / (darker + 0.05)
    return {
        "foreground": _rgb_to_hex(fg),
        "background": _rgb_to_hex(bg),
        "ratio": round(ratio, 2),
        "aa_normal": ratio >= 4.5,
        "aa_large": ratio >= 3.0,
        "aaa_normal": ratio >= 7.0,
        "aaa_large": ratio >= 4.5,
    }


def generate_palette(
    base: str,
    harmony: str = "complementary",
    prefix: str = "color",
) -> dict[str, Any]:
    rgb = parse_color_rgb(base)
    h, l, s = colorsys.rgb_to_hls(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
    scheme = harmony.strip().lower()

    if scheme == "complementary":
        specs = [(h, s, l), ((h + 0.5) % 1.0, s, l), (h, s, max(0.15, l - 0.18)), ((h + 0.5) % 1.0, s, min(0.88, l + 0.18))]
    elif scheme == "analogous":
        specs = [((h - 30 / 360) % 1.0, s, l), (h, s, l), ((h + 30 / 360) % 1.0, s, l)]
    elif scheme == "triadic":
        specs = [(h, s, l), ((h + 1 / 3) % 1.0, s, l), ((h + 2 / 3) % 1.0, s, l)]
    elif scheme == "split_complementary":
        specs = [(h, s, l), ((h + 150 / 360) % 1.0, s, l), ((h + 210 / 360) % 1.0, s, l)]
    elif scheme == "monochrome":
        specs = [(h, s, max(0.12, min(0.92, l + d))) for d in (-0.30, -0.15, 0.0, 0.15, 0.30)]
    else:
        raise ValueError(f"Unsupported harmony scheme: {harmony!r}")

    safe_prefix = re.sub(r"[^a-zA-Z0-9_-]", "-", prefix.strip()) or "color"
    swatches: list[dict[str, Any]] = []
    css_lines = [":root {"]
    svg_parts = []
    swatch_w = 96
    total_w = swatch_w * len(specs)

    for idx, (sh, ss, sl) in enumerate(specs, start=1):
        rr, gg, bb = colorsys.hls_to_rgb(sh, sl, ss)
        c_rgb = (_clamp_u8(rr * 255), _clamp_u8(gg * 255), _clamp_u8(bb * 255))
        hx = _rgb_to_hex(c_rgb)
        text_color = "#0f172a" if relative_luminance(c_rgb) > 0.35 else "#ffffff"
        swatches.append({"name": f"--{safe_prefix}-{idx}", "hex": hx, "hsl": _rgb_to_hsl(c_rgb)})
        css_lines.append(f"  --{safe_prefix}-{idx}: {hx};")
        x = (idx - 1) * swatch_w
        svg_parts.append(
            f'<rect x="{x}" y="0" width="{swatch_w}" height="64" fill="{hx}"/>'
            f'<text x="{x + swatch_w / 2:.1f}" y="38" fill="{text_color}" '
            f'font-family="monospace" font-size="11" text-anchor="middle">{hx}</text>'
        )
    css_lines.append("}")
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w}" height="64" '
        f'viewBox="0 0 {total_w} 64">{"".join(svg_parts)}</svg>'
    )
    return {
        "base": _rgb_to_hex(rgb),
        "harmony": scheme,
        "swatches": swatches,
        "css": "\n".join(css_lines),
        "svg": svg,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    try:
        if tool_name == "convert_color":
            return {"ok": True, "result": convert_color(args["color"])}
        if tool_name == "check_contrast":
            return {"ok": True, "result": check_contrast(args["foreground"], args["background"])}
        if tool_name == "generate_palette":
            return {
                "ok": True,
                "result": generate_palette(
                    args["base"],
                    str(args.get("harmony", "complementary")),
                    str(args.get("prefix", "color")),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Palette & Color Lab CLI")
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
