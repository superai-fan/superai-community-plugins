"""Brand Skin Builder — compile 1-3 seed colors into light/dark UI skins."""

from __future__ import annotations

import argparse
import colorsys
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-brand-skin-builder"

HEX_RE = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")

SCALE_TARGETS: tuple[tuple[str, float], ...] = (
    ("50", 0.96),
    ("100", 0.91),
    ("200", 0.83),
    ("300", 0.72),
    ("400", 0.60),
    ("500", 0.50),
    ("600", 0.41),
    ("700", 0.33),
    ("800", 0.25),
    ("900", 0.18),
    ("950", 0.11),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compile_brand_skin",
        "description": "Derive light and dark semantic UI palettes, contrast metrics, and CSS custom properties from 1-3 seed hex colors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seeds": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 3},
                "brand_name": {"type": "string", "default": "Brand"},
                "prefix": {"type": "string", "default": "brand"},
            },
            "required": ["seeds"],
        },
    },
    {
        "name": "export_tailwind_config",
        "description": "Export a Tailwind-compatible theme.extend.colors JSON configuration from 1-3 seed hex colors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seeds": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 3},
                "brand_key": {"type": "string", "default": "brand"},
            },
            "required": ["seeds"],
        },
    },
    {
        "name": "render_palette_svg",
        "description": "Render a self-contained SVG preview card displaying the compiled light and dark semantic swatches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seeds": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 3},
                "brand_name": {"type": "string", "default": "Brand"},
            },
            "required": ["seeds"],
        },
    },
]


def _normalize_hex(value: str) -> str:
    match = HEX_RE.match(value.strip())
    if not match:
        raise ValueError(f"Invalid hex color: {value!r}")
    raw = match.group(1).upper()
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    return f"#{raw}"


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    norm = _normalize_hex(value)
    return int(norm[1:3], 16), int(norm[3:5], 16), int(norm[5:7], 16)


def _rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{max(0, min(255, r)):02X}{max(0, min(255, g)):02X}{max(0, min(255, b)):02X}"


def _hex_to_hls(value: str) -> tuple[float, float, float]:
    r, g, b = _hex_to_rgb(value)
    return colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)


def _hls_to_hex(h: float, l_val: float, s: float) -> str:
    r, g, b = colorsys.hls_to_rgb(h % 1.0, max(0.0, min(1.0, l_val)), max(0.0, min(1.0, s)))
    return _rgb_to_hex(int(round(r * 255)), int(round(g * 255)), int(round(b * 255)))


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


def _best_fg(bg_hex: str) -> str:
    c_dark = contrast_ratio("#0F172A", bg_hex)
    c_light = contrast_ratio("#FFFFFF", bg_hex)
    return "#FFFFFF" if c_light >= c_dark else "#0F172A"


def _sanitize_key(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9-]", "", name.strip().lower()).strip("-")
    if not cleaned:
        raise ValueError("identifier must contain alphanumeric characters")
    return cleaned


def _expand_seeds(seeds: list[str]) -> tuple[str, str, str]:
    if not isinstance(seeds, list) or not (1 <= len(seeds) <= 3):
        raise ValueError("seeds must contain 1 to 3 hex colors")
    normed = [_normalize_hex(str(s)) for s in seeds]
    primary = normed[0]
    h, l_val, s = _hex_to_hls(primary)
    secondary = normed[1] if len(normed) >= 2 else _hls_to_hex(h + 0.083, max(0.32, min(0.58, l_val)), max(0.25, s * 0.75))
    accent = normed[2] if len(normed) == 3 else _hls_to_hex(h + 0.42, max(0.40, min(0.60, l_val)), max(0.45, s))
    return primary, secondary, accent


def _build_scale(seed_hex: str) -> dict[str, str]:
    h, _, s = _hex_to_hls(seed_hex)
    scale: dict[str, str] = {}
    for label, target_l in SCALE_TARGETS:
        sat_adj = s * (0.65 if target_l > 0.85 else 0.9 if target_l < 0.2 else 1.0)
        scale[label] = _hls_to_hex(h, target_l, sat_adj)
    return scale


def compile_brand_skin(
    seeds: list[str],
    brand_name: str = "Brand",
    prefix: str = "brand",
) -> dict[str, Any]:
    safe_prefix = _sanitize_key(prefix)
    primary, secondary, accent = _expand_seeds(seeds)
    hp, lp, sp = _hex_to_hls(primary)
    neutral_s = min(0.12, sp * 0.16)

    light_primary_hover = _hls_to_hex(hp, max(0.15, lp - 0.08), sp)
    dark_primary = _hls_to_hex(hp, max(0.58, min(0.72, lp + 0.16)), min(0.9, sp + 0.05))
    dark_primary_hover = _hls_to_hex(hp, min(0.82, max(0.66, lp + 0.24)), min(0.9, sp + 0.05))

    light = {
        "primary": primary,
        "primary-hover": light_primary_hover,
        "primary-fg": _best_fg(primary),
        "secondary": secondary,
        "accent": accent,
        "surface": _hls_to_hex(hp, 0.99, neutral_s),
        "surface-muted": _hls_to_hex(hp, 0.95, neutral_s),
        "border": _hls_to_hex(hp, 0.86, neutral_s),
        "text": _hls_to_hex(hp, 0.11, min(0.18, neutral_s * 1.4)),
        "text-muted": _hls_to_hex(hp, 0.36, min(0.14, neutral_s)),
        "success": "#15803D",
        "warn": "#B45309",
        "error": "#B91C1C",
        "info": "#1D4ED8",
    }
    dark = {
        "primary": dark_primary,
        "primary-hover": dark_primary_hover,
        "primary-fg": _best_fg(dark_primary),
        "secondary": _hls_to_hex(_hex_to_hls(secondary)[0], 0.65, min(0.75, _hex_to_hls(secondary)[2])),
        "accent": _hls_to_hex(_hex_to_hls(accent)[0], 0.66, min(0.85, _hex_to_hls(accent)[2])),
        "surface": _hls_to_hex(hp, 0.08, neutral_s),
        "surface-muted": _hls_to_hex(hp, 0.13, neutral_s),
        "border": _hls_to_hex(hp, 0.22, neutral_s),
        "text": _hls_to_hex(hp, 0.95, neutral_s * 0.5),
        "text-muted": _hls_to_hex(hp, 0.72, neutral_s * 0.8),
        "success": "#4ADE80",
        "warn": "#FBBF24",
        "error": "#F87171",
        "info": "#60A5FA",
    }

    lines = [":root {"]
    for k, v in light.items():
        lines.append(f"  --{safe_prefix}-{k}: {v};")
    lines.append("}")
    lines.append("")
    lines.append('[data-theme="dark"] {')
    for k, v in dark.items():
        lines.append(f"  --{safe_prefix}-{k}: {v};")
    lines.append("}")

    return {
        "brand_name": brand_name,
        "seeds_used": {"primary": primary, "secondary": secondary, "accent": accent},
        "palettes": {"light": light, "dark": dark},
        "contrast": {
            "light_text_on_surface": contrast_ratio(light["text"], light["surface"]),
            "light_primary_fg": contrast_ratio(light["primary-fg"], light["primary"]),
            "dark_text_on_surface": contrast_ratio(dark["text"], dark["surface"]),
            "dark_primary_fg": contrast_ratio(dark["primary-fg"], dark["primary"]),
        },
        "css": "\n".join(lines),
    }


def export_tailwind_config(seeds: list[str], brand_key: str = "brand") -> dict[str, Any]:
    key = _sanitize_key(brand_key)
    skin = compile_brand_skin(seeds=seeds, prefix=key)
    primary_scale = _build_scale(skin["seeds_used"]["primary"])
    config = {
        "theme": {
            "extend": {
                "colors": {
                    key: primary_scale,
                    f"{key}-secondary": skin["seeds_used"]["secondary"],
                    f"{key}-accent": skin["seeds_used"]["accent"],
                    "semantic": skin["palettes"]["light"],
                    "semantic-dark": skin["palettes"]["dark"],
                }
            }
        }
    }
    return {"brand_key": key, "tailwind_config": config}


def render_palette_svg(seeds: list[str], brand_name: str = "Brand") -> dict[str, Any]:
    skin = compile_brand_skin(seeds=seeds, brand_name=brand_name)
    safe_name = html.escape(brand_name.strip() or "Brand", quote=True)
    keys = ("primary", "secondary", "accent", "surface", "surface-muted", "border", "text", "success", "warn", "error")
    tile_w = 70
    gap = 8
    width = 40 + len(keys) * (tile_w + gap)
    height = 220
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<rect width="{width}" height="{height}" rx="12" fill="#F8FAFC"/>',
        f'<text x="20" y="28" font-family="sans-serif" font-size="16" font-weight="700" fill="#0F172A">{safe_name} Palette</text>',
    ]
    for row_idx, (mode, y_off) in enumerate((("light", 46), ("dark", 128))):
        palette = skin["palettes"][mode]
        label = "LIGHT" if row_idx == 0 else "DARK"
        parts.append(f'<text x="20" y="{y_off - 4}" font-family="sans-serif" font-size="10" font-weight="600" fill="#475569">{label}</text>')
        for idx, key in enumerate(keys):
            x = 20 + idx * (tile_w + gap)
            hx = html.escape(palette[key], quote=True)
            parts.append(f'<rect x="{x}" y="{y_off}" width="{tile_w}" height="44" rx="6" fill="{hx}" stroke="#CBD5E1" stroke-width="1"/>')
            parts.append(f'<text x="{x + 4}" y="{y_off + 58}" font-family="sans-serif" font-size="9" fill="#334155">{html.escape(key)}</text>')
            parts.append(f'<text x="{x + 4}" y="{y_off + 70}" font-family="monospace" font-size="9" fill="#64748B">{hx}</text>')
    parts.append("</svg>")
    svg = "\n".join(parts)
    return {"brand_name": brand_name, "svg": svg, "bytes": len(svg.encode("utf-8"))}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "compile_brand_skin":
            result = compile_brand_skin(
                seeds=args.get("seeds", []),
                brand_name=str(args.get("brand_name", "Brand")),
                prefix=str(args.get("prefix", "brand")),
            )
            return {"ok": True, "result": result}
        if tool_name == "export_tailwind_config":
            result = export_tailwind_config(
                seeds=args.get("seeds", []),
                brand_key=str(args.get("brand_key", "brand")),
            )
            return {"ok": True, "result": result}
        if tool_name == "render_palette_svg":
            result = render_palette_svg(
                seeds=args.get("seeds", []),
                brand_name=str(args.get("brand_name", "Brand")),
            )
            return {"ok": True, "result": result}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Brand Skin Builder MCP CLI")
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
