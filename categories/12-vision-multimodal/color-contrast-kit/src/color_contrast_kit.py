"""Pure-stdlib WCAG 2.1/2.2 color contrast, CVD simulator, and palette ramp toolkit."""

from __future__ import annotations

import argparse
import colorsys
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-color-contrast-kit"

_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
_RGB_RE = re.compile(
    r"^rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)(?:\s*,\s*([\d.]+))?\s*\)$",
    re.IGNORECASE,
)
_HSL_RE = re.compile(
    r"^hsla?\(\s*(-?[\d.]+)(?:deg)?\s*,\s*([\d.]+)%\s*,\s*([\d.]+)%(?:\s*,\s*([\d.]+))?\s*\)$",
    re.IGNORECASE,
)

# Linear-RGB simulation matrices (Vienot 1999 approximations) for dichromacy.
_CVD_MATRICES: dict[str, tuple[tuple[float, float, float], ...]] = {
    "protanopia": (
        (0.152286, 1.052583, -0.204868),
        (0.114503, 0.786281, 0.099216),
        (-0.003882, -0.048116, 1.051998),
    ),
    "deuteranopia": (
        (0.367322, 0.860646, -0.227968),
        (0.280085, 0.672501, 0.047413),
        (-0.011820, 0.042940, 0.968881),
    ),
    "tritanopia": (
        (1.255528, -0.076749, -0.178779),
        (-0.078411, 0.930809, 0.147602),
        (0.004733, 0.691367, 0.303900),
    ),
}

_RAMP_STEPS: tuple[tuple[str, float], ...] = (
    ("50", 0.97),
    ("100", 0.93),
    ("200", 0.86),
    ("300", 0.75),
    ("400", 0.61),
    ("500", 0.48),
    ("600", 0.39),
    ("700", 0.31),
    ("800", 0.24),
    ("900", 0.18),
    ("950", 0.11),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "check_contrast",
        "description": "Compute relative luminance, contrast ratio, and WCAG 2.1/2.2 AA/AAA pass status.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "foreground": {"type": "string"},
                "background": {"type": "string"},
            },
            "required": ["foreground", "background"],
        },
    },
    {
        "name": "simulate_colorblind",
        "description": "Simulate protanopia, deuteranopia, and tritanopia shifts and contrast deltas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "color": {"type": "string"},
                "compare_with": {"type": "string"},
            },
            "required": ["color"],
        },
    },
    {
        "name": "suggest_accessible_color",
        "description": "Adjust foreground or background lightness to meet a target WCAG contrast ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "foreground": {"type": "string"},
                "background": {"type": "string"},
                "target_ratio": {"type": "number"},
                "adjust": {"type": "string", "enum": ["foreground", "background"]},
            },
            "required": ["foreground", "background"],
        },
    },
    {
        "name": "generate_palette_ramp",
        "description": "Generate a 50-950 tonal scale from a seed color with accessible text pairings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seed": {"type": "string"},
                "name": {"type": "string"},
            },
            "required": ["seed"],
        },
    },
    {
        "name": "audit_palette",
        "description": "Audit theme fg/bg pairs for WCAG contrast and color-vision distinguishability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pairs": {"type": "array", "items": {"type": "object"}},
                "min_ratio": {"type": "number"},
            },
            "required": ["pairs"],
        },
    },
]


def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, v))


def _parse_rgba(color: str) -> tuple[float, float, float, float]:
    if not isinstance(color, str) or not color.strip():
        raise ValueError("color must be a non-empty string")
    s = color.strip()
    m = _HEX_RE.match(s)
    if m:
        hx = m.group(1)
        if len(hx) in (3, 4):
            r = int(hx[0] * 2, 16) / 255.0
            g = int(hx[1] * 2, 16) / 255.0
            b = int(hx[2] * 2, 16) / 255.0
            a = int(hx[3] * 2, 16) / 255.0 if len(hx) == 4 else 1.0
        else:
            r = int(hx[0:2], 16) / 255.0
            g = int(hx[2:4], 16) / 255.0
            b = int(hx[4:6], 16) / 255.0
            a = int(hx[6:8], 16) / 255.0 if len(hx) == 8 else 1.0
        return r, g, b, a
    m = _RGB_RE.match(s)
    if m:
        r, g, b = float(m.group(1)) / 255.0, float(m.group(2)) / 255.0, float(m.group(3)) / 255.0
        a = float(m.group(4)) if m.group(4) is not None else 1.0
        return _clamp01(r), _clamp01(g), _clamp01(b), _clamp01(a)
    m = _HSL_RE.match(s)
    if m:
        hue = (float(m.group(1)) % 360.0) / 360.0
        sat = _clamp01(float(m.group(2)) / 100.0)
        lit = _clamp01(float(m.group(3)) / 100.0)
        a = _clamp01(float(m.group(4))) if m.group(4) is not None else 1.0
        r, g, b = colorsys.hls_to_rgb(hue, lit, sat)
        return r, g, b, a
    raise ValueError(f"Unsupported color format: {color!r}")


def _composite_over(fg: tuple[float, float, float, float], bg: tuple[float, float, float]) -> tuple[float, float, float]:
    fr, fg_c, fb, fa = fg
    if fa >= 1.0:
        return fr, fg_c, fb
    br, bg_c, bb = bg
    return (
        fr * fa + br * (1.0 - fa),
        fg_c * fa + bg_c * (1.0 - fa),
        fb * fa + bb * (1.0 - fa),
    )


def _to_hex(rgb: tuple[float, float, float]) -> str:
    r, g, b = (int(round(_clamp01(c) * 255.0)) for c in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


def _to_rgb_str(rgb: tuple[float, float, float]) -> str:
    r, g, b = (int(round(_clamp01(c) * 255.0)) for c in rgb)
    return f"rgb({r}, {g}, {b})"


def _to_hsl_str(rgb: tuple[float, float, float]) -> str:
    h, l, s = colorsys.rgb_to_hls(*rgb)
    return f"hsl({round(h * 360.0)}, {round(s * 100.0)}%, {round(l * 100.0)}%)"


def _srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _linear_to_srgb(c: float) -> float:
    c = _clamp01(c)
    return 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1.0 / 2.4)) - 0.055


def _luminance(rgb: tuple[float, float, float]) -> float:
    r, g, b = (_srgb_to_linear(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast_ratio(rgb1: tuple[float, float, float], rgb2: tuple[float, float, float]) -> float:
    l1, l2 = _luminance(rgb1), _luminance(rgb2)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def _apply_cvd(rgb: tuple[float, float, float], mode: str) -> tuple[float, float, float]:
    lin = [_srgb_to_linear(c) for c in rgb]
    mat = _CVD_MATRICES[mode]
    out_lin = [
        sum(mat[row][col] * lin[col] for col in range(3))
        for row in range(3)
    ]
    return tuple(_linear_to_srgb(c) for c in out_lin)  # type: ignore[return-value]


def _rgb_distance(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    # Weighted Euclidean RGB distance scaled 0..100 for intuitive delta comparison.
    dr, dg, db = (a[0] - b[0]) * 255.0, (a[1] - b[1]) * 255.0, (a[2] - b[2]) * 255.0
    rmean = (a[0] + b[0]) * 127.5
    dist = math.sqrt((2 + rmean / 256.0) * dr * dr + 4 * dg * dg + (2 + (255 - rmean) / 256.0) * db * db)
    return round(dist / 7.65, 2)


def check_contrast(foreground: str, background: str) -> dict[str, Any]:
    """Compute WCAG 2.1/2.2 contrast ratio and AA/AAA status."""
    bg_rgba = _parse_rgba(background)
    bg_rgb = _composite_over(bg_rgba, (1.0, 1.0, 1.0))
    fg_rgba = _parse_rgba(foreground)
    fg_rgb = _composite_over(fg_rgba, bg_rgb)
    ratio = _contrast_ratio(fg_rgb, bg_rgb)
    grade = "AAA" if ratio >= 7.0 else ("AA" if ratio >= 4.5 else ("AA_Large" if ratio >= 3.0 else "Fail"))
    return {
        "foreground": _to_hex(fg_rgb),
        "background": _to_hex(bg_rgb),
        "fg_luminance": round(_luminance(fg_rgb), 5),
        "bg_luminance": round(_luminance(bg_rgb), 5),
        "ratio": round(ratio, 3),
        "grade": grade,
        "wcag": {
            "aa_normal": ratio >= 4.5,
            "aaa_normal": ratio >= 7.0,
            "aa_large": ratio >= 3.0,
            "aaa_large": ratio >= 4.5,
            "ui_component": ratio >= 3.0,
        },
        "formats": {
            "foreground": {"hex": _to_hex(fg_rgb), "rgb": _to_rgb_str(fg_rgb), "hsl": _to_hsl_str(fg_rgb)},
            "background": {"hex": _to_hex(bg_rgb), "rgb": _to_rgb_str(bg_rgb), "hsl": _to_hsl_str(bg_rgb)},
        },
    }


def simulate_colorblind(color: str, compare_with: str | None = None) -> dict[str, Any]:
    """Simulate protanopia, deuteranopia, and tritanopia shifts."""
    base_rgba = _parse_rgba(color)
    base_rgb = _composite_over(base_rgba, (1.0, 1.0, 1.0))
    cmp_rgb = _composite_over(_parse_rgba(compare_with), (1.0, 1.0, 1.0)) if compare_with else None
    base_ratio = _contrast_ratio(base_rgb, cmp_rgb) if cmp_rgb else None

    simulations: dict[str, Any] = {}
    for mode in ("protanopia", "deuteranopia", "tritanopia"):
        sim_rgb = _apply_cvd(base_rgb, mode)
        entry: dict[str, Any] = {
            "hex": _to_hex(sim_rgb),
            "rgb": _to_rgb_str(sim_rgb),
            "delta_from_original": _rgb_distance(base_rgb, sim_rgb),
        }
        if cmp_rgb is not None:
            sim_cmp = _apply_cvd(cmp_rgb, mode)
            sim_ratio = _contrast_ratio(sim_rgb, sim_cmp)
            entry["compared_hex"] = _to_hex(sim_cmp)
            entry["simulated_ratio"] = round(sim_ratio, 3)
            entry["color_distance"] = _rgb_distance(sim_rgb, sim_cmp)
            entry["distinguishable"] = entry["color_distance"] >= 12.0 or sim_ratio >= 2.0
        simulations[mode] = entry

    return {
        "original_hex": _to_hex(base_rgb),
        "compare_hex": _to_hex(cmp_rgb) if cmp_rgb else None,
        "original_ratio": round(base_ratio, 3) if base_ratio is not None else None,
        "simulations": simulations,
    }


def suggest_accessible_color(
    foreground: str,
    background: str,
    target_ratio: float = 4.5,
    adjust: str = "foreground",
) -> dict[str, Any]:
    """Tune foreground or background lightness to reach target_ratio."""
    if adjust not in ("foreground", "background"):
        raise ValueError("adjust must be 'foreground' or 'background'")
    if not (1.0 <= target_ratio <= 21.0):
        raise ValueError("target_ratio must be between 1.0 and 21.0")

    bg_rgb = _composite_over(_parse_rgba(background), (1.0, 1.0, 1.0))
    fg_rgb = _composite_over(_parse_rgba(foreground), bg_rgb)
    orig_ratio = _contrast_ratio(fg_rgb, bg_rgb)
    if orig_ratio >= target_ratio:
        chosen = fg_rgb if adjust == "foreground" else bg_rgb
        return {
            "adjusted_target": adjust,
            "already_passing": True,
            "original_ratio": round(orig_ratio, 3),
            "suggested_color": _to_hex(chosen),
            "ratio": round(orig_ratio, 3),
            "delta": 0.0,
        }

    movable = fg_rgb if adjust == "foreground" else bg_rgb
    fixed = bg_rgb if adjust == "foreground" else fg_rgb
    h, lit, s = colorsys.rgb_to_hls(*movable)

    candidates: list[tuple[float, float, tuple[float, float, float]]] = []
    for direction in (-1.0, 1.0):
        lo, hi = (0.0, lit) if direction < 0 else (lit, 1.0)
        best_rgb: tuple[float, float, float] | None = None
        best_r = 0.0
        for _ in range(28):
            mid = (lo + hi) / 2.0
            trial = colorsys.hls_to_rgb(h, mid, s)
            r = _contrast_ratio(trial, fixed)
            if r >= target_ratio:
                best_rgb = trial
                best_r = r
                if direction < 0:
                    lo = mid
                else:
                    hi = mid
            else:
                if direction < 0:
                    hi = mid
                else:
                    lo = mid
        if best_rgb is not None:
            candidates.append((_rgb_distance(movable, best_rgb), best_r, best_rgb))

    if not candidates:
        fallback = (0.0, 0.0, 0.0) if _luminance(fixed) > 0.5 else (1.0, 1.0, 1.0)
        return {
            "adjusted_target": adjust,
            "already_passing": False,
            "original_ratio": round(orig_ratio, 3),
            "suggested_color": _to_hex(fallback),
            "ratio": round(_contrast_ratio(fallback, fixed), 3),
            "delta": _rgb_distance(movable, fallback),
        }
    candidates.sort(key=lambda item: item[0])
    dist, ratio, chosen_rgb = candidates[0]
    return {
        "adjusted_target": adjust,
        "already_passing": False,
        "original_ratio": round(orig_ratio, 3),
        "suggested_color": _to_hex(chosen_rgb),
        "ratio": round(ratio, 3),
        "delta": dist,
    }


def generate_palette_ramp(seed: str, name: str = "primary") -> dict[str, Any]:
    """Generate a 50-950 tonal scale with accessible foreground pairings."""
    seed_rgb = _composite_over(_parse_rgba(seed), (1.0, 1.0, 1.0))
    h, _, s = colorsys.rgb_to_hls(*seed_rgb)
    dark_text = _parse_rgba("#0f172a")[:3]
    light_text = (1.0, 1.0, 1.0)
    steps: list[dict[str, Any]] = []
    for token, target_l in _RAMP_STEPS:
        # Gently taper saturation near extreme light/dark ends for natural ramps.
        sat_scale = 0.65 if target_l > 0.9 else (0.85 if target_l < 0.2 else 1.0)
        rgb = colorsys.hls_to_rgb(h, target_l, _clamp01(s * sat_scale))
        r_dark = _contrast_ratio(dark_text, rgb)
        r_light = _contrast_ratio(light_text, rgb)
        best_fg = "#0f172a" if r_dark >= r_light else "#ffffff"
        best_ratio = max(r_dark, r_light)
        steps.append({
            "token": f"{name}-{token}",
            "hex": _to_hex(rgb),
            "recommended_text": best_fg,
            "text_contrast": round(best_ratio, 3),
            "aa_normal": best_ratio >= 4.5,
        })
    return {"name": name, "seed": _to_hex(seed_rgb), "steps": steps}


def audit_palette(pairs: list[dict[str, Any]], min_ratio: float = 4.5) -> dict[str, Any]:
    """Audit fg/bg pairs in a theme for contrast failures and CVD confusion."""
    if not isinstance(pairs, list) or not pairs:
        raise ValueError("pairs must be a non-empty list")
    results: list[dict[str, Any]] = []
    passed = 0
    cvd_warnings = 0
    for idx, pair in enumerate(pairs):
        if not isinstance(pair, dict) or "foreground" not in pair or "background" not in pair:
            raise ValueError(f"pairs[{idx}] must include 'foreground' and 'background'")
        label = str(pair.get("name") or f"pair_{idx}")
        fg = str(pair["foreground"])
        bg = str(pair["background"])
        chk = check_contrast(fg, bg)
        sim = simulate_colorblind(fg, compare_with=bg)
        ok = chk["ratio"] >= min_ratio
        if ok:
            passed += 1
        cvd_issues = [m for m, info in sim["simulations"].items() if not info["distinguishable"]]
        if cvd_issues:
            cvd_warnings += 1
        results.append({
            "name": label,
            "foreground": chk["foreground"],
            "background": chk["background"],
            "ratio": chk["ratio"],
            "grade": chk["grade"],
            "pass": ok,
            "cvd_warnings": cvd_issues,
            "suggestion": None if ok else suggest_accessible_color(fg, bg, target_ratio=min_ratio)["suggested_color"],
        })
    return {
        "total_pairs": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "cvd_warning_count": cvd_warnings,
        "min_ratio": min_ratio,
        "results": results,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "check_contrast":
            res = check_contrast(str(payload["foreground"]), str(payload["background"]))
        elif name == "simulate_colorblind":
            res = simulate_colorblind(str(payload["color"]), payload.get("compare_with"))
        elif name == "suggest_accessible_color":
            res = suggest_accessible_color(
                str(payload["foreground"]),
                str(payload["background"]),
                target_ratio=float(payload.get("target_ratio", 4.5)),
                adjust=str(payload.get("adjust", "foreground")),
            )
        elif name == "generate_palette_ramp":
            res = generate_palette_ramp(str(payload["seed"]), name=str(payload.get("name", "primary")))
        elif name == "audit_palette":
            res = audit_palette(payload["pairs"], min_ratio=float(payload.get("min_ratio", 4.5)))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="WCAG color contrast and accessibility toolkit")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
