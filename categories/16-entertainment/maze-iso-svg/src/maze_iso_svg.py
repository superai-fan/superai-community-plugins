"""Pure Python 3.12 stdlib 2.5D isometric grid heightmap generator and zero-CDN SVG renderer."""

from __future__ import annotations

import argparse
import html
import json
import random
from collections import Counter, deque
from typing import Any

PLUGIN_ID = "superai-maze-iso-svg"

THEMES: dict[str, dict[str, Any]] = {
    "dungeon": {
        "bg": "#0f172a",
        "levels": {
            1: ("#64748b", "#475569", "#334155"),
            2: ("#94a3b8", "#64748b", "#475569"),
            3: ("#cbd5e1", "#64748b", "#1e293b"),
        },
        "pit": "#020617",
        "marker": "#f59e0b",
    },
    "meadow": {
        "bg": "#ecfdf5",
        "levels": {
            1: ("#4ade80", "#16a34a", "#15803d"),
            2: ("#86efac", "#22c55e", "#166534"),
            3: ("#d6d3d1", "#a8a29e", "#78716c"),
        },
        "pit": "#38bdf8",
        "marker": "#f97316",
    },
    "volcano": {
        "bg": "#1c0a0a",
        "levels": {
            1: ("#57534e", "#44403c", "#292524"),
            2: ("#78716c", "#57534e", "#292524"),
            3: ("#dc2626", "#991b1b", "#450a0a"),
        },
        "pit": "#f97316",
        "marker": "#fde047",
    },
    "glacier": {
        "bg": "#0c4a6e",
        "levels": {
            1: ("#bae6fd", "#38bdf8", "#0284c7"),
            2: ("#e0f2fe", "#7dd3fc", "#0369a1"),
            3: ("#f8fafc", "#bae6fd", "#075985"),
        },
        "pit": "#082f49",
        "marker": "#f43f5e",
    },
    "temple": {
        "bg": "#292524",
        "levels": {
            1: ("#e7e5e4", "#d6d3d1", "#a8a29e"),
            2: ("#fde68a", "#d97706", "#92400e"),
            3: ("#fef3c7", "#b45309", "#78350f"),
        },
        "pit": "#1c1917",
        "marker": "#0ea5e9",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_iso_room",
        "description": "Generate a deterministic 2.5D isometric dungeon room heightmap with walls, dais, and doorway.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {"type": "integer", "minimum": 4, "maximum": 16, "default": 8},
                "depth": {"type": "integer", "minimum": 4, "maximum": 16, "default": 8},
                "theme": {"type": "string", "enum": ["dungeon", "meadow", "volcano", "glacier", "temple"], "default": "dungeon"},
                "pillar_count": {"type": "integer", "minimum": 0, "maximum": 8, "default": 2},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "render_iso_svg",
        "description": "Render an integer heightmap matrix into shaded isometric cubes in standalone zero-CDN SVG.",
        "inputSchema": {
            "type": "object",
            "required": ["heights"],
            "properties": {
                "heights": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
                "theme": {"type": "string", "enum": ["dungeon", "meadow", "volcano", "glacier", "temple"], "default": "dungeon"},
                "tile_w": {"type": "integer", "minimum": 24, "maximum": 80, "default": 44},
                "block_h": {"type": "integer", "minimum": 8, "maximum": 36, "default": 16},
                "markers": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}, "default": []},
                "title": {"type": "string", "default": "Isometric Dungeon Room"},
            },
        },
    },
    {
        "name": "compute_iso_metrics",
        "description": "Analyze heightmap walkability connectivity, elevation histogram, and wall ratio.",
        "inputSchema": {
            "type": "object",
            "required": ["heights"],
            "properties": {
                "heights": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
            },
        },
    },
    {
        "name": "export_iso_html",
        "description": "Generate a standalone zero-CDN HTML preview sheet for an isometric room SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {"type": "integer", "minimum": 4, "maximum": 16, "default": 8},
                "depth": {"type": "integer", "minimum": 4, "maximum": 16, "default": 8},
                "theme": {"type": "string", "enum": ["dungeon", "meadow", "volcano", "glacier", "temple"], "default": "dungeon"},
                "seed": {"type": "integer", "default": 42},
                "title": {"type": "string", "default": "Isometric Room Preview"},
            },
        },
    },
]


def _validate_heights(heights: list[list[int]]) -> tuple[int, int]:
    if not isinstance(heights, list) or not heights or not isinstance(heights[0], list):
        raise ValueError("heights must be a non-empty 2D list of integers.")
    d = len(heights)
    w = len(heights[0])
    if w == 0 or d > 20 or w > 20:
        raise ValueError("heights dimensions must be between 1x1 and 20x20.")
    for r_idx, row in enumerate(heights):
        if len(row) != w:
            raise ValueError(f"Row {r_idx} length {len(row)} does not match width {w}.")
        for val in row:
            if not isinstance(val, int) or isinstance(val, bool) or not (0 <= val <= 5):
                raise ValueError(f"Tile height {val!r} must be an integer between 0 and 5.")
    return d, w


def generate_iso_room(
    width: int = 8,
    depth: int = 8,
    theme: str = "dungeon",
    pillar_count: int = 2,
    seed: int = 42,
) -> dict[str, Any]:
    """Generate a reproducible isometric dungeon room heightmap."""
    if not (4 <= width <= 16 and 4 <= depth <= 16):
        raise ValueError("width and depth must be between 4 and 16.")
    if theme not in THEMES:
        raise ValueError(f"Unknown theme {theme!r}. Valid: {sorted(THEMES)}.")
    if not (0 <= pillar_count <= 8):
        raise ValueError("pillar_count must be between 0 and 8.")

    rng = random.Random(seed)
    grid = [[1 for _ in range(width)] for _ in range(depth)]
    # Back walls on north (r=0) and west (c=0) give classic open cutaway diorama view
    for c in range(width):
        grid[0][c] = 3
    for r in range(depth):
        grid[r][0] = 3

    # Raised altar/dais in center-back quadrant
    if width >= 6 and depth >= 6:
        dr, dc = rng.randint(1, 2), rng.randint(1, 2)
        for rr in range(dr, min(dr + 2, depth - 1)):
            for cc in range(dc, min(dc + 2, width - 1)):
                grid[rr][cc] = 2

    # Doorway cutout on back north wall
    door_col = rng.randint(1, max(1, width - 2))
    grid[0][door_col] = 1

    # Optional interior pillars avoiding walls and doorway
    interior = [
        (r, c)
        for r in range(2, depth - 1)
        for c in range(2, width - 1)
        if grid[r][c] == 1
    ]
    rng.shuffle(interior)
    pillars = []
    for r, c in interior[:pillar_count]:
        grid[r][c] = 3
        pillars.append([r, c])

    markers = [[0, door_col]]
    walkable = [(r, c) for r in range(1, depth) for c in range(1, width) if grid[r][c] in {1, 2}]
    if walkable:
        tr, tc = rng.choice(walkable)
        markers.append([tr, tc])

    return {
        "seed": seed,
        "width": width,
        "depth": depth,
        "theme": theme,
        "doorway": [0, door_col],
        "pillars": pillars,
        "markers": markers,
        "heights": grid,
    }


def _cube_polygons(
    cx: float,
    cy: float,
    half_w: float,
    half_h: float,
    elevation_px: float,
    top_col: str,
    left_col: str,
    right_col: str,
    stroke: str = "#0f172a",
) -> list[str]:
    top_y = cy - elevation_px
    top_pts = f"{cx:.1f},{top_y - half_h:.1f} {cx + half_w:.1f},{top_y:.1f} {cx:.1f},{top_y + half_h:.1f} {cx - half_w:.1f},{top_y:.1f}"
    left_pts = f"{cx - half_w:.1f},{top_y:.1f} {cx:.1f},{top_y + half_h:.1f} {cx:.1f},{cy + half_h:.1f} {cx - half_w:.1f},{cy:.1f}"
    right_pts = f"{cx + half_w:.1f},{top_y:.1f} {cx:.1f},{top_y + half_h:.1f} {cx:.1f},{cy + half_h:.1f} {cx + half_w:.1f},{cy:.1f}"
    return [
        f'<polygon points="{left_pts}" fill="{left_col}" stroke="{stroke}" stroke-width="0.8"/>',
        f'<polygon points="{right_pts}" fill="{right_col}" stroke="{stroke}" stroke-width="0.8"/>',
        f'<polygon points="{top_pts}" fill="{top_col}" stroke="{stroke}" stroke-width="0.8"/>',
    ]


def render_iso_svg(
    heights: list[list[int]],
    theme: str = "dungeon",
    tile_w: int = 44,
    block_h: int = 16,
    markers: list[list[int]] | None = None,
    title: str = "Isometric Dungeon Room",
) -> dict[str, Any]:
    """Render an integer heightmap as painter-ordered shaded isometric SVG cubes."""
    depth, width = _validate_heights(heights)
    if theme not in THEMES:
        raise ValueError(f"Unknown theme {theme!r}. Valid: {sorted(THEMES)}.")
    if not (24 <= tile_w <= 80 and 8 <= block_h <= 36):
        raise ValueError("tile_w must be 24..80 and block_h must be 8..36.")

    pal = THEMES[theme]
    half_w = tile_w / 2.0
    half_h = tile_w / 4.0
    max_elev = max(max(row) for row in heights)
    svg_w = int((width + depth) * half_w + 64)
    svg_h = int((width + depth) * half_h + max_elev * block_h + 96)
    origin_x = depth * half_w + 32
    origin_y = max_elev * block_h + 52
    marker_set = {(m[0], m[1]) for m in (markers or []) if len(m) == 2}

    text_color = "#0f172a" if theme == "meadow" else "#f8fafc"
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {svg_w} {svg_h}" width="{svg_w}" height="{svg_h}">',
        f'<rect width="{svg_w}" height="{svg_h}" fill="{pal["bg"]}" rx="12"/>',
        f'<text x="{svg_w // 2}" y="26" text-anchor="middle" fill="{text_color}" font-family="sans-serif" font-size="15" font-weight="bold">{html.escape(title)}</text>',
    ]

    # Painter's algorithm: iterate back-to-front by (r + c)
    for r in range(depth):
        for c in range(width):
            h_val = heights[r][c]
            cx = origin_x + (c - r) * half_w
            cy = origin_y + (c + r) * half_h
            if h_val == 0:
                pts = f"{cx:.1f},{cy - half_h:.1f} {cx + half_w:.1f},{cy:.1f} {cx:.1f},{cy + half_h:.1f} {cx - half_w:.1f},{cy:.1f}"
                parts.append(f'<polygon points="{pts}" fill="{pal["pit"]}" stroke="#334155" stroke-width="0.6" stroke-dasharray="3,2"/>')
                continue
            level_key = min(max(h_val, 1), 3)
            top_c, left_c, right_c = pal["levels"][level_key]
            parts.extend(_cube_polygons(cx, cy, half_w, half_h, h_val * block_h, top_c, left_c, right_c))
            if (r, c) in marker_set:
                my = cy - h_val * block_h - 6
                parts.append(f'<circle cx="{cx:.1f}" cy="{my:.1f}" r="6" fill="{pal["marker"]}" stroke="#ffffff" stroke-width="1.5"/>')

    parts.append("</svg>")
    return {
        "theme": theme,
        "width": width,
        "depth": depth,
        "svg_width": svg_w,
        "svg_height": svg_h,
        "tile_count": width * depth,
        "svg": "\n".join(parts),
    }


def compute_iso_metrics(heights: list[list[int]]) -> dict[str, Any]:
    """Compute elevation histogram, wall ratio, and BFS walkability connectivity."""
    depth, width = _validate_heights(heights)
    hist = Counter(val for row in heights for val in row)
    walkable = {(r, c) for r in range(depth) for c in range(width) if heights[r][c] in {1, 2}}
    connected = True
    largest_comp = 0
    comp_count = 0
    seen: set[tuple[int, int]] = set()
    for cell in sorted(walkable):
        if cell in seen:
            continue
        comp_count += 1
        q = deque([cell])
        seen.add(cell)
        size = 0
        while q:
            r, c = q.popleft()
            size += 1
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nb = (r + dr, c + dc)
                if nb in walkable and nb not in seen:
                    seen.add(nb)
                    q.append(nb)
        if size > largest_comp:
            largest_comp = size
    if comp_count > 1:
        connected = False
    total = width * depth
    return {
        "width": width,
        "depth": depth,
        "total_tiles": total,
        "walkable_tiles": len(walkable),
        "wall_tiles": sum(v for k, v in hist.items() if k >= 3),
        "pit_tiles": hist.get(0, 0),
        "wall_ratio": round(sum(v for k, v in hist.items() if k >= 3) / total, 4),
        "walkable_connected": connected,
        "component_count": comp_count,
        "largest_walkable_region": largest_comp,
        "elevation_histogram": {str(k): hist[k] for k in sorted(hist)},
    }


def export_iso_html(
    width: int = 8,
    depth: int = 8,
    theme: str = "dungeon",
    seed: int = 42,
    title: str = "Isometric Room Preview",
) -> dict[str, Any]:
    """Generate a standalone zero-CDN HTML preview sheet for an isometric room."""
    room = generate_iso_room(width=width, depth=depth, theme=theme, seed=seed)
    rendered = render_iso_svg(room["heights"], theme=theme, markers=room["markers"], title=title)
    metrics = compute_iso_metrics(room["heights"])
    page = (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
        f"<title>{html.escape(title)}</title>"
        "<style>body{font-family:sans-serif;background:#0b1120;color:#e2e8f0;text-align:center;padding:24px;}"
        ".meta{margin-top:12px;font-size:13px;color:#94a3b8;}</style></head>"
        f"<body><h1>{html.escape(title)}</h1>{rendered['svg']}"
        f"<p class='meta'>Theme: {html.escape(theme)} | Seed: {seed} | "
        f"Walkable: {metrics['walkable_tiles']}/{metrics['total_tiles']} | "
        f"Connected: {metrics['walkable_connected']}</p></body></html>"
    )
    return {
        "seed": seed,
        "theme": theme,
        "metrics": metrics,
        "svg": rendered["svg"],
        "html": page,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "generate_iso_room":
        return generate_iso_room(**args)
    if name == "render_iso_svg":
        return render_iso_svg(**args)
    if name == "compute_iso_metrics":
        return compute_iso_metrics(**args)
    if name == "export_iso_html":
        return export_iso_html(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Isometric Grid & Dungeon Room SVG Craft CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments")
    parsed = parser.parse_args()
    if parsed.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(parsed.args)
    result = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
