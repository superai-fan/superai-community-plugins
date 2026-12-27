"""CSS color-mix() & OKLCH Tint/Shade Forge.

Clean-room pure Python 3.12 stdlib generator for modern CSS color-mix()
interactive states and tint/shade ramps paired with precomputed static hex
fallbacks and WCAG contrast checks.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-css-color-mix-gen"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "mix_colors",
        "description": "Mix two hex colors in OKLCH or sRGB space, returning static hex fallback and CSS color-mix() expression.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_hex": {"type": "string"},
                "mix_hex": {"type": "string"},
                "base_pct": {"type": "number", "description": "Percentage weight of base_hex in [0, 100] (default 80)."},
                "space": {"type": "string", "enum": ["oklch", "srgb"]},
            },
            "required": ["base_hex", "mix_hex"],
        },
    },
    {
        "name": "build_state_tokens",
        "description": "Generate hover, active, subtle, border, and accessible ink tokens from a brand seed hex.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seed": {"type": "string"},
                "name": {"type": "string", "description": "Semantic token name (default 'brand')."},
                "space": {"type": "string", "enum": ["oklch", "srgb"]},
            },
            "required": ["seed"],
        },
    },
    {
        "name": "build_tint_shade_ramp",
        "description": "Build symmetric tint and shade steps around a seed hex with static hex and color-mix() expressions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seed": {"type": "string"},
                "steps": {"type": "integer", "description": "Number of tints and shades per side (2-6, default 4)."},
                "space": {"type": "string", "enum": ["oklch", "srgb"]},
            },
            "required": ["seed"],
        },
    },
    {
        "name": "export_color_mix_css",
        "description": "Emit progressive-enhancement CSS with hex fallbacks upgraded inside @supports (color: color-mix(...)).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seed": {"type": "string"},
                "name": {"type": "string"},
                "space": {"type": "string", "enum": ["oklch", "srgb"]},
            },
            "required": ["seed"],
        },
    },
]


def _clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def _cbrt(v: float) -> float:
    return -((-v) ** (1.0 / 3.0)) if v < 0.0 else v ** (1.0 / 3.0)


def _parse_hex(color: str) -> tuple[float, float, float]:
    if not isinstance(color, str):
        raise ValueError("Hex color must be a string.")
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
    a, b = chroma * math.cos(rad), chroma * math.sin(rad)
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


def _luminance(color: str) -> float:
    r, g, b = (_srgb_to_lin(ch) for ch in _parse_hex(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(fg: str, bg: str) -> float:
    l1, l2 = _luminance(fg), _luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def mix_colors(
    base_hex: str,
    mix_hex: str,
    base_pct: float = 80.0,
    space: str = "oklch",
) -> dict[str, Any]:
    """Mix two hex colors in OKLCH or sRGB and emit static hex + color-mix() CSS."""
    if space not in ("oklch", "srgb"):
        raise ValueError("space must be 'oklch' or 'srgb'.")
    if not (0.0 <= base_pct <= 100.0):
        raise ValueError("base_pct must be between 0 and 100.")
    b_rgb = _parse_hex(base_hex)
    m_rgb = _parse_hex(mix_hex)
    b_norm = _rgb_to_hex(b_rgb)
    m_norm = _rgb_to_hex(m_rgb)
    w = base_pct / 100.0

    if space == "srgb":
        out_hex = _rgb_to_hex((
            b_rgb[0] * w + m_rgb[0] * (1.0 - w),
            b_rgb[1] * w + m_rgb[1] * (1.0 - w),
            b_rgb[2] * w + m_rgb[2] * (1.0 - w),
        ))
    else:
        al, ac, ah = _hex_to_oklch(b_norm)
        bl, bc, bh = _hex_to_oklch(m_norm)
        ol = al * w + bl * (1.0 - w)
        oc = ac * w + bc * (1.0 - w)
        if ac < 1e-4:
            oh = bh
        elif bc < 1e-4:
            oh = ah
        else:
            delta = (bh - ah) % 360.0
            if delta > 180.0:
                delta -= 360.0
            oh = (ah + delta * (1.0 - w)) % 360.0
        out_hex = _oklch_to_hex(ol, oc, oh)

    css_expr = f"color-mix(in {space}, {b_norm} {base_pct:g}%, {m_norm})"
    return {
        "base": b_norm,
        "mix": m_norm,
        "base_pct": base_pct,
        "space": space,
        "hex": out_hex,
        "color_mix": css_expr,
    }


def build_state_tokens(seed: str, name: str = "brand", space: str = "oklch") -> dict[str, Any]:
    """Generate interactive state tokens from a seed hex color."""
    base = _rgb_to_hex(_parse_hex(seed))
    clean_name = name.strip().lower().replace(" ", "-") or "brand"
    hover = mix_colors(base, "#000000", 88.0, space=space)
    active = mix_colors(base, "#000000", 76.0, space=space)
    subtle = mix_colors(base, "#ffffff", 12.0, space=space)
    border = mix_colors(base, "#ffffff", 35.0, space=space)
    ink = "#ffffff" if _contrast("#ffffff", base) >= _contrast("#0b0d10", base) else "#0b0d10"

    tokens = {
        "base": {"hex": base, "css": base},
        "hover": {"hex": hover["hex"], "css": hover["color_mix"]},
        "active": {"hex": active["hex"], "css": active["color_mix"]},
        "subtle": {"hex": subtle["hex"], "css": subtle["color_mix"]},
        "border": {"hex": border["hex"], "css": border["color_mix"]},
        "ink": {"hex": ink, "css": ink},
    }
    return {
        "name": clean_name,
        "space": space,
        "ink_contrast": round(_contrast(ink, base), 3),
        "tokens": tokens,
    }


def build_tint_shade_ramp(seed: str, steps: int = 4, space: str = "oklch") -> dict[str, Any]:
    """Generate symmetric tint (white) and shade (black) steps around seed."""
    if not (2 <= steps <= 6):
        raise ValueError("steps must be between 2 and 6.")
    base = _rgb_to_hex(_parse_hex(seed))
    tints: list[dict[str, Any]] = []
    shades: list[dict[str, Any]] = []

    for i in range(1, steps + 1):
        base_pct = round(100.0 - (i / (steps + 1)) * 85.0, 1)
        t_mix = mix_colors(base, "#ffffff", base_pct, space=space)
        s_mix = mix_colors(base, "#000000", base_pct, space=space)
        tints.append({"step": f"tint-{i}", "hex": t_mix["hex"], "color_mix": t_mix["color_mix"]})
        shades.append({"step": f"shade-{i}", "hex": s_mix["hex"], "color_mix": s_mix["color_mix"]})

    return {"seed": base, "space": space, "steps_per_side": steps, "tints": tints, "shades": shades}


def export_color_mix_css(seed: str, name: str = "brand", space: str = "oklch") -> dict[str, Any]:
    """Export progressive-enhancement CSS using static hex fallbacks + @supports color-mix()."""
    states = build_state_tokens(seed, name=name, space=space)
    nm = states["name"]
    fb_lines = [":root {"]
    up_lines = [f"@supports (color: color-mix(in {space}, white, black)) {{", "  :root {"]
    for role, info in states["tokens"].items():
        fb_lines.append(f"  --{nm}-{role}: {info['hex']};")
        if info["css"].startswith("color-mix"):
            up_lines.append(f"    --{nm}-{role}: {info['css']};")
    fb_lines.append("}")
    up_lines.extend(["  }", "}"])
    css = "\n".join(fb_lines) + "\n\n" + "\n".join(up_lines)
    return {"name": nm, "space": space, "ink_contrast": states["ink_contrast"], "css": css}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "mix_colors":
            data = mix_colors(
                base_hex=args["base_hex"],
                mix_hex=args["mix_hex"],
                base_pct=float(args.get("base_pct", 80.0)),
                space=args.get("space", "oklch"),
            )
        elif name == "build_state_tokens":
            data = build_state_tokens(
                seed=args["seed"],
                name=args.get("name", "brand"),
                space=args.get("space", "oklch"),
            )
        elif name == "build_tint_shade_ramp":
            data = build_tint_shade_ramp(
                seed=args["seed"],
                steps=int(args.get("steps", 4)),
                space=args.get("space", "oklch"),
            )
        elif name == "export_color_mix_css":
            data = export_color_mix_css(
                seed=args["seed"],
                name=args.get("name", "brand"),
                space=args.get("space", "oklch"),
            )
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CSS color-mix() & OKLCH Tint/Shade Forge CLI")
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
