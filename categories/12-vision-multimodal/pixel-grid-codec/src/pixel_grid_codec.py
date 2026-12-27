"""Pure-stdlib pixel-art / bitmap grid encoder, transformer, RLE codec, and SVG renderer."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-pixel-grid-codec"
_SVG_NS = "http://www.w3.org/2000/svg"
_HEX_RE = re.compile(r"^#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3}(?:[0-9a-fA-F]{2})?)?$")
_RLE_TOKEN_RE = re.compile(r"(\d*)([^\d])")

_DEFAULT_PALETTE: dict[str, str] = {
    "#": "#0f172a",
    "R": "#ef4444",
    "G": "#22c55e",
    "B": "#3b82f6",
    "Y": "#eab308",
    "P": "#a855f7",
    "C": "#06b6d4",
    "W": "#ffffff",
}
_TRANSPARENT_SYMBOLS = {".", " ", "_", "0"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_pixel_svg",
        "description": "Convert an ASCII/symbol pixel grid and palette into a crisp accessible SVG sprite.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "palette": {"type": "object"},
                "pixel_size": {"type": "integer"},
                "merge_runs": {"type": "boolean"},
                "show_grid": {"type": "boolean"},
                "title": {"type": "string"},
            },
            "required": ["rows"],
        },
    },
    {
        "name": "transform_grid",
        "description": "Apply mirror_h, mirror_v, rotate_90, rotate_180, rotate_270, upscale, or crop_trim.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "operation": {"type": "string", "enum": ["mirror_h", "mirror_v", "rotate_90", "rotate_180", "rotate_270", "upscale", "crop_trim"]},
                "factor": {"type": "integer"},
                "transparent": {"type": "string"},
            },
            "required": ["rows", "operation"],
        },
    },
    {
        "name": "rle_codec",
        "description": "Encode or decode pixel grid rows using compact run-length encoding.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["encode", "decode"]},
                "rows": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["mode", "rows"],
        },
    },
    {
        "name": "extract_histogram",
        "description": "Extract symbol/color frequency histogram, opaque count, bounding box, and symmetry flags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "palette": {"type": "object"},
                "transparent": {"type": "string"},
            },
            "required": ["rows"],
        },
    },
    {
        "name": "export_css_box_shadow",
        "description": "Export a single-element CSS box-shadow pixel-art snippet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "palette": {"type": "object"},
                "pixel_size": {"type": "integer"},
                "class_name": {"type": "string"},
            },
            "required": ["rows"],
        },
    },
]


def _normalize_rows(rows: Any) -> list[str]:
    if not isinstance(rows, list) or not rows:
        raise ValueError("rows must be a non-empty list of strings")
    strs = [str(r) for r in rows]
    width = max(len(r) for r in strs)
    if width == 0:
        raise ValueError("rows must contain at least one column")
    return [r.ljust(width, ".") for r in strs]


def _resolve_palette(palette: dict[str, Any] | None) -> dict[str, str]:
    merged = dict(_DEFAULT_PALETTE)
    if palette:
        for k, v in palette.items():
            sym = str(k)
            val = str(v).strip()
            if val.lower() in ("none", "transparent"):
                merged[sym] = "transparent"
            elif _HEX_RE.match(val):
                merged[sym] = val.lower()
            else:
                raise ValueError(f"Invalid palette color for {sym!r}: {val!r}")
    return merged


def _is_transparent(sym: str, pal: dict[str, str], transparent_override: str | None = None) -> bool:
    if transparent_override is not None:
        return sym == transparent_override
    if sym in pal:
        return pal[sym] == "transparent"
    return sym in _TRANSPARENT_SYMBOLS


def render_pixel_svg(
    rows: list[str],
    palette: dict[str, Any] | None = None,
    pixel_size: int = 10,
    merge_runs: bool = True,
    show_grid: bool = False,
    title: str = "Pixel Sprite",
) -> dict[str, Any]:
    """Render an ASCII pixel grid as a crisp accessible SVG sprite."""
    grid = _normalize_rows(rows)
    pal = _resolve_palette(palette)
    ps = max(1, min(64, int(pixel_size)))
    h_px = len(grid)
    w_px = len(grid[0])
    svg_w, svg_h = w_px * ps, h_px * ps

    rects: list[str] = []
    for y, row in enumerate(grid):
        x = 0
        while x < w_px:
            sym = row[x]
            if _is_transparent(sym, pal):
                x += 1
                continue
            color = pal.get(sym, "#0f172a")
            run = 1
            if merge_runs:
                while x + run < w_px and row[x + run] == sym:
                    run += 1
            rects.append(f'<rect x="{x * ps}" y="{y * ps}" width="{run * ps}" height="{ps}" fill="{color}"/>')
            x += run

    grid_lines: list[str] = []
    if show_grid and ps >= 4:
        for gx in range(w_px + 1):
            grid_lines.append(f'<line x1="{gx * ps}" y1="0" x2="{gx * ps}" y2="{svg_h}" stroke="#94a3b8" stroke-opacity="0.35" stroke-width="0.6"/>')
        for gy in range(h_px + 1):
            grid_lines.append(f'<line x1="0" y1="{gy * ps}" x2="{svg_w}" y2="{gy * ps}" stroke="#94a3b8" stroke-opacity="0.35" stroke-width="0.6"/>')

    esc_title = html.escape(str(title), quote=True)
    svg = "\n".join([
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {svg_w} {svg_h}" width="{svg_w}" height="{svg_h}" '
        f'shape-rendering="crispEdges" role="img" aria-label="{esc_title}">',
        f'<title>{esc_title}</title>',
        *rects,
        *grid_lines,
        "</svg>",
    ])
    return {
        "grid_size": [w_px, h_px],
        "svg_size": [svg_w, svg_h],
        "rect_count": len(rects),
        "merge_runs": merge_runs,
        "svg": svg,
    }


def transform_grid(
    rows: list[str],
    operation: str,
    factor: int = 2,
    transparent: str = ".",
) -> dict[str, Any]:
    """Transform a pixel grid via mirror, rotate, upscale, or crop_trim."""
    grid = _normalize_rows(rows)
    h, w = len(grid), len(grid[0])
    if operation == "mirror_h":
        out = [r[::-1] for r in grid]
    elif operation == "mirror_v":
        out = list(reversed(grid))
    elif operation == "rotate_90":
        out = ["".join(grid[h - 1 - r][c] for r in range(h)) for c in range(w)]
    elif operation == "rotate_180":
        out = [r[::-1] for r in reversed(grid)]
    elif operation == "rotate_270":
        out = ["".join(grid[r][w - 1 - c] for r in range(h)) for c in range(w)]
    elif operation == "upscale":
        k = max(1, min(8, int(factor)))
        out = []
        for r in grid:
            scaled_row = "".join(ch * k for ch in r)
            out.extend([scaled_row] * k)
    elif operation == "crop_trim":
        non_empty_rows = [r_i for r_i, row in enumerate(grid) if any(ch != transparent for ch in row)]
        if not non_empty_rows:
            out = [transparent]
        else:
            r0, r1 = non_empty_rows[0], non_empty_rows[-1]
            non_empty_cols = [c_i for c_i in range(w) if any(grid[r_i][c_i] != transparent for r_i in range(r0, r1 + 1))]
            c0, c1 = non_empty_cols[0], non_empty_cols[-1]
            out = [grid[r_i][c0:c1 + 1] for r_i in range(r0, r1 + 1)]
    else:
        raise ValueError(f"Unsupported operation: {operation!r}")
    return {
        "operation": operation,
        "input_size": [w, h],
        "output_size": [len(out[0]), len(out)],
        "rows": out,
    }


def rle_codec(mode: str, rows: list[str]) -> dict[str, Any]:
    """Encode or decode pixel grid rows with run-length encoding."""
    if mode == "encode":
        grid = _normalize_rows(rows)
        encoded: list[str] = []
        for r in grid:
            parts: list[str] = []
            i = 0
            while i < len(r):
                ch = r[i]
                run = 1
                while i + run < len(r) and r[i + run] == ch:
                    run += 1
                parts.append(f"{run}{ch}" if run > 1 else ch)
                i += run
            encoded.append("".join(parts))
        raw_chars = sum(len(r) for r in grid)
        enc_chars = sum(len(e) for e in encoded)
        ratio = round(enc_chars / max(1, raw_chars), 4)
        return {"mode": "encode", "raw_chars": raw_chars, "encoded_chars": enc_chars, "compression_ratio": ratio, "rows": encoded}
    if mode == "decode":
        if not isinstance(rows, list) or not rows:
            raise ValueError("rows must be a non-empty list of RLE strings")
        decoded: list[str] = []
        for r in rows:
            buf: list[str] = []
            for count_str, ch in _RLE_TOKEN_RE.findall(str(r)):
                n = int(count_str) if count_str else 1
                if n > 2048:
                    raise ValueError("RLE run length exceeds safety cap (2048)")
                buf.append(ch * n)
            decoded.append("".join(buf))
        return {"mode": "decode", "rows": _normalize_rows(decoded)}
    raise ValueError("mode must be 'encode' or 'decode'")


def extract_histogram(
    rows: list[str],
    palette: dict[str, Any] | None = None,
    transparent: str | None = None,
) -> dict[str, Any]:
    """Compute symbol/color histogram, opaque count, bounding box, and symmetry."""
    grid = _normalize_rows(rows)
    pal = _resolve_palette(palette)
    counts: dict[str, int] = {}
    opaque = 0
    min_x, min_y = len(grid[0]), len(grid)
    max_x, max_y = -1, -1
    for y, r in enumerate(grid):
        for x, ch in enumerate(r):
            counts[ch] = counts.get(ch, 0) + 1
            if not _is_transparent(ch, pal, transparent):
                opaque += 1
                min_x, max_x = min(min_x, x), max(max_x, x)
                min_y, max_y = min(min_y, y), max(max_y, y)
    sym_h = all(r == r[::-1] for r in grid)
    sym_v = grid == list(reversed(grid))
    entries = [
        {"symbol": sym, "count": cnt, "color": pal.get(sym, "#0f172a" if not _is_transparent(sym, pal, transparent) else "transparent")}
        for sym, cnt in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    bbox = [min_x, min_y, max_x - min_x + 1, max_y - min_y + 1] if opaque > 0 else None
    return {
        "grid_size": [len(grid[0]), len(grid)],
        "total_pixels": len(grid) * len(grid[0]),
        "opaque_pixels": opaque,
        "unique_symbols": len(counts),
        "bounding_box": bbox,
        "symmetric_horizontal": sym_h,
        "symmetric_vertical": sym_v,
        "histogram": entries,
    }


def export_css_box_shadow(
    rows: list[str],
    palette: dict[str, Any] | None = None,
    pixel_size: int = 8,
    class_name: str = "pixel-icon",
) -> dict[str, Any]:
    """Export single-element CSS box-shadow pixel art snippet."""
    grid = _normalize_rows(rows)
    pal = _resolve_palette(palette)
    ps = max(1, min(32, int(pixel_size)))
    cls = re.sub(r"[^A-Za-z0-9_-]+", "-", class_name).strip("-") or "pixel-icon"
    shadows: list[str] = []
    for y, r in enumerate(grid):
        for x, sym in enumerate(r):
            if _is_transparent(sym, pal):
                continue
            col = pal.get(sym, "#0f172a")
            shadows.append(f"{(x + 1) * ps}px {(y + 1) * ps}px 0 {col}")
    css = "\n".join([
        f".{cls} {{",
        f"  width: {ps}px;",
        f"  height: {ps}px;",
        "  background: transparent;",
        f"  box-shadow: {', '.join(shadows) if shadows else 'none'};",
        "}",
    ])
    return {"class_name": cls, "pixel_count": len(shadows), "pixel_size": ps, "css": css}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "render_pixel_svg":
            res = render_pixel_svg(
                payload["rows"],
                palette=payload.get("palette"),
                pixel_size=int(payload.get("pixel_size", 10)),
                merge_runs=bool(payload.get("merge_runs", True)),
                show_grid=bool(payload.get("show_grid", False)),
                title=str(payload.get("title", "Pixel Sprite")),
            )
        elif name == "transform_grid":
            res = transform_grid(
                payload["rows"],
                str(payload["operation"]),
                factor=int(payload.get("factor", 2)),
                transparent=str(payload.get("transparent", ".")),
            )
        elif name == "rle_codec":
            res = rle_codec(str(payload["mode"]), payload["rows"])
        elif name == "extract_histogram":
            res = extract_histogram(payload["rows"], palette=payload.get("palette"), transparent=payload.get("transparent"))
        elif name == "export_css_box_shadow":
            res = export_css_box_shadow(
                payload["rows"],
                palette=payload.get("palette"),
                pixel_size=int(payload.get("pixel_size", 8)),
                class_name=str(payload.get("class_name", "pixel-icon")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Pixel grid and sprite codec")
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
