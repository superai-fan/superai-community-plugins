"""Pure-Python procedural maze (backtracker/Prim) and BSP dungeon generator with BFS solver and SVG export."""

from __future__ import annotations

import argparse
import html
import json
import random
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-maze-dungeon-gen"

CARDINALS = [(0, 1), (1, 0), (0, -1), (-1, 0)]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_maze",
        "description": "Generate a deterministic maze using recursive backtracker or randomized Prim algorithm.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {"type": "integer", "description": "Grid width (odd integer >= 5, rounded up if even; default 15)."},
                "height": {"type": "integer", "description": "Grid height (odd integer >= 5, rounded up if even; default 11)."},
                "algorithm": {"type": "string", "enum": ["backtracker", "prim"], "description": "Maze algorithm."},
                "seed": {"type": "integer", "description": "Optional deterministic seed (default 42)."},
            },
        },
    },
    {
        "name": "generate_dungeon",
        "description": "Generate a seeded BSP dungeon map with non-overlapping rooms, corridors, and spawn points.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {"type": "integer", "description": "Dungeon width (default 36)."},
                "height": {"type": "integer", "description": "Dungeon height (default 22)."},
                "depth": {"type": "integer", "description": "BSP split depth (1..5, default 3)."},
                "seed": {"type": "integer", "description": "Optional deterministic seed (default 42)."},
            },
        },
    },
    {
        "name": "solve_grid_path",
        "description": "Compute the shortest BFS path across an ASCII grid map between start and goal coordinates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}, "description": "ASCII map rows ('#' is wall)."},
                "start": {"type": "array", "items": {"type": "integer"}, "description": "[row, col] start coordinate."},
                "goal": {"type": "array", "items": {"type": "integer"}, "description": "[row, col] goal coordinate."},
                "wall_char": {"type": "string", "description": "Wall character (default '#')."},
            },
            "required": ["rows", "start", "goal"],
        },
    },
    {
        "name": "export_map_svg",
        "description": "Export a maze or dungeon map dict (with optional solution path) as standalone zero-CDN SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "map_data": {"type": "object", "description": "Output dict from generate_maze or generate_dungeon."},
                "cell_size": {"type": "integer", "description": "Cell size in px (default 18)."},
                "show_path": {"type": "boolean", "description": "Highlight shortest solution path (default true)."},
                "title": {"type": "string", "description": "Accessible SVG title."},
            },
            "required": ["map_data"],
        },
    },
]


def _odd_dim(val: int, name: str) -> int:
    if val < 5 or val > 61:
        raise ValueError(f"{name} must be between 5 and 61.")
    return val if val % 2 == 1 else val + 1


def solve_grid_path(
    rows: list[str],
    start: list[int] | tuple[int, int],
    goal: list[int] | tuple[int, int],
    wall_char: str = "#",
) -> dict[str, Any]:
    """Solve shortest path across a 2D ASCII grid using breadth-first search."""
    if not rows:
        raise ValueError("rows cannot be empty.")
    height = len(rows)
    width = len(rows[0])
    if any(len(r) != width for r in rows):
        raise ValueError("All grid rows must have equal width.")
    sr, sc = int(start[0]), int(start[1])
    gr, gc = int(goal[0]), int(goal[1])
    if not (0 <= sr < height and 0 <= sc < width and 0 <= gr < height and 0 <= gc < width):
        raise ValueError("start or goal coordinate is out of bounds.")
    if rows[sr][sc] == wall_char or rows[gr][gc] == wall_char:
        return {"solvable": False, "path": [], "distance": None, "visited_count": 0}

    queue: deque[tuple[int, int]] = deque([(sr, sc)])
    parent: dict[tuple[int, int], tuple[int, int] | None] = {(sr, sc): None}
    while queue:
        r, c = queue.popleft()
        if (r, c) == (gr, gc):
            break
        for dr, dc in CARDINALS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < height and 0 <= nc < width and rows[nr][nc] != wall_char and (nr, nc) not in parent:
                parent[(nr, nc)] = (r, c)
                queue.append((nr, nc))

    if (gr, gc) not in parent:
        return {"solvable": False, "path": [], "distance": None, "visited_count": len(parent)}

    path: list[list[int]] = []
    curr: tuple[int, int] | None = (gr, gc)
    while curr is not None:
        path.append([curr[0], curr[1]])
        curr = parent[curr]
    path.reverse()
    return {
        "solvable": True,
        "path": path,
        "distance": len(path) - 1,
        "visited_count": len(parent),
    }


def _overlay_path(rows: list[str], path: list[list[int]], start: list[int], goal: list[int]) -> str:
    grid = [list(r) for r in rows]
    for r, c in path:
        grid[r][c] = "*"
    grid[start[0]][start[1]] = "S"
    grid[goal[0]][goal[1]] = "E"
    return "\n".join("".join(row) for row in grid)


def generate_maze(
    width: int = 15,
    height: int = 11,
    algorithm: str = "backtracker",
    seed: int = 42,
) -> dict[str, Any]:
    """Generate a perfect maze with recursive backtracker or randomized Prim algorithm."""
    w = _odd_dim(width, "width")
    h = _odd_dim(height, "height")
    algo = algorithm.strip().lower()
    if algo not in ("backtracker", "prim"):
        raise ValueError(f"Unsupported algorithm {algorithm!r}. Choose 'backtracker' or 'prim'.")
    rng = random.Random(seed)
    grid = [["#" for _ in range(w)] for _ in range(h)]
    grid[1][1] = "."

    if algo == "backtracker":
        stack = [(1, 1)]
        while stack:
            r, c = stack[-1]
            neighbors = []
            for dr, dc in CARDINALS:
                nr, nc = r + dr * 2, c + dc * 2
                if 1 <= nr < h - 1 and 1 <= nc < w - 1 and grid[nr][nc] == "#":
                    neighbors.append((nr, nc, r + dr, c + dc))
            if neighbors:
                nr, nc, wr, wc = rng.choice(neighbors)
                grid[wr][wc] = "."
                grid[nr][nc] = "."
                stack.append((nr, nc))
            else:
                stack.pop()
    else:
        frontier: list[tuple[int, int, int, int]] = []
        for dr, dc in CARDINALS:
            nr, nc = 1 + dr * 2, 1 + dc * 2
            if 1 <= nr < h - 1 and 1 <= nc < w - 1:
                frontier.append((nr, nc, 1 + dr, 1 + dc))
        while frontier:
            idx = rng.randrange(len(frontier))
            nr, nc, wr, wc = frontier.pop(idx)
            if grid[nr][nc] == "#":
                grid[wr][wc] = "."
                grid[nr][nc] = "."
                for dr, dc in CARDINALS:
                    nnr, nnc = nr + dr * 2, nc + dc * 2
                    if 1 <= nnr < h - 1 and 1 <= nnc < w - 1 and grid[nnr][nnc] == "#":
                        frontier.append((nnr, nnc, nr + dr, nc + dc))

    start = [1, 1]
    goal = [h - 2, w - 2]
    rows = ["".join(r) for r in grid]
    solved = solve_grid_path(rows, start, goal)
    dead_ends = 0
    floor_cells = 0
    for r in range(1, h - 1):
        for c in range(1, w - 1):
            if grid[r][c] == ".":
                floor_cells += 1
                open_nb = sum(1 for dr, dc in CARDINALS if grid[r + dr][c + dc] == ".")
                if open_nb == 1:
                    dead_ends += 1
    return {
        "map_type": "maze",
        "algorithm": algo,
        "seed": seed,
        "width": w,
        "height": h,
        "start": start,
        "goal": goal,
        "floor_cells": floor_cells,
        "dead_ends": dead_ends,
        "solvable": solved["solvable"],
        "solution_length": solved["distance"],
        "solution_path": solved["path"],
        "rows": rows,
        "ascii_map": "\n".join(rows),
        "ascii_solved": _overlay_path(rows, solved["path"], start, goal),
    }


def _split_bsp(
    rect: tuple[int, int, int, int],
    depth: int,
    rng: random.Random,
    leaves: list[tuple[int, int, int, int]],
) -> None:
    x, y, w, h = rect
    if depth <= 0 or (w < 12 and h < 10):
        leaves.append(rect)
        return
    split_h = h > w if abs(h - w) > 2 else (rng.random() < 0.5)
    if split_h and h >= 10:
        cut = rng.randint(5, h - 5)
        _split_bsp((x, y, w, cut), depth - 1, rng, leaves)
        _split_bsp((x, y + cut, w, h - cut), depth - 1, rng, leaves)
    elif w >= 12:
        cut = rng.randint(6, w - 6)
        _split_bsp((x, y, cut, h), depth - 1, rng, leaves)
        _split_bsp((x + cut, y, w - cut, h), depth - 1, rng, leaves)
    else:
        leaves.append(rect)


def _carve_corridor(grid: list[list[str]], p1: tuple[int, int], p2: tuple[int, int], rng: random.Random) -> None:
    r1, c1 = p1
    r2, c2 = p2
    if rng.random() < 0.5:
        for c in range(min(c1, c2), max(c1, c2) + 1):
            grid[r1][c] = "."
        for r in range(min(r1, r2), max(r1, r2) + 1):
            grid[r][c2] = "."
    else:
        for r in range(min(r1, r2), max(r1, r2) + 1):
            grid[r][c1] = "."
        for c in range(min(c1, c2), max(c1, c2) + 1):
            grid[r2][c] = "."


def generate_dungeon(
    width: int = 36,
    height: int = 22,
    depth: int = 3,
    seed: int = 42,
) -> dict[str, Any]:
    """Generate a BSP room-and-corridor dungeon with guaranteed connectivity."""
    if width < 16 or width > 80 or height < 12 or height > 60:
        raise ValueError("Dungeon width must be 16..80 and height 12..60.")
    if depth < 1 or depth > 5:
        raise ValueError("depth must be between 1 and 5.")
    rng = random.Random(seed)
    grid = [["#" for _ in range(width)] for _ in range(height)]
    leaves: list[tuple[int, int, int, int]] = []
    _split_bsp((1, 1, width - 2, height - 2), depth, rng, leaves)

    rooms: list[dict[str, Any]] = []
    centers: list[tuple[int, int]] = []
    for idx, (lx, ly, lw, lh) in enumerate(leaves):
        rw = rng.randint(min(4, lw - 2), max(4, lw - 2))
        rh = rng.randint(min(3, lh - 2), max(3, lh - 2))
        rx = rng.randint(lx + 1, max(lx + 1, lx + lw - rw - 1))
        ry = rng.randint(ly + 1, max(ly + 1, ly + lh - rh - 1))
        for r in range(ry, ry + rh):
            for c in range(rx, rx + rw):
                grid[r][c] = "."
        center = (ry + rh // 2, rx + rw // 2)
        centers.append(center)
        rooms.append({"id": idx + 1, "x": rx, "y": ry, "w": rw, "h": rh, "center": [center[0], center[1]]})

    # Connect room centers in sequence to guarantee full graph connectivity.
    for i in range(1, len(centers)):
        _carve_corridor(grid, centers[i - 1], centers[i], rng)

    start = list(centers[0])
    goal = list(centers[-1])
    rows = ["".join(r) for r in grid]
    solved = solve_grid_path(rows, start, goal)
    floor_cells = sum(1 for r in grid for cell in r if cell == ".")
    return {
        "map_type": "dungeon",
        "seed": seed,
        "width": width,
        "height": height,
        "depth": depth,
        "room_count": len(rooms),
        "rooms": rooms,
        "start": start,
        "goal": goal,
        "floor_cells": floor_cells,
        "solvable": solved["solvable"],
        "solution_length": solved["distance"],
        "solution_path": solved["path"],
        "rows": rows,
        "ascii_map": "\n".join(rows),
        "ascii_solved": _overlay_path(rows, solved["path"], start, goal),
    }


def export_map_svg(
    map_data: dict[str, Any],
    cell_size: int = 18,
    show_path: bool = True,
    title: str = "Procedural Map",
) -> dict[str, Any]:
    """Render a maze or dungeon map into a standalone zero-CDN SVG string."""
    rows = list(map_data.get("rows", []))
    if not rows:
        raise ValueError("map_data.rows cannot be empty.")
    if cell_size < 4 or cell_size > 48:
        raise ValueError("cell_size must be between 4 and 48.")
    h = len(rows)
    w = len(rows[0])
    svg_w = w * cell_size
    svg_h = h * cell_size
    parts = [f'<rect width="{svg_w}" height="{svg_h}" fill="#1e293b"/>']
    for r in range(h):
        for c in range(w):
            if rows[r][c] != "#":
                parts.append(
                    f'<rect x="{c * cell_size}" y="{r * cell_size}" width="{cell_size}" height="{cell_size}" fill="#f1f5f9"/>'
                )
    if show_path and map_data.get("solution_path"):
        pts = " ".join(
            f"{c * cell_size + cell_size / 2:.1f},{r * cell_size + cell_size / 2:.1f}"
            for r, c in map_data["solution_path"]
        )
        parts.append(
            f'<polyline points="{pts}" fill="none" stroke="#2563eb" stroke-width="{max(2, cell_size * 0.28):.1f}" stroke-linecap="round" stroke-linejoin="round"/>'
        )
    start = map_data.get("start")
    goal = map_data.get("goal")
    if start:
        parts.append(
            f'<circle cx="{start[1] * cell_size + cell_size / 2:.1f}" cy="{start[0] * cell_size + cell_size / 2:.1f}" r="{cell_size * 0.32:.1f}" fill="#16a34a"/>'
        )
    if goal:
        parts.append(
            f'<circle cx="{goal[1] * cell_size + cell_size / 2:.1f}" cy="{goal[0] * cell_size + cell_size / 2:.1f}" r="{cell_size * 0.32:.1f}" fill="#dc2626"/>'
        )
    label = html.escape(title, quote=True)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" '
        f'viewBox="0 0 {svg_w} {svg_h}" role="img" aria-label="{label}">'
        + "".join(parts)
        + "</svg>"
    )
    return {"title": title, "width_px": svg_w, "height_px": svg_h, "zero_cdn": True, "svg": svg}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding maze/dungeon function."""
    args = arguments or {}
    if name == "generate_maze":
        return generate_maze(
            width=int(args.get("width", 15)),
            height=int(args.get("height", 11)),
            algorithm=str(args.get("algorithm", "backtracker")),
            seed=int(args.get("seed", 42)),
        )
    if name == "generate_dungeon":
        return generate_dungeon(
            width=int(args.get("width", 36)),
            height=int(args.get("height", 22)),
            depth=int(args.get("depth", 3)),
            seed=int(args.get("seed", 42)),
        )
    if name == "solve_grid_path":
        return solve_grid_path(
            rows=list(args["rows"]),
            start=list(args["start"]),
            goal=list(args["goal"]),
            wall_char=str(args.get("wall_char", "#")),
        )
    if name == "export_map_svg":
        return export_map_svg(
            map_data=dict(args["map_data"]),
            cell_size=int(args.get("cell_size", 18)),
            show_path=bool(args.get("show_path", True)),
            title=str(args.get("title", "Procedural Map")),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Procedural Maze & Dungeon Map Forge CLI")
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
