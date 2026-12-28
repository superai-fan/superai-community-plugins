"""OKLCH Perceptual Palette & Scale Forge.

Clean-room pure Python 3.12 stdlib implementation of exact sRGB, linear RGB,
Oklab, and OKLCH conversions, binary-search gamut mapping, 11-step perceptual
color scales, WCAG 2.1 contrast auditing, and design-token export.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-oklch-palette-forge"

SCALE_STEPS: tuple[int, ...] = (50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950)

# Perceptual lightness curve matched to modern UI ramps (50 lightest -> 950 darkest).
DEFAULT_LIGHTNESS: dict[int, float] = {
    50: 0.975,
    100: 0.942,
    200: 0.878,
    300: 0.790,
    400: 0.692,
    500: 0.595,
    600: 0.505,
    700: 0.422,
    800: 0.345,
    900: 0.272,
    950: 0.205,
}

# Relative chroma multipliers across the ramp to keep highlights crisp and shadows rich.
DEFAULT_CHROMA_CURVE: dict[int, float] = {
    50: 0.14,
    100: 0.26,
    200: 0.48,
    300: 0.72,
    400: 0.90,
    500: 1.00,
    600: 0.96,
    700: 0.84,
    800: 0.70,
    900: 0.56,
    950: 0.40,
}

HARMONY_OFFSETS: dict[str, list[float]] = {
    "monochromatic": [0.0],
    "complementary": [0.0, 180.0],
    "analogous": [-30.0, 0.0, 30.0],
    "triadic": [0.0, 120.0, 240.0],
    "split_complementary": [0.0, 150.0, 210.0],
    "tetradic": [0.0, 90.0, 180.0, 270.0],
}

DARK_PAIR_MAP: dict[int, int] = {
    50: 950,
    100: 900,
    200: 800,
    300: 700,
    400: 600,
    500: 500,
    600: 400,
    700: 300,
    800: 200,
    900: 100,
    950: 50,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "convert_color",
        "description": "Convert a hex or OKLCH color across sRGB, linear RGB, Oklab, OKLCH, CSS string, and relative luminance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hex": {"type": "string", "description": "Hex color (#RGB or #RRGGBB)."},
                "oklch": {
                    "type": "array",
                    "items": {"type": "number"},
                    "minItems": 3,
                    "maxItems": 3,
                    "description": "OKLCH tuple [L, C, H] where L in [0,1], C>=0, H in degrees.",
                },
            },
        },
    },
    {
        "name": "generate_scale",
        "description": "Generate an 11-step (50-950) gamut-mapped perceptual OKLCH scale and optional hue harmony schemes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Semantic palette token name."},
                "seed": {"type": "string", "description": "Base hex color (#RGB or #RRGGBB)."},
                "hue_drift": {"type": "number", "description": "Total hue shift across 50->950 in degrees."},
                "chroma_scale": {"type": "number", "description": "Multiplier applied to seed chroma (0.0-2.0)."},
                "harmony": {
                    "type": "string",
                    "enum": list(HARMONY_OFFSETS.keys()),
                    "description": "Optional color harmony scheme to compute alongside the scale.",
                },
            },
            "required": ["seed"],
        },
    },
    {
        "name": "audit_contrast",
        "description": "Compute WCAG 2.1 contrast ratio for a foreground/background pair or accessible pairings across a scale.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "foreground": {"type": "string", "description": "Foreground hex color."},
                "background": {"type": "string", "description": "Background hex color."},
                "seed": {"type": "string", "description": "Generate a scale from this hex and audit all pairs."},
                "min_ratio": {"type": "number", "description": "Minimum WCAG contrast ratio threshold (default 4.5)."},
            },
        },
    },
    {
        "name": "export_tokens",
        "description": "Export one or more named palettes as CSS custom properties, DTCG JSON tokens, or Tailwind object.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "palettes": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                    "description": "Map of palette name to seed hex color.",
                },
                "format": {
                    "type": "string",
                    "enum": ["css", "json", "tailwind"],
                    "description": "Output token format.",
                },
                "color_format": {
                    "type": "string",
                    "enum": ["hex", "oklch"],
                    "description": "Color notation used in CSS/Tailwind outputs.",
                },
                "include_dark": {"type": "boolean", "description": "Emit inverted dark-mode overrides for CSS export."},
                "prefix": {"type": "string", "description": "CSS variable prefix (default 'color')."},
            },
            "required": ["palettes"],
        },
    },
]


def _clamp01(value: float) -> float:
    return 0.0 if value < 0.0 else (1.0 if value > 1.0 else value)


def _normalize_hue(hue: float) -> float:
    wrapped = hue % 360.0
    return 0.0 if math.isclose(wrapped, 360.0, abs_tol=1e-9) else wrapped


def _cbrt(value: float) -> float:
    if value < 0.0:
        return -((-value) ** (1.0 / 3.0))
    return value ** (1.0 / 3.0)


def parse_hex(color: str) -> tuple[float, float, float]:
    """Parse #RGB or #RRGGBB hex string into normalized sRGB tuple [0, 1]."""
    if not isinstance(color, str):
        raise ValueError("Hex color must be a string.")
    cleaned = color.strip()
    if cleaned.startswith("#"):
        cleaned = cleaned[1:]
    if len(cleaned) == 3:
        cleaned = "".join(ch * 2 for ch in cleaned)
    if len(cleaned) != 6:
        raise ValueError(f"Invalid hex color length: {color!r}")
    try:
        r = int(cleaned[0:2], 16) / 255.0
        g = int(cleaned[2:4], 16) / 255.0
        b = int(cleaned[4:6], 16) / 255.0
    except ValueError as exc:
        raise ValueError(f"Invalid hex digits in color: {color!r}") from exc
    return (r, g, b)


def rgb_to_hex(rgb: tuple[float, float, float]) -> str:
    """Format normalized sRGB tuple [0, 1] as lowercase #rrggbb."""
    channels = [int(round(_clamp01(c) * 255.0)) for c in rgb]
    return "#{:02x}{:02x}{:02x}".format(*channels)


def srgb_to_linear(channel: float) -> float:
    """Exact IEC 61966-2-1 sRGB to linear light transfer."""
    c = _clamp01(channel)
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def linear_to_srgb(channel: float) -> float:
    """Exact linear light to sRGB transfer."""
    c = _clamp01(channel)
    if c <= 0.0031308:
        return 12.92 * c
    return 1.055 * (c ** (1.0 / 2.4)) - 0.055


def rgb_to_linear(rgb: tuple[float, float, float]) -> tuple[float, float, float]:
    return (srgb_to_linear(rgb[0]), srgb_to_linear(rgb[1]), srgb_to_linear(rgb[2]))


def linear_to_rgb(linear: tuple[float, float, float]) -> tuple[float, float, float]:
    return (linear_to_srgb(linear[0]), linear_to_srgb(linear[1]), linear_to_srgb(linear[2]))


def linear_to_oklab(linear: tuple[float, float, float]) -> tuple[float, float, float]:
    """Convert linear sRGB tuple to Oklab (L, a, b)."""
    r, g, b = linear
    l_comp = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m_comp = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s_comp = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b

    l_root = _cbrt(l_comp)
    m_root = _cbrt(m_comp)
    s_root = _cbrt(s_comp)

    ok_l = 0.2104542553 * l_root + 0.7936177850 * m_root - 0.0040720468 * s_root
    ok_a = 1.9779984951 * l_root - 2.4285922050 * m_root + 0.4505937099 * s_root
    ok_b = 0.0259040371 * l_root + 0.7827717662 * m_root - 0.8086757660 * s_root
    return (ok_l, ok_a, ok_b)


def oklab_to_linear(oklab: tuple[float, float, float]) -> tuple[float, float, float]:
    """Convert Oklab (L, a, b) to unclamped linear sRGB."""
    ok_l, ok_a, ok_b = oklab
    l_root = ok_l + 0.3963377774 * ok_a + 0.2158037573 * ok_b
    m_root = ok_l - 0.1055613458 * ok_a - 0.0638541728 * ok_b
    s_root = ok_l - 0.0894841775 * ok_a - 1.2914855480 * ok_b

    l_comp = l_root * l_root * l_root
    m_comp = m_root * m_root * m_root
    s_comp = s_root * s_root * s_root

    r = 4.0767416621 * l_comp - 3.3077115913 * m_comp + 0.2309699292 * s_comp
    g = -1.2684380046 * l_comp + 2.6097574011 * m_comp - 0.3413193965 * s_comp
    b = -0.0041960863 * l_comp - 0.7034186147 * m_comp + 1.7076147010 * s_comp
    return (r, g, b)


def oklab_to_oklch(oklab: tuple[float, float, float]) -> tuple[float, float, float]:
    """Convert Oklab (L, a, b) to OKLCH (L, C, H degrees)."""
    ok_l, ok_a, ok_b = oklab
    chroma = math.hypot(ok_a, ok_b)
    if chroma < 1e-7:
        return (ok_l, 0.0, 0.0)
    hue = _normalize_hue(math.degrees(math.atan2(ok_b, ok_a)))
    return (ok_l, chroma, hue)


def oklch_to_oklab(oklch: tuple[float, float, float]) -> tuple[float, float, float]:
    """Convert OKLCH (L, C, H degrees) to Oklab (L, a, b)."""
    ok_l, chroma, hue = oklch
    rad = math.radians(hue)
    return (ok_l, chroma * math.cos(rad), chroma * math.sin(rad))


def is_in_srgb_gamut(linear: tuple[float, float, float], eps: float = 1e-6) -> bool:
    """Return True if all linear sRGB channels lie within [0, 1]."""
    return all(-eps <= channel <= 1.0 + eps for channel in linear)


def gamut_map_oklch(oklch: tuple[float, float, float]) -> tuple[tuple[float, float, float], bool]:
    """Binary-search chroma in OKLCH to map into the sRGB gamut preserving L and H."""
    lightness = _clamp01(oklch[0])
    chroma = max(0.0, float(oklch[1]))
    hue = _normalize_hue(float(oklch[2]))

    if lightness <= 0.0:
        return ((0.0, 0.0, 0.0), chroma > 1e-5)
    if lightness >= 1.0:
        return ((1.0, 0.0, 0.0), chroma > 1e-5)

    candidate = oklab_to_linear(oklch_to_oklab((lightness, chroma, hue)))
    if is_in_srgb_gamut(candidate):
        return ((lightness, chroma, hue), False)

    low = 0.0
    high = chroma
    for _ in range(28):
        mid = (low + high) * 0.5
        lin = oklab_to_linear(oklch_to_oklab((lightness, mid, hue)))
        if is_in_srgb_gamut(lin):
            low = mid
        else:
            high = mid
    return ((lightness, low, hue), True)


def hex_to_oklch(color: str) -> tuple[float, float, float]:
    """Convert hex color directly to OKLCH (L, C, H)."""
    linear = rgb_to_linear(parse_hex(color))
    return oklab_to_oklch(linear_to_oklab(linear))


def oklch_to_hex(oklch: tuple[float, float, float]) -> str:
    """Convert OKLCH (L, C, H) to gamut-mapped lowercase #rrggbb hex."""
    mapped, _ = gamut_map_oklch(oklch)
    linear = oklab_to_linear(oklch_to_oklab(mapped))
    return rgb_to_hex(linear_to_rgb(linear))


def format_oklch_css(oklch: tuple[float, float, float]) -> str:
    """Format OKLCH tuple as CSS Color 4 oklch(...) string."""
    ok_l, chroma, hue = oklch
    return f"oklch({ok_l * 100.0:.2f}% {chroma:.4f} {hue:.2f})"


def relative_luminance(color: str | tuple[float, float, float]) -> float:
    """Compute WCAG 2.1 relative luminance for a hex string or sRGB tuple."""
    rgb = parse_hex(color) if isinstance(color, str) else color
    r, g, b = rgb_to_linear(rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(fg: str, bg: str) -> float:
    """Compute WCAG 2.1 contrast ratio between two hex colors."""
    lum1 = relative_luminance(fg)
    lum2 = relative_luminance(bg)
    bright, dark = (lum1, lum2) if lum1 >= lum2 else (lum2, lum1)
    return (bright + 0.05) / (dark + 0.05)


def wcag_grade(ratio: float) -> str:
    """Classify contrast ratio according to WCAG 2.1 thresholds."""
    if ratio >= 7.0:
        return "AAA"
    if ratio >= 4.5:
        return "AA"
    if ratio >= 3.0:
        return "AA_LARGE"
    return "FAIL"


def best_ink_for(background: str, dark_ink: str = "#0b0d10", light_ink: str = "#ffffff") -> dict[str, Any]:
    """Select the higher-contrast ink color against the given background."""
    dark_ratio = contrast_ratio(dark_ink, background)
    light_ratio = contrast_ratio(light_ink, background)
    if light_ratio >= dark_ratio:
        chosen, ratio = light_ink, light_ratio
    else:
        chosen, ratio = dark_ink, dark_ratio
    return {
        "ink": rgb_to_hex(parse_hex(chosen)),
        "ratio": round(ratio, 3),
        "grade": wcag_grade(ratio),
    }


def convert_color(
    hex_color: str | None = None,
    oklch: list[float] | tuple[float, float, float] | None = None,
) -> dict[str, Any]:
    """Convert a hex or OKLCH color into all supported color representations."""
    if (hex_color is None) == (oklch is None):
        raise ValueError("Provide exactly one of 'hex' or 'oklch'.")

    was_mapped = False
    if hex_color is not None:
        rgb = parse_hex(hex_color)
        linear = rgb_to_linear(rgb)
        oklab = linear_to_oklab(linear)
        lch = oklab_to_oklch(oklab)
        normalized_hex = rgb_to_hex(rgb)
    else:
        if len(oklch) != 3:  # type: ignore[arg-type]
            raise ValueError("oklch must contain exactly 3 numbers [L, C, H].")
        raw_lch = (float(oklch[0]), float(oklch[1]), float(oklch[2]))  # type: ignore[index]
        lch, was_mapped = gamut_map_oklch(raw_lch)
        oklab = oklch_to_oklab(lch)
        linear = oklab_to_linear(oklab)
        rgb = linear_to_rgb(linear)
        normalized_hex = rgb_to_hex(rgb)

    lum = 0.2126 * _clamp01(linear[0]) + 0.7152 * _clamp01(linear[1]) + 0.0722 * _clamp01(linear[2])
    return {
        "hex": normalized_hex,
        "srgb": [round(_clamp01(c), 5) for c in rgb],
        "srgb_255": [int(round(_clamp01(c) * 255.0)) for c in rgb],
        "linear_rgb": [round(_clamp01(c), 6) for c in linear],
        "oklab": [round(oklab[0], 5), round(oklab[1], 5), round(oklab[2], 5)],
        "oklch": [round(lch[0], 5), round(lch[1], 5), round(lch[2], 3)],
        "css_oklch": format_oklch_css(lch),
        "gamut_mapped": was_mapped,
        "relative_luminance": round(lum, 5),
        "best_ink": best_ink_for(normalized_hex),
    }


def generate_harmony(seed: str, scheme: str = "triadic") -> dict[str, str]:
    """Generate hue-rotated harmony seed hex colors in OKLCH space."""
    if scheme not in HARMONY_OFFSETS:
        raise ValueError(f"Unsupported harmony scheme: {scheme!r}. Choose from {list(HARMONY_OFFSETS)}.")
    base_l, base_c, base_h = hex_to_oklch(seed)
    result: dict[str, str] = {}
    for idx, offset in enumerate(HARMONY_OFFSETS[scheme]):
        role = "base" if idx == 0 else f"accent_{idx}"
        rotated = (base_l, base_c, _normalize_hue(base_h + offset))
        result[role] = oklch_to_hex(rotated)
    return result


def generate_scale(
    seed: str,
    name: str = "brand",
    hue_drift: float = 0.0,
    chroma_scale: float = 1.0,
    harmony: str | None = None,
) -> dict[str, Any]:
    """Generate an 11-step (50..950) perceptual scale anchored on the seed hue/chroma."""
    if not (0.0 <= chroma_scale <= 2.0):
        raise ValueError("chroma_scale must be between 0.0 and 2.0.")
    if not (-60.0 <= hue_drift <= 60.0):
        raise ValueError("hue_drift must be between -60.0 and 60.0 degrees.")
    clean_name = name.strip().lower().replace(" ", "-") or "brand"
    _, base_c, base_h = hex_to_oklch(seed)
    peak_c = max(0.0, base_c * chroma_scale)

    steps: dict[str, dict[str, Any]] = {}
    count = len(SCALE_STEPS) - 1
    for idx, step in enumerate(SCALE_STEPS):
        t = (idx / count) - 0.5
        target_l = DEFAULT_LIGHTNESS[step]
        target_c = peak_c * DEFAULT_CHROMA_CURVE[step]
        target_h = _normalize_hue(base_h + hue_drift * t)
        mapped_lch, clipped = gamut_map_oklch((target_l, target_c, target_h))
        hex_val = rgb_to_hex(linear_to_rgb(oklab_to_linear(oklch_to_oklab(mapped_lch))))
        steps[str(step)] = {
            "step": step,
            "hex": hex_val,
            "oklch": [round(mapped_lch[0], 4), round(mapped_lch[1], 4), round(mapped_lch[2], 2)],
            "css_oklch": format_oklch_css(mapped_lch),
            "gamut_mapped": clipped,
            "relative_luminance": round(relative_luminance(hex_val), 5),
            "best_ink": best_ink_for(hex_val),
        }

    payload: dict[str, Any] = {
        "name": clean_name,
        "seed": rgb_to_hex(parse_hex(seed)),
        "hue_drift": hue_drift,
        "chroma_scale": chroma_scale,
        "steps": steps,
    }
    if harmony is not None:
        payload["harmony"] = {
            "scheme": harmony,
            "seeds": generate_harmony(seed, harmony),
        }
    return payload


def audit_contrast(
    foreground: str | None = None,
    background: str | None = None,
    seed: str | None = None,
    min_ratio: float = 4.5,
) -> dict[str, Any]:
    """Audit WCAG 2.1 contrast for one pair or all pairings across a generated scale."""
    if min_ratio <= 1.0 or min_ratio > 21.0:
        raise ValueError("min_ratio must be in (1.0, 21.0].")

    if foreground is not None and background is not None:
        ratio = contrast_ratio(foreground, background)
        grade = wcag_grade(ratio)
        return {
            "mode": "pair",
            "foreground": rgb_to_hex(parse_hex(foreground)),
            "background": rgb_to_hex(parse_hex(background)),
            "ratio": round(ratio, 3),
            "grade": grade,
            "passes_threshold": ratio >= min_ratio,
            "passes_aa_normal": ratio >= 4.5,
            "passes_aa_large": ratio >= 3.0,
            "passes_aaa_normal": ratio >= 7.0,
            "min_ratio": min_ratio,
        }

    if seed is not None:
        scale = generate_scale(seed=seed)
        entries = list(scale["steps"].values())
        passing: list[dict[str, Any]] = []
        aaa_count = 0
        for bg in entries:
            for fg in entries:
                if bg["step"] == fg["step"]:
                    continue
                ratio = contrast_ratio(fg["hex"], bg["hex"])
                if ratio >= min_ratio:
                    grade = wcag_grade(ratio)
                    if grade == "AAA":
                        aaa_count += 1
                    passing.append(
                        {
                            "foreground_step": fg["step"],
                            "background_step": bg["step"],
                            "foreground": fg["hex"],
                            "background": bg["hex"],
                            "ratio": round(ratio, 3),
                            "grade": grade,
                        }
                    )
        passing.sort(key=lambda item: (-item["ratio"], item["background_step"], item["foreground_step"]))
        return {
            "mode": "scale_matrix",
            "seed": scale["seed"],
            "min_ratio": min_ratio,
            "total_pairs_checked": len(entries) * (len(entries) - 1),
            "passing_count": len(passing),
            "aaa_count": aaa_count,
            "recommended_light_surface_text": {"bg": 50, "fg": 900, "ratio": round(contrast_ratio(scale["steps"]["900"]["hex"], scale["steps"]["50"]["hex"]), 3)},
            "recommended_dark_surface_text": {"bg": 950, "fg": 100, "ratio": round(contrast_ratio(scale["steps"]["100"]["hex"], scale["steps"]["950"]["hex"]), 3)},
            "passing_pairs": passing[:40],
        }

    raise ValueError("Provide either ('foreground' and 'background') or 'seed'.")


def export_tokens(
    palettes: dict[str, str],
    export_format: str = "css",
    color_format: str = "hex",
    include_dark: bool = False,
    prefix: str = "color",
) -> dict[str, Any]:
    """Export named scales as CSS custom properties, DTCG JSON tokens, or Tailwind object."""
    if not palettes:
        raise ValueError("palettes must contain at least one name -> hex entry.")
    if export_format not in ("css", "json", "tailwind"):
        raise ValueError(f"Unsupported format: {export_format!r}")
    if color_format not in ("hex", "oklch"):
        raise ValueError(f"Unsupported color_format: {color_format!r}")

    clean_prefix = prefix.strip().strip("-") or "color"
    built = {name: generate_scale(seed=hex_val, name=name) for name, hex_val in palettes.items()}

    if export_format == "css":
        lines = [":root {"]
        for palette in built.values():
            pname = palette["name"]
            for step in SCALE_STEPS:
                info = palette["steps"][str(step)]
                value = info["css_oklch"] if color_format == "oklch" else info["hex"]
                lines.append(f"  --{clean_prefix}-{pname}-{step}: {value};")
        lines.append("}")
        if include_dark:
            lines.append("")
            lines.append('[data-theme="dark"] {')
            for palette in built.values():
                pname = palette["name"]
                for step in SCALE_STEPS:
                    mapped_step = DARK_PAIR_MAP[step]
                    info = palette["steps"][str(mapped_step)]
                    value = info["css_oklch"] if color_format == "oklch" else info["hex"]
                    lines.append(f"  --{clean_prefix}-{pname}-{step}: {value};")
            lines.append("}")
        rendered = "\n".join(lines)
    elif export_format == "json":
        dtcg: dict[str, Any] = {}
        for palette in built.values():
            pname = palette["name"]
            dtcg[pname] = {
                str(step): {
                    "$type": "color",
                    "$value": palette["steps"][str(step)]["css_oklch"]
                    if color_format == "oklch"
                    else palette["steps"][str(step)]["hex"],
                    "$extensions": {
                        "hex": palette["steps"][str(step)]["hex"],
                        "oklch": palette["steps"][str(step)]["oklch"],
                    },
                }
                for step in SCALE_STEPS
            }
        rendered = json.dumps(dtcg, indent=2)
    else:
        tw: dict[str, dict[str, str]] = {}
        for palette in built.values():
            pname = palette["name"]
            tw[pname] = {
                str(step): palette["steps"][str(step)]["css_oklch"]
                if color_format == "oklch"
                else palette["steps"][str(step)]["hex"]
                for step in SCALE_STEPS
            }
        rendered = "module.exports = " + json.dumps({"colors": tw}, indent=2) + ";"

    return {
        "format": export_format,
        "color_format": color_format,
        "include_dark": include_dark,
        "palette_count": len(built),
        "token_count": len(built) * len(SCALE_STEPS),
        "output": rendered,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "convert_color":
            data = convert_color(hex_color=args.get("hex"), oklch=args.get("oklch"))
        elif name == "generate_scale":
            data = generate_scale(
                seed=args["seed"],
                name=args.get("name", "brand"),
                hue_drift=float(args.get("hue_drift", 0.0)),
                chroma_scale=float(args.get("chroma_scale", 1.0)),
                harmony=args.get("harmony"),
            )
        elif name == "audit_contrast":
            data = audit_contrast(
                foreground=args.get("foreground"),
                background=args.get("background"),
                seed=args.get("seed"),
                min_ratio=float(args.get("min_ratio", 4.5)),
            )
        elif name == "export_tokens":
            data = export_tokens(
                palettes=args["palettes"],
                export_format=args.get("format", "css"),
                color_format=args.get("color_format", "hex"),
                include_dark=bool(args.get("include_dark", False)),
                prefix=args.get("prefix", "color"),
            )
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OKLCH Perceptual Palette & Scale Forge CLI")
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
