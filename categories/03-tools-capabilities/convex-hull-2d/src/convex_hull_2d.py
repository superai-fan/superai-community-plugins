"""Offline 2D computational geometry toolkit (pure Python stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-convex-hull-2d"
DEFAULT_EPS = 1e-9

Point = tuple[float, float]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "convex_hull",
        "description": "Compute 2D convex hull via Andrew's monotone chain algorithm.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array", "description": "List of [x, y] coordinate pairs."},
                "include_collinear": {"type": "boolean", "default": False},
                "eps": {"type": "number", "default": DEFAULT_EPS},
            },
            "required": ["points"],
        },
    },
    {
        "name": "polygon_metrics",
        "description": "Compute shoelace area, perimeter, centroid, orientation, convexity, and simplicity.",
        "input_schema": {
            "type": "object",
            "properties": {
                "polygon": {"type": "array", "description": "Ordered list of [x, y] vertices."},
                "eps": {"type": "number", "default": DEFAULT_EPS},
            },
            "required": ["polygon"],
        },
    },
    {
        "name": "point_in_polygon",
        "description": "Classify query points as inside, boundary, or outside a 2D polygon.",
        "input_schema": {
            "type": "object",
            "properties": {
                "polygon": {"type": "array", "description": "Ordered list of [x, y] vertices."},
                "queries": {"type": "array", "description": "List of [x, y] query points."},
                "eps": {"type": "number", "default": DEFAULT_EPS},
            },
            "required": ["polygon", "queries"],
        },
    },
    {
        "name": "hull_diameter",
        "description": "Compute convex hull diameter via rotating calipers, AABB, and minimum width.",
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
        "name": "closest_pair",
        "description": "Find closest pair of points in 2D using divide-and-conquer.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array", "description": "List of [x, y] coordinate pairs."},
                "deduplicate": {"type": "boolean", "default": False},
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


def _parse_point(raw: Any, label: str = "point") -> Point:
    if isinstance(raw, dict) and "x" in raw and "y" in raw:
        x_val, y_val = raw["x"], raw["y"]
    elif isinstance(raw, (list, tuple)) and len(raw) == 2:
        x_val, y_val = raw[0], raw[1]
    else:
        raise ValueError(f"{label} must be [x, y] or {{'x': x, 'y': y}}")
    if isinstance(x_val, bool) or isinstance(y_val, bool):
        raise ValueError(f"{label} coordinates must be numeric")
    if not isinstance(x_val, (int, float)) or not isinstance(y_val, (int, float)):
        raise ValueError(f"{label} coordinates must be numeric")
    x_f, y_f = float(x_val), float(y_val)
    if not (math.isfinite(x_f) and math.isfinite(y_f)):
        raise ValueError(f"{label} coordinates must be finite")
    return (x_f, y_f)


def _parse_points(raw: Any, min_count: int = 1, label: str = "points") -> list[Point]:
    if not isinstance(raw, list):
        raise ValueError(f"{label} must be a list of 2D points")
    if len(raw) < min_count:
        raise ValueError(f"{label} requires at least {min_count} points")
    return [_parse_point(item, f"{label}[{idx}]") for idx, item in enumerate(raw)]


def _strip_closing_vertex(poly: list[Point], eps: float) -> list[Point]:
    if len(poly) >= 2 and _dist(poly[0], poly[-1]) <= eps:
        return poly[:-1]
    return list(poly)


def _cross(o: Point, a: Point, b: Point) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _dist_sq(a: Point, b: Point) -> float:
    dx = a[0] - b[0]
    dy = a[1] - b[1]
    return dx * dx + dy * dy


def _dist(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _round_pt(p: Point, digits: int = 9) -> list[float]:
    return [round(p[0], digits), round(p[1], digits)]


def _dedupe_sorted(points: Sequence[Point], eps: float) -> list[Point]:
    ordered = sorted(points)
    unique: list[Point] = []
    for pt in ordered:
        if not unique or abs(pt[0] - unique[-1][0]) > eps or abs(pt[1] - unique[-1][1]) > eps:
            unique.append(pt)
    return unique


def _compute_hull(
    points: Sequence[Point], include_collinear: bool = False, eps: float = DEFAULT_EPS
) -> list[Point]:
    pts = _dedupe_sorted(points, eps)
    if len(pts) <= 2:
        return pts

    lower: list[Point] = []
    for p in pts:
        while len(lower) >= 2:
            c = _cross(lower[-2], lower[-1], p)
            if (include_collinear and c < -eps) or (not include_collinear and c <= eps):
                lower.pop()
            else:
                break
        lower.append(p)

    upper: list[Point] = []
    for p in reversed(pts):
        while len(upper) >= 2:
            c = _cross(upper[-2], upper[-1], p)
            if (include_collinear and c < -eps) or (not include_collinear and c <= eps):
                upper.pop()
            else:
                break
        upper.append(p)

    hull = lower[:-1] + upper[:-1]
    if include_collinear and len(hull) > 2:
        cleaned: list[Point] = []
        for p in hull:
            if not cleaned or _dist(p, cleaned[-1]) > eps:
                cleaned.append(p)
        if len(cleaned) > 1 and _dist(cleaned[0], cleaned[-1]) <= eps:
            cleaned.pop()
        hull = cleaned
    return hull


def _polygon_signed_area(poly: Sequence[Point]) -> float:
    n = len(poly)
    if n < 3:
        return 0.0
    total = 0.0
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        total += x1 * y2 - x2 * y1
    return 0.5 * total


def _polygon_perimeter(poly: Sequence[Point]) -> float:
    n = len(poly)
    if n < 2:
        return 0.0
    if n == 2:
        return 2.0 * _dist(poly[0], poly[1])
    return sum(_dist(poly[i], poly[(i + 1) % n]) for i in range(n))


def _polygon_centroid(poly: Sequence[Point], signed_area: float, eps: float) -> Point:
    n = len(poly)
    if abs(signed_area) <= eps:
        return (sum(p[0] for p in poly) / n, sum(p[1] for p in poly) / n)
    cx = 0.0
    cy = 0.0
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        factor = x1 * y2 - x2 * y1
        cx += (x1 + x2) * factor
        cy += (y1 + y2) * factor
    denom = 6.0 * signed_area
    return (cx / denom, cy / denom)


def _point_on_segment(p: Point, a: Point, b: Point, eps: float) -> bool:
    if abs(_cross(a, b, p)) > eps * max(1.0, _dist(a, b)):
        return False
    return (
        min(a[0], b[0]) - eps <= p[0] <= max(a[0], b[0]) + eps
        and min(a[1], b[1]) - eps <= p[1] <= max(a[1], b[1]) + eps
    )


def _segments_intersect(a: Point, b: Point, c: Point, d: Point, eps: float) -> bool:
    o1 = _cross(a, b, c)
    o2 = _cross(a, b, d)
    o3 = _cross(c, d, a)
    o4 = _cross(c, d, b)

    if ((o1 > eps and o2 < -eps) or (o1 < -eps and o2 > eps)) and (
        (o3 > eps and o4 < -eps) or (o3 < -eps and o4 > eps)
    ):
        return True
    if abs(o1) <= eps and _point_on_segment(c, a, b, eps):
        return True
    if abs(o2) <= eps and _point_on_segment(d, a, b, eps):
        return True
    if abs(o3) <= eps and _point_on_segment(a, c, d, eps):
        return True
    if abs(o4) <= eps and _point_on_segment(b, c, d, eps):
        return True
    return False


def _is_simple_polygon(poly: Sequence[Point], eps: float) -> bool:
    n = len(poly)
    if n < 3:
        return False
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        if _dist(a, b) <= eps:
            return False
        for j in range(i + 1, n):
            if j == i or j == (i + 1) % n or (j + 1) % n == i:
                continue
            c, d = poly[j], poly[(j + 1) % n]
            if _segments_intersect(a, b, c, d, eps):
                return False
    return True


def _is_convex_polygon(poly: Sequence[Point], eps: float) -> bool:
    n = len(poly)
    if n < 3:
        return False
    sign = 0
    for i in range(n):
        c = _cross(poly[i], poly[(i + 1) % n], poly[(i + 2) % n])
        if abs(c) > eps:
            cur = 1 if c > 0 else -1
            if sign == 0:
                sign = cur
            elif sign != cur:
                return False
    return sign != 0


def _bounding_box(points: Sequence[Point]) -> dict[str, float]:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    width = max_x - min_x
    height = max_y - min_y
    return {
        "min_x": round(min_x, 9),
        "min_y": round(min_y, 9),
        "max_x": round(max_x, 9),
        "max_y": round(max_y, 9),
        "width": round(width, 9),
        "height": round(height, 9),
        "area": round(width * height, 9),
    }


def _classify_point(p: Point, poly: Sequence[Point], eps: float) -> tuple[str, int]:
    n = len(poly)
    for i in range(n):
        if _point_on_segment(p, poly[i], poly[(i + 1) % n], eps):
            return ("boundary", 0)
    crossings = 0
    px, py = p
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > py) != (y2 > py):
            x_intersect = x1 + (py - y1) * (x2 - x1) / (y2 - y1)
            if px < x_intersect:
                crossings += 1
    return ("inside" if crossings % 2 == 1 else "outside", crossings)


def _rotating_calipers(hull: Sequence[Point]) -> tuple[float, Point, Point]:
    n = len(hull)
    if n == 1:
        return (0.0, hull[0], hull[0])
    if n == 2:
        return (_dist(hull[0], hull[1]), hull[0], hull[1])

    best_sq = -1.0
    best_a, best_b = hull[0], hull[1]
    j = 1
    for i in range(n):
        ni = (i + 1) % n
        while True:
            nj = (j + 1) % n
            cur_area = abs(_cross(hull[i], hull[ni], hull[j]))
            next_area = abs(_cross(hull[i], hull[ni], hull[nj]))
            if next_area > cur_area:
                j = nj
            else:
                break
        for cand_idx in (i, ni):
            d_sq = _dist_sq(hull[cand_idx], hull[j])
            if d_sq > best_sq:
                best_sq = d_sq
                best_a, best_b = hull[cand_idx], hull[j]
    return (math.sqrt(max(0.0, best_sq)), best_a, best_b)


def _min_hull_width(hull: Sequence[Point], eps: float) -> float:
    n = len(hull)
    if n < 3:
        return 0.0
    min_w = math.inf
    for i in range(n):
        a = hull[i]
        b = hull[(i + 1) % n]
        edge_len = _dist(a, b)
        if edge_len <= eps:
            continue
        max_h = 0.0
        for p in hull:
            h = abs(_cross(a, b, p)) / edge_len
            if h > max_h:
                max_h = h
        if max_h < min_w:
            min_w = max_h
    return 0.0 if not math.isfinite(min_w) else min_w


def _closest_pair_rec(px: list[Point], py: list[Point]) -> tuple[float, Point, Point]:
    n = len(px)
    if n <= 3:
        best_sq = math.inf
        best_pair = (px[0], px[1])
        for i in range(n):
            for j in range(i + 1, n):
                d_sq = _dist_sq(px[i], px[j])
                if d_sq < best_sq:
                    best_sq = d_sq
                    best_pair = (px[i], px[j])
        return (best_sq, best_pair[0], best_pair[1])

    mid = n // 2
    mid_pt = px[mid]
    left_x = px[:mid]
    right_x = px[mid:]
    left_set = set(left_x)
    left_y: list[Point] = []
    right_y: list[Point] = []
    left_remaining = len(left_x)
    for pt in py:
        if pt in left_set and (pt[0] < mid_pt[0] or (pt[0] == mid_pt[0] and left_remaining > 0)):
            left_y.append(pt)
            left_remaining -= 1
        else:
            right_y.append(pt)

    dl, al, bl = _closest_pair_rec(left_x, left_y)
    dr, ar, br = _closest_pair_rec(right_x, right_y)
    if dl <= dr:
        best_sq, best_a, best_b = dl, al, bl
    else:
        best_sq, best_a, best_b = dr, ar, br

    delta = math.sqrt(best_sq)
    strip = [pt for pt in py if abs(pt[0] - mid_pt[0]) < delta]
    for i in range(len(strip)):
        for j in range(i + 1, len(strip)):
            dy = strip[j][1] - strip[i][1]
            if dy * dy >= best_sq:
                break
            d_sq = _dist_sq(strip[i], strip[j])
            if d_sq < best_sq:
                best_sq = d_sq
                best_a, best_b = strip[i], strip[j]
    return (best_sq, best_a, best_b)


def _tool_convex_hull(args: dict[str, Any]) -> dict[str, Any]:
    points = _parse_points(args.get("points"), min_count=1, label="points")
    include_collinear = bool(args.get("include_collinear", False))
    eps = _parse_eps(args.get("eps"))

    hull = _compute_hull(points, include_collinear=include_collinear, eps=eps)
    signed_area = _polygon_signed_area(hull)
    unique_count = len(_dedupe_sorted(points, eps))
    perimeter = _polygon_perimeter(hull) if len(hull) >= 2 else 0.0
    if len(hull) == 2:
        perimeter = 2.0 * _dist(hull[0], hull[1])
    return {
        "input_count": len(points),
        "unique_count": unique_count,
        "hull_count": len(hull),
        "interior_count": max(0, unique_count - len(hull)),
        "hull": [_round_pt(p) for p in hull],
        "perimeter": round(perimeter, 9),
        "area": round(abs(signed_area), 9),
        "include_collinear": include_collinear,
        "is_degenerate": abs(signed_area) <= eps,
        "bounding_box": _bounding_box(hull),
    }


def _tool_polygon_metrics(args: dict[str, Any]) -> dict[str, Any]:
    raw_poly = _parse_points(args.get("polygon"), min_count=3, label="polygon")
    eps = _parse_eps(args.get("eps"))
    poly = _strip_closing_vertex(raw_poly, eps)
    if len(poly) < 3:
        raise ValueError("polygon requires at least 3 distinct vertices")

    signed_area = _polygon_signed_area(poly)
    centroid = _polygon_centroid(poly, signed_area, eps)
    if abs(signed_area) <= eps:
        orientation = "degenerate"
    else:
        orientation = "ccw" if signed_area > 0 else "cw"

    return {
        "vertex_count": len(poly),
        "signed_area": round(signed_area, 9),
        "area": round(abs(signed_area), 9),
        "perimeter": round(_polygon_perimeter(poly), 9),
        "centroid": _round_pt(centroid),
        "orientation": orientation,
        "is_convex": _is_convex_polygon(poly, eps),
        "is_simple": _is_simple_polygon(poly, eps),
        "bounding_box": _bounding_box(poly),
    }


def _tool_point_in_polygon(args: dict[str, Any]) -> dict[str, Any]:
    raw_poly = _parse_points(args.get("polygon"), min_count=3, label="polygon")
    queries = _parse_points(args.get("queries"), min_count=1, label="queries")
    eps = _parse_eps(args.get("eps"))
    poly = _strip_closing_vertex(raw_poly, eps)
    if len(poly) < 3:
        raise ValueError("polygon requires at least 3 distinct vertices")

    results: list[dict[str, Any]] = []
    counts = {"inside": 0, "boundary": 0, "outside": 0}
    for q in queries:
        status, crossings = _classify_point(q, poly, eps)
        counts[status] += 1
        results.append(
            {
                "point": _round_pt(q),
                "status": status,
                "inside_or_boundary": status != "outside",
                "ray_crossings": crossings,
            }
        )
    return {
        "query_count": len(queries),
        "counts": counts,
        "results": results,
    }


def _tool_hull_diameter(args: dict[str, Any]) -> dict[str, Any]:
    points = _parse_points(args.get("points"), min_count=1, label="points")
    eps = _parse_eps(args.get("eps"))
    hull = _compute_hull(points, include_collinear=False, eps=eps)
    diameter, pt_a, pt_b = _rotating_calipers(hull)
    min_width = _min_hull_width(hull, eps)
    bbox = _bounding_box(hull)
    aspect_ratio = (
        round(max(bbox["width"], bbox["height"]) / max(min(bbox["width"], bbox["height"]), eps), 9)
        if min(bbox["width"], bbox["height"]) > eps
        else None
    )
    return {
        "hull_count": len(hull),
        "diameter": round(diameter, 9),
        "farthest_pair": [_round_pt(pt_a), _round_pt(pt_b)],
        "min_width": round(min_width, 9),
        "elongation": round(diameter / min_width, 9) if min_width > eps else None,
        "bounding_box": bbox,
        "aabb_aspect_ratio": aspect_ratio,
    }


def _tool_closest_pair(args: dict[str, Any]) -> dict[str, Any]:
    points = _parse_points(args.get("points"), min_count=2, label="points")
    deduplicate = bool(args.get("deduplicate", False))
    eps = _parse_eps(args.get("eps"))

    working = _dedupe_sorted(points, eps) if deduplicate else list(points)
    if len(working) < 2:
        raise ValueError("at least 2 distinct points are required after deduplication")

    px = sorted(working, key=lambda p: (p[0], p[1]))
    py = sorted(working, key=lambda p: (p[1], p[0]))
    d_sq, pt_a, pt_b = _closest_pair_rec(px, py)
    distance = math.sqrt(max(0.0, d_sq))
    return {
        "point_count": len(working),
        "deduplicated": deduplicate,
        "distance": round(distance, 9),
        "pair": [_round_pt(pt_a), _round_pt(pt_b)],
        "has_duplicate": distance <= eps,
    }


_DISPATCH = {
    "convex_hull": _tool_convex_hull,
    "polygon_metrics": _tool_polygon_metrics,
    "point_in_polygon": _tool_point_in_polygon,
    "hull_diameter": _tool_hull_diameter,
    "closest_pair": _tool_closest_pair,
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
    parser = argparse.ArgumentParser(prog="convex_hull_2d")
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
