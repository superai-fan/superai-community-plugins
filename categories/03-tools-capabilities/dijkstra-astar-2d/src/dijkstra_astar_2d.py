"""Pure-Python 2D grid pathfinding engine (A*, Dijkstra, BFS, smoothing, SVG)."""

from __future__ import annotations

import argparse
import heapq
import json
import math
import sys
from collections import deque
from typing import Any, Sequence

PLUGIN_ID = "superai-dijkstra-astar-2d"

Coord = tuple[int, int]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "find_path",
        "description": "Find shortest path on a 2D grid using A*, Dijkstra, or BFS.",
        "input_schema": {
            "type": "object",
            "properties": {
                "grid": {"type": "array", "description": "2D array (0=open, 1=wall) or weights."},
                "start": {"type": "array", "description": "[row, col]."},
                "goal": {"type": "array", "description": "[row, col]."},
                "algorithm": {"type": "string", "enum": ["astar", "dijkstra", "bfs"], "default": "astar"},
                "heuristic": {"type": "string", "enum": ["manhattan", "octile", "euclidean"], "default": "manhattan"},
                "allow_diagonal": {"type": "boolean", "default": False},
                "weighted": {"type": "boolean", "default": False},
                "include_ascii": {"type": "boolean", "default": False},
            },
            "required": ["grid", "start", "goal"],
        },
    },
    {
        "name": "compare_algorithms",
        "description": "Compare expanded nodes, cost, and steps of A*, Dijkstra, and BFS.",
        "input_schema": {
            "type": "object",
            "properties": {
                "grid": {"type": "array"},
                "start": {"type": "array"},
                "goal": {"type": "array"},
                "allow_diagonal": {"type": "boolean", "default": False},
                "weighted": {"type": "boolean", "default": False},
            },
            "required": ["grid", "start", "goal"],
        },
    },
    {
        "name": "smooth_path",
        "description": "Shorten a grid path using Bresenham line-of-sight checks.",
        "input_schema": {
            "type": "object",
            "properties": {
                "grid": {"type": "array"},
                "path": {"type": "array"},
                "weighted": {"type": "boolean", "default": False},
            },
            "required": ["grid", "path"],
        },
    },
    {
        "name": "render_preview",
        "description": "Render ASCII map and script-free SVG preview for a grid and path.",
        "input_schema": {
            "type": "object",
            "properties": {
                "grid": {"type": "array"},
                "path": {"type": "array", "default": []},
                "start": {"type": "array"},
                "goal": {"type": "array"},
                "cell_size": {"type": "integer", "default": 24},
                "weighted": {"type": "boolean", "default": False},
            },
            "required": ["grid"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_grid(raw: Any, weighted: bool = False) -> tuple[list[list[float]], int, int]:
    if not isinstance(raw, list) or not raw or not all(isinstance(r, list) for r in raw):
        raise ValueError("grid must be a non-empty 2D list")
    rows = len(raw)
    cols = len(raw[0])
    if cols == 0 or any(len(r) != cols for r in raw):
        raise ValueError("grid rows must have equal positive length")
    parsed: list[list[float]] = []
    for i, row in enumerate(raw):
        out_r: list[float] = []
        for j, cell in enumerate(row):
            if isinstance(cell, bool):
                out_r.append(math.inf if (cell and not weighted) else float(cell))
            elif isinstance(cell, (int, float)):
                fv = float(cell)
                if weighted:
                    if fv < 0:
                        out_r.append(math.inf)
                    elif fv == 0:
                        out_r.append(math.inf)
                    else:
                        out_r.append(fv)
                else:
                    out_r.append(math.inf if fv != 0 else 1.0)
            else:
                raise ValueError(f"grid[{i}][{j}] must be numeric")
        parsed.append(out_r)
    return parsed, rows, cols


def _parse_coord(raw: Any, rows: int, cols: int, label: str) -> Coord:
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        raise ValueError(f"{label} must be [row, col]")
    r, c = raw
    if isinstance(r, bool) or isinstance(c, bool) or not isinstance(r, int) or not isinstance(c, int):
        raise ValueError(f"{label} indices must be integers")
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(f"{label} ({r}, {c}) out of bounds for {rows}x{cols} grid")
    return (r, c)


def _heuristic_fn(name: str, a: Coord, b: Coord) -> float:
    dr = abs(a[0] - b[0])
    dc = abs(a[1] - b[1])
    if name == "manhattan":
        return float(dr + dc)
    if name == "euclidean":
        return math.hypot(dr, dc)
    if name == "octile":
        return (dr + dc) + (math.sqrt(2.0) - 2.0) * min(dr, dc)
    raise ValueError("heuristic must be 'manhattan', 'octile', or 'euclidean'")


def _neighbors(grid: list[list[float]], rows: int, cols: int, cur: Coord, allow_diag: bool) -> list[tuple[Coord, float]]:
    r, c = cur
    dirs = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0)]
    out: list[tuple[Coord, float]] = []
    for dr, dc, base_cost in dirs:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and math.isfinite(grid[nr][nc]):
            out.append(((nr, nc), base_cost * grid[nr][nc]))
    if allow_diag:
        for dr, dc in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and math.isfinite(grid[nr][nc]):
                # Prevent diagonal corner cutting through walls
                if math.isfinite(grid[r + dr][c]) and math.isfinite(grid[r][c + dc]):
                    out.append(((nr, nc), math.sqrt(2.0) * grid[nr][nc]))
    return out


def _reconstruct(came_from: dict[Coord, Coord], start: Coord, goal: Coord) -> list[Coord]:
    path = [goal]
    cur = goal
    while cur != start:
        cur = came_from[cur]
        path.append(cur)
    path.reverse()
    return path


def _search(
    grid: list[list[float]],
    rows: int,
    cols: int,
    start: Coord,
    goal: Coord,
    algorithm: str,
    heuristic: str,
    allow_diag: bool,
) -> dict[str, Any]:
    if not math.isfinite(grid[start[0]][start[1]]):
        raise ValueError("start cell is blocked")
    if not math.isfinite(grid[goal[0]][goal[1]]):
        raise ValueError("goal cell is blocked")

    if algorithm == "bfs":
        q: deque[Coord] = deque([start])
        came_from: dict[Coord, Coord] = {}
        seen: set[Coord] = {start}
        expanded = 0
        while q:
            cur = q.popleft()
            expanded += 1
            if cur == goal:
                path = _reconstruct(came_from, start, goal)
                cost = sum(
                    (math.sqrt(2.0) if (path[i][0] != path[i - 1][0] and path[i][1] != path[i - 1][1]) else 1.0)
                    * grid[path[i][0]][path[i][1]]
                    for i in range(1, len(path))
                )
                return {"found": True, "path": [list(p) for p in path], "steps": len(path) - 1, "cost": round(cost, 6), "expanded": expanded}
            for nxt, _ in _neighbors(grid, rows, cols, cur, allow_diag):
                if nxt not in seen:
                    seen.add(nxt)
                    came_from[nxt] = cur
                    q.append(nxt)
        return {"found": False, "path": [], "steps": 0, "cost": None, "expanded": expanded}

    use_h = algorithm == "astar"
    heap: list[tuple[float, float, Coord]] = []
    h0 = _heuristic_fn(heuristic, start, goal) if use_h else 0.0
    heapq.heappush(heap, (h0, 0.0, start))
    g_score: dict[Coord, float] = {start: 0.0}
    came_from = {}
    closed: set[Coord] = set()
    expanded = 0

    while heap:
        _, g_cur, cur = heapq.heappop(heap)
        if cur in closed:
            continue
        closed.add(cur)
        expanded += 1
        if cur == goal:
            path = _reconstruct(came_from, start, goal)
            return {"found": True, "path": [list(p) for p in path], "steps": len(path) - 1, "cost": round(g_cur, 6), "expanded": expanded}
        for nxt, step_cost in _neighbors(grid, rows, cols, cur, allow_diag):
            if nxt in closed:
                continue
            cand = g_cur + step_cost
            if cand < g_score.get(nxt, math.inf):
                g_score[nxt] = cand
                came_from[nxt] = cur
                h_val = _heuristic_fn(heuristic, nxt, goal) if use_h else 0.0
                heapq.heappush(heap, (cand + h_val, cand, nxt))

    return {"found": False, "path": [], "steps": 0, "cost": None, "expanded": expanded}


def _line_of_sight(grid: list[list[float]], a: Coord, b: Coord) -> bool:
    r0, c0 = a
    r1, c1 = b
    dr = abs(r1 - r0)
    dc = abs(c1 - c0)
    sr = 1 if r1 > r0 else -1
    sc = 1 if c1 > c0 else -1
    err = dr - dc
    r, c = r0, c0
    while True:
        if not math.isfinite(grid[r][c]):
            return False
        if (r, c) == (r1, c1):
            return True
        e2 = 2 * err
        if e2 > -dc:
            err -= dc
            r += sr
        if e2 < dr:
            err += dr
            c += sc


def _render_ascii(grid: list[list[float]], path: Sequence[Coord], start: Coord | None, goal: Coord | None) -> str:
    path_set = set(path)
    lines: list[str] = []
    for r, row in enumerate(grid):
        chars = []
        for c, cell in enumerate(row):
            pos = (r, c)
            if pos == start:
                chars.append("S")
            elif pos == goal:
                chars.append("G")
            elif not math.isfinite(cell):
                chars.append("#")
            elif pos in path_set:
                chars.append("*")
            else:
                chars.append(".")
        lines.append("".join(chars))
    return "\n".join(lines)


def _render_svg(grid: list[list[float]], path: Sequence[Coord], start: Coord | None, goal: Coord | None, cell_size: int) -> str:
    rows, cols = len(grid), len(grid[0])
    w, h = cols * cell_size, rows * cell_size
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img">']
    for r in range(rows):
        for c in range(cols):
            fill = "#1e293b" if not math.isfinite(grid[r][c]) else "#f8fafc"
            parts.append(
                f'<rect x="{c * cell_size}" y="{r * cell_size}" width="{cell_size}" height="{cell_size}" fill="{fill}" stroke="#cbd5e1" stroke-width="0.5"/>'
            )
    if len(path) >= 2:
        pts = " ".join(
            f"{c * cell_size + cell_size / 2:.1f},{r * cell_size + cell_size / 2:.1f}"
            for r, c in path
        )
        parts.append(f'<polyline points="{pts}" fill="none" stroke="#2563eb" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>')
    if start is not None:
        parts.append(f'<circle cx="{start[1] * cell_size + cell_size / 2:.1f}" cy="{start[0] * cell_size + cell_size / 2:.1f}" r="{cell_size * 0.3:.1f}" fill="#16a34a"/>')
    if goal is not None:
        parts.append(f'<circle cx="{goal[1] * cell_size + cell_size / 2:.1f}" cy="{goal[0] * cell_size + cell_size / 2:.1f}" r="{cell_size * 0.3:.1f}" fill="#dc2626"/>')
    parts.append("</svg>")
    return "".join(parts)


def _tool_find_path(args: dict[str, Any]) -> dict[str, Any]:
    weighted = bool(args.get("weighted", False))
    allow_diag = bool(args.get("allow_diagonal", False))
    algo = str(args.get("algorithm", "astar"))
    if algo not in {"astar", "dijkstra", "bfs"}:
        raise ValueError("algorithm must be 'astar', 'dijkstra', or 'bfs'")
    heur = str(args.get("heuristic", "octile" if allow_diag else "manhattan"))
    grid, rows, cols = _parse_grid(args.get("grid"), weighted=weighted)
    start = _parse_coord(args.get("start"), rows, cols, "start")
    goal = _parse_coord(args.get("goal"), rows, cols, "goal")

    res = _search(grid, rows, cols, start, goal, algo, heur, allow_diag)
    res["algorithm"] = algo
    res["heuristic"] = heur if algo == "astar" else None
    if args.get("include_ascii", False):
        coords = [(p[0], p[1]) for p in res["path"]]
        res["ascii"] = _render_ascii(grid, coords, start, goal)
    return res


def _tool_compare(args: dict[str, Any]) -> dict[str, Any]:
    weighted = bool(args.get("weighted", False))
    allow_diag = bool(args.get("allow_diagonal", False))
    grid, rows, cols = _parse_grid(args.get("grid"), weighted=weighted)
    start = _parse_coord(args.get("start"), rows, cols, "start")
    goal = _parse_coord(args.get("goal"), rows, cols, "goal")
    heur = "octile" if allow_diag else "manhattan"
    comparison: dict[str, Any] = {}
    for algo in ("astar", "dijkstra", "bfs"):
        r = _search(grid, rows, cols, start, goal, algo, heur, allow_diag)
        comparison[algo] = {
            "found": r["found"],
            "steps": r["steps"],
            "cost": r["cost"],
            "expanded": r["expanded"],
        }
    return {"grid_size": [rows, cols], "allow_diagonal": allow_diag, "comparison": comparison}


def _tool_smooth(args: dict[str, Any]) -> dict[str, Any]:
    weighted = bool(args.get("weighted", False))
    grid, rows, cols = _parse_grid(args.get("grid"), weighted=weighted)
    raw_path = args.get("path")
    if not isinstance(raw_path, list) or len(raw_path) < 2:
        raise ValueError("path must contain at least 2 [row, col] coordinates")
    path = [_parse_coord(p, rows, cols, f"path[{i}]") for i, p in enumerate(raw_path)]
    smoothed = [path[0]]
    anchor = 0
    while anchor < len(path) - 1:
        furthest = anchor + 1
        for cand in range(len(path) - 1, anchor + 1, -1):
            if _line_of_sight(grid, path[anchor], path[cand]):
                furthest = cand
                break
        smoothed.append(path[furthest])
        anchor = furthest
    return {
        "original_waypoints": len(path),
        "smoothed_waypoints": len(smoothed),
        "smoothed_path": [list(p) for p in smoothed],
        "reduction_ratio": round(1.0 - len(smoothed) / len(path), 6),
    }


def _tool_render(args: dict[str, Any]) -> dict[str, Any]:
    weighted = bool(args.get("weighted", False))
    cell_size = int(args.get("cell_size", 24))
    if cell_size < 4 or cell_size > 128:
        raise ValueError("cell_size must be between 4 and 128")
    grid, rows, cols = _parse_grid(args.get("grid"), weighted=weighted)
    raw_path = args.get("path", [])
    path = [_parse_coord(p, rows, cols, f"path[{i}]") for i, p in enumerate(raw_path)]
    start = _parse_coord(args["start"], rows, cols, "start") if args.get("start") is not None else (path[0] if path else None)
    goal = _parse_coord(args["goal"], rows, cols, "goal") if args.get("goal") is not None else (path[-1] if path else None)
    return {
        "grid_size": [rows, cols],
        "ascii": _render_ascii(grid, path, start, goal),
        "svg": _render_svg(grid, path, start, goal, cell_size),
    }


_DISPATCH = {
    "find_path": _tool_find_path,
    "compare_algorithms": _tool_compare,
    "smooth_path": _tool_smooth,
    "render_preview": _tool_render,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return the standard SuperAI envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return _err(str(name), f"Unknown tool: {name}")
    if args is not None and not isinstance(args, dict):
        return _err(name, "args must be a JSON object")
    try:
        return _ok(name, handler(args or {}))
    except (ValueError, TypeError) as exc:
        return _err(name, str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="dijkstra_astar_2d")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps(_err(parsed.tool, f"Invalid JSON args: {exc}"), ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
