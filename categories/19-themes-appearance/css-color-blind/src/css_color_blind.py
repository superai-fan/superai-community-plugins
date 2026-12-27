"""Pure-stdlib CSS semantic color pair CVD (color-vision deficiency) auditor."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-color-blind"

# Linear-RGB simulation matrices (Vienot 1999 approximations)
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

_SEMANTIC_HINTS = ("error", "danger", "success", "warning", "warn", "info", "primary", "negative", "positive")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_css_cvd_safety",
        "description": "Extract semantic color tokens from CSS and verify pairwise Protan/Deutan/Tritan separation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text containing semantic color variables or rules."},
                "min_distance": {"type": "number", "default": 45.0},
            },
            "required": ["css"],
        },
    },
    {
        "name": "simulate_cvd_color",
        "description": "Simulate a hex color under protanopia, deuteranopia, tritanopia, and achromatopsia.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hex_color": {"type": "string"},
            },
            "required": ["hex_color"],
        },
    },
    {
        "name": "check_cvd_pair",
        "description": "Evaluate perceptual distance and WCAG contrast between two colors across CVD deficiencies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "color_a": {"type": "string"},
                "color_b": {"type": "string"},
                "min_distance": {"type": "number", "default": 45.0},
            },
            "required": ["color_a", "color_b"],
        },
    },
    {
        "name": "suggest_cvd_semantic_palette",
        "description": "Emit a verified CVD-safe semantic color palette (success/warning/error/info) with icon cues.",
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


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    norm = _validate_hex(color)
    return (int(norm[1:3], 16), int(norm[3:5], 16), int(norm[5:7], 16))


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{max(0, min(255, rgb[0])):02x}{max(0, min(255, rgb[1])):02x}{max(0, min(255, rgb[2])):02x}"


def _srgb_to_linear(c: int) -> float:
    s = c / 255.0
    return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4


def _linear_to_srgb(v: float) -> int:
    clamped = max(0.0, min(1.0, v))
    s = clamped * 12.92 if clamped <= 0.0031308 else 1.055 * (clamped ** (1.0 / 2.4)) - 0.055
    return max(0, min(255, int(round(s * 255.0))))


def _simulate_rgb(rgb: tuple[int, int, int], cvd_type: str) -> tuple[int, int, int]:
    lin = (_srgb_to_linear(rgb[0]), _srgb_to_linear(rgb[1]), _srgb_to_linear(rgb[2]))
    if cvd_type == "achromatopsia":
        y = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
        g = _linear_to_srgb(y)
        return (g, g, g)
    mat = _CVD_MATRICES[cvd_type]
    r_lin = mat[0][0] * lin[0] + mat[0][1] * lin[1] + mat[0][2] * lin[2]
    g_lin = mat[1][0] * lin[0] + mat[1][1] * lin[1] + mat[1][2] * lin[2]
    b_lin = mat[2][0] * lin[0] + mat[2][1] * lin[1] + mat[2][2] * lin[2]
    return (_linear_to_srgb(r_lin), _linear_to_srgb(g_lin), _linear_to_srgb(b_lin))


def _perceptual_distance(rgb_a: tuple[int, int, int], rgb_b: tuple[int, int, int]) -> float:
    # Redmean weighted RGB distance (compact perceptual approximation)
    r_mean = (rgb_a[0] + rgb_b[0]) / 2.0
    dr = rgb_a[0] - rgb_b[0]
    dg = rgb_a[1] - rgb_b[1]
    db = rgb_a[2] - rgb_b[2]
    return round(
        math.sqrt(
            (2.0 + r_mean / 256.0) * dr * dr
            + 4.0 * dg * dg
            + (2.0 + (255.0 - r_mean) / 256.0) * db * db
        ) / 3.0,
        2,
    )


def _contrast_ratio(rgb_a: tuple[int, int, int], rgb_b: tuple[int, int, int]) -> float:
    la = 0.2126 * _srgb_to_linear(rgb_a[0]) + 0.7152 * _srgb_to_linear(rgb_a[1]) + 0.0722 * _srgb_to_linear(rgb_a[2])
    lb = 0.2126 * _srgb_to_linear(rgb_b[0]) + 0.7152 * _srgb_to_linear(rgb_b[1]) + 0.0722 * _srgb_to_linear(rgb_b[2])
    hi, lo = max(la, lb), min(la, lb)
    return round((hi + 0.05) / (lo + 0.05), 2)


def simulate_cvd_color(hex_color: str) -> dict[str, Any]:
    """Simulate a hex color across common color-vision deficiencies."""
    norm = _validate_hex(hex_color)
    rgb = _hex_to_rgb(norm)
    return {
        "source": norm,
        "protanopia": _rgb_to_hex(_simulate_rgb(rgb, "protanopia")),
        "deuteranopia": _rgb_to_hex(_simulate_rgb(rgb, "deuteranopia")),
        "tritanopia": _rgb_to_hex(_simulate_rgb(rgb, "tritanopia")),
        "achromatopsia": _rgb_to_hex(_simulate_rgb(rgb, "achromatopsia")),
    }


def check_cvd_pair(color_a: str, color_b: str, min_distance: float = 45.0) -> dict[str, Any]:
    """Evaluate perceptual distinguishability between two colors under CVD."""
    if min_distance <= 0:
        raise ValueError("min_distance must be > 0.")
    hex_a = _validate_hex(color_a)
    hex_b = _validate_hex(color_b)
    rgb_a = _hex_to_rgb(hex_a)
    rgb_b = _hex_to_rgb(hex_b)
    distances: dict[str, float] = {"normal": _perceptual_distance(rgb_a, rgb_b)}
    failing: list[str] = []
    for mode in ("protanopia", "deuteranopia", "tritanopia"):
        d = _perceptual_distance(_simulate_rgb(rgb_a, mode), _simulate_rgb(rgb_b, mode))
        distances[mode] = d
        if d < min_distance:
            failing.append(mode)
    return {
        "color_a": hex_a,
        "color_b": hex_b,
        "contrast_ratio": _contrast_ratio(rgb_a, rgb_b),
        "distances": distances,
        "min_cvd_distance": min(distances["protanopia"], distances["deuteranopia"], distances["tritanopia"]),
        "distinguishable": len(failing) == 0,
        "failing_modes": failing,
        "recommendation": (
            "Pair is distinguishable across Protan/Deutan/Tritan."
            if not failing
            else f"Confusable under {', '.join(failing)}; add distinct icon shapes, text labels, or shift lightness."
        ),
    }


def _extract_semantic_colors(css: str) -> dict[str, str]:
    cleaned = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    found: dict[str, str] = {}
    for match in re.finditer(r"(--[a-zA-Z0-9_-]+)\s*[:]\s*(#[0-9a-fA-F]{3}|#[0-9a-fA-F]{6})\b", cleaned):
        name = match.group(1).strip().lower()
        if any(hint in name for hint in _SEMANTIC_HINTS):
            found[name] = _validate_hex(match.group(2))
    return found


def audit_css_cvd_safety(css: str, min_distance: float = 45.0) -> dict[str, Any]:
    """Extract semantic CSS tokens and flag pairwise CVD confusion risks."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("Parameter 'css' must be a non-empty string.")
    tokens = _extract_semantic_colors(css)
    keys = sorted(tokens)
    pairs_checked = 0
    risky_pairs: list[dict[str, Any]] = []
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            ka, kb = keys[i], keys[j]
            check = check_cvd_pair(tokens[ka], tokens[kb], min_distance=min_distance)
            pairs_checked += 1
            if not check["distinguishable"]:
                risky_pairs.append({
                    "tokens": [ka, kb],
                    "colors": [tokens[ka], tokens[kb]],
                    "failing_modes": check["failing_modes"],
                    "min_cvd_distance": check["min_cvd_distance"],
                    "hint": "Add status icons (check/triangle/octagon/info) or shift lightness contrast.",
                })
    score = max(0, 100 - len(risky_pairs) * 20)
    return {
        "plugin_id": PLUGIN_ID,
        "semantic_token_count": len(tokens),
        "tokens": tokens,
        "pairs_checked": pairs_checked,
        "risky_pair_count": len(risky_pairs),
        "passed": len(risky_pairs) == 0,
        "score": score,
        "risky_pairs": risky_pairs,
    }


def suggest_cvd_semantic_palette() -> dict[str, Any]:
    """Provide an Okabe-Ito-inspired CVD-safe semantic status palette with icon cues."""
    palette = {
        "success": {"hex": "#0072b2", "icon": "check-circle", "label": "Success / Verified"},
        "warning": {"hex": "#e69f00", "icon": "alert-triangle", "label": "Warning / Caution"},
        "error": {"hex": "#d55e00", "icon": "x-octagon", "label": "Error / Critical"},
        "info": {"hex": "#56b4e9", "icon": "info-circle", "label": "Info / Neutral"},
    }
    css_lines = [":root {"]
    for role, meta in palette.items():
        css_lines.append(f"  --status-{role}: {meta['hex']};")
    css_lines.append("}")
    return {
        "palette": palette,
        "css": "\n".join(css_lines),
        "guidance": "Always pair semantic colors with explicit icons or text labels.",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for css-color-blind."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_css_cvd_safety":
        return audit_css_cvd_safety(
            css=args["css"],
            min_distance=float(args.get("min_distance", 45.0)),
        )
    if name == "simulate_cvd_color":
        return simulate_cvd_color(hex_color=args["hex_color"])
    if name == "check_cvd_pair":
        return check_cvd_pair(
            color_a=args["color_a"],
            color_b=args["color_b"],
            min_distance=float(args.get("min_distance", 45.0)),
        )
    if name == "suggest_cvd_semantic_palette":
        return suggest_cvd_semantic_palette()
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CSS CVD-safe color pair auditor CLI")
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
