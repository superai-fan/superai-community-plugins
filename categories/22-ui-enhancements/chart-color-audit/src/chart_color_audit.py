"""Pure-stdlib multi-series chart palette CVD separability, monotonicity, and legend auditor."""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-chart-color-audit"

# Vienot 1999 linearized RGB simulation matrices for CVD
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

_MARKERS = ("circle", "square", "triangle", "diamond", "cross", "plus")
_DASHES = ("solid", "6,3", "2,2", "8,3,2,3", "10,4", "3,3,1,3")
_PATTERNS = ("none", "diagonal-stripe", "dots", "crosshatch", "horizontal-line", "vertical-line")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_chart_palette",
        "description": "Audit categorical, sequential, or diverging chart palettes for contrast, CVD separability, and monotonicity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "colors": {"type": "array", "items": {"type": "string"}},
                "palette_type": {"type": "string", "enum": ["categorical", "sequential", "diverging"], "default": "categorical"},
                "background": {"type": "string", "default": "#ffffff"},
            },
            "required": ["colors"],
        },
    },
    {
        "name": "suggest_marker_fallbacks",
        "description": "Assign distinct non-color marker, dash, and pattern fallbacks to chart series.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "series_names": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["series_names"],
        },
    },
    {
        "name": "audit_legend_clarity",
        "description": "Audit chart legend items for count overload, duplicate names, long labels, and swatch contrast.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "background": {"type": "string", "default": "#ffffff"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "render_palette_preview_svg",
        "description": "Render a zero-CDN inline SVG swatch comparing original and deuteranopia-simulated colors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "colors": {"type": "array", "items": {"type": "string"}},
                "title": {"type": "string", "default": "Palette Preview"},
            },
            "required": ["colors"],
        },
    },
]


def _parse_hex(color: str) -> tuple[int, int, int]:
    cleaned = color.strip().lstrip("#")
    if len(cleaned) == 3 and re.fullmatch(r"[0-9a-fA-F]{3}", cleaned):
        cleaned = "".join(c * 2 for c in cleaned)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", cleaned):
        raise ValueError(f"Invalid hex color: '{color}'")
    return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)


def _to_linear(val: int) -> float:
    s = val / 255.0
    return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4


def _from_linear(val: float) -> int:
    c = max(0.0, min(1.0, val))
    s = c * 12.92 if c <= 0.0031308 else 1.055 * (c ** (1.0 / 2.4)) - 0.055
    return int(round(max(0.0, min(1.0, s)) * 255))


def _simulate_cvd(rgb: tuple[int, int, int], mode: str) -> tuple[int, int, int]:
    mat = _CVD_MATRICES[mode]
    lr, lg, lb = _to_linear(rgb[0]), _to_linear(rgb[1]), _to_linear(rgb[2])
    nr = mat[0][0] * lr + mat[0][1] * lg + mat[0][2] * lb
    ng = mat[1][0] * lr + mat[1][1] * lg + mat[1][2] * lb
    nb = mat[2][0] * lr + mat[2][1] * lg + mat[2][2] * lb
    return _from_linear(nr), _from_linear(ng), _from_linear(nb)


def _rgb_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def _luminance(rgb: tuple[int, int, int]) -> float:
    return 0.2126 * _to_linear(rgb[0]) + 0.7152 * _to_linear(rgb[1]) + 0.0722 * _to_linear(rgb[2])


def _contrast_ratio(rgb_a: tuple[int, int, int], rgb_b: tuple[int, int, int]) -> float:
    la, lb = _luminance(rgb_a), _luminance(rgb_b)
    return round((max(la, lb) + 0.05) / (min(la, lb) + 0.05), 2)


def _color_distance(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    rmean = (a[0] + b[0]) / 2.0
    dr, dg, db = a[0] - b[0], a[1] - b[1], a[2] - b[2]
    return math.sqrt(((2.0 + rmean / 256.0) * dr * dr) + (4.0 * dg * dg) + ((2.0 + (255.0 - rmean) / 256.0) * db * db))


def audit_chart_palette(
    colors: list[str],
    palette_type: str = "categorical",
    background: str = "#ffffff",
) -> dict[str, Any]:
    """Audit chart palette contrast, CVD separability, and luminance ordering."""
    if not isinstance(colors, list) or len(colors) < 2:
        raise ValueError("colors must contain at least 2 hex values")
    if palette_type not in {"categorical", "sequential", "diverging"}:
        raise ValueError(f"Unsupported palette_type '{palette_type}'")

    rgbs = [_parse_hex(c) for c in colors]
    bg_rgb = _parse_hex(background)
    lums = [round(_luminance(r), 4) for r in rgbs]
    issues: list[dict[str, Any]] = []
    score = 100

    # Background contrast check
    low_bg: list[str] = []
    for raw, rgb in zip(colors, rgbs):
        cr = _contrast_ratio(rgb, bg_rgb)
        if palette_type == "categorical" and cr < 2.2:
            low_bg.append(raw)
    if low_bg:
        score -= min(25, len(low_bg) * 8)
        issues.append(
            {
                "severity": "warning",
                "rule": "low-background-contrast",
                "message": f"Color(s) {', '.join(low_bg)} blend into background {background} (<2.2:1).",
            }
        )

    # CVD pairwise collision check for categorical palettes
    cvd_collisions: list[dict[str, Any]] = []
    if palette_type == "categorical":
        for mode in _CVD_MATRICES:
            sim_rgbs = [_simulate_cvd(rgb, mode) for rgb in rgbs]
            for i in range(len(sim_rgbs)):
                for j in range(i + 1, len(sim_rgbs)):
                    dist = _color_distance(sim_rgbs[i], sim_rgbs[j])
                    if dist < 56.0:
                        cvd_collisions.append(
                            {
                                "mode": mode,
                                "pair": [colors[i], colors[j]],
                                "distance": round(dist, 1),
                            }
                        )
        if cvd_collisions:
            score -= min(40, len(cvd_collisions) * 10)
            issues.append(
                {
                    "severity": "error",
                    "rule": "cvd-collision",
                    "message": f"Found {len(cvd_collisions)} pair(s) hard to distinguish under CVD simulation.",
                }
            )
        if len(colors) > 8:
            score -= 10
            issues.append(
                {
                    "severity": "warning",
                    "rule": "too-many-series",
                    "message": f"Categorical palette has {len(colors)} colors (>8); group tail series into 'Other'.",
                }
            )

    # Monotonicity check for sequential palettes
    monotonic = True
    if palette_type == "sequential":
        inc = all(lums[i] <= lums[i + 1] + 0.01 for i in range(len(lums) - 1))
        dec = all(lums[i] >= lums[i + 1] - 0.01 for i in range(len(lums) - 1))
        monotonic = inc or dec
        if not monotonic:
            score -= 25
            issues.append(
                {
                    "severity": "error",
                    "rule": "non-monotonic-luminance",
                    "message": "Sequential palette luminance should change monotonically from light to dark (or vice versa).",
                }
            )

    # Diverging midpoint check
    if palette_type == "diverging" and len(lums) >= 3:
        mid = len(lums) // 2
        if lums[mid] < max(lums[0], lums[-1]):
            score -= 15
            issues.append(
                {
                    "severity": "warning",
                    "rule": "diverging-midpoint-dark",
                    "message": "Diverging palette midpoint should be the lightest (neutral) stop.",
                }
            )

    score = max(0, score)
    return {
        "palette_type": palette_type,
        "color_count": len(colors),
        "score": score,
        "accessible": score >= 75 and not any(i["severity"] == "error" for i in issues),
        "monotonic_luminance": monotonic,
        "luminances": lums,
        "cvd_collisions": cvd_collisions,
        "issues": issues,
    }


def suggest_marker_fallbacks(series_names: list[str]) -> dict[str, Any]:
    """Assign distinct non-color shape, dash, and pattern encodings per series."""
    if not isinstance(series_names, list) or not series_names:
        raise ValueError("series_names must be a non-empty list")
    assignments = []
    for idx, name in enumerate(series_names):
        assignments.append(
            {
                "series": str(name),
                "marker": _MARKERS[idx % len(_MARKERS)],
                "dash_array": _DASHES[idx % len(_DASHES)],
                "pattern": _PATTERNS[idx % len(_PATTERNS)],
            }
        )
    return {
        "series_count": len(assignments),
        "assignments": assignments,
    }


def audit_legend_clarity(items: list[dict[str, Any]], background: str = "#ffffff") -> dict[str, Any]:
    """Check chart legend count, label uniqueness, length, and swatch contrast."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")
    bg_rgb = _parse_hex(background)
    seen_labels: set[str] = set()
    issues: list[dict[str, str]] = []

    if len(items) > 8:
        issues.append({"severity": "warning", "rule": "legend-overcrowded", "target": "legend", "message": f"Legend has {len(items)} items (>8); consider direct labels or filtering."})

    for idx, item in enumerate(items):
        if not isinstance(item, dict) or "label" not in item:
            issues.append({"severity": "error", "rule": "missing-label", "target": f"index:{idx}", "message": "Legend item missing label."})
            continue
        lbl = str(item["label"]).strip()
        key = lbl.lower()
        if key in seen_labels:
            issues.append({"severity": "error", "rule": "duplicate-label", "target": lbl, "message": f"Duplicate legend label '{lbl}'."})
        seen_labels.add(key)
        if len(lbl) > 28:
            issues.append({"severity": "warning", "rule": "label-too-long", "target": lbl, "message": f"Legend label '{lbl}' exceeds 28 characters."})
        if item.get("color"):
            rgb = _parse_hex(str(item["color"]))
            if _contrast_ratio(rgb, bg_rgb) < 2.2:
                issues.append({"severity": "warning", "rule": "weak-swatch", "target": lbl, "message": f"Swatch '{item['color']}' has low contrast against {background}."})

    penalty = sum(20 if i["severity"] == "error" else 10 for i in issues)
    return {
        "item_count": len(items),
        "score": max(0, 100 - penalty),
        "clear": not any(i["severity"] == "error" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def render_palette_preview_svg(colors: list[str], title: str = "Palette Preview") -> dict[str, Any]:
    """Render a zero-CDN inline SVG swatch comparing original vs deuteranopia simulation."""
    if not isinstance(colors, list) or not colors:
        raise ValueError("colors must be a non-empty list")
    sw = 68
    gap = 10
    width = 110 + len(colors) * (sw + gap) + 12
    elems = [
        f'<text x="12" y="22" font-family="system-ui,sans-serif" font-size="13" font-weight="700" fill="#0f172a">{html.escape(title)}</text>',
        '<text x="12" y="56" font-family="monospace" font-size="11" fill="#334155">Original</text>',
        '<text x="12" y="106" font-family="monospace" font-size="11" fill="#334155">Deutan</text>',
    ]
    for idx, col in enumerate(colors):
        rgb = _parse_hex(col)
        sim_hex = _rgb_hex(_simulate_cvd(rgb, "deuteranopia"))
        x = 100 + idx * (sw + gap)
        elems.append(f'<rect x="{x}" y="36" width="{sw}" height="32" rx="6" fill="{html.escape(col)}" stroke="#cbd5e1"/>')
        elems.append(f'<rect x="{x}" y="86" width="{sw}" height="32" rx="6" fill="{sim_hex}" stroke="#cbd5e1"/>')
        elems.append(f'<text x="{x + sw / 2:.1f}" y="134" text-anchor="middle" font-family="monospace" font-size="10" fill="#475569">{html.escape(col)}</text>')
    svg = (
        f'<svg role="img" aria-label="{html.escape(title)}" viewBox="0 0 {width} 146" '
        f'width="100%" style="max-width:{min(780, width)}px;display:block">'
        + "".join(elems)
        + "</svg>"
    )
    return {"color_count": len(colors), "svg": svg}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-chart-color-audit."""
    args = arguments or {}
    if name == "audit_chart_palette":
        if "colors" not in args:
            raise ValueError("Missing required argument: colors")
        return audit_chart_palette(
            args["colors"],
            palette_type=str(args.get("palette_type", "categorical")),
            background=str(args.get("background", "#ffffff")),
        )
    if name == "suggest_marker_fallbacks":
        if "series_names" not in args:
            raise ValueError("Missing required argument: series_names")
        return suggest_marker_fallbacks(args["series_names"])
    if name == "audit_legend_clarity":
        if "items" not in args:
            raise ValueError("Missing required argument: items")
        return audit_legend_clarity(args["items"], background=str(args.get("background", "#ffffff")))
    if name == "render_palette_preview_svg":
        if "colors" not in args:
            raise ValueError("Missing required argument: colors")
        return render_palette_preview_svg(args["colors"], title=str(args.get("title", "Palette Preview")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Series Chart Palette & Legend Auditor")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
