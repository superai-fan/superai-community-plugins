"""Pure-Python procedural 2D pixel sprite, tilemap, SVG & retro game loop forge."""

from __future__ import annotations

import argparse
import json
import random
from typing import Any

PLUGIN_ID = "superai-pixel-game-forge"

PALETTES: dict[str, dict[str, str]] = {
    "retro": {"outline": "#1b1b2f", "primary": "#e94560", "secondary": "#f9ed69", "accent": "#4ecca3"},
    "forest": {"outline": "#1a2b1f", "primary": "#3e8e41", "secondary": "#a3d977", "accent": "#f4d35e"},
    "ocean": {"outline": "#0f2035", "primary": "#1f6f8b", "secondary": "#99a8b2", "accent": "#f2f4f7"},
    "sunset": {"outline": "#2b1636", "primary": "#d94f70", "secondary": "#f6a65d", "accent": "#fce38a"},
    "cyber": {"outline": "#120c2b", "primary": "#00f5d4", "secondary": "#ff4d9e", "accent": "#fee440"},
}

TILE_COLORS: dict[str, str] = {
    "#": "#263042",  # wall / rock
    ".": "#596a7e",  # floor
    "~": "#2b6cb0",  # water
    ",": "#48bb78",  # grass
    "*": "#ecc94b",  # treasure / spawn
    "D": "#dd6b20",  # door / exit
}

ASCII_RAMP = " .o@#"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_sprite",
        "description": "Generate a deterministic symmetrical 2D pixel sprite with ASCII preview and crisp-edges inline SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "size": {"type": "integer", "minimum": 4, "maximum": 24, "default": 8},
                "seed": {"type": "integer", "default": 42},
                "symmetry": {"type": "string", "enum": ["horizontal", "vertical", "quad", "none"], "default": "horizontal"},
                "palette": {"type": "string", "enum": list(PALETTES.keys()), "default": "retro"},
                "outline": {"type": "boolean", "default": True},
                "density": {"type": "number", "minimum": 0.15, "maximum": 0.9, "default": 0.52},
                "pixel_scale": {"type": "integer", "minimum": 2, "maximum": 32, "default": 12},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "generate_tilemap",
        "description": "Generate a procedural mini-tilemap (dungeon, island, or maze) with ASCII and inline SVG export.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {"type": "integer", "minimum": 5, "maximum": 32, "default": 12},
                "height": {"type": "integer", "minimum": 5, "maximum": 24, "default": 9},
                "mode": {"type": "string", "enum": ["dungeon", "island", "maze"], "default": "dungeon"},
                "seed": {"type": "integer", "default": 7},
                "tile_scale": {"type": "integer", "minimum": 4, "maximum": 32, "default": 16},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "build_game_loop_spec",
        "description": "Build a retro fixed-timestep game loop specification covering FPS, states, controls, and collisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "Tiny Retro Quest"},
                "genre": {"type": "string", "enum": ["platformer", "topdown", "shmup", "puzzle"], "default": "topdown"},
                "fps": {"type": "integer", "minimum": 15, "maximum": 120, "default": 60},
                "resolution": {"type": "array", "items": {"type": "integer"}, "default": [160, 144]},
            },
            "additionalProperties": False,
        },
    },
]


def _render_svg(grid: list[list[str]], color_map: dict[str, str], scale: int, bg: str = "#111827") -> str:
    height = len(grid)
    width = len(grid[0]) if height else 0
    svg_w = width * scale
    svg_h = height * scale
    rects: list[str] = [
        f'<rect width="{svg_w}" height="{svg_h}" fill="{bg}"/>'
    ]
    for y, row in enumerate(grid):
        for x, cell in enumerate(row):
            color = color_map.get(cell)
            if color:
                rects.append(
                    f'<rect x="{x * scale}" y="{y * scale}" width="{scale}" height="{scale}" fill="{color}"/>'
                )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {svg_w} {svg_h}" '
        f'width="{svg_w}" height="{svg_h}" shape-rendering="crispEdges">'
        + "".join(rects)
        + "</svg>"
    )


def generate_sprite(
    size: int = 8,
    seed: int = 42,
    symmetry: str = "horizontal",
    palette: str = "retro",
    outline: bool = True,
    density: float = 0.52,
    pixel_scale: int = 12,
) -> dict[str, Any]:
    if not (4 <= int(size) <= 24):
        raise ValueError("size must be between 4 and 24")
    if symmetry not in {"horizontal", "vertical", "quad", "none"}:
        raise ValueError(f"Unsupported symmetry: {symmetry!r}")
    if palette not in PALETTES:
        raise ValueError(f"Unknown palette: {palette!r}")
    if not (0.15 <= float(density) <= 0.9):
        raise ValueError("density must be between 0.15 and 0.9")
    if not (2 <= int(pixel_scale) <= 32):
        raise ValueError("pixel_scale must be between 2 and 32")

    rng = random.Random(int(seed))
    n = int(size)
    grid: list[list[int]] = [[0 for _ in range(n)] for _ in range(n)]

    half_x = (n + 1) // 2 if symmetry in {"horizontal", "quad"} else n
    half_y = (n + 1) // 2 if symmetry in {"vertical", "quad"} else n

    for y in range(half_y):
        for x in range(half_x):
            if rng.random() < float(density):
                tone = rng.choices([1, 2, 3], weights=[0.55, 0.30, 0.15])[0]
                grid[y][x] = tone
                if symmetry in {"horizontal", "quad"}:
                    grid[y][n - 1 - x] = tone
                if symmetry in {"vertical", "quad"}:
                    grid[n - 1 - y][x] = tone
                if symmetry == "quad":
                    grid[n - 1 - y][n - 1 - x] = tone

    if outline:
        outlined = [row[:] for row in grid]
        for y in range(n):
            for x in range(n):
                if grid[y][x] != 0:
                    continue
                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < n and 0 <= nx < n and grid[ny][nx] > 0:
                        outlined[y][x] = 4
                        break
        grid = outlined

    pal = PALETTES[palette]
    code_map = {0: " ", 1: "o", 2: "@", 3: "*", 4: "#"}
    color_map = {"o": pal["primary"], "@": pal["secondary"], "*": pal["accent"], "#": pal["outline"]}
    char_grid = [[code_map[v] for v in row] for row in grid]
    ascii_art = "\n".join("".join(row) for row in char_grid)
    svg = _render_svg(char_grid, color_map, int(pixel_scale))

    return {
        "size": n,
        "seed": int(seed),
        "symmetry": symmetry,
        "palette": palette,
        "colors": pal,
        "filled_pixels": sum(1 for row in grid for v in row if v > 0),
        "matrix": grid,
        "ascii": ascii_art,
        "svg": svg,
    }


def generate_tilemap(
    width: int = 12,
    height: int = 9,
    mode: str = "dungeon",
    seed: int = 7,
    tile_scale: int = 16,
) -> dict[str, Any]:
    w, h = int(width), int(height)
    if not (5 <= w <= 32) or not (5 <= h <= 24):
        raise ValueError("width must be 5..32 and height must be 5..24")
    if mode not in {"dungeon", "island", "maze"}:
        raise ValueError(f"Unsupported tilemap mode: {mode!r}")
    if not (4 <= int(tile_scale) <= 32):
        raise ValueError("tile_scale must be between 4 and 32")

    rng = random.Random(int(seed))
    grid: list[list[str]] = [["#" for _ in range(w)] for _ in range(h)]

    if mode == "dungeon":
        for y in range(1, h - 1):
            for x in range(1, w - 1):
                grid[y][x] = "." if rng.random() > 0.22 else "#"
        grid[1][1] = "*"
        grid[h - 2][w - 2] = "D"
        # Carve guaranteed L-corridor from start to exit
        for x in range(1, w - 1):
            if grid[1][x] == "#":
                grid[1][x] = "."
        for y in range(1, h - 2):
            if grid[y][w - 2] == "#":
                grid[y][w - 2] = "."
    elif mode == "island":
        cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
        for y in range(h):
            for x in range(w):
                dx = (x - cx) / max(cx, 1.0)
                dy = (y - cy) / max(cy, 1.0)
                dist = (dx * dx + dy * dy) ** 0.5 + rng.uniform(-0.18, 0.18)
                if dist > 0.85:
                    grid[y][x] = "~"
                elif dist > 0.65:
                    grid[y][x] = "."
                else:
                    grid[y][x] = ","
        grid[int(cy)][int(cx)] = "*"
    else:  # maze
        for y in range(1, h - 1):
            for x in range(1, w - 1):
                if y % 2 == 1 and x % 2 == 1:
                    grid[y][x] = "."
                    if rng.random() < 0.5 and x + 1 < w - 1:
                        grid[y][x + 1] = "."
                    elif y + 1 < h - 1:
                        grid[y + 1][x] = "."
        grid[1][1] = "*"
        grid[h - 2][w - 2] = "D"

    ascii_art = "\n".join("".join(row) for row in grid)
    svg = _render_svg(grid, TILE_COLORS, int(tile_scale), bg="#0f172a")
    legend = {
        "#": "wall",
        ".": "floor/sand",
        "~": "water",
        ",": "grass",
        "*": "spawn/treasure",
        "D": "door/exit",
    }
    return {
        "width": w,
        "height": h,
        "mode": mode,
        "seed": int(seed),
        "legend": legend,
        "grid": grid,
        "ascii": ascii_art,
        "svg": svg,
    }


def build_game_loop_spec(
    title: str = "Tiny Retro Quest",
    genre: str = "topdown",
    fps: int = 60,
    resolution: list[int] | None = None,
) -> dict[str, Any]:
    if genre not in {"platformer", "topdown", "shmup", "puzzle"}:
        raise ValueError(f"Unsupported genre: {genre!r}")
    if not (15 <= int(fps) <= 120):
        raise ValueError("fps must be between 15 and 120")
    res = list(resolution) if resolution else [160, 144]
    if len(res) != 2 or any(not isinstance(v, int) or v <= 0 for v in res):
        raise ValueError("resolution must be [width, height] positive integers")

    genre_controls = {
        "platformer": ["move_left", "move_right", "jump", "attack", "pause"],
        "topdown": ["move_up", "move_down", "move_left", "move_right", "interact", "pause"],
        "shmup": ["steer", "fire", "bomb", "focus_slow", "pause"],
        "puzzle": ["cursor_move", "rotate", "drop", "undo", "pause"],
    }
    dt_ms = round(1000.0 / int(fps), 3)
    return {
        "title": str(title).strip() or "Tiny Retro Quest",
        "genre": genre,
        "target_fps": int(fps),
        "fixed_timestep_ms": dt_ms,
        "max_frame_skip": 4,
        "resolution": {"width": res[0], "height": res[1]},
        "loop_phases": ["poll_input", "fixed_update", "resolve_collisions", "audio_tick", "render"],
        "states": {
            "boot": ["title"],
            "title": ["playing"],
            "playing": ["paused", "gameover", "victory"],
            "paused": ["playing", "title"],
            "gameover": ["playing", "title"],
            "victory": ["title", "playing"],
        },
        "input_actions": genre_controls[genre],
        "collision_layers": ["player", "enemy", "projectile", "world", "pickup"],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "generate_sprite":
            return {"ok": True, "result": generate_sprite(**args)}
        if tool_name == "generate_tilemap":
            return {"ok": True, "result": generate_tilemap(**args)}
        if tool_name == "build_game_loop_spec":
            return {"ok": True, "result": build_game_loop_spec(**args)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pixel Game Forge CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid --args JSON: {exc}"}))
        return 2
    res = handle_tool(args.tool, parsed_args)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
