"""Color Wheel Harmony & Accent Pair Studio.

Clean-room pure Python 3.12 stdlib generator for complementary, split-
complementary, triadic, tetradic, analogous, and monochromatic brand schemes in
OKLCH or HSL space with surface/accent role mapping and WCAG verification.
"""

from __future__ import annotations

import argparse
import colorsys
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-palettes-harmony"

HARMONY_ANGLES: dict[str, tuple[float, ...]] = {
    "complementary": (0.0, 180.0),
    "split_complementary": (0.0, 150.0, 210.0),
    "triadic": (0.0, 120.0, 240.0),
    "tetradic": (0.0, 90.0, 180.0, 270.0),
    "analogous": (-30.0, 0.0, 30.0),
    "monochromatic": (0.0, 0.0, 0.0, 0.0),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_harmony_scheme",
        "description": "Generate a color-wheel harmony scheme in OKLCH or HSL with semantic roles and WCAG contrast checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seed": {"type": "string", "description": "Base brand hex color."},
                "scheme": {"type": "string", "enum": list(HARMONY_ANGLES.keys())},
                "space": {"type": "string", "enum": ["oklch", "hsl"]},
                "spread_deg": {"type": "number", "description": "Hue angle spread override for analogous scheme (10-60)."},
            },
            "required": ["seed"],
        },
    },
    {
        "name": "compare_all_harmonies",
        "description": "Generate all 6 color-wheel harmony palettes from one seed hex color for rapid comparison.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seed": {"type": "string"},
                "space": {"type": "string", "enum": ["oklch", "hsl"]},
            },
            "required": ["seed"],
        },
    },
    {
        "name": "pair_accent_with_surface",
        "description": "Evaluate an accent color against light and dark surfaces and pick accessible button/badge ink.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "accent": {"type": "string"},
                "light_surface": {"type": "string"},
                "dark_surface": {"type": "string"},
            },
            "required": ["accent"],
        },
    },
    {
        "name": "export_harmony_css",
        "description": "Export a harmony palette with semantic surface/accent/ink roles as CSS custom properties.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seed": {"type": "string"},
                "scheme": {"type": "string", "enum": list(HARMONY_ANGLES.keys())},
                "space": {"type": "string", "enum": ["oklch", "hsl"]},
                "prefix": {"type": "string", "description": "CSS variable prefix (default 'harmony')."},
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
    l_clamped = _clamp01(ok_l)
    low, high = 0.0, max(0.0, chroma)
    lin = _oklch_to_linear(l_clamped, high, hue)
    if not all(-1e-6 <= ch <= 1.0 + 1e-6 for ch in lin):
        for _ in range(22):
            mid = (low + high) * 0.5
            test = _oklch_to_linear(l_clamped, mid, hue)
            if all(-1e-6 <= ch <= 1.0 + 1e-6 for ch in test):
                low = mid
            else:
                high = mid
        lin = _oklch_to_linear(l_clamped, low, hue)
    return _rgb_to_hex((_lin_to_srgb(lin[0]), _lin_to_srgb(lin[1]), _lin_to_srgb(lin[2])))


def _luminance(color: str) -> float:
    r, g, b = (_srgb_to_lin(ch) for ch in _parse_hex(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(fg: str, bg: str) -> float:
    l1, l2 = _luminance(fg), _luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def _wcag_grade(ratio: float) -> str:
    if ratio >= 7.0:
        return "AAA"
    if ratio >= 4.5:
        return "AA"
    if ratio >= 3.0:
        return "AA_LARGE"
    return "FAIL"


def pair_accent_with_surface(
    accent: str,
    light_surface: str = "#f8fafc",
    dark_surface: str = "#0f172a",
) -> dict[str, Any]:
    """Evaluate accent contrast against light/dark surfaces and select best ink."""
    acc = _rgb_to_hex(_parse_hex(accent))
    ls = _rgb_to_hex(_parse_hex(light_surface))
    ds = _rgb_to_hex(_parse_hex(dark_surface))
    dark_ink_ratio = _contrast("#0b0d10", acc)
    light_ink_ratio = _contrast("#ffffff", acc)
    if light_ink_ratio >= dark_ink_ratio:
        ink, ink_ratio = "#ffffff", light_ink_ratio
    else:
        ink, ink_ratio = "#0b0d10", dark_ink_ratio

    r_light = _contrast(acc, ls)
    r_dark = _contrast(acc, ds)
    return {
        "accent": acc,
        "recommended_ink": ink,
        "ink_contrast": round(ink_ratio, 3),
        "ink_grade": _wcag_grade(ink_ratio),
        "vs_light_surface": {"surface": ls, "ratio": round(r_light, 3), "grade": _wcag_grade(r_light)},
        "vs_dark_surface": {"surface": ds, "ratio": round(r_dark, 3), "grade": _wcag_grade(r_dark)},
    }


def generate_harmony_scheme(
    seed: str,
    scheme: str = "triadic",
    space: str = "oklch",
    spread_deg: float = 30.0,
) -> dict[str, Any]:
    """Generate a harmony palette with semantic surface/accent roles and contrast checks."""
    key = scheme.strip().lower()
    if key not in HARMONY_ANGLES:
        raise ValueError(f"Unknown scheme: {scheme!r}. Choose from {list(HARMONY_ANGLES)}.")
    if space not in ("oklch", "hsl"):
        raise ValueError("space must be 'oklch' or 'hsl'.")
    if not (10.0 <= spread_deg <= 60.0):
        raise ValueError("spread_deg must be between 10 and 60.")

    norm_seed = _rgb_to_hex(_parse_hex(seed))
    offsets = (-spread_deg, 0.0, spread_deg) if key == "analogous" else HARMONY_ANGLES[key]
    mono_light_steps = (0.34, 0.52, 0.70, 0.86)
    swatches: list[dict[str, Any]] = []

    if space == "oklch":
        base_l, base_c, base_h = _hex_to_oklch(norm_seed)
        light_surface = _oklch_to_hex(0.975, min(0.015, base_c * 0.12), base_h)
        dark_surface = _oklch_to_hex(0.18, min(0.03, base_c * 0.22), base_h)
        for idx, offset in enumerate(offsets):
            target_l = mono_light_steps[idx] if key == "monochromatic" else base_l
            target_h = (base_h + offset) % 360.0
            hx = _oklch_to_hex(target_l, base_c, target_h)
            swatches.append({
                "role": "primary" if idx == 0 else ("secondary" if idx == 1 else f"accent_{idx - 1}"),
                "hue_offset_deg": offset,
                "hex": hx,
                "pairing": pair_accent_with_surface(hx, light_surface, dark_surface),
            })
    else:
        r, g, b = _parse_hex(norm_seed)
        h, l_val, s = colorsys.rgb_to_hls(r, g, b)
        base_h = h * 360.0
        light_surface = _rgb_to_hex(colorsys.hls_to_rgb(h, 0.97, min(0.18, s * 0.2)))
        dark_surface = _rgb_to_hex(colorsys.hls_to_rgb(h, 0.10, min(0.28, s * 0.35)))
        for idx, offset in enumerate(offsets):
            target_l = mono_light_steps[idx] if key == "monochromatic" else l_val
            target_h = ((base_h + offset) % 360.0) / 360.0
            hx = _rgb_to_hex(colorsys.hls_to_rgb(target_h, target_l, s))
            swatches.append({
                "role": "primary" if idx == 0 else ("secondary" if idx == 1 else f"accent_{idx - 1}"),
                "hue_offset_deg": offset,
                "hex": hx,
                "pairing": pair_accent_with_surface(hx, light_surface, dark_surface),
            })

    return {
        "seed": norm_seed,
        "scheme": key,
        "space": space,
        "swatch_count": len(swatches),
        "surfaces": {
            "light": light_surface,
            "dark": dark_surface,
            "text_on_light": "#0f172a",
            "text_on_dark": "#f8fafc",
        },
        "swatches": swatches,
    }


def compare_all_harmonies(seed: str, space: str = "oklch") -> dict[str, Any]:
    """Generate all 6 color-wheel harmony palettes from one seed color."""
    schemes: dict[str, list[str]] = {}
    for name in HARMONY_ANGLES:
        res = generate_harmony_scheme(seed, scheme=name, space=space)
        schemes[name] = [sw["hex"] for sw in res["swatches"]]
    return {
        "seed": _rgb_to_hex(_parse_hex(seed)),
        "space": space,
        "schemes": schemes,
    }


def export_harmony_css(
    seed: str,
    scheme: str = "triadic",
    space: str = "oklch",
    prefix: str = "harmony",
) -> dict[str, Any]:
    """Export a harmony palette as :root and [data-theme='dark'] CSS variables."""
    data = generate_harmony_scheme(seed, scheme=scheme, space=space)
    clean_prefix = prefix.strip().strip("-") or "harmony"
    lines = [":root {"]
    lines.append(f"  --{clean_prefix}-surface: {data['surfaces']['light']};")
    lines.append(f"  --{clean_prefix}-text: {data['surfaces']['text_on_light']};")
    for sw in data["swatches"]:
        lines.append(f"  --{clean_prefix}-{sw['role']}: {sw['hex']};")
        lines.append(f"  --{clean_prefix}-{sw['role']}-ink: {sw['pairing']['recommended_ink']};")
    lines.extend([
        "}",
        "",
        '[data-theme="dark"] {',
        f"  --{clean_prefix}-surface: {data['surfaces']['dark']};",
        f"  --{clean_prefix}-text: {data['surfaces']['text_on_dark']};",
        "}",
    ])
    return {
        "scheme": data["scheme"],
        "space": data["space"],
        "css": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "generate_harmony_scheme":
            data = generate_harmony_scheme(
                seed=args["seed"],
                scheme=args.get("scheme", "triadic"),
                space=args.get("space", "oklch"),
                spread_deg=float(args.get("spread_deg", 30.0)),
            )
        elif name == "compare_all_harmonies":
            data = compare_all_harmonies(seed=args["seed"], space=args.get("space", "oklch"))
        elif name == "pair_accent_with_surface":
            data = pair_accent_with_surface(
                accent=args["accent"],
                light_surface=args.get("light_surface", "#f8fafc"),
                dark_surface=args.get("dark_surface", "#0f172a"),
            )
        elif name == "export_harmony_css":
            data = export_harmony_css(
                seed=args["seed"],
                scheme=args.get("scheme", "triadic"),
                space=args.get("space", "oklch"),
                prefix=args.get("prefix", "harmony"),
            )
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Color Wheel Harmony & Accent Pair Studio CLI")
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
