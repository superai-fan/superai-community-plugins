"""Pure-Python axial/cube hexagonal grid geometry, LOS raycast, terrain-weighted A* pathfinding, and SVG exporter."""

from __future__ import annotations

import argparse
import heapq
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-mines-hex-grid"

HEX_DIRS: tuple[tuple[int, int], ...] = ((1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1))

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "hex_geometry_query",
        "description": "Compute hex coordinate conversions, distance, neighbors, ring, or spiral cells.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": ["convert", "distance", "neighbors", "ring", "spiral"]},
                "center": {"type": "array", "items": {"type": "integer"}, "description": "Axial [q, r]."},
                "target": {"type": "array", "items": {"type": "integer"}, "description": "Target axial [q, r] for distance."},
                "radius": {"type": "integer", "description": "Radius for ring/spiral queries."},
            },
            "required": ["op", "center"],
        },
    },
    {
        "name": "hex_line_of_sight",
        "description": "Trace a hex line between two axial tiles and check whether obstacles block line-of-sight.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start": {"type": "array", "items": {"type": "integer"}},
                "goal": {"type": "array", "items": {"type": "integer"}},
                "obstacles": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
            },
            "required": ["start", "goal"],
        },
    },
    {
        "name": "hex_astar_path",
        "description": "Find the minimum-cost A* path across a hex map with terrain costs and impassable obstacles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "radius": {"type": "integer", "description": "Hex map radius around (0,0) (default 3)."},
                "start": {"type": "array", "items": {"type": "integer"}},
                "goal": {"type": "array", "items": {"type": "integer"}},
                "obstacles": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
                "costs": {"type": "object", "description": "Map 'q,r' -> movement cost float (>= 1.0)."},
            },
            "required": ["start", "goal"],
        },
    },
    {
        "name": "export_hex_svg",
        "description": "Render a pointy-top hex map with obstacles, terrain weights, and optional path as zero-CDN SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "radius": {"type": "integer", "description": "Hex map radius (default 3)."},
                "hex_size": {"type": "number", "description": "Hex outer radius in px (default 28)."},
                "obstacles": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
                "path": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
                "title": {"type": "string"},
            },
        },
    },
]


def _hex_dist(a: tuple[int, int], b: tuple[int, int]) -> int:
    dq = a[0] - b[0]
    dr = a[1] - b[1]
    ds = (-a[0] - a[1]) - (-b[0] - b[1])
    return (abs(dq) + abs(dr) + abs(ds)) // 2


def _axial_to_cube(q: int, r: int) -> tuple[int, int, int]:
    return q, r, -q - r


def _axial_to_oddr(q: int, r: int) -> tuple[int, int]:
    col = q + (r - (r & 1)) // 2
    return col, r


def _cube_round(fx: float, fy: float, fz: float) -> tuple[int, int, int]:
    rx, ry, rz = round(fx), round(fy), round(fz)
    dx, dy, dz = abs(rx - fx), abs(ry - fy), abs(rz - fz)
    if dx > dy and dx > dz:
        rx = -ry - rz
    elif dy > dz:
        ry = -rx - rz
    else:
        rz = -rx - ry
    return int(rx), int(ry), int(rz)


def _hex_ring(center: tuple[int, int], radius: int) -> list[tuple[int, int]]:
    if radius == 0:
        return [center]
    cq, cr = center
    q = cq + HEX_DIRS[4][0] * radius
    r = cr + HEX_DIRS[4][1] * radius
    out: list[tuple[int, int]] = []
    for dq, dr in HEX_DIRS:
        for _ in range(radius):
            out.append((q, r))
            q += dq
            r += dr
    return out


def hex_geometry_query(
    op: str,
    center: list[int] | tuple[int, int],
    target: list[int] | tuple[int, int] | None = None,
    radius: int = 1,
) -> dict[str, Any]:
    """Run hex coordinate conversions, distance, neighbors, ring, or spiral queries."""
    cq, cr = int(center[0]), int(center[1])
    mode = op.strip().lower()
    if mode == "convert":
        cx, cy, cz = _axial_to_cube(cq, cr)
        oc, orow = _axial_to_oddr(cq, cr)
        return {"axial": [cq, cr], "cube": [cx, cy, cz], "offset_odd_r": [oc, orow]}
    if mode == "distance":
        if target is None:
            raise ValueError("target is required for distance query.")
        tq, tr = int(target[0]), int(target[1])
        return {"from": [cq, cr], "to": [tq, tr], "distance": _hex_dist((cq, cr), (tq, tr))}
    if mode == "neighbors":
        return {"center": [cq, cr], "neighbors": [[cq + dq, cr + dr] for dq, dr in HEX_DIRS]}
    if mode == "ring":
        if radius < 0 or radius > 15:
            raise ValueError("radius must be between 0 and 15.")
        ring = _hex_ring((cq, cr), radius)
        return {"center": [cq, cr], "radius": radius, "count": len(ring), "cells": [list(p) for p in ring]}
    if mode == "spiral":
        if radius < 0 or radius > 10:
            raise ValueError("radius must be between 0 and 10.")
        cells: list[tuple[int, int]] = []
        for k in range(radius + 1):
            cells.extend(_hex_ring((cq, cr), k))
        return {"center": [cq, cr], "radius": radius, "count": len(cells), "cells": [list(p) for p in cells]}
    raise ValueError(f"Unsupported op {op!r}.")


def hex_line_of_sight(
    start: list[int] | tuple[int, int],
    goal: list[int] | tuple[int, int],
    obstacles: list[list[int]] | None = None,
) -> dict[str, Any]:
    """Trace cube-interpolated hex line and detect obstacle blocking."""
    a = (int(start[0]), int(start[1]))
    b = (int(goal[0]), int(goal[1]))
    dist = _hex_dist(a, b)
    blocked_set = {(int(o[0]), int(o[1])) for o in (obstacles or [])}
    ax, ay, az = _axial_to_cube(*a)
    bx, by, bz = _axial_to_cube(*b)
    # Tiny nudge avoids ambiguous rounding directly on edge boundaries.
    line: list[list[int]] = []
    blocker: list[int] | None = None
    if dist == 0:
        line = [[a[0], a[1]]]
    else:
        for i in range(dist + 1):
            t = i / dist
            fx = (ax + 1e-6) + ((bx - ax) * t)
            fy = (ay + 2e-6) + ((by - ay) * t)
            fz = (az - 3e-6) + ((bz - az) * t)
            rq, rr, _ = _cube_round(fx, fy, fz)
            line.append([rq, rr])
            if 0 < i < dist and (rq, rr) in blocked_set and blocker is None:
                blocker = [rq, rr]
    return {
        "start": [a[0], a[1]],
        "goal": [b[0], b[1]],
        "distance": dist,
        "line": line,
        "clear": blocker is None,
        "blocked_by": blocker,
    }


def hex_astar_path(
    start: list[int] | tuple[int, int],
    goal: list[int] | tuple[int, int],
    radius: int = 3,
    obstacles: list[list[int]] | None = None,
    costs: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Run terrain-weighted A* pathfinding across a hex grid of given radius."""
    if radius < 1 or radius > 12:
        raise ValueError("radius must be between 1 and 12.")
    src = (int(start[0]), int(start[1]))
    dst = (int(goal[0]), int(goal[1]))
    origin = (0, 0)
    if _hex_dist(origin, src) > radius or _hex_dist(origin, dst) > radius:
        raise ValueError("start or goal lies outside the hex map radius.")
    walls = {(int(o[0]), int(o[1])) for o in (obstacles or [])}
    cost_map: dict[tuple[int, int], float] = {}
    for k, v in (costs or {}).items():
        parts = k.split(",")
        if len(parts) == 2:
            val = float(v)
            if val < 1.0:
                raise ValueError("Terrain movement cost must be >= 1.0.")
            cost_map[(int(parts[0]), int(parts[1]))] = val

    if src in walls or dst in walls:
        return {"reachable": False, "path": [], "total_cost": None, "steps": None}

    heap: list[tuple[float, float, tuple[int, int]]] = [(float(_hex_dist(src, dst)), 0.0, src)]
    came_from: dict[tuple[int, int], tuple[int, int] | None] = {src: None}
    g_score: dict[tuple[int, int], float] = {src: 0.0}

    while heap:
        _, g_curr, curr = heapq.heappop(heap)
        if curr == dst:
            path: list[list[int]] = []
            node: tuple[int, int] | None = dst
            while node is not None:
                path.append([node[0], node[1]])
                node = came_from[node]
            path.reverse()
            return {
                "reachable": True,
                "path": path,
                "steps": len(path) - 1,
                "total_cost": round(g_curr, 3),
                "visited_count": len(came_from),
            }
        for dq, dr in HEX_DIRS:
            nxt = (curr[0] + dq, curr[1] + dr)
            if _hex_dist(origin, nxt) > radius or nxt in walls:
                continue
            step_cost = cost_map.get(nxt, 1.0)
            tentative = g_curr + step_cost
            if tentative < g_score.get(nxt, float("inf")):
                g_score[nxt] = tentative
                came_from[nxt] = curr
                f_score = tentative + _hex_dist(nxt, dst)
                heapq.heappush(heap, (f_score, tentative, nxt))

    return {"reachable": False, "path": [], "total_cost": None, "steps": None, "visited_count": len(came_from)}


def _axial_to_pixel(q: int, r: int, size: float) -> tuple[float, float]:
    x = size * math.sqrt(3.0) * (q + r / 2.0)
    y = size * 1.5 * r
    return x, y


def export_hex_svg(
    radius: int = 3,
    hex_size: float = 28.0,
    obstacles: list[list[int]] | None = None,
    path: list[list[int]] | None = None,
    title: str = "Hex Tactical Map",
) -> dict[str, Any]:
    """Render a pointy-top hex map with optional obstacles and path overlay as zero-CDN SVG."""
    if radius < 1 or radius > 10:
        raise ValueError("radius must be between 1 and 10.")
    walls = {(int(o[0]), int(o[1])) for o in (obstacles or [])}
    path_set = {(int(p[0]), int(p[1])) for p in (path or [])}
    cells = [p for k in range(radius + 1) for p in _hex_ring((0, 0), k)]
    centers = {c: _axial_to_pixel(c[0], c[1], hex_size) for c in cells}
    xs = [pt[0] for pt in centers.values()]
    ys = [pt[1] for pt in centers.values()]
    pad = hex_size + 12.0
    min_x, max_x = min(xs) - pad, max(xs) + pad
    min_y, max_y = min(ys) - pad, max(ys) + pad
    svg_w = round(max_x - min_x, 1)
    svg_h = round(max_y - min_y, 1)

    polys: list[str] = [f'<rect width="{svg_w}" height="{svg_h}" fill="#f8fafc"/>']
    for q, r in cells:
        cx, cy = centers[(q, r)]
        cx -= min_x
        cy -= min_y
        corners = []
        for i in range(6):
            ang = math.radians(60 * i - 30)
            corners.append(f"{cx + hex_size * math.cos(ang):.1f},{cy + hex_size * math.sin(ang):.1f}")
        if (q, r) in walls:
            fill = "#334155"
        elif (q, r) in path_set:
            fill = "#bfdbfe"
        else:
            fill = "#e2e8f0"
        polys.append(f'<polygon points="{" ".join(corners)}" fill="{fill}" stroke="#64748b" stroke-width="1.2"/>')
    if path and len(path) >= 2:
        pts = " ".join(f"{centers[(int(p[0]), int(p[1]))][0] - min_x:.1f},{centers[(int(p[0]), int(p[1]))][1] - min_y:.1f}" for p in path if (int(p[0]), int(p[1])) in centers)
        polys.append(f'<polyline points="{pts}" fill="none" stroke="#2563eb" stroke-width="3" stroke-linecap="round"/>')

    label = html.escape(title, quote=True)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" '
        f'viewBox="0 0 {svg_w} {svg_h}" role="img" aria-label="{label}">'
        + "".join(polys)
        + "</svg>"
    )
    return {"title": title, "cell_count": len(cells), "zero_cdn": True, "svg": svg}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding hex grid function."""
    args = arguments or {}
    if name == "hex_geometry_query":
        return hex_geometry_query(
            op=str(args["op"]),
            center=list(args["center"]),
            target=args.get("target"),
            radius=int(args.get("radius", 1)),
        )
    if name == "hex_line_of_sight":
        return hex_line_of_sight(
            start=list(args["start"]),
            goal=list(args["goal"]),
            obstacles=args.get("obstacles"),
        )
    if name == "hex_astar_path":
        return hex_astar_path(
            start=list(args["start"]),
            goal=list(args["goal"]),
            radius=int(args.get("radius", 3)),
            obstacles=args.get("obstacles"),
            costs=args.get("costs"),
        )
    if name == "export_hex_svg":
        return export_hex_svg(
            radius=int(args.get("radius", 3)),
            hex_size=float(args.get("hex_size", 28.0)),
            obstacles=args.get("obstacles"),
            path=args.get("path"),
            title=str(args.get("title", "Hex Tactical Map")),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Hexagonal Grid Coordinates & Pathfinding Lab CLI")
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
