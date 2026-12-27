"""Pure-stdlib accessible dual-layer :focus-visible ring token generator & contrast auditor."""

from __future__ import annotations

import argparse
import colorsys
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-focus-ring"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_focus_ring_css",
        "description": "Generate dual-layer outline + halo :focus-visible CSS verified >= 3:1 on light and dark surfaces.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "brand_hex": {"type": "string", "default": "#2563eb"},
                "light_bg": {"type": "string", "default": "#ffffff"},
                "dark_bg": {"type": "string", "default": "#0f172a"},
                "width_px": {"type": "number", "default": 2.0},
                "offset_px": {"type": "number", "default": 2.0},
                "halo_px": {"type": "number", "default": 4.0},
                "selector": {"type": "string", "default": ":focus-visible"},
            },
        },
    },
    {
        "name": "audit_focus_contrast",
        "description": "Audit focus-ring outer/inner colors against light and dark surfaces for WCAG 3:1 non-text contrast.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ring_hex": {"type": "string"},
                "halo_hex": {"type": "string", "default": "#ffffff"},
                "light_bg": {"type": "string", "default": "#ffffff"},
                "dark_bg": {"type": "string", "default": "#0f172a"},
                "min_ratio": {"type": "number", "default": 3.0},
            },
            "required": ["ring_hex"],
        },
    },
    {
        "name": "derive_focus_pair",
        "description": "Derive accessible light-mode and dark-mode focus-ring pairs from a base brand hex color.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "brand_hex": {"type": "string", "default": "#4f46e5"},
                "light_bg": {"type": "string", "default": "#ffffff"},
                "dark_bg": {"type": "string", "default": "#0f172a"},
                "min_ratio": {"type": "number", "default": 3.0},
            },
        },
    },
    {
        "name": "export_focus_tokens",
        "description": "Export CSS custom properties and JSON tokens for standard, inset, and error focus-ring variants.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "brand_hex": {"type": "string", "default": "#2563eb"},
                "error_hex": {"type": "string", "default": "#dc2626"},
                "light_bg": {"type": "string", "default": "#ffffff"},
                "dark_bg": {"type": "string", "default": "#0f172a"},
            },
        },
    },
]


def _validate_hex(color: str) -> str:
    if not isinstance(color, str):
        raise ValueError("Color must be a hex string.")
    cleaned = color.strip().lower()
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


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    out: list[float] = []
    for ch in rgb:
        s = ch / 255.0
        out.append(s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]


def _contrast_ratio(hex_a: str, hex_b: str) -> float:
    la = _relative_luminance(_hex_to_rgb(hex_a))
    lb = _relative_luminance(_hex_to_rgb(hex_b))
    hi, lo = max(la, lb), min(la, lb)
    return round((hi + 0.05) / (lo + 0.05), 2)


def _tune_for_surface(base_hex: str, surface_hex: str, min_ratio: float) -> str:
    norm = _validate_hex(base_hex)
    surf = _validate_hex(surface_hex)
    if _contrast_ratio(norm, surf) >= min_ratio:
        return norm
    r, g, b = (c / 255.0 for c in _hex_to_rgb(norm))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    surf_lum = _relative_luminance(_hex_to_rgb(surf))
    step = -0.025 if surf_lum >= 0.5 else 0.025
    cur_l = l
    for _ in range(45):
        cur_l = max(0.02, min(0.98, cur_l + step))
        nr, ng, nb = colorsys.hls_to_rgb(h, cur_l, min(1.0, max(0.18, s)))
        cand = _rgb_to_hex((int(round(nr * 255)), int(round(ng * 255)), int(round(nb * 255))))
        if _contrast_ratio(cand, surf) >= min_ratio:
            return cand
    return "#000000" if surf_lum >= 0.5 else "#ffffff"


def _hex_to_rgba(color: str, alpha: float) -> str:
    r, g, b = _hex_to_rgb(color)
    return f"rgba({r}, {g}, {b}, {round(max(0.0, min(1.0, alpha)), 2)})"


def audit_focus_contrast(
    ring_hex: str,
    halo_hex: str = "#ffffff",
    light_bg: str = "#ffffff",
    dark_bg: str = "#0f172a",
    min_ratio: float = 3.0,
) -> dict[str, Any]:
    """Check focus-ring outer/inner colors against light and dark surfaces."""
    if min_ratio < 1.0 or min_ratio > 21.0:
        raise ValueError("min_ratio must be between 1.0 and 21.0.")
    ring = _validate_hex(ring_hex)
    halo = _validate_hex(halo_hex)
    light = _validate_hex(light_bg)
    dark = _validate_hex(dark_bg)

    ring_vs_light = _contrast_ratio(ring, light)
    ring_vs_dark = _contrast_ratio(ring, dark)
    ring_vs_halo = _contrast_ratio(ring, halo)

    issues: list[str] = []
    if ring_vs_light < min_ratio:
        issues.append(f"ring {ring} vs light {light} is {ring_vs_light}:1 (< {min_ratio}:1)")
    if ring_vs_dark < min_ratio:
        issues.append(f"ring {ring} vs dark {dark} is {ring_vs_dark}:1 (< {min_ratio}:1)")
    if ring_vs_halo < min_ratio:
        issues.append(f"ring {ring} vs halo {halo} is {ring_vs_halo}:1 (< {min_ratio}:1)")

    return {
        "ring_hex": ring,
        "halo_hex": halo,
        "ratios": {
            "vs_light_bg": ring_vs_light,
            "vs_dark_bg": ring_vs_dark,
            "vs_halo": ring_vs_halo,
        },
        "passes_light": ring_vs_light >= min_ratio,
        "passes_dark": ring_vs_dark >= min_ratio,
        "passes_halo": ring_vs_halo >= min_ratio,
        "passed_all": len(issues) == 0,
        "issues": issues,
    }


def derive_focus_pair(
    brand_hex: str = "#4f46e5",
    light_bg: str = "#ffffff",
    dark_bg: str = "#0f172a",
    min_ratio: float = 3.0,
) -> dict[str, Any]:
    """Derive accessible light-mode and dark-mode focus-ring pairs from a brand hex."""
    if min_ratio < 1.0 or min_ratio > 21.0:
        raise ValueError("min_ratio must be between 1.0 and 21.0.")
    brand = _validate_hex(brand_hex)
    light = _validate_hex(light_bg)
    dark = _validate_hex(dark_bg)

    light_ring = _tune_for_surface(brand, light, min_ratio)
    dark_ring = _tune_for_surface(brand, dark, min_ratio)
    return {
        "brand_hex": brand,
        "min_ratio": min_ratio,
        "light": {
            "ring": light_ring,
            "inner_gap": light,
            "halo": _hex_to_rgba(light_ring, 0.28),
            "contrast_vs_bg": _contrast_ratio(light_ring, light),
            "contrast_vs_gap": _contrast_ratio(light_ring, light),
        },
        "dark": {
            "ring": dark_ring,
            "inner_gap": dark,
            "halo": _hex_to_rgba(dark_ring, 0.36),
            "contrast_vs_bg": _contrast_ratio(dark_ring, dark),
            "contrast_vs_gap": _contrast_ratio(dark_ring, dark),
        },
    }


def generate_focus_ring_css(
    brand_hex: str = "#2563eb",
    light_bg: str = "#ffffff",
    dark_bg: str = "#0f172a",
    width_px: float = 2.0,
    offset_px: float = 2.0,
    halo_px: float = 4.0,
    selector: str = ":focus-visible",
) -> dict[str, Any]:
    """Emit dual-layer outline + halo :focus-visible CSS with light, dark, and forced-colors rules."""
    if width_px < 1.0 or width_px > 8.0:
        raise ValueError("width_px must be between 1.0 and 8.0.")
    if offset_px < 0.0 or offset_px > 12.0:
        raise ValueError("offset_px must be between 0.0 and 12.0.")
    if halo_px < 0.0 or halo_px > 16.0:
        raise ValueError("halo_px must be between 0.0 and 16.0.")
    safe_sel = selector.strip() or ":focus-visible"
    if "{" in safe_sel or "}" in safe_sel:
        raise ValueError("selector must not contain braces.")

    pair = derive_focus_pair(brand_hex=brand_hex, light_bg=light_bg, dark_bg=dark_bg, min_ratio=3.0)
    css = (
        ":root {\n"
        f"  --focus-ring-color: {pair['light']['ring']};\n"
        f"  --focus-ring-gap: {pair['light']['inner_gap']};\n"
        f"  --focus-ring-halo: {pair['light']['halo']};\n"
        f"  --focus-ring-width: {width_px:g}px;\n"
        f"  --focus-ring-offset: {offset_px:g}px;\n"
        f"  --focus-ring-halo-width: {halo_px:g}px;\n"
        "}\n\n"
        "[data-theme=\"dark\"], .dark {\n"
        f"  --focus-ring-color: {pair['dark']['ring']};\n"
        f"  --focus-ring-gap: {pair['dark']['inner_gap']};\n"
        f"  --focus-ring-halo: {pair['dark']['halo']};\n"
        "}\n\n"
        f"{safe_sel} {{\n"
        "  outline: var(--focus-ring-width) solid var(--focus-ring-color);\n"
        "  outline-offset: var(--focus-ring-offset);\n"
        "  box-shadow: 0 0 0 var(--focus-ring-offset) var(--focus-ring-gap),\n"
        "              0 0 0 calc(var(--focus-ring-offset) + var(--focus-ring-halo-width)) var(--focus-ring-halo);\n"
        "}\n\n"
        "@media (forced-colors: active) {\n"
        f"  {safe_sel} {{\n"
        f"    outline: {max(2.0, width_px):g}px solid Highlight;\n"
        f"    outline-offset: {offset_px:g}px;\n"
        "    box-shadow: none;\n"
        "  }\n"
        "}"
    )
    return {
        "plugin_id": PLUGIN_ID,
        "pair": pair,
        "css": css,
    }


def export_focus_tokens(
    brand_hex: str = "#2563eb",
    error_hex: str = "#dc2626",
    light_bg: str = "#ffffff",
    dark_bg: str = "#0f172a",
) -> dict[str, Any]:
    """Export JSON design tokens and CSS variables for standard, inset, and error focus variants."""
    primary = derive_focus_pair(brand_hex=brand_hex, light_bg=light_bg, dark_bg=dark_bg, min_ratio=3.0)
    danger = derive_focus_pair(brand_hex=error_hex, light_bg=light_bg, dark_bg=dark_bg, min_ratio=3.0)
    tokens = {
        "focus": {
            "primary": {
                "light": {"$value": primary["light"]["ring"], "$type": "color"},
                "dark": {"$value": primary["dark"]["ring"], "$type": "color"},
            },
            "error": {
                "light": {"$value": danger["light"]["ring"], "$type": "color"},
                "dark": {"$value": danger["dark"]["ring"], "$type": "color"},
            },
            "width": {
                "sm": {"$value": "2px", "$type": "dimension"},
                "md": {"$value": "2.5px", "$type": "dimension"},
                "lg": {"$value": "3px", "$type": "dimension"},
            },
            "offset": {
                "default": {"$value": "2px", "$type": "dimension"},
                "inset": {"$value": "-2px", "$type": "dimension"},
            },
        }
    }
    css_vars = (
        ":root {\n"
        f"  --focus-primary: {primary['light']['ring']};\n"
        f"  --focus-error: {danger['light']['ring']};\n"
        "  --focus-width-sm: 2px;\n"
        "  --focus-width-md: 2.5px;\n"
        "  --focus-width-lg: 3px;\n"
        "  --focus-offset-default: 2px;\n"
        "  --focus-offset-inset: -2px;\n"
        "}\n"
        "[data-theme=\"dark\"], .dark {\n"
        f"  --focus-primary: {primary['dark']['ring']};\n"
        f"  --focus-error: {danger['dark']['ring']};\n"
        "}"
    )
    return {
        "tokens": tokens,
        "css_vars": css_vars,
        "primary_contrast": {
            "light": primary["light"]["contrast_vs_bg"],
            "dark": primary["dark"]["contrast_vs_bg"],
        },
        "error_contrast": {
            "light": danger["light"]["contrast_vs_bg"],
            "dark": danger["dark"]["contrast_vs_bg"],
        },
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for css-focus-ring."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "generate_focus_ring_css":
        return generate_focus_ring_css(
            brand_hex=args.get("brand_hex", "#2563eb"),
            light_bg=args.get("light_bg", "#ffffff"),
            dark_bg=args.get("dark_bg", "#0f172a"),
            width_px=float(args.get("width_px", 2.0)),
            offset_px=float(args.get("offset_px", 2.0)),
            halo_px=float(args.get("halo_px", 4.0)),
            selector=args.get("selector", ":focus-visible"),
        )
    if name == "audit_focus_contrast":
        return audit_focus_contrast(
            ring_hex=args["ring_hex"],
            halo_hex=args.get("halo_hex", "#ffffff"),
            light_bg=args.get("light_bg", "#ffffff"),
            dark_bg=args.get("dark_bg", "#0f172a"),
            min_ratio=float(args.get("min_ratio", 3.0)),
        )
    if name == "derive_focus_pair":
        return derive_focus_pair(
            brand_hex=args.get("brand_hex", "#4f46e5"),
            light_bg=args.get("light_bg", "#ffffff"),
            dark_bg=args.get("dark_bg", "#0f172a"),
            min_ratio=float(args.get("min_ratio", 3.0)),
        )
    if name == "export_focus_tokens":
        return export_focus_tokens(
            brand_hex=args.get("brand_hex", "#2563eb"),
            error_hex=args.get("error_hex", "#dc2626"),
            light_bg=args.get("light_bg", "#ffffff"),
            dark_bg=args.get("dark_bg", "#0f172a"),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Accessible focus-visible ring token forge CLI")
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
