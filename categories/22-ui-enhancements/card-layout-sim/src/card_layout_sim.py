"""Pure-stdlib masonry vs equal-height card grid packing simulator and SVG comparator."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-card-layout-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "pack_masonry_columns",
        "description": "Simulate shortest-column masonry packing for variable-height cards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "heights": {"type": "array", "items": {"type": "number"}},
                "columns": {"type": "integer", "minimum": 1, "default": 3},
                "gap_px": {"type": "number", "minimum": 0, "default": 16},
                "col_width_px": {"type": "number", "minimum": 40, "default": 240},
                "fold_height_px": {"type": "number", "minimum": 100, "default": 720},
            },
            "required": ["heights"],
        },
    },
    {
        "name": "pack_equal_height_rows",
        "description": "Simulate equal-height CSS Grid row packing for variable-height cards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "heights": {"type": "array", "items": {"type": "number"}},
                "columns": {"type": "integer", "minimum": 1, "default": 3},
                "gap_px": {"type": "number", "minimum": 0, "default": 16},
                "col_width_px": {"type": "number", "minimum": 40, "default": 240},
                "fold_height_px": {"type": "number", "minimum": 100, "default": 720},
            },
            "required": ["heights"],
        },
    },
    {
        "name": "compare_card_layouts",
        "description": "Compare masonry vs equal-height row layouts on dead space, height, and fold count.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "heights": {"type": "array", "items": {"type": "number"}},
                "columns": {"type": "integer", "minimum": 1, "default": 3},
                "gap_px": {"type": "number", "minimum": 0, "default": 16},
                "fold_height_px": {"type": "number", "minimum": 100, "default": 720},
            },
            "required": ["heights"],
        },
    },
    {
        "name": "render_layout_comparison_svg",
        "description": "Render a zero-CDN side-by-side inline SVG comparing masonry and equal-height layouts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "heights": {"type": "array", "items": {"type": "number"}},
                "columns": {"type": "integer", "minimum": 1, "default": 3},
                "gap_px": {"type": "number", "minimum": 0, "default": 16},
            },
            "required": ["heights"],
        },
    },
]


def _validate_heights(heights: list[float], columns: int) -> list[float]:
    if not isinstance(heights, list) or not heights:
        raise ValueError("heights must be a non-empty list")
    if columns < 1:
        raise ValueError("columns must be >= 1")
    vals = [float(h) for h in heights]
    if any(h <= 0 for h in vals):
        raise ValueError("All card heights must be positive")
    return vals


def pack_masonry_columns(
    heights: list[float],
    columns: int = 3,
    gap_px: float = 16.0,
    col_width_px: float = 240.0,
    fold_height_px: float = 720.0,
) -> dict[str, Any]:
    """Pack variable-height cards greedily into the shortest column."""
    vals = _validate_heights(heights, columns)
    col_bottoms = [0.0] * columns
    placements: list[dict[str, Any]] = []
    above_fold = 0

    for idx, h in enumerate(vals):
        col = min(range(columns), key=lambda c: (col_bottoms[c], c))
        y = col_bottoms[col] + (gap_px if col_bottoms[col] > 0 else 0.0)
        x = col * (col_width_px + gap_px)
        col_bottoms[col] = y + h
        if y < fold_height_px:
            above_fold += 1
        placements.append(
            {
                "index": idx,
                "column": col,
                "x": round(x, 1),
                "y": round(y, 1),
                "width": round(col_width_px, 1),
                "height": round(h, 1),
            }
        )

    total_height = max(col_bottoms)
    total_width = columns * col_width_px + (columns - 1) * gap_px
    content_area = sum(h * col_width_px for h in vals)
    col_box_area = sum(total_height * col_width_px for _ in range(columns))
    dead_space_pct = round(max(0.0, (1.0 - (content_area / max(col_box_area, 1.0))) * 100.0), 1)
    imbalance = round(max(col_bottoms) - min(col_bottoms), 1)

    return {
        "strategy": "masonry",
        "columns": columns,
        "card_count": len(vals),
        "total_width_px": round(total_width, 1),
        "total_height_px": round(total_height, 1),
        "column_heights_px": [round(b, 1) for b in col_bottoms],
        "imbalance_px": imbalance,
        "dead_space_pct": dead_space_pct,
        "above_fold_count": above_fold,
        "placements": placements,
    }


def pack_equal_height_rows(
    heights: list[float],
    columns: int = 3,
    gap_px: float = 16.0,
    col_width_px: float = 240.0,
    fold_height_px: float = 720.0,
) -> dict[str, Any]:
    """Pack cards into uniform equal-height rows matching the tallest item in each row."""
    vals = _validate_heights(heights, columns)
    placements: list[dict[str, Any]] = []
    y = 0.0
    above_fold = 0
    row_dead_area = 0.0
    total_box_area = 0.0

    for row_start in range(0, len(vals), columns):
        row_items = vals[row_start : row_start + columns]
        row_h = max(row_items)
        for col, h in enumerate(row_items):
            x = col * (col_width_px + gap_px)
            if y < fold_height_px:
                above_fold += 1
            row_dead_area += (row_h - h) * col_width_px
            total_box_area += row_h * col_width_px
            placements.append(
                {
                    "index": row_start + col,
                    "row": row_start // columns,
                    "column": col,
                    "x": round(x, 1),
                    "y": round(y, 1),
                    "width": round(col_width_px, 1),
                    "content_height": round(h, 1),
                    "box_height": round(row_h, 1),
                }
            )
        y += row_h + gap_px

    total_height = max(0.0, y - gap_px)
    total_width = columns * col_width_px + (columns - 1) * gap_px
    dead_space_pct = round((row_dead_area / max(total_box_area, 1.0)) * 100.0, 1)

    return {
        "strategy": "equal_height_rows",
        "columns": columns,
        "card_count": len(vals),
        "total_width_px": round(total_width, 1),
        "total_height_px": round(total_height, 1),
        "dead_space_pct": dead_space_pct,
        "above_fold_count": above_fold,
        "placements": placements,
    }


def compare_card_layouts(
    heights: list[float],
    columns: int = 3,
    gap_px: float = 16.0,
    fold_height_px: float = 720.0,
) -> dict[str, Any]:
    """Compare masonry vs equal-height rows and recommend the optimal strategy."""
    mas = pack_masonry_columns(heights, columns=columns, gap_px=gap_px, fold_height_px=fold_height_px)
    eq = pack_equal_height_rows(heights, columns=columns, gap_px=gap_px, fold_height_px=fold_height_px)
    height_saved = round(eq["total_height_px"] - mas["total_height_px"], 1)
    dead_saved = round(eq["dead_space_pct"] - mas["dead_space_pct"], 1)

    if height_saved >= 80 and dead_saved >= 10:
        rec = "masonry"
        reason = f"Masonry saves {height_saved}px total height and {dead_saved}% dead space."
    else:
        rec = "equal_height_rows"
        reason = "Card heights are fairly uniform; equal-height rows preserve cleaner left-to-right scanning order."

    return {
        "recommended": rec,
        "reason": reason,
        "height_saved_by_masonry_px": height_saved,
        "dead_space_delta_pct": dead_saved,
        "masonry": {
            "total_height_px": mas["total_height_px"],
            "dead_space_pct": mas["dead_space_pct"],
            "above_fold_count": mas["above_fold_count"],
            "imbalance_px": mas["imbalance_px"],
        },
        "equal_height_rows": {
            "total_height_px": eq["total_height_px"],
            "dead_space_pct": eq["dead_space_pct"],
            "above_fold_count": eq["above_fold_count"],
        },
    }


def render_layout_comparison_svg(
    heights: list[float],
    columns: int = 3,
    gap_px: float = 16.0,
) -> dict[str, Any]:
    """Render a zero-CDN side-by-side inline SVG comparing masonry and equal-height rows."""
    mas = pack_masonry_columns(heights, columns=columns, gap_px=gap_px, col_width_px=60, fold_height_px=260)
    eq = pack_equal_height_rows(heights, columns=columns, gap_px=gap_px, col_width_px=60, fold_height_px=260)
    scale = 0.35
    panel_w = max(140.0, mas["total_width_px"] * scale + 24.0)
    max_h = max(mas["total_height_px"], eq["total_height_px"]) * scale + 48.0
    total_w = panel_w * 2 + 24.0

    elems = [
        '<text x="12" y="20" font-family="monospace" font-size="11" font-weight="700" fill="#0f172a">Masonry</text>',
        f'<text x="{panel_w + 36:.1f}" y="20" font-family="monospace" font-size="11" font-weight="700" fill="#0f172a">Equal Rows</text>',
    ]
    for p in mas["placements"]:
        elems.append(
            f'<rect x="{12 + p["x"] * scale:.1f}" y="{32 + p["y"] * scale:.1f}" '
            f'width="{p["width"] * scale:.1f}" height="{p["height"] * scale:.1f}" rx="3" fill="#2563eb" opacity="0.85"/>'
        )
    for p in eq["placements"]:
        bx = panel_w + 36 + p["x"] * scale
        by = 32 + p["y"] * scale
        elems.append(
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{p["width"] * scale:.1f}" '
            f'height="{p["box_height"] * scale:.1f}" rx="3" fill="#e2e8f0" stroke="#94a3b8"/>'
        )
        elems.append(
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{p["width"] * scale:.1f}" '
            f'height="{p["content_height"] * scale:.1f}" rx="3" fill="#0f766e" opacity="0.88"/>'
        )

    svg = (
        f'<svg role="img" aria-label="Masonry vs Equal-Height Card Grid" viewBox="0 0 {total_w:.0f} {max_h:.0f}" '
        f'width="100%" style="max-width:{int(total_w * 1.8)}px;display:block">'
        + "".join(elems)
        + "</svg>"
    )
    return {
        "card_count": len(heights),
        "svg": svg,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-card-layout-sim."""
    args = arguments or {}
    if name == "pack_masonry_columns":
        if "heights" not in args:
            raise ValueError("Missing required argument: heights")
        return pack_masonry_columns(
            args["heights"],
            columns=int(args.get("columns", 3)),
            gap_px=float(args.get("gap_px", 16)),
            col_width_px=float(args.get("col_width_px", 240)),
            fold_height_px=float(args.get("fold_height_px", 720)),
        )
    if name == "pack_equal_height_rows":
        if "heights" not in args:
            raise ValueError("Missing required argument: heights")
        return pack_equal_height_rows(
            args["heights"],
            columns=int(args.get("columns", 3)),
            gap_px=float(args.get("gap_px", 16)),
            col_width_px=float(args.get("col_width_px", 240)),
            fold_height_px=float(args.get("fold_height_px", 720)),
        )
    if name == "compare_card_layouts":
        if "heights" not in args:
            raise ValueError("Missing required argument: heights")
        return compare_card_layouts(
            args["heights"],
            columns=int(args.get("columns", 3)),
            gap_px=float(args.get("gap_px", 16)),
            fold_height_px=float(args.get("fold_height_px", 720)),
        )
    if name == "render_layout_comparison_svg":
        if "heights" not in args:
            raise ValueError("Missing required argument: heights")
        return render_layout_comparison_svg(
            args["heights"],
            columns=int(args.get("columns", 3)),
            gap_px=float(args.get("gap_px", 16)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Masonry vs Equal-Height Card Grid Solver")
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
