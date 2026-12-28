"""Pure-Python deterministic hash-seeded pixel avatar and geometric SVG identicon lab."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-pixel-svg-avatar"

PALETTES: dict[str, dict[str, Any]] = {
    "auto": {"bg": "#f4f6f8", "colors": ["#2563eb", "#0d9488", "#d97706", "#dc2626", "#7c3aed", "#059669"]},
    "retro": {"bg": "#1e1b18", "colors": ["#f97316", "#facc15", "#4ade80", "#38bdf8", "#fb7185"]},
    "cyber": {"bg": "#0f172a", "colors": ["#22d3ee", "#a78bfa", "#f472b6", "#34d399", "#facc15"]},
    "pastel": {"bg": "#fffdf7", "colors": ["#64748b", "#3b82f6", "#ec4899", "#10b981", "#f59e0b"]},
    "mono": {"bg": "#f8fafc", "colors": ["#0f172a", "#334155", "#475569"]},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_pixel_avatar",
        "description": "Generate a deterministic SHA-256 seeded 8x8, 12x12, or 16x16 symmetric pixel avatar as SVG and ASCII.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seed": {"type": "string", "description": "Seed identifier string (e.g. username)."},
                "grid_size": {"type": "integer", "enum": [8, 12, 16], "description": "Pixel grid dimension (default 8)."},
                "pixel_size": {"type": "integer", "description": "Width/height of one pixel cell in px (default 20)."},
                "palette": {"type": "string", "enum": list(PALETTES.keys()), "description": "Color palette preset."},
                "symmetry": {"type": "string", "enum": ["vertical", "quad"], "description": "Mirroring mode (default vertical)."},
                "rounded": {"type": "boolean", "description": "Slightly round pixel corners (default false)."},
            },
            "required": ["seed"],
        },
    },
    {
        "name": "generate_geometric_identicon",
        "description": "Generate a deterministic geometric SVG identicon (rings, diamonds, radial shards).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seed": {"type": "string", "description": "Seed identifier string."},
                "size": {"type": "integer", "description": "SVG viewport size in px (default 160)."},
                "palette": {"type": "string", "enum": list(PALETTES.keys()), "description": "Palette preset (default cyber)."},
                "rings": {"type": "integer", "description": "Number of radial symmetry layers (2..4, default 3)."},
            },
            "required": ["seed"],
        },
    },
    {
        "name": "audit_avatar_palette",
        "description": "Compute WCAG relative luminance contrast ratios for foreground/background hex color pairs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "background": {"type": "string", "description": "Background hex color (e.g. #0f172a)."},
                "foregrounds": {"type": "array", "items": {"type": "string"}, "description": "List of foreground hex colors."},
            },
            "required": ["background", "foregrounds"],
        },
    },
    {
        "name": "export_avatar_gallery",
        "description": "Render multiple seeded avatars into a standalone zero-CDN HTML gallery page.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seeds": {"type": "array", "items": {"type": "string"}, "description": "Seed strings to render."},
                "style": {"type": "string", "enum": ["pixel", "geometric"], "description": "Avatar style (default pixel)."},
                "grid_size": {"type": "integer", "enum": [8, 12, 16], "description": "Grid size for pixel avatars."},
                "palette": {"type": "string", "enum": list(PALETTES.keys()), "description": "Palette preset."},
                "title": {"type": "string", "description": "Gallery HTML title."},
            },
            "required": ["seeds"],
        },
    },
]


def _digest_bytes(seed: str, salt: str = "") -> bytes:
    return hashlib.sha256(f"{seed}|{salt}".encode("utf-8")).digest() + hashlib.sha256(
        f"{salt}|{seed}|v2".encode("utf-8")
    ).digest()


def _parse_hex(color: str) -> tuple[int, int, int]:
    cleaned = color.strip().lstrip("#")
    if len(cleaned) == 3:
        cleaned = "".join(ch * 2 for ch in cleaned)
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", cleaned):
        raise ValueError(f"Invalid hex color: {color!r}")
    return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    def chan(v: int) -> float:
        s = v / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * chan(r) + 0.7152 * chan(g) + 0.0722 * chan(b)


def _contrast_ratio(hex_a: str, hex_b: str) -> float:
    la = _relative_luminance(_parse_hex(hex_a))
    lb = _relative_luminance(_parse_hex(hex_b))
    lighter, darker = max(la, lb), min(la, lb)
    return round((lighter + 0.05) / (darker + 0.05), 2)


def audit_avatar_palette(background: str, foregrounds: list[str]) -> dict[str, Any]:
    """Audit foreground colors against a background hex color using WCAG contrast ratios."""
    _parse_hex(background)
    if not foregrounds:
        raise ValueError("foregrounds list cannot be empty.")
    results: list[dict[str, Any]] = []
    for fg in foregrounds:
        ratio = _contrast_ratio(background, fg)
        results.append(
            {
                "foreground": fg,
                "contrast_ratio": ratio,
                "passes_ui_3_0": ratio >= 3.0,
                "passes_aa_4_5": ratio >= 4.5,
                "passes_aaa_7_0": ratio >= 7.0,
            }
        )
    return {
        "background": background,
        "count": len(results),
        "all_ui_accessible": all(r["passes_ui_3_0"] for r in results),
        "results": results,
    }


def _select_colors(seed: str, palette_name: str, data: bytes) -> tuple[str, str, str]:
    pal_key = palette_name.strip().lower()
    if pal_key not in PALETTES:
        raise ValueError(f"Unsupported palette {palette_name!r}. Choose from {sorted(PALETTES)}.")
    pal = PALETTES[pal_key]
    bg = pal["bg"]
    colors = pal["colors"]
    primary = colors[data[0] % len(colors)]
    accent = colors[(data[1] + 1) % len(colors)]
    if accent == primary and len(colors) > 1:
        accent = colors[(data[0] + 1) % len(colors)]
    return bg, primary, accent


def generate_pixel_avatar(
    seed: str,
    grid_size: int = 8,
    pixel_size: int = 20,
    palette: str = "auto",
    symmetry: str = "vertical",
    rounded: bool = False,
) -> dict[str, Any]:
    """Generate a deterministic symmetric pixel avatar as standalone SVG and ASCII art."""
    if not seed.strip():
        raise ValueError("seed cannot be empty.")
    if grid_size not in (8, 12, 16):
        raise ValueError("grid_size must be 8, 12, or 16.")
    if pixel_size < 4 or pixel_size > 64:
        raise ValueError("pixel_size must be between 4 and 64.")
    sym = symmetry.strip().lower()
    if sym not in ("vertical", "quad"):
        raise ValueError("symmetry must be 'vertical' or 'quad'.")

    data = _digest_bytes(seed, salt=f"pixel|{grid_size}|{sym}|{palette}")
    bg, primary, accent = _select_colors(seed, palette, data)
    half_w = grid_size // 2
    half_h = (grid_size // 2) if sym == "quad" else grid_size
    matrix = [[0 for _ in range(grid_size)] for _ in range(grid_size)]
    bit_idx = 16
    filled = 0
    for r in range(half_h):
        for c in range(half_w):
            byte_val = data[(bit_idx // 4) % len(data)]
            nibble = (byte_val >> ((bit_idx % 4) * 2)) & 0b11
            bit_idx += 1
            if nibble in (0, 1):
                color_idx = 0
            elif nibble == 2:
                color_idx = 1
            else:
                color_idx = 2
            matrix[r][c] = color_idx
            matrix[r][grid_size - 1 - c] = color_idx
            if sym == "quad":
                matrix[grid_size - 1 - r][c] = color_idx
                matrix[grid_size - 1 - r][grid_size - 1 - c] = color_idx

    # Ensure avatar is never empty.
    filled = sum(1 for row in matrix for cell in row if cell > 0)
    if filled < grid_size:
        mid = grid_size // 2
        matrix[mid - 1][mid - 1] = 1
        matrix[mid - 1][mid] = 1
        matrix[mid][mid - 1] = 2
        matrix[mid][mid] = 2
        filled = sum(1 for row in matrix for cell in row if cell > 0)

    dim = grid_size * pixel_size
    rad = round(pixel_size * 0.2, 1) if rounded else 0
    rx_attr = f' rx="{rad}" ry="{rad}"' if rounded else ""
    rects = [f'<rect width="{dim}" height="{dim}" fill="{bg}"/>']
    ascii_rows: list[str] = []
    glyphs = {0: ".", 1: "#", 2: "+"}
    for r in range(grid_size):
        row_chars: list[str] = []
        for c in range(grid_size):
            val = matrix[r][c]
            row_chars.append(glyphs[val])
            if val > 0:
                fill = primary if val == 1 else accent
                x = c * pixel_size
                y = r * pixel_size
                rects.append(f'<rect x="{x}" y="{y}" width="{pixel_size}" height="{pixel_size}" fill="{fill}"{rx_attr}/>')
        ascii_rows.append("".join(row_chars))

    label = html.escape(f"Pixel avatar for {seed}", quote=True)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{dim}" height="{dim}" '
        f'viewBox="0 0 {dim} {dim}" role="img" aria-label="{label}">'
        + "".join(rects)
        + "</svg>"
    )
    return {
        "seed": seed,
        "hash_hex": hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16],
        "style": "pixel",
        "grid_size": grid_size,
        "symmetry": sym,
        "palette": palette,
        "background": bg,
        "primary_color": primary,
        "accent_color": accent,
        "contrast_primary": _contrast_ratio(bg, primary),
        "filled_pixels": filled,
        "ascii_preview": "\n".join(ascii_rows),
        "svg": svg,
    }


def generate_geometric_identicon(
    seed: str,
    size: int = 160,
    palette: str = "cyber",
    rings: int = 3,
) -> dict[str, Any]:
    """Generate a crisp deterministic radial geometric identicon SVG."""
    if not seed.strip():
        raise ValueError("seed cannot be empty.")
    if size < 48 or size > 512:
        raise ValueError("size must be between 48 and 512.")
    if rings < 2 or rings > 4:
        raise ValueError("rings must be between 2 and 4.")
    data = _digest_bytes(seed, salt=f"geo|{rings}|{palette}")
    bg, primary, accent = _select_colors(seed, palette, data)
    cx = cy = size / 2.0
    elements = [f'<rect width="{size}" height="{size}" fill="{bg}"/>']
    sides = 4 + (data[2] % 5)  # 4..8-fold radial symmetry
    for layer in range(rings):
        radius_outer = size * (0.44 - layer * 0.11)
        radius_inner = max(size * 0.06, radius_outer * (0.48 + (data[4 + layer] % 30) / 100.0))
        angle_offset = ((data[8 + layer] % 360) * math.pi) / 180.0
        pts: list[str] = []
        steps = sides * 2
        for i in range(steps):
            r = radius_outer if i % 2 == 0 else radius_inner
            theta = angle_offset + (2.0 * math.pi * i) / steps
            px = round(cx + r * math.cos(theta), 2)
            py = round(cy + r * math.sin(theta), 2)
            pts.append(f"{px},{py}")
        fill = primary if layer % 2 == 0 else accent
        opacity = round(0.88 - layer * 0.15, 2)
        elements.append(f'<polygon points="{" ".join(pts)}" fill="{fill}" fill-opacity="{opacity}"/>')
    elements.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{size * 0.08:.2f}" fill="{bg}"/>')
    label = html.escape(f"Geometric identicon for {seed}", quote=True)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 {size} {size}" role="img" aria-label="{label}">'
        + "".join(elements)
        + "</svg>"
    )
    return {
        "seed": seed,
        "hash_hex": hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16],
        "style": "geometric",
        "size": size,
        "symmetry_sides": sides,
        "rings": rings,
        "palette": palette,
        "background": bg,
        "primary_color": primary,
        "accent_color": accent,
        "svg": svg,
    }


def export_avatar_gallery(
    seeds: list[str],
    style: str = "pixel",
    grid_size: int = 8,
    palette: str = "cyber",
    title: str = "Avatar Gallery",
) -> dict[str, Any]:
    """Export a list of seeds into a standalone zero-CDN HTML avatar gallery."""
    if not seeds:
        raise ValueError("seeds list cannot be empty.")
    style_key = style.strip().lower()
    cards: list[str] = []
    for seed in seeds:
        if style_key == "pixel":
            item = generate_pixel_avatar(seed=seed, grid_size=grid_size, pixel_size=14, palette=palette)
        elif style_key == "geometric":
            item = generate_geometric_identicon(seed=seed, size=112, palette=palette)
        else:
            raise ValueError(f"Unsupported style {style!r}. Use 'pixel' or 'geometric'.")
        cards.append(
            f"<figure class='card'>{item['svg']}<figcaption>{html.escape(seed)}</figcaption></figure>"
        )
    esc_title = html.escape(title, quote=True)
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{esc_title}</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 24px; background: #f8fafc; color: #0f172a; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 16px; }}
  .card {{ margin: 0; padding: 12px; background: #fff; border: 1px solid #cbd5e1; border-radius: 10px; text-align: center; }}
  figcaption {{ margin-top: 8px; font-size: 13px; color: #334155; word-break: break-word; }}
</style>
</head>
<body>
<h1>{esc_title}</h1>
<div class="grid">{''.join(cards)}</div>
</body>
</html>"""
    return {"title": title, "style": style_key, "count": len(cards), "zero_cdn": True, "html": doc}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding avatar lab function."""
    args = arguments or {}
    if name == "generate_pixel_avatar":
        return generate_pixel_avatar(
            seed=str(args["seed"]),
            grid_size=int(args.get("grid_size", 8)),
            pixel_size=int(args.get("pixel_size", 20)),
            palette=str(args.get("palette", "auto")),
            symmetry=str(args.get("symmetry", "vertical")),
            rounded=bool(args.get("rounded", False)),
        )
    if name == "generate_geometric_identicon":
        return generate_geometric_identicon(
            seed=str(args["seed"]),
            size=int(args.get("size", 160)),
            palette=str(args.get("palette", "cyber")),
            rings=int(args.get("rings", 3)),
        )
    if name == "audit_avatar_palette":
        return audit_avatar_palette(
            background=str(args["background"]),
            foregrounds=list(args["foregrounds"]),
        )
    if name == "export_avatar_gallery":
        return export_avatar_gallery(
            seeds=list(args["seeds"]),
            style=str(args.get("style", "pixel")),
            grid_size=int(args.get("grid_size", 8)),
            palette=str(args.get("palette", "cyber")),
            title=str(args.get("title", "Avatar Gallery")),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic Identicon & Pixel Avatar Lab CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    result = handle_tool_call(ns.tool, json.loads(ns.args))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
