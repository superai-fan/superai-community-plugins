"""Pure-stdlib zero-JS animated SVG skeleton loader forge with reduced-motion support."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-skeleton-svg-gen"

_THEMES: dict[str, tuple[str, str, str]] = {
    "light": ("#e2e8f0", "#f8fafc", "#ffffff"),
    "dark": ("#334155", "#475569", "#0f172a"),
}

_PRESETS = ("card", "table", "feed", "profile", "article")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_skeleton_svg",
        "description": "Generate a zero-JS animated SVG shimmer skeleton loader for a UI layout preset.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": list(_PRESETS), "default": "card"},
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
                "width": {"type": "integer", "minimum": 120, "default": 400},
                "height": {"type": "integer", "minimum": 60, "default": 260},
                "rows": {"type": "integer", "minimum": 1, "maximum": 12, "default": 4},
                "cols": {"type": "integer", "minimum": 1, "maximum": 8, "default": 4},
                "duration_sec": {"type": "number", "minimum": 0.5, "default": 1.5},
                "label": {"type": "string", "default": "Loading content..."},
            },
        },
    },
    {
        "name": "generate_skeleton_css",
        "description": "Emit copy-ready CSS shimmer keyframes honoring prefers-reduced-motion.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
                "prefix": {"type": "string", "default": "skel"},
                "duration_sec": {"type": "number", "default": 1.5},
                "radius_px": {"type": "integer", "default": 6},
            },
        },
    },
    {
        "name": "compose_custom_skeleton",
        "description": "Build a custom SVG skeleton loader from explicit rect, circle, and line_stack primitives.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {"type": "integer", "minimum": 40},
                "height": {"type": "integer", "minimum": 40},
                "blocks": {"type": "array", "items": {"type": "object"}},
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
                "duration_sec": {"type": "number", "default": 1.5},
                "label": {"type": "string", "default": "Loading..."},
            },
            "required": ["width", "height", "blocks"],
        },
    },
    {
        "name": "render_skeleton_preview_html",
        "description": "Render a zero-CDN standalone HTML5 gallery previewing skeleton presets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "presets": {"type": "array", "items": {"type": "string"}},
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
            },
        },
    },
]


def _wrap_svg(
    shapes: list[str],
    width: int,
    height: int,
    theme: str,
    duration_sec: float,
    label: str,
    grad_id: str,
) -> str:
    base, highlight, _ = _THEMES[theme]
    safe_label = html.escape(label)
    clip_id = f"{grad_id}-clip"
    return (
        f'<svg role="status" aria-label="{safe_label}" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" style="max-width:100%;height:auto;display:block">'
        f"<title>{safe_label}</title>"
        "<style>"
        f"@keyframes shimmer-{grad_id}{{0%{{transform:translateX(-100%)}}100%{{transform:translateX(100%)}}}}"
        f".shimmer-{grad_id}{{animation:shimmer-{grad_id} {duration_sec:.2f}s ease-in-out infinite}}"
        f"@media (prefers-reduced-motion:reduce){{.shimmer-{grad_id}{{animation:none}}}}"
        "</style>"
        f"<defs><clipPath id=\"{clip_id}\">{''.join(shapes)}</clipPath>"
        f'<linearGradient id="{grad_id}" x1="0%" y1="0%" x2="100%" y2="0%">'
        f'<stop offset="0%" stop-color="{base}"/>'
        f'<stop offset="50%" stop-color="{highlight}"/>'
        f'<stop offset="100%" stop-color="{base}"/>'
        "</linearGradient></defs>"
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="{base}" clip-path="url(#{clip_id})"/>'
        f'<rect class="shimmer-{grad_id}" x="0" y="0" width="{width}" height="{height}" '
        f'fill="url(#{grad_id})" clip-path="url(#{clip_id})"/>'
        "</svg>"
    )


def _preset_shapes(preset: str, width: int, height: int, rows: int, cols: int) -> list[str]:
    pad = 16
    inner_w = max(40, width - pad * 2)
    shapes: list[str] = []

    if preset == "card":
        media_h = max(60, int(height * 0.48))
        shapes.append(f'<rect x="{pad}" y="{pad}" width="{inner_w}" height="{media_h}" rx="8"/>')
        y = pad + media_h + 16
        shapes.append(f'<rect x="{pad}" y="{y}" width="{int(inner_w * 0.65)}" height="16" rx="4"/>')
        y += 26
        shapes.append(f'<rect x="{pad}" y="{y}" width="{inner_w}" height="12" rx="4"/>')
        y += 20
        shapes.append(f'<rect x="{pad}" y="{y}" width="{int(inner_w * 0.82)}" height="12" rx="4"/>')
        if y + 40 <= height:
            shapes.append(f'<rect x="{pad}" y="{y + 24}" width="96" height="28" rx="6"/>')
    elif preset == "table":
        col_gap = 12
        col_w = max(24, (inner_w - col_gap * (cols - 1)) // cols)
        y = pad
        for c in range(cols):
            shapes.append(f'<rect x="{pad + c * (col_w + col_gap)}" y="{y}" width="{col_w}" height="16" rx="4"/>')
        row_h = max(22, (height - pad * 2 - 28) // max(1, rows))
        for r in range(rows):
            ry = pad + 28 + r * row_h
            for c in range(cols):
                w = int(col_w * (0.9 if (r + c) % 2 == 0 else 0.7))
                shapes.append(f'<rect x="{pad + c * (col_w + col_gap)}" y="{ry}" width="{w}" height="12" rx="4"/>')
    elif preset == "feed":
        row_h = max(56, (height - pad * 2) // max(1, rows))
        for r in range(rows):
            ry = pad + r * row_h
            shapes.append(f'<circle cx="{pad + 18}" cy="{ry + 20}" r="18"/>')
            tx = pad + 48
            tw = max(40, inner_w - 48)
            shapes.append(f'<rect x="{tx}" y="{ry + 6}" width="{int(tw * 0.45)}" height="12" rx="4"/>')
            shapes.append(f'<rect x="{tx}" y="{ry + 26}" width="{tw}" height="10" rx="4"/>')
            shapes.append(f'<rect x="{tx}" y="{ry + 42}" width="{int(tw * 0.7)}" height="10" rx="4"/>')
    elif preset == "profile":
        cx = width // 2
        shapes.append(f'<circle cx="{cx}" cy="{pad + 42}" r="38"/>')
        shapes.append(f'<rect x="{cx - 75}" y="{pad + 94}" width="150" height="16" rx="4"/>')
        shapes.append(f'<rect x="{cx - 50}" y="{pad + 118}" width="100" height="12" rx="4"/>')
        for idx in range(3):
            bw = max(40, (inner_w - 24) // 3)
            shapes.append(f'<rect x="{pad + idx * (bw + 12)}" y="{pad + 150}" width="{bw}" height="44" rx="8"/>')
    elif preset == "article":
        shapes.append(f'<rect x="{pad}" y="{pad}" width="{int(inner_w * 0.78)}" height="22" rx="4"/>')
        shapes.append(f'<rect x="{pad}" y="{pad + 32}" width="{int(inner_w * 0.35)}" height="12" rx="4"/>')
        y = pad + 60
        for idx in range(rows + 2):
            if y + 14 > height:
                break
            frac = 0.62 if idx == rows + 1 else (0.94 if idx % 2 == 0 else 0.88)
            shapes.append(f'<rect x="{pad}" y="{y}" width="{int(inner_w * frac)}" height="11" rx="4"/>')
            y += 22
    else:
        raise ValueError(f"Unsupported preset: {preset}")
    return shapes


def generate_skeleton_svg(
    preset: str = "card",
    theme: str = "light",
    width: int = 400,
    height: int = 260,
    rows: int = 4,
    cols: int = 4,
    duration_sec: float = 1.5,
    label: str = "Loading content...",
) -> dict[str, Any]:
    """Generate a zero-JS animated SVG skeleton loader."""
    if preset not in _PRESETS:
        raise ValueError(f"Unsupported preset '{preset}'. Expected one of: {', '.join(_PRESETS)}")
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme '{theme}'")
    if width < 120 or height < 60:
        raise ValueError("width must be >= 120 and height must be >= 60")
    shapes = _preset_shapes(preset, width, height, rows, cols)
    svg = _wrap_svg(shapes, width, height, theme, float(duration_sec), label, grad_id=f"sk-{preset}-{theme}")
    return {
        "preset": preset,
        "theme": theme,
        "width": width,
        "height": height,
        "shape_count": len(shapes),
        "reduced_motion_safe": True,
        "svg": svg,
    }


def generate_skeleton_css(
    theme: str = "light",
    prefix: str = "skel",
    duration_sec: float = 1.5,
    radius_px: int = 6,
) -> dict[str, Any]:
    """Emit reusable CSS shimmer keyframes honoring prefers-reduced-motion."""
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme '{theme}'")
    base, highlight, _ = _THEMES[theme]
    safe_prefix = "".join(ch for ch in prefix if ch.isalnum() or ch in "-_").strip("-_") or "skel"
    css = "\n".join(
        [
            f"@keyframes {safe_prefix}-shimmer {{",
            "  0% { background-position: 200% 0; }",
            "  100% { background-position: -200% 0; }",
            "}",
            f".{safe_prefix} {{",
            f"  background: linear-gradient(90deg, {base} 25%, {highlight} 50%, {base} 75%);",
            "  background-size: 200% 100%;",
            f"  border-radius: {radius_px}px;",
            f"  animation: {safe_prefix}-shimmer {duration_sec:.2f}s ease-in-out infinite;",
            "}",
            f".{safe_prefix}-circle {{ border-radius: 9999px; }}",
            f".{safe_prefix}-line {{ height: 12px; width: 100%; margin-bottom: 8px; }}",
            "@media (prefers-reduced-motion: reduce) {",
            f"  .{safe_prefix} {{ animation: none; background: {base}; }}",
            "}",
        ]
    )
    return {
        "theme": theme,
        "prefix": safe_prefix,
        "base_color": base,
        "highlight_color": highlight,
        "reduced_motion_safe": True,
        "css": css,
    }


def compose_custom_skeleton(
    width: int,
    height: int,
    blocks: list[dict[str, Any]],
    theme: str = "light",
    duration_sec: float = 1.5,
    label: str = "Loading...",
) -> dict[str, Any]:
    """Compose a custom SVG skeleton loader from explicit block primitives."""
    if width < 40 or height < 40:
        raise ValueError("width and height must be >= 40")
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme '{theme}'")
    if not isinstance(blocks, list) or not blocks:
        raise ValueError("blocks must be a non-empty list")

    shapes: list[str] = []
    for idx, blk in enumerate(blocks):
        if not isinstance(blk, dict):
            raise ValueError(f"Block at index {idx} must be an object")
        btype = str(blk.get("type", "rect")).lower()
        if btype == "rect":
            x = int(blk.get("x", 0))
            y = int(blk.get("y", 0))
            w = int(blk.get("width", 100))
            h = int(blk.get("height", 16))
            rx = int(blk.get("rx", 4))
            shapes.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}"/>')
        elif btype == "circle":
            cx = int(blk.get("cx", 24))
            cy = int(blk.get("cy", 24))
            r = int(blk.get("r", 20))
            shapes.append(f'<circle cx="{cx}" cy="{cy}" r="{r}"/>')
        elif btype == "line_stack":
            x = int(blk.get("x", 0))
            y = int(blk.get("y", 0))
            w = int(blk.get("width", 180))
            lines = max(1, int(blk.get("lines", 3)))
            lh = int(blk.get("line_height", 12))
            gap = int(blk.get("gap", 10))
            for li in range(lines):
                lw = int(w * (0.65 if li == lines - 1 and lines > 1 else 1.0))
                shapes.append(f'<rect x="{x}" y="{y + li * (lh + gap)}" width="{lw}" height="{lh}" rx="4"/>')
        else:
            raise ValueError(f"Unsupported block type '{btype}'")

    svg = _wrap_svg(shapes, width, height, theme, float(duration_sec), label, grad_id="sk-custom")
    return {
        "width": width,
        "height": height,
        "theme": theme,
        "shape_count": len(shapes),
        "svg": svg,
    }


def render_skeleton_preview_html(
    presets: list[str] | None = None,
    theme: str = "light",
) -> dict[str, Any]:
    """Render a zero-CDN standalone HTML5 showcase of skeleton loaders."""
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme '{theme}'")
    _, _, surface = _THEMES[theme]
    bg = "#020617" if theme == "dark" else "#f1f5f9"
    fg = "#f8fafc" if theme == "dark" else "#0f172a"
    selected = list(presets) if presets else ["card", "table", "feed", "profile"]
    cards: list[str] = []
    for preset in selected:
        item = generate_skeleton_svg(preset=preset, theme=theme, width=380, height=230)
        cards.append(
            f'<section class="card"><h2>{html.escape(preset.title())}</h2>{item["svg"]}</section>'
        )
    page = (
        "<!DOCTYPE html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>SVG Skeleton Preview</title>"
        "<style>"
        f"body{{font-family:system-ui,-apple-system,sans-serif;margin:0;padding:24px;background:{bg};color:{fg}}}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px;max-width:1040px;margin:0 auto}"
        f".card{{background:{surface};border:1px solid #cbd5e133;border-radius:12px;padding:16px}}"
        "h1{max-width:1040px;margin:0 auto 16px}h2{margin:0 0 10px;font-size:15px}"
        "</style></head><body>"
        f'<h1>Zero-JS SVG Skeleton Gallery ({html.escape(theme)})</h1>'
        f'<div class="grid">{"".join(cards)}</div></body></html>'
    )
    return {
        "theme": theme,
        "preset_count": len(selected),
        "html": page,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-skeleton-svg-gen."""
    args = arguments or {}
    if name == "generate_skeleton_svg":
        return generate_skeleton_svg(
            preset=str(args.get("preset", "card")),
            theme=str(args.get("theme", "light")),
            width=int(args.get("width", 400)),
            height=int(args.get("height", 260)),
            rows=int(args.get("rows", 4)),
            cols=int(args.get("cols", 4)),
            duration_sec=float(args.get("duration_sec", 1.5)),
            label=str(args.get("label", "Loading content...")),
        )
    if name == "generate_skeleton_css":
        return generate_skeleton_css(
            theme=str(args.get("theme", "light")),
            prefix=str(args.get("prefix", "skel")),
            duration_sec=float(args.get("duration_sec", 1.5)),
            radius_px=int(args.get("radius_px", 6)),
        )
    if name == "compose_custom_skeleton":
        if "width" not in args or "height" not in args or "blocks" not in args:
            raise ValueError("Missing required arguments: width, height, blocks")
        return compose_custom_skeleton(
            int(args["width"]),
            int(args["height"]),
            args["blocks"],
            theme=str(args.get("theme", "light")),
            duration_sec=float(args.get("duration_sec", 1.5)),
            label=str(args.get("label", "Loading...")),
        )
    if name == "render_skeleton_preview_html":
        return render_skeleton_preview_html(
            presets=args.get("presets"),
            theme=str(args.get("theme", "light")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Zero-JS Animated SVG Skeleton Loader Forge")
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
