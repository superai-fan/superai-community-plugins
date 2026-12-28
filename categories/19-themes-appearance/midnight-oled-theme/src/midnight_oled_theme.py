"""Midnight OLED Theme — true-black OLED deep-night theme pack."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-midnight-oled-theme"

HEX_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")

ELEVATION_TINTS: dict[str, list[str]] = {
    "neutral": ["#000000", "#080808", "#111111", "#1A1A1A", "#242424"],
    "obsidian": ["#000000", "#07090B", "#0E1216", "#161C22", "#1F2730"],
    "slate-tint": ["#000000", "#08080C", "#11111A", "#1A1A26", "#242433"],
}

PHOSPHOR_ACCENTS: dict[str, dict[str, str]] = {
    "emerald": {"name_zh": "荧光翠绿", "accent": "#34D399", "accent-soft": "#0B291E", "accent-fg": "#02120B"},
    "amber": {"name_zh": "磷光琥珀", "accent": "#FBBF24", "accent-soft": "#2B2006", "accent-fg": "#140D00"},
    "cyan": {"name_zh": "深海青光", "accent": "#22D3EE", "accent-soft": "#07282E", "accent-fg": "#011216"},
    "violet": {"name_zh": "极光紫", "accent": "#A78BFA", "accent-soft": "#1D1633", "accent-fg": "#0B0718"},
    "ice": {"name_zh": "冰川蓝", "accent": "#7DD3FC", "accent-soft": "#0C2533", "accent-fg": "#031018"},
}

DEFAULT_WEIGHTS: dict[str, float] = {
    "canvas": 0.55,
    "surface": 0.25,
    "panel": 0.10,
    "border": 0.05,
    "text": 0.05,
}

LIGHT_REFERENCE_LUM = 0.88

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_oled_theme",
        "description": "Generate a true-black OLED theme pack with surface elevation ladder, phosphor accent, JSON tokens, and CSS variables.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "accent": {"type": "string", "enum": list(PHOSPHOR_ACCENTS), "default": "emerald"},
                "tint": {"type": "string", "enum": list(ELEVATION_TINTS), "default": "neutral"},
                "soft_text": {"type": "boolean", "default": True},
                "prefix": {"type": "string", "default": "oled"},
            },
        },
    },
    {
        "name": "estimate_oled_power",
        "description": "Estimate dark-pixel ratio and relative OLED power savings vs a standard light UI theme.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "accent": {"type": "string", "enum": list(PHOSPHOR_ACCENTS), "default": "emerald"},
                "tint": {"type": "string", "enum": list(ELEVATION_TINTS), "default": "neutral"},
                "canvas_share": {"type": "number", "minimum": 0.2, "maximum": 0.85, "default": 0.55},
            },
        },
    },
    {
        "name": "list_phosphor_variants",
        "description": "List all phosphor accent variants with WCAG contrast ratios against true black and elevated surfaces.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tint": {"type": "string", "enum": list(ELEVATION_TINTS), "default": "neutral"},
            },
        },
    },
]


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    match = HEX_RE.match(value.strip())
    if not match:
        raise ValueError(f"Invalid 6-digit hex color: {value!r}")
    raw = match.group(1)
    return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)


def _linear(c: int) -> float:
    s = c / 255.0
    return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color: str) -> float:
    r, g, b = _hex_to_rgb(hex_color)
    return 0.2126 * _linear(r) + 0.7152 * _linear(g) + 0.0722 * _linear(b)


def contrast_ratio(fg: str, bg: str) -> float:
    l1, l2 = relative_luminance(fg), relative_luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return round((hi + 0.05) / (lo + 0.05), 2)


def _sanitize_prefix(prefix: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9-]", "", prefix.strip().lower()).strip("-")
    if not cleaned:
        raise ValueError("prefix must contain alphanumeric characters")
    return cleaned


def generate_oled_theme(
    accent: str = "emerald",
    tint: str = "neutral",
    soft_text: bool = True,
    prefix: str = "oled",
) -> dict[str, Any]:
    if accent not in PHOSPHOR_ACCENTS:
        raise ValueError(f"Unknown accent {accent!r}; expected one of {list(PHOSPHOR_ACCENTS)}")
    if tint not in ELEVATION_TINTS:
        raise ValueError(f"Unknown tint {tint!r}; expected one of {list(ELEVATION_TINTS)}")
    safe_prefix = _sanitize_prefix(prefix)
    ladder = ELEVATION_TINTS[tint]
    acc = PHOSPHOR_ACCENTS[accent]
    tokens = {
        "surface-0": ladder[0],
        "surface-1": ladder[1],
        "surface-2": ladder[2],
        "surface-3": ladder[3],
        "surface-4": ladder[4],
        "border-subtle": ladder[3],
        "border-strong": "#3B3B3B" if tint == "neutral" else "#334155",
        "fg-primary": "#E5E7EB" if soft_text else "#FFFFFF",
        "fg-secondary": "#A1A1AA",
        "fg-muted": "#7A7A86",
        "accent": acc["accent"],
        "accent-soft": acc["accent-soft"],
        "accent-fg": acc["accent-fg"],
    }
    lines = [":root {"]
    for key, val in tokens.items():
        lines.append(f"  --{safe_prefix}-{key}: {val};")
    lines.append("  color-scheme: dark;")
    lines.append("}")
    return {
        "accent": accent,
        "accent_name_zh": acc["name_zh"],
        "tint": tint,
        "soft_text": bool(soft_text),
        "elevation_ladder": ladder,
        "tokens": tokens,
        "contrast": {
            "primary_on_black": contrast_ratio(tokens["fg-primary"], "#000000"),
            "accent_on_black": contrast_ratio(tokens["accent"], "#000000"),
            "accent_fg_on_accent": contrast_ratio(tokens["accent-fg"], tokens["accent"]),
        },
        "css": "\n".join(lines),
    }


def estimate_oled_power(
    accent: str = "emerald",
    tint: str = "neutral",
    canvas_share: float = 0.55,
) -> dict[str, Any]:
    if not (0.2 <= canvas_share <= 0.85):
        raise ValueError("canvas_share must be between 0.2 and 0.85")
    theme = generate_oled_theme(accent=accent, tint=tint)
    tokens = theme["tokens"]
    remainder = 1.0 - canvas_share
    scale = remainder / (1.0 - DEFAULT_WEIGHTS["canvas"])
    weights = {
        "canvas": canvas_share,
        "surface": DEFAULT_WEIGHTS["surface"] * scale,
        "panel": DEFAULT_WEIGHTS["panel"] * scale,
        "border": DEFAULT_WEIGHTS["border"] * scale,
        "text": DEFAULT_WEIGHTS["text"] * scale,
    }
    color_map = {
        "canvas": tokens["surface-0"],
        "surface": tokens["surface-1"],
        "panel": tokens["surface-2"],
        "border": tokens["border-strong"],
        "text": tokens["fg-primary"],
    }
    weighted_lum = 0.0
    pure_black_ratio = 0.0
    near_black_ratio = 0.0
    breakdown: list[dict[str, Any]] = []
    for role, w in weights.items():
        hx = color_map[role]
        lum = relative_luminance(hx)
        weighted_lum += w * lum
        if hx.upper() == "#000000":
            pure_black_ratio += w
        if lum <= 0.02:
            near_black_ratio += w
        breakdown.append({
            "role": role,
            "hex": hx,
            "area_weight": round(w, 4),
            "luminance": round(lum, 5),
        })
    # Baseline OLED panel idle driver overhead (~15%) + linear emissive term (~85%)
    oled_power_index = 0.15 + 0.85 * weighted_lum
    light_power_index = 0.15 + 0.85 * LIGHT_REFERENCE_LUM
    savings_pct = round((1.0 - oled_power_index / light_power_index) * 100.0, 1)
    return {
        "accent": accent,
        "tint": tint,
        "pure_black_ratio_pct": round(pure_black_ratio * 100.0, 1),
        "near_black_ratio_pct": round(near_black_ratio * 100.0, 1),
        "weighted_luminance": round(weighted_lum, 5),
        "estimated_power_savings_pct": max(0.0, min(95.0, savings_pct)),
        "breakdown": breakdown,
    }


def list_phosphor_variants(tint: str = "neutral") -> dict[str, Any]:
    if tint not in ELEVATION_TINTS:
        raise ValueError(f"Unknown tint {tint!r}; expected one of {list(ELEVATION_TINTS)}")
    elevated = ELEVATION_TINTS[tint][2]
    variants: list[dict[str, Any]] = []
    for key, spec in PHOSPHOR_ACCENTS.items():
        c_black = contrast_ratio(spec["accent"], "#000000")
        c_elev = contrast_ratio(spec["accent"], elevated)
        c_btn = contrast_ratio(spec["accent-fg"], spec["accent"])
        variants.append({
            "key": key,
            "name_zh": spec["name_zh"],
            "accent": spec["accent"],
            "accent_soft": spec["accent-soft"],
            "accent_fg": spec["accent-fg"],
            "contrast_on_black": c_black,
            "contrast_on_elevated": c_elev,
            "contrast_button_fg": c_btn,
            "passes_aa_all": min(c_black, c_elev, c_btn) >= 4.5,
        })
    return {"tint": tint, "elevated_surface": elevated, "variants": variants}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "generate_oled_theme":
            result = generate_oled_theme(
                accent=str(args.get("accent", "emerald")),
                tint=str(args.get("tint", "neutral")),
                soft_text=bool(args.get("soft_text", True)),
                prefix=str(args.get("prefix", "oled")),
            )
            return {"ok": True, "result": result}
        if tool_name == "estimate_oled_power":
            result = estimate_oled_power(
                accent=str(args.get("accent", "emerald")),
                tint=str(args.get("tint", "neutral")),
                canvas_share=float(args.get("canvas_share", 0.55)),
            )
            return {"ok": True, "result": result}
        if tool_name == "list_phosphor_variants":
            result = list_phosphor_variants(tint=str(args.get("tint", "neutral")))
            return {"ok": True, "result": result}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Midnight OLED Theme MCP CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)
    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    resp = handle_tool(parsed.tool, args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
