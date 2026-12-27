"""Automatic WCAG Color Contrast Auto-Tuner.

Clean-room pure Python 3.12 stdlib OKLCH binary-search solver that minimally
shifts lightness (preserving hue and chroma with gamut mapping) to achieve WCAG
2.1 AA (4.5:1) or AAA (7:1) contrast, plus batch palette and CSS autofixing.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-contrast-fix"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "fix_color_contrast",
        "description": "Binary-search OKLCH lightness to minimally adjust foreground hex to meet target WCAG contrast.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "foreground": {"type": "string"},
                "background": {"type": "string"},
                "target_ratio": {"type": "number", "description": "Desired WCAG contrast ratio (default 4.5)."},
                "direction": {"type": "string", "enum": ["auto", "darker", "lighter"]},
            },
            "required": ["foreground", "background"],
        },
    },
    {
        "name": "fix_palette_against_bg",
        "description": "Batch-adjust a named hex palette against a single background surface color.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "colors": {"type": "object", "additionalProperties": {"type": "string"}},
                "background": {"type": "string"},
                "target_ratio": {"type": "number"},
                "direction": {"type": "string", "enum": ["auto", "darker", "lighter"]},
            },
            "required": ["colors", "background"],
        },
    },
    {
        "name": "autofix_css_contrast",
        "description": "Scan CSS rule blocks with hex color and background(-color) pairs and patch failing foreground colors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "target_ratio": {"type": "number"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "pick_accessible_ink",
        "description": "Choose the higher-contrast ink between dark and light candidates against a background hex.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "background": {"type": "string"},
                "dark_ink": {"type": "string"},
                "light_ink": {"type": "string"},
            },
            "required": ["background"],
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


def _hex_to_oklab(color: str) -> tuple[float, float, float]:
    r, g, b = (_srgb_to_lin(ch) for ch in _parse_hex(color))
    l_r = _cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    m_r = _cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s_r = _cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    return (
        0.2104542553 * l_r + 0.7936177850 * m_r - 0.0040720468 * s_r,
        1.9779984951 * l_r - 2.4285922050 * m_r + 0.4505937099 * s_r,
        0.0259040371 * l_r + 0.7827717662 * m_r - 0.8086757660 * s_r,
    )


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
    if l_clamped <= 0.0:
        return "#000000"
    if l_clamped >= 1.0:
        return "#ffffff"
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


def contrast_ratio(foreground: str, background: str) -> float:
    """Compute exact WCAG 2.1 contrast ratio between two hex colors."""
    l1, l2 = _luminance(foreground), _luminance(background)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def _oklab_distance(hex_a: str, hex_b: str) -> float:
    la, aa, ba = _hex_to_oklab(hex_a)
    lb, ab, bb = _hex_to_oklab(hex_b)
    return math.sqrt((la - lb) ** 2 + (aa - ab) ** 2 + (ba - bb) ** 2)


def _grade(ratio: float) -> str:
    if ratio >= 7.0:
        return "AAA"
    if ratio >= 4.5:
        return "AA"
    if ratio >= 3.0:
        return "AA_LARGE"
    return "FAIL"


def _search_direction(
    start_l: float,
    chroma: float,
    hue: float,
    bg_hex: str,
    target_ratio: float,
    go_darker: bool,
) -> tuple[str, float, float] | None:
    extreme_l = 0.0 if go_darker else 1.0
    extreme_hex = _oklch_to_hex(extreme_l, chroma, hue)
    if contrast_ratio(extreme_hex, bg_hex) < target_ratio:
        return None

    low_step = 0.0
    high_step = 1.0
    best_hex = extreme_hex
    for _ in range(28):
        mid_step = (low_step + high_step) * 0.5
        cand_l = start_l + (extreme_l - start_l) * mid_step
        cand_hex = _oklch_to_hex(cand_l, chroma, hue)
        if contrast_ratio(cand_hex, bg_hex) >= target_ratio:
            best_hex = cand_hex
            high_step = mid_step
        else:
            low_step = mid_step
    return best_hex, contrast_ratio(best_hex, bg_hex), (extreme_l - start_l) * high_step


def fix_color_contrast(
    foreground: str,
    background: str,
    target_ratio: float = 4.5,
    direction: str = "auto",
) -> dict[str, Any]:
    """Minimally adjust foreground lightness in OKLCH to satisfy target WCAG contrast."""
    if not (1.5 <= target_ratio <= 21.0):
        raise ValueError("target_ratio must be in [1.5, 21.0].")
    if direction not in ("auto", "darker", "lighter"):
        raise ValueError("direction must be 'auto', 'darker', or 'lighter'.")

    fg_norm = _rgb_to_hex(_parse_hex(foreground))
    bg_norm = _rgb_to_hex(_parse_hex(background))
    before = contrast_ratio(fg_norm, bg_norm)
    if before >= target_ratio:
        return {
            "foreground_before": fg_norm,
            "foreground_after": fg_norm,
            "background": bg_norm,
            "before_ratio": round(before, 3),
            "after_ratio": round(before, 3),
            "grade_after": _grade(before),
            "oklab_shift": 0.0,
            "adjusted": False,
            "direction_used": "none",
        }

    ok_l, ok_a, ok_b = _hex_to_oklab(fg_norm)
    chroma = math.hypot(ok_a, ok_b)
    hue = 0.0 if chroma < 1e-6 else (math.degrees(math.atan2(ok_b, ok_a)) % 360.0)

    candidates: list[tuple[float, str, str, float]] = []
    if direction in ("auto", "darker"):
        res_d = _search_direction(ok_l, chroma, hue, bg_norm, target_ratio, go_darker=True)
        if res_d:
            hx, rat, _ = res_d
            candidates.append((_oklab_distance(fg_norm, hx), "darker", hx, rat))
    if direction in ("auto", "lighter"):
        res_l = _search_direction(ok_l, chroma, hue, bg_norm, target_ratio, go_darker=False)
        if res_l:
            hx, rat, _ = res_l
            candidates.append((_oklab_distance(fg_norm, hx), "lighter", hx, rat))

    if not candidates:
        # Fall back to whichever extreme maximizes contrast against bg.
        dark_rat = contrast_ratio("#000000", bg_norm)
        light_rat = contrast_ratio("#ffffff", bg_norm)
        if light_rat >= dark_rat:
            chosen_hex, chosen_rat, chosen_dir = "#ffffff", light_rat, "lighter"
        else:
            chosen_hex, chosen_rat, chosen_dir = "#000000", dark_rat, "darker"
        shift = _oklab_distance(fg_norm, chosen_hex)
    else:
        candidates.sort(key=lambda item: item[0])
        shift, chosen_dir, chosen_hex, chosen_rat = candidates[0]

    return {
        "foreground_before": fg_norm,
        "foreground_after": chosen_hex,
        "background": bg_norm,
        "before_ratio": round(before, 3),
        "after_ratio": round(chosen_rat, 3),
        "grade_after": _grade(chosen_rat),
        "oklab_shift": round(shift, 4),
        "adjusted": chosen_hex != fg_norm,
        "direction_used": chosen_dir,
    }


def fix_palette_against_bg(
    colors: dict[str, str],
    background: str,
    target_ratio: float = 4.5,
    direction: str = "auto",
) -> dict[str, Any]:
    """Batch-adjust every named hex color in a palette against a surface background."""
    if not isinstance(colors, dict) or not colors:
        raise ValueError("colors must be a non-empty mapping of name -> hex.")
    results: dict[str, dict[str, Any]] = {}
    fixed_palette: dict[str, str] = {}
    adjusted_count = 0
    for name, hx in colors.items():
        res = fix_color_contrast(hx, background, target_ratio=target_ratio, direction=direction)
        results[name] = res
        fixed_palette[name] = res["foreground_after"]
        if res["adjusted"]:
            adjusted_count += 1
    return {
        "background": _rgb_to_hex(_parse_hex(background)),
        "target_ratio": target_ratio,
        "total_tokens": len(colors),
        "adjusted_count": adjusted_count,
        "fixed_palette": fixed_palette,
        "details": results,
    }


def autofix_css_contrast(css: str, target_ratio: float = 4.5) -> dict[str, Any]:
    """Scan CSS rule blocks with hex color + background(-color) and patch failing colors."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("css must be a non-empty string.")
    fixes: list[dict[str, Any]] = []

    def _rewrite_block(match: re.Match[str]) -> str:
        header = match.group(1)
        body = match.group(2)
        bg_match = re.search(r"background(?:-color)?[:]\s*(#[0-9a-fA-F]{3,6})\b", body, flags=re.I)
        fg_match = re.search(r"(?<![-\w])color[:]\s*(#[0-9a-fA-F]{3,6})\b", body, flags=re.I)
        if not bg_match or not fg_match:
            return match.group(0)
        bg_hex = bg_match.group(1)
        fg_hex = fg_match.group(1)
        res = fix_color_contrast(fg_hex, bg_hex, target_ratio=target_ratio)
        if not res["adjusted"]:
            return match.group(0)
        fixes.append({
            "selector": " ".join(header.split()),
            "before": res["foreground_before"],
            "after": res["foreground_after"],
            "background": res["background"],
            "before_ratio": res["before_ratio"],
            "after_ratio": res["after_ratio"],
        })
        start, end = fg_match.span(1)
        patched_body = body[:start] + res["foreground_after"] + body[end:]
        return f"{header}{{{patched_body}}}"

    patched_css = re.sub(r"([^{}]+)\{([^{}]+)\}", _rewrite_block, css)
    return {
        "fix_count": len(fixes),
        "target_ratio": target_ratio,
        "fixes": fixes,
        "css": patched_css,
    }


def pick_accessible_ink(
    background: str,
    dark_ink: str = "#0b0d10",
    light_ink: str = "#ffffff",
) -> dict[str, Any]:
    """Select the higher-contrast ink between dark and light candidates."""
    bg = _rgb_to_hex(_parse_hex(background))
    d_norm = _rgb_to_hex(_parse_hex(dark_ink))
    l_norm = _rgb_to_hex(_parse_hex(light_ink))
    d_ratio = contrast_ratio(d_norm, bg)
    l_ratio = contrast_ratio(l_norm, bg)
    if l_ratio >= d_ratio:
        return {"background": bg, "ink": l_norm, "ratio": round(l_ratio, 3), "grade": _grade(l_ratio)}
    return {"background": bg, "ink": d_norm, "ratio": round(d_ratio, 3), "grade": _grade(d_ratio)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "fix_color_contrast":
            data = fix_color_contrast(
                foreground=args["foreground"],
                background=args["background"],
                target_ratio=float(args.get("target_ratio", 4.5)),
                direction=args.get("direction", "auto"),
            )
        elif name == "fix_palette_against_bg":
            data = fix_palette_against_bg(
                colors=args["colors"],
                background=args["background"],
                target_ratio=float(args.get("target_ratio", 4.5)),
                direction=args.get("direction", "auto"),
            )
        elif name == "autofix_css_contrast":
            data = autofix_css_contrast(
                css=args["css"],
                target_ratio=float(args.get("target_ratio", 4.5)),
            )
        elif name == "pick_accessible_ink":
            data = pick_accessible_ink(
                background=args["background"],
                dark_ink=args.get("dark_ink", "#0b0d10"),
                light_ink=args.get("light_ink", "#ffffff"),
            )
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Automatic WCAG Color Contrast Auto-Tuner CLI")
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
