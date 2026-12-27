"""Pure-Python 2D quadratic and cubic Bezier geometry toolkit."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any, Sequence

PLUGIN_ID = "superai-bezier-geom-2d"

Point = tuple[float, float]

# 8-point Gauss-Legendre quadrature nodes and weights on [-1, 1]
_GL_NODES = (
    -0.9602898564975363,
    -0.7966664774136267,
    -0.5255324099163290,
    -0.1834346424956498,
    0.1834346424956498,
    0.5255324099163290,
    0.7966664774136267,
    0.9602898564975363,
)
_GL_WEIGHTS = (
    0.1012285362903763,
    0.2223810344533745,
    0.3137066458778873,
    0.3626837833783620,
    0.3626837833783620,
    0.3137066458778873,
    0.2223810344533745,
    0.1012285362903763,
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "eval_split",
        "description": "Evaluate Bezier curve point/tangent and split via de Casteljau at t.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array", "description": "3 (quadratic) or 4 (cubic) [x, y] points."},
                "t": {"type": "number", "default": 0.5},
            },
            "required": ["points"],
        },
    },
    {
        "name": "arc_length",
        "description": "Compute Gauss-Legendre arc length and optional uniform samples.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "subdivisions": {"type": "integer", "default": 4},
                "samples": {"type": "integer", "default": 0},
            },
            "required": ["points"],
        },
    },
    {
        "name": "tight_bbox",
        "description": "Compute exact tight axis-aligned bounding box from derivative roots.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
            },
            "required": ["points"],
        },
    },
    {
        "name": "curvature_analysis",
        "description": "Sample signed curvature and find cubic inflection points.",
        "input_schema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "samples": {"type": "integer", "default": 11},
            },
            "required": ["points"],
        },
    },
    {
        "name": "intersect_curves",
        "description": "Find approximate intersections between two 2D Bezier curves.",
        "input_schema": {
            "type": "object",
            "properties": {
                "curve_a": {"type": "array"},
                "curve_b": {"type": "array"},
                "tol": {"type": "number", "default": 1e-4},
            },
            "required": ["curve_a", "curve_b"],
        },
    },
]


def _ok(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool, "result": result}


def _err(tool: str, message: str) -> dict[str, Any]:
    return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool, "error": message}


def _parse_curve(raw: Any, label: str = "points") -> list[Point]:
    if not isinstance(raw, list) or len(raw) not in (3, 4):
        raise ValueError(f"{label} must contain 3 (quadratic) or 4 (cubic) [x, y] control points")
    pts: list[Point] = []
    for i, item in enumerate(raw):
        if isinstance(item, dict) and "x" in item and "y" in item:
            xv, yv = item["x"], item["y"]
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            xv, yv = item[0], item[1]
        else:
            raise ValueError(f"{label}[{i}] must be [x, y]")
        if isinstance(xv, bool) or isinstance(yv, bool):
            raise ValueError(f"{label}[{i}] must be numeric")
        if not isinstance(xv, (int, float)) or not isinstance(yv, (int, float)):
            raise ValueError(f"{label}[{i}] must be numeric")
        xf, yf = float(xv), float(yv)
        if not (math.isfinite(xf) and math.isfinite(yf)):
            raise ValueError(f"{label}[{i}] must be finite")
        pts.append((xf, yf))
    return pts


def _lerp(a: Point, b: Point, t: float) -> Point:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def _de_casteljau_split(pts: Sequence[Point], t: float) -> tuple[Point, list[Point], list[Point]]:
    left = [pts[0]]
    right = [pts[-1]]
    level = list(pts)
    while len(level) > 1:
        level = [_lerp(level[i], level[i + 1], t) for i in range(len(level) - 1)]
        left.append(level[0])
        right.append(level[-1])
    right.reverse()
    return level[0], left, right


def _eval_point(pts: Sequence[Point], t: float) -> Point:
    level = list(pts)
    while len(level) > 1:
        level = [_lerp(level[i], level[i + 1], t) for i in range(len(level) - 1)]
    return level[0]


def _eval_d1(pts: Sequence[Point], t: float) -> Point:
    n = len(pts) - 1
    d_pts = [(n * (pts[i + 1][0] - pts[i][0]), n * (pts[i + 1][1] - pts[i][1])) for i in range(n)]
    return _eval_point(d_pts, t)


def _eval_d2(pts: Sequence[Point], t: float) -> Point:
    n = len(pts) - 1
    if n < 2:
        return (0.0, 0.0)
    d1_pts = [(n * (pts[i + 1][0] - pts[i][0]), n * (pts[i + 1][1] - pts[i][1])) for i in range(n)]
    return _eval_d1(d1_pts, t)


def _arc_length_interval(pts: Sequence[Point], t0: float, t1: float) -> float:
    half = 0.5 * (t1 - t0)
    mid = 0.5 * (t0 + t1)
    acc = 0.0
    for node, wt in zip(_GL_NODES, _GL_WEIGHTS):
        d = _eval_d1(pts, mid + half * node)
        acc += wt * math.hypot(d[0], d[1])
    return half * acc


def _arc_length(pts: Sequence[Point], subdivisions: int = 4) -> float:
    return sum(_arc_length_interval(pts, i / subdivisions, (i + 1) / subdivisions) for i in range(subdivisions))


def _solve_quadratic_unit(a: float, b: float, c: float) -> list[float]:
    roots: list[float] = []
    if abs(a) < 1e-12:
        if abs(b) > 1e-12:
            r = -c / b
            if 0.0 < r < 1.0:
                roots.append(r)
        return roots
    disc = b * b - 4.0 * a * c
    if disc < 0.0:
        return roots
    sq = math.sqrt(max(0.0, disc))
    for r in ((-b - sq) / (2.0 * a), (-b + sq) / (2.0 * a)):
        if 0.0 < r < 1.0:
            roots.append(r)
    return sorted(roots)


def _extrema_t(pts: Sequence[Point], axis: int) -> list[float]:
    vals = [p[axis] for p in pts]
    if len(vals) == 3:
        p0, p1, p2 = vals
        denom = p0 - 2.0 * p1 + p2
        if abs(denom) > 1e-12:
            r = (p0 - p1) / denom
            if 0.0 < r < 1.0:
                return [r]
        return []
    p0, p1, p2, p3 = vals
    a = 3.0 * (-p0 + 3.0 * p1 - 3.0 * p2 + p3)
    b = 6.0 * (p0 - 2.0 * p1 + p2)
    c = 3.0 * (p1 - p0)
    return _solve_quadratic_unit(a, b, c)


def _tight_bbox(pts: Sequence[Point]) -> tuple[tuple[float, float, float, float], list[float]]:
    tx = _extrema_t(pts, 0)
    ty = _extrema_t(pts, 1)
    ts = sorted({0.0, 1.0, *tx, *ty})
    sample_pts = [_eval_point(pts, t) for t in ts]
    xs = [p[0] for p in sample_pts]
    ys = [p[1] for p in sample_pts]
    return (min(xs), min(ys), max(xs), max(ys)), sorted({*tx, *ty})


def _control_bbox(pts: Sequence[Point]) -> tuple[float, float, float, float]:
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def _bbox_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float], tol: float = 0.0) -> bool:
    return not (a[2] + tol < b[0] or b[2] + tol < a[0] or a[3] + tol < b[1] or b[3] + tol < a[1])


def _bbox_diag(box: tuple[float, float, float, float]) -> float:
    return math.hypot(box[2] - box[0], box[3] - box[1])


def _find_intersections(
    c1: Sequence[Point],
    c2: Sequence[Point],
    tol: float,
    t1_range: tuple[float, float] = (0.0, 1.0),
    t2_range: tuple[float, float] = (0.0, 1.0),
    depth: int = 0,
    found: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    if found is None:
        found = []
    b1 = _control_bbox(c1)
    b2 = _control_bbox(c2)
    if not _bbox_overlap(b1, b2, tol=tol * 0.5):
        return found
    d1 = _bbox_diag(b1)
    d2 = _bbox_diag(b2)
    if (d1 <= tol and d2 <= tol) or depth >= 28:
        t1 = 0.5 * (t1_range[0] + t1_range[1])
        t2 = 0.5 * (t2_range[0] + t2_range[1])
        pt1 = _eval_point(c1, 0.5)
        pt2 = _eval_point(c2, 0.5)
        mid = (0.5 * (pt1[0] + pt2[0]), 0.5 * (pt1[1] + pt2[1]))
        if all(math.hypot(mid[0] - f["point"][0], mid[1] - f["point"][1]) > max(tol * 10.0, 1e-3) for f in found):
            found.append(
                {
                    "point": [round(mid[0], 6), round(mid[1], 6)],
                    "t_a": round(t1, 6),
                    "t_b": round(t2, 6),
                }
            )
        return found

    if d1 >= d2:
        _, l1, r1 = _de_casteljau_split(c1, 0.5)
        tm = 0.5 * (t1_range[0] + t1_range[1])
        _find_intersections(l1, c2, tol, (t1_range[0], tm), t2_range, depth + 1, found)
        _find_intersections(r1, c2, tol, (tm, t1_range[1]), t2_range, depth + 1, found)
    else:
        _, l2, r2 = _de_casteljau_split(c2, 0.5)
        tm = 0.5 * (t2_range[0] + t2_range[1])
        _find_intersections(c1, l2, tol, t1_range, (t2_range[0], tm), depth + 1, found)
        _find_intersections(c1, r2, tol, t1_range, (tm, t2_range[1]), depth + 1, found)
    return found


def _inflection_points_cubic(pts: Sequence[Point]) -> list[float]:
    if len(pts) != 4:
        return []
    p0, p1, p2, p3 = pts
    # Convert to power basis: a*t^3 + b*t^2 + c*t + d
    ax = -p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]
    ay = -p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]
    bx = 3 * (p0[0] - 2 * p1[0] + p2[0])
    by = 3 * (p0[1] - 2 * p1[1] + p2[1])
    cx = 3 * (p1[0] - p0[0])
    cy = 3 * (p1[1] - p0[1])
    # Inflection where B'(t) x B''(t) = 0 -> quadratic in t
    qa = 6.0 * (bx * ay - by * ax)
    qb = 6.0 * (cx * ay - cy * ax)
    qc = 2.0 * (cx * by - cy * bx)
    return _solve_quadratic_unit(qa, qb, qc)


def _round_pt(p: Point, digits: int = 9) -> list[float]:
    return [round(p[0], digits), round(p[1], digits)]


def _tool_eval_split(args: dict[str, Any]) -> dict[str, Any]:
    pts = _parse_curve(args.get("points"))
    t = float(args.get("t", 0.5))
    if not (0.0 <= t <= 1.0):
        raise ValueError("t must be in [0, 1]")
    pt, left, right = _de_casteljau_split(pts, t)
    d1 = _eval_d1(pts, t)
    speed = math.hypot(d1[0], d1[1])
    tangent = (d1[0] / speed, d1[1] / speed) if speed > 1e-12 else (0.0, 0.0)
    normal = (-tangent[1], tangent[0])
    return {
        "degree": len(pts) - 1,
        "t": round(t, 9),
        "point": _round_pt(pt),
        "derivative": _round_pt(d1),
        "tangent": _round_pt(tangent),
        "normal": _round_pt(normal),
        "left": [_round_pt(p) for p in left],
        "right": [_round_pt(p) for p in right],
    }


def _tool_arc_length(args: dict[str, Any]) -> dict[str, Any]:
    pts = _parse_curve(args.get("points"))
    sub = int(args.get("subdivisions", 4))
    samples = int(args.get("samples", 0))
    if sub < 1 or sub > 64:
        raise ValueError("subdivisions must be between 1 and 64")
    total = _arc_length(pts, subdivisions=sub)
    out: dict[str, Any] = {
        "degree": len(pts) - 1,
        "arc_length": round(total, 9),
        "chord_length": round(math.hypot(pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1]), 9),
        "subdivisions": sub,
    }
    if samples >= 2:
        pts_sampled = [_round_pt(_eval_point(pts, i / (samples - 1))) for i in range(samples)]
        out["samples"] = pts_sampled
    return out


def _tool_tight_bbox(args: dict[str, Any]) -> dict[str, Any]:
    pts = _parse_curve(args.get("points"))
    box, extrema = _tight_bbox(pts)
    width = box[2] - box[0]
    height = box[3] - box[1]
    return {
        "bbox": {
            "min_x": round(box[0], 9),
            "min_y": round(box[1], 9),
            "max_x": round(box[2], 9),
            "max_y": round(box[3], 9),
            "width": round(width, 9),
            "height": round(height, 9),
        },
        "extrema_t": [round(t, 9) for t in extrema],
    }


def _tool_curvature(args: dict[str, Any]) -> dict[str, Any]:
    pts = _parse_curve(args.get("points"))
    samples = int(args.get("samples", 11))
    if samples < 2:
        raise ValueError("samples must be >= 2")
    profile: list[dict[str, Any]] = []
    for i in range(samples):
        t = i / (samples - 1)
        d1 = _eval_d1(pts, t)
        d2 = _eval_d2(pts, t)
        cross = d1[0] * d2[1] - d1[1] * d2[0]
        speed = math.hypot(d1[0], d1[1])
        kappa = cross / (speed**3) if speed > 1e-12 else 0.0
        profile.append(
            {
                "t": round(t, 6),
                "point": _round_pt(_eval_point(pts, t)),
                "curvature": round(kappa, 9),
            }
        )
    inflections = _inflection_points_cubic(pts)
    return {
        "degree": len(pts) - 1,
        "max_abs_curvature": round(max(abs(p["curvature"]) for p in profile), 9),
        "inflection_t": [round(t, 9) for t in inflections],
        "inflection_points": [_round_pt(_eval_point(pts, t)) for t in inflections],
        "samples": profile,
    }


def _tool_intersect(args: dict[str, Any]) -> dict[str, Any]:
    ca = _parse_curve(args.get("curve_a"), "curve_a")
    cb = _parse_curve(args.get("curve_b"), "curve_b")
    tol = float(args.get("tol", 1e-4))
    if tol <= 0 or not math.isfinite(tol):
        raise ValueError("tol must be positive and finite")
    hits = _find_intersections(ca, cb, tol=tol)
    return {
        "intersection_count": len(hits),
        "intersections": hits,
    }


_DISPATCH = {
    "eval_split": _tool_eval_split,
    "arc_length": _tool_arc_length,
    "tight_bbox": _tool_tight_bbox,
    "curvature_analysis": _tool_curvature,
    "intersect_curves": _tool_intersect,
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
    parser = argparse.ArgumentParser(prog="bezier_geom_2d")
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
