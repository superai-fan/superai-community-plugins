"""Pure-Python Bowyer-Watson 2D Delaunay triangulation toolkit."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from typing import Any, Sequence

PLUGIN_ID = "superai-delaunay-tri-2d"
DEFAULT_EPS = 1e-9

Point = tuple[float, float]
Tri = tuple[int, int, int]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "triangulate",
        "description": "Compute 2D Delaunay triangulation via Bowyer-Watson algorithm.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array", "description": "List of [x, y] coordinate pairs."},
                "eps": {"type": "number", "default": DEFAULT_EPS},
            },
            "required": ["points"],
        },
    },
    {
        "name": "circumcircles",
        "description": "Compute circumcenters, radii, and empty-circumcircle verification.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array", "description": "List of [x, y] coordinate pairs."},
                "eps": {"type": "number", "default": DEFAULT_EPS},
            },
            "required": ["points"],
        },
    },
    {
        "name": "mesh_quality",
        "description": "Evaluate triangle angles, areas, aspect ratios, and radius ratios.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array", "description": "List of [x, y] coordinate pairs."},
                "eps": {"type": "number", "default": DEFAULT_EPS},
            },
            "required": ["points"],
        },
    },
    {
        "name": "locate_point",
        "description": "Locate query points in the Delaunay mesh using barycentric coordinates.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array", "description": "Mesh site [x, y] coordinates."},
                "queries": {"type": "array", "description": "Query [x, y] points."},
                "eps": {"type": "number", "default": DEFAULT_EPS},
            },
            "required": ["points", "queries"],
        },
    },
    {
        "name": "export_svg_mesh",
        "description": "Emit SVG-ready triangle polygon strings, edges, and viewBox coordinates.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array", "description": "List of [x, y] coordinate pairs."},
                "width": {"type": "number", "default": 400.0},
                "height": {"type": "number", "default": 300.0},
                "padding": {"type": "number", "default": 20.0},
                "eps": {"type": "number", "default": DEFAULT_EPS},
            },
            "required": ["points"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_eps(value: Any) -> float:
    if value is None:
        return DEFAULT_EPS
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("eps must be a positive number")
    eps = float(value)
    if not math.isfinite(eps) or eps <= 0:
        raise ValueError("eps must be finite and > 0")
    return eps


def _parse_points(raw: Any, min_count: int = 3, label: str = "points") -> list[Point]:
    if not isinstance(raw, list) or len(raw) < min_count:
        raise ValueError(f"{label} must be a list of at least {min_count} [x, y] points")
    pts: list[Point] = []
    for idx, item in enumerate(raw):
        if isinstance(item, dict) and "x" in item and "y" in item:
            xv, yv = item["x"], item["y"]
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            xv, yv = item[0], item[1]
        else:
            raise ValueError(f"{label}[{idx}] must be [x, y] or {{'x': x, 'y': y}}")
        if isinstance(xv, bool) or isinstance(yv, bool):
            raise ValueError(f"{label}[{idx}] coordinates must be numeric")
        if not isinstance(xv, (int, float)) or not isinstance(yv, (int, float)):
            raise ValueError(f"{label}[{idx}] coordinates must be numeric")
        xf, yf = float(xv), float(yv)
        if not (math.isfinite(xf) and math.isfinite(yf)):
            raise ValueError(f"{label}[{idx}] coordinates must be finite")
        pts.append((xf, yf))
    return pts


def _dedupe_points(points: Sequence[Point], eps: float) -> list[Point]:
    unique: list[Point] = []
    for pt in points:
        if all(math.hypot(pt[0] - u[0], pt[1] - u[1]) > eps for u in unique):
            unique.append(pt)
    return unique


def _orient(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _dist(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _circumcircle(a: Point, b: Point, c: Point, eps: float) -> tuple[Point, float] | None:
    ax, ay = a
    bx, by = b
    cx, cy = c
    denom = 2.0 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(denom) <= eps:
        return None
    a2 = ax * ax + ay * ay
    b2 = bx * bx + by * by
    c2 = cx * cx + cy * cy
    ux = (a2 * (by - cy) + b2 * (cy - ay) + c2 * (ay - by)) / denom
    uy = (a2 * (cx - bx) + b2 * (ax - cx) + c2 * (bx - ax)) / denom
    radius = math.hypot(ax - ux, ay - uy)
    return ((ux, uy), radius)


def _ensure_ccw(tri: Tri, pts: Sequence[Point]) -> Tri:
    i, j, k = tri
    if _orient(pts[i], pts[j], pts[k]) < 0:
        return (i, k, j)
    return tri


def _bowyer_watson(points: Sequence[Point], eps: float) -> tuple[list[Point], list[Tri]]:
    pts = _dedupe_points(points, eps)
    if len(pts) < 3:
        raise ValueError("at least 3 non-duplicate points are required")

    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    dx = max_x - min_x
    dy = max_y - min_y
    delta = max(dx, dy, 1.0)
    mid_x = 0.5 * (min_x + max_x)
    mid_y = 0.5 * (min_y + max_y)

    n = len(pts)
    all_pts = list(pts) + [
        (mid_x - 20.0 * delta, mid_y - 10.0 * delta),
        (mid_x, mid_y + 20.0 * delta),
        (mid_x + 20.0 * delta, mid_y - 10.0 * delta),
    ]
    super_indices = {n, n + 1, n + 2}
    triangles: list[Tri] = [(n, n + 1, n + 2)]

    for p_idx in range(n):
        p = all_pts[p_idx]
        bad: list[Tri] = []
        good: list[Tri] = []
        for tri in triangles:
            cc = _circumcircle(all_pts[tri[0]], all_pts[tri[1]], all_pts[tri[2]], eps * 1e-3)
            if cc is None:
                continue
            center, radius = cc
            if math.hypot(p[0] - center[0], p[1] - center[1]) <= radius + eps * max(1.0, radius):
                bad.append(tri)
            else:
                good.append(tri)

        edge_counts: Counter[tuple[int, int]] = Counter()
        for i, j, k in bad:
            for e in ((i, j), (j, k), (k, i)):
                edge_counts[(min(e[0], e[1]), max(e[0], e[1]))] += 1

        boundary = [edge for edge, count in edge_counts.items() if count == 1]
        triangles = good
        for u, v in boundary:
            if abs(_orient(all_pts[u], all_pts[v], p)) <= eps * max(1.0, delta * 1e-3):
                continue
            triangles.append(_ensure_ccw((u, v, p_idx), all_pts))

    final_tris: list[Tri] = []
    for tri in triangles:
        if any(idx in super_indices for idx in tri):
            continue
        if abs(_orient(pts[tri[0]], pts[tri[1]], pts[tri[2]])) <= eps:
            continue
        final_tris.append(_ensure_ccw(tri, pts))
    return pts, final_tris


def _extract_edges(triangles: Sequence[Tri]) -> tuple[list[list[int]], list[list[int]]]:
    edge_counts: Counter[tuple[int, int]] = Counter()
    for i, j, k in triangles:
        for u, v in ((i, j), (j, k), (k, i)):
            edge_counts[(min(u, v), max(u, v))] += 1
    edges = [[u, v] for u, v in sorted(edge_counts)]
    boundary = [[u, v] for (u, v), c in sorted(edge_counts.items()) if c == 1]
    return edges, boundary


def _triangle_metrics(a: Point, b: Point, c: Point, eps: float) -> dict[str, Any]:
    s1 = _dist(a, b)
    s2 = _dist(b, c)
    s3 = _dist(c, a)
    perimeter = s1 + s2 + s3
    area = 0.5 * abs(_orient(a, b, c))
    semi = 0.5 * perimeter
    inradius = area / semi if semi > eps else 0.0
    cc = _circumcircle(a, b, c, eps)
    circumradius = cc[1] if cc is not None else 0.0
    longest = max(s1, s2, s3)
    shortest = min(s1, s2, s3)
    altitude = (2.0 * area / longest) if longest > eps else 0.0
    aspect_ratio = (longest / altitude) if altitude > eps else math.inf
    radius_ratio = (circumradius / (2.0 * inradius)) if inradius > eps else math.inf

    def _angle_deg(opp: float, adj1: float, adj2: float) -> float:
        denom = 2.0 * adj1 * adj2
        if denom <= eps:
            return 0.0
        cos_val = max(-1.0, min(1.0, (adj1 * adj1 + adj2 * adj2 - opp * opp) / denom))
        return math.degrees(math.acos(cos_val))

    angles = [_angle_deg(s2, s1, s3), _angle_deg(s3, s1, s2), _angle_deg(s1, s2, s3)]
    return {
        "area": round(area, 9),
        "perimeter": round(perimeter, 9),
        "min_angle_deg": round(min(angles), 6),
        "max_angle_deg": round(max(angles), 6),
        "edge_ratio": round(longest / shortest, 6) if shortest > eps else None,
        "aspect_ratio": round(aspect_ratio, 6) if math.isfinite(aspect_ratio) else None,
        "radius_ratio": round(radius_ratio, 6) if math.isfinite(radius_ratio) else None,
    }


def _barycentric(p: Point, a: Point, b: Point, c: Point, eps: float) -> tuple[float, float, float] | None:
    det = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
    if abs(det) <= eps:
        return None
    l1 = ((b[1] - c[1]) * (p[0] - c[0]) + (c[0] - b[0]) * (p[1] - c[1])) / det
    l2 = ((c[1] - a[1]) * (p[0] - c[0]) + (a[0] - c[0]) * (p[1] - c[1])) / det
    l3 = 1.0 - l1 - l2
    return (l1, l2, l3)


def _tool_triangulate(args: dict[str, Any]) -> dict[str, Any]:
    raw_pts = _parse_points(args.get("points"), min_count=3)
    eps = _parse_eps(args.get("eps"))
    pts, tris = _bowyer_watson(raw_pts, eps)
    edges, boundary = _extract_edges(tris)
    total_area = sum(0.5 * abs(_orient(pts[i], pts[j], pts[k])) for i, j, k in tris)
    return {
        "input_count": len(raw_pts),
        "site_count": len(pts),
        "triangle_count": len(tris),
        "edge_count": len(edges),
        "boundary_edge_count": len(boundary),
        "total_area": round(total_area, 9),
        "sites": [[round(p[0], 9), round(p[1], 9)] for p in pts],
        "triangles": [list(t) for t in tris],
        "triangle_coords": [
            [[round(pts[idx][0], 9), round(pts[idx][1], 9)] for idx in t] for t in tris
        ],
        "edges": edges,
        "boundary_edges": boundary,
    }


def _tool_circumcircles(args: dict[str, Any]) -> dict[str, Any]:
    raw_pts = _parse_points(args.get("points"), min_count=3)
    eps = _parse_eps(args.get("eps"))
    pts, tris = _bowyer_watson(raw_pts, eps)
    circles: list[dict[str, Any]] = []
    all_empty = True
    for t_idx, tri in enumerate(tris):
        cc = _circumcircle(pts[tri[0]], pts[tri[1]], pts[tri[2]], eps)
        if cc is None:
            continue
        center, radius = cc
        violations = 0
        for p_idx, pt in enumerate(pts):
            if p_idx in tri:
                continue
            if math.hypot(pt[0] - center[0], pt[1] - center[1]) < radius - eps * max(1.0, radius) * 10:
                violations += 1
        if violations > 0:
            all_empty = False
        circles.append(
            {
                "triangle_index": t_idx,
                "triangle": list(tri),
                "center": [round(center[0], 9), round(center[1], 9)],
                "radius": round(radius, 9),
                "empty_circle_ok": violations == 0,
                "violations": violations,
            }
        )
    return {
        "triangle_count": len(tris),
        "all_empty_circle_ok": all_empty,
        "circles": circles,
    }


def _tool_mesh_quality(args: dict[str, Any]) -> dict[str, Any]:
    raw_pts = _parse_points(args.get("points"), min_count=3)
    eps = _parse_eps(args.get("eps"))
    pts, tris = _bowyer_watson(raw_pts, eps)
    if not tris:
        return {
            "triangle_count": 0,
            "total_area": 0.0,
            "min_angle_deg": 0.0,
            "max_angle_deg": 0.0,
            "mean_aspect_ratio": None,
            "worst_aspect_ratio": None,
            "triangles": [],
        }
    items: list[dict[str, Any]] = []
    for idx, tri in enumerate(tris):
        m = _triangle_metrics(pts[tri[0]], pts[tri[1]], pts[tri[2]], eps)
        m["triangle_index"] = idx
        m["triangle"] = list(tri)
        items.append(m)
    aspects = [x["aspect_ratio"] for x in items if x["aspect_ratio"] is not None]
    worst = max(items, key=lambda x: x["aspect_ratio"] if x["aspect_ratio"] is not None else -1.0)
    return {
        "triangle_count": len(items),
        "total_area": round(sum(x["area"] for x in items), 9),
        "min_angle_deg": round(min(x["min_angle_deg"] for x in items), 6),
        "max_angle_deg": round(max(x["max_angle_deg"] for x in items), 6),
        "mean_aspect_ratio": round(sum(aspects) / len(aspects), 6) if aspects else None,
        "worst_aspect_ratio": worst["aspect_ratio"],
        "worst_triangle_index": worst["triangle_index"],
        "triangles": items,
    }


def _tool_locate_point(args: dict[str, Any]) -> dict[str, Any]:
    raw_pts = _parse_points(args.get("points"), min_count=3, label="points")
    queries = _parse_points(args.get("queries"), min_count=1, label="queries")
    eps = _parse_eps(args.get("eps"))
    pts, tris = _bowyer_watson(raw_pts, eps)
    results: list[dict[str, Any]] = []
    for q in queries:
        hit: dict[str, Any] | None = None
        for t_idx, tri in enumerate(tris):
            bc = _barycentric(q, pts[tri[0]], pts[tri[1]], pts[tri[2]], eps)
            if bc is None:
                continue
            l1, l2, l3 = bc
            if l1 >= -eps and l2 >= -eps and l3 >= -eps:
                zeros = sum(1 for lam in (l1, l2, l3) if abs(lam) <= eps)
                if zeros >= 2:
                    location = "vertex"
                elif zeros == 1:
                    location = "edge"
                else:
                    location = "interior"
                hit = {
                    "query": [round(q[0], 9), round(q[1], 9)],
                    "found": True,
                    "location": location,
                    "triangle_index": t_idx,
                    "triangle": list(tri),
                    "barycentric": [round(l1, 9), round(l2, 9), round(l3, 9)],
                }
                break
        if hit is None:
            hit = {
                "query": [round(q[0], 9), round(q[1], 9)],
                "found": False,
                "location": "outside",
                "triangle_index": None,
                "triangle": None,
                "barycentric": None,
            }
        results.append(hit)
    return {
        "query_count": len(queries),
        "inside_count": sum(1 for r in results if r["found"]),
        "results": results,
    }


def _tool_export_svg_mesh(args: dict[str, Any]) -> dict[str, Any]:
    raw_pts = _parse_points(args.get("points"), min_count=3)
    width = float(args.get("width", 400.0))
    height = float(args.get("height", 300.0))
    padding = float(args.get("padding", 20.0))
    eps = _parse_eps(args.get("eps"))
    if width <= 2 * padding or height <= 2 * padding:
        raise ValueError("width and height must exceed 2 * padding")
    pts, tris = _bowyer_watson(raw_pts, eps)
    edges, _ = _extract_edges(tris)
    min_x = min(p[0] for p in pts)
    max_x = max(p[0] for p in pts)
    min_y = min(p[1] for p in pts)
    max_y = max(p[1] for p in pts)
    span_x = max(max_x - min_x, eps)
    span_y = max(max_y - min_y, eps)
    scale = min((width - 2 * padding) / span_x, (height - 2 * padding) / span_y)

    def _map(pt: Point) -> tuple[float, float]:
        sx = padding + (pt[0] - min_x) * scale
        sy = height - padding - (pt[1] - min_y) * scale
        return (round(sx, 3), round(sy, 3))

    mapped = [_map(p) for p in pts]
    polygons = [
        " ".join(f"{mapped[idx][0]},{mapped[idx][1]}" for idx in tri) for tri in tris
    ]
    edge_lines = [
        {"x1": mapped[u][0], "y1": mapped[u][1], "x2": mapped[v][0], "y2": mapped[v][1]}
        for u, v in edges
    ]
    poly_tags = [
        f'<polygon points="{p}" fill="none" stroke="#2563eb" stroke-width="1"/>' for p in polygons
    ]
    dot_tags = [
        f'<circle cx="{mx}" cy="{my}" r="2.5" fill="#1e293b"/>' for mx, my in mapped
    ]
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">'
        + "".join(poly_tags)
        + "".join(dot_tags)
        + "</svg>"
    )
    return {
        "viewBox": f"0 0 {width} {height}",
        "triangle_count": len(tris),
        "edge_count": len(edges),
        "polygons": polygons,
        "edges": edge_lines,
        "sites": [list(m) for m in mapped],
        "svg": svg,
    }


_DISPATCH = {
    "triangulate": _tool_triangulate,
    "circumcircles": _tool_circumcircles,
    "mesh_quality": _tool_mesh_quality,
    "locate_point": _tool_locate_point,
    "export_svg_mesh": _tool_export_svg_mesh,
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
    except (ValueError, TypeError, ZeroDivisionError) as exc:
        return _err(name, str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="delaunay_tri_2d")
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
