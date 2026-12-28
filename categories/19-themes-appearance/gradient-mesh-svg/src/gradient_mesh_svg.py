"""Perceptual OKLCH Gradient & SVG Mesh Studio.

Clean-room pure Python 3.12 stdlib generator for banding-free OKLCH gradients
with sRGB multi-stop fallbacks, soft radial-mesh SVG wallpapers, and WCAG text
overlay scrim recommendations.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from typing import Any

PLUGIN_ID = "superai-gradient-mesh-svg"

GRADIENT_PRESETS: dict[str, dict[str, Any]] = {
    "aurora": {"stops": ["#0f172a", "#0284c7", "#10b981"], "angle_deg": 135},
    "sunset_silk": {"stops": ["#f97316", "#ec4899", "#6366f1"], "angle_deg": 120},
    "ocean_glass": {"stops": ["#1e3a8a", "#0ea5e9", "#67e8f9"], "angle_deg": 145},
    "warm_paper": {"stops": ["#fef3c7", "#fde68a", "#fca5a5"], "angle_deg": 160},
    "slate_dusk": {"stops": ["#0f172a", "#1e293b", "#3b82f6"], "angle_deg": 130},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_oklch_gradient",
        "description": "Interpolate hex stops in OKLCH space to emit banding-free CSS gradients with sRGB fallback stops.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stops": {"type": "array", "items": {"type": "string"}, "minItems": 2},
                "steps": {"type": "integer", "description": "Total emitted fallback stops (3-21, default 7)."},
                "kind": {"type": "string", "enum": ["linear", "radial"]},
                "angle_deg": {"type": "number", "description": "Linear gradient angle in degrees (default 135)."},
                "hue_mode": {"type": "string", "enum": ["shorter", "longer"]},
            },
            "required": ["stops"],
        },
    },
    {
        "name": "generate_mesh_svg",
        "description": "Generate a deterministic soft radial-mesh SVG wallpaper from a palette and seed.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "colors": {"type": "array", "items": {"type": "string"}, "minItems": 2},
                "width": {"type": "integer", "description": "Canvas width in px (default 1200)."},
                "height": {"type": "integer", "description": "Canvas height in px (default 675)."},
                "seed": {"type": "integer", "description": "Deterministic placement seed (default 42)."},
                "base_color": {"type": "string", "description": "Optional base background hex (defaults to first color)."},
            },
            "required": ["colors"],
        },
    },
    {
        "name": "audit_gradient_overlay",
        "description": "Evaluate worst-case WCAG contrast for text overlaid on a list of gradient hex stops and suggest a scrim.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stops": {"type": "array", "items": {"type": "string"}, "minItems": 1},
                "text_hex": {"type": "string", "description": "Foreground text hex color (default #ffffff)."},
                "target_ratio": {"type": "number", "description": "Target WCAG contrast ratio (default 4.5)."},
            },
            "required": ["stops"],
        },
    },
    {
        "name": "list_gradient_presets",
        "description": "Return curated harmonic gradient presets ready for UI heroes and slide backdrops.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def _cbrt(v: float) -> float:
    return -((-v) ** (1.0 / 3.0)) if v < 0.0 else v ** (1.0 / 3.0)


def _parse_hex(color: str) -> tuple[float, float, float]:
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
        return (int(raw[0:2], 16) / 255.0, int(raw[2:4], 16) / 255.0, int(raw[4:6], 16) / 255.0)
    except ValueError as exc:
        raise ValueError(f"Invalid hex digits in color: {color!r}") from exc


def _rgb_to_hex(rgb: tuple[float, float, float]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*(int(round(_clamp01(c) * 255.0)) for c in rgb))


def _srgb_to_lin(c: float) -> float:
    x = _clamp01(c)
    return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4


def _lin_to_srgb(c: float) -> float:
    x = _clamp01(c)
    return 12.92 * x if x <= 0.0031308 else 1.055 * (x ** (1.0 / 2.4)) - 0.055


def _hex_to_oklch(color: str) -> tuple[float, float, float]:
    r, g, b = (_srgb_to_lin(ch) for ch in _parse_hex(color))
    l_r = _cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    m_r = _cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s_r = _cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    ok_l = 0.2104542553 * l_r + 0.7936177850 * m_r - 0.0040720468 * s_r
    ok_a = 1.9779984951 * l_r - 2.4285922050 * m_r + 0.4505937099 * s_r
    ok_b = 0.0259040371 * l_r + 0.7827717662 * m_r - 0.8086757660 * s_r
    chroma = math.hypot(ok_a, ok_b)
    hue = 0.0 if chroma < 1e-6 else (math.degrees(math.atan2(ok_b, ok_a)) % 360.0)
    return (ok_l, chroma, hue)


def _oklch_to_linear(ok_l: float, chroma: float, hue: float) -> tuple[float, float, float]:
    rad = math.radians(hue)
    a = chroma * math.cos(rad)
    b = chroma * math.sin(rad)
    l_r = ok_l + 0.3963377774 * a + 0.2158037573 * b
    m_r = ok_l - 0.1055613458 * a - 0.0638541728 * b
    s_r = ok_l - 0.0894841775 * a - 1.2914855480 * b
    lc, mc, sc = l_r ** 3, m_r ** 3, s_r ** 3
    return (
        4.0767416621 * lc - 3.3077115913 * mc + 0.2309699292 * sc,
        -1.2684380046 * lc + 2.6097574011 * mc - 0.3413193965 * sc,
        -0.0041960863 * lc - 0.7034186147 * mc + 1.7076147010 * sc,
    )


def _oklch_to_hex(ok_l: float, chroma: float, hue: float) -> str:
    low, high = 0.0, max(0.0, chroma)
    lin = _oklch_to_linear(ok_l, high, hue)
    if not all(-1e-6 <= ch <= 1.0 + 1e-6 for ch in lin):
        for _ in range(20):
            mid = (low + high) * 0.5
            test = _oklch_to_linear(ok_l, mid, hue)
            if all(-1e-6 <= ch <= 1.0 + 1e-6 for ch in test):
                low = mid
            else:
                high = mid
        lin = _oklch_to_linear(ok_l, low, hue)
    return _rgb_to_hex((_lin_to_srgb(lin[0]), _lin_to_srgb(lin[1]), _lin_to_srgb(lin[2])))


def _interp_hue(h1: float, h2: float, t: float, mode: str) -> float:
    delta = (h2 - h1) % 360.0
    if mode == "shorter" and delta > 180.0:
        delta -= 360.0
    elif mode == "longer" and 0.0 < delta <= 180.0:
        delta -= 360.0
    return (h1 + delta * t) % 360.0


def _luminance(color: str) -> float:
    r, g, b = (_srgb_to_lin(ch) for ch in _parse_hex(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(fg: str, bg: str) -> float:
    l1, l2 = _luminance(fg), _luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def generate_oklch_gradient(
    stops: list[str],
    steps: int = 7,
    kind: str = "linear",
    angle_deg: float = 135.0,
    hue_mode: str = "shorter",
) -> dict[str, Any]:
    """Interpolate input stops in OKLCH space and emit progressive CSS gradients."""
    if not isinstance(stops, list) or len(stops) < 2:
        raise ValueError("stops must contain at least 2 hex colors.")
    if steps < 3 or steps > 21:
        raise ValueError("steps must be between 3 and 21.")
    if kind not in ("linear", "radial"):
        raise ValueError("kind must be 'linear' or 'radial'.")
    if hue_mode not in ("shorter", "longer"):
        raise ValueError("hue_mode must be 'shorter' or 'longer'.")

    parsed_lch = [_hex_to_oklch(c) for c in stops]
    sampled: list[dict[str, Any]] = []
    segments = len(parsed_lch) - 1

    for i in range(steps):
        pos = i / (steps - 1)
        scaled = pos * segments
        seg_idx = min(segments - 1, int(scaled))
        local_t = scaled - seg_idx
        a_l, a_c, a_h = parsed_lch[seg_idx]
        b_l, b_c, b_h = parsed_lch[seg_idx + 1]
        cur_l = a_l + (b_l - a_l) * local_t
        cur_c = a_c + (b_c - a_c) * local_t
        if a_c < 1e-4:
            cur_h = b_h
        elif b_c < 1e-4:
            cur_h = a_h
        else:
            cur_h = _interp_hue(a_h, b_h, local_t, hue_mode)
        hx = _oklch_to_hex(cur_l, cur_c, cur_h)
        sampled.append({
            "position_pct": round(pos * 100.0, 1),
            "hex": hx,
            "oklch": [round(cur_l, 4), round(cur_c, 4), round(cur_h, 2)],
        })

    fallback_list = ", ".join(f"{item['hex']} {item['position_pct']:g}%" for item in sampled)
    norm_inputs = ", ".join(_rgb_to_hex(_parse_hex(c)) for c in stops)
    if kind == "linear":
        prefix_ok = f"linear-gradient({angle_deg:g}deg in oklch {hue_mode} hue, {norm_inputs})"
        prefix_fb = f"linear-gradient({angle_deg:g}deg, {fallback_list})"
    else:
        prefix_ok = f"radial-gradient(circle in oklch {hue_mode} hue, {norm_inputs})"
        prefix_fb = f"radial-gradient(circle, {fallback_list})"

    css = f"background-image: {prefix_fb};\nbackground-image: {prefix_ok};"
    return {
        "kind": kind,
        "hue_mode": hue_mode,
        "step_count": len(sampled),
        "stops": sampled,
        "fallback_css": prefix_fb,
        "oklch_css": prefix_ok,
        "css": css,
    }


def generate_mesh_svg(
    colors: list[str],
    width: int = 1200,
    height: int = 675,
    seed: int = 42,
    base_color: str | None = None,
) -> dict[str, Any]:
    """Generate a deterministic soft radial-mesh SVG wallpaper."""
    if not isinstance(colors, list) or len(colors) < 2:
        raise ValueError("colors must contain at least 2 hex colors.")
    if not (160 <= width <= 4096 and 160 <= height <= 4096):
        raise ValueError("width and height must be between 160 and 4096 px.")

    norm_colors = [_rgb_to_hex(_parse_hex(c)) for c in colors]
    bg = _rgb_to_hex(_parse_hex(base_color)) if base_color else norm_colors[0]
    rng = random.Random(int(seed))

    defs: list[str] = []
    blobs: list[str] = []
    blob_count = max(4, min(10, len(norm_colors) * 2))

    for idx in range(blob_count):
        col = norm_colors[idx % len(norm_colors)]
        cx = round(rng.uniform(0.08, 0.92) * 100.0, 1)
        cy = round(rng.uniform(0.10, 0.90) * 100.0, 1)
        rad = round(rng.uniform(0.42, 0.78) * 100.0, 1)
        alpha = round(rng.uniform(0.55, 0.85), 2)
        gid = f"m{idx}"
        defs.append(
            f'<radialGradient id="{gid}" cx="{cx}%" cy="{cy}%" r="{rad}%">'
            f'<stop offset="0%" stop-color="{col}" stop-opacity="{alpha}"/>'
            f'<stop offset="100%" stop-color="{col}" stop-opacity="0"/>'
            "</radialGradient>"
        )
        blobs.append(f'<rect width="{width}" height="{height}" fill="url(#{gid})"/>')

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">'
        f"<defs>{''.join(defs)}</defs>"
        f'<rect width="{width}" height="{height}" fill="{bg}"/>'
        f"{''.join(blobs)}</svg>"
    )
    return {
        "seed": seed,
        "width": width,
        "height": height,
        "blob_count": blob_count,
        "base_color": bg,
        "svg_bytes": len(svg.encode("utf-8")),
        "svg": svg,
    }


def audit_gradient_overlay(
    stops: list[str],
    text_hex: str = "#ffffff",
    target_ratio: float = 4.5,
) -> dict[str, Any]:
    """Audit worst-case WCAG contrast for overlaid text and suggest scrim opacity."""
    if not stops:
        raise ValueError("stops must contain at least 1 hex color.")
    fg = _rgb_to_hex(_parse_hex(text_hex))
    ratios = [round(_contrast(fg, _rgb_to_hex(_parse_hex(s))), 3) for s in stops]
    worst = min(ratios)
    scrim_color = (0.0, 0.0, 0.0) if _luminance(fg) >= 0.45 else (1.0, 1.0, 1.0)
    scrim_hex = "#000000" if scrim_color[0] == 0.0 else "#ffffff"
    scrim_opacity = 0.0

    if worst < target_ratio:
        for step in range(5, 96, 5):
            alpha = step / 100.0
            blended_ok = True
            for s in stops:
                sr, sg, sb = _parse_hex(s)
                mixed = _rgb_to_hex((
                    sr * (1.0 - alpha) + scrim_color[0] * alpha,
                    sg * (1.0 - alpha) + scrim_color[1] * alpha,
                    sb * (1.0 - alpha) + scrim_color[2] * alpha,
                ))
                if _contrast(fg, mixed) < target_ratio:
                    blended_ok = False
                    break
            if blended_ok:
                scrim_opacity = alpha
                break
        else:
            scrim_opacity = 0.95

    return {
        "text_hex": fg,
        "target_ratio": target_ratio,
        "stop_ratios": ratios,
        "worst_ratio": worst,
        "passes_without_scrim": worst >= target_ratio,
        "recommended_scrim": {
            "color": scrim_hex,
            "opacity": scrim_opacity,
            "css": f"rgba({int(scrim_color[0]*255)}, {int(scrim_color[1]*255)}, {int(scrim_color[2]*255)}, {scrim_opacity:.2f})",
        },
    }


def list_gradient_presets() -> dict[str, Any]:
    """Return curated OKLCH gradient presets."""
    return {"presets": GRADIENT_PRESETS}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "generate_oklch_gradient":
            data = generate_oklch_gradient(
                stops=args["stops"],
                steps=int(args.get("steps", 7)),
                kind=args.get("kind", "linear"),
                angle_deg=float(args.get("angle_deg", 135.0)),
                hue_mode=args.get("hue_mode", "shorter"),
            )
        elif name == "generate_mesh_svg":
            data = generate_mesh_svg(
                colors=args["colors"],
                width=int(args.get("width", 1200)),
                height=int(args.get("height", 675)),
                seed=int(args.get("seed", 42)),
                base_color=args.get("base_color"),
            )
        elif name == "audit_gradient_overlay":
            data = audit_gradient_overlay(
                stops=args["stops"],
                text_hex=args.get("text_hex", "#ffffff"),
                target_ratio=float(args.get("target_ratio", 4.5)),
            )
        elif name == "list_gradient_presets":
            data = list_gradient_presets()
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Perceptual OKLCH Gradient & SVG Mesh Studio CLI")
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
