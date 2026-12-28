"""Pure-stdlib flat-top hexagonal binning (hexbin) density SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-hexbin-map"
_SVG_NS = "http://www.w3.org/2000/svg"
_SQRT3 = math.sqrt(3.0)
_HEX_DIRS = ((1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1))

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "stroke": "#ffffff",
        "axis": "#cbd5e1",
        "text": "#0f172a",
        "muted": "#64748b",
        "dot": "#0f172a",
        "ramps": ["#dbeafe", "#93c5fd", "#60a5fa", "#2563eb", "#1d4ed8", "#1e3a8a"],
    },
    "dark": {
        "bg": "#0f172a",
        "stroke": "#0f172a",
        "axis": "#334155",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "dot": "#f8fafc",
        "ramps": ["#1e3a5f", "#1d4ed8", "#0284c7", "#06b6d4", "#22d3ee", "#a5f3fc"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "aggregate_hexbins",
        "description": "Bin 2D (x, y, value?) points into flat-top axial (q, r) hexagonal cells.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "radius": {"type": "number"},
            },
            "required": ["points"],
        },
    },
    {
        "name": "compute_quantile_ramps",
        "description": "Compute discrete quantile or equal-interval bin edges and palette colors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array"},
                "bins": {"type": "integer"},
                "method": {"type": "string", "enum": ["quantile", "equal"]},
                "theme": {"type": "string", "enum": ["light", "dark"]},
            },
            "required": ["values"],
        },
    },
    {
        "name": "find_density_hotspots",
        "description": "Return top-K densest hex cells with neighbor counts and share of total points.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "radius": {"type": "number"},
                "top_k": {"type": "integer"},
                "metric": {"type": "string", "enum": ["count", "sum", "mean", "max"]},
            },
            "required": ["points"],
        },
    },
    {
        "name": "render_hexbin_svg",
        "description": "Render an accessible dark/light flat-top hexbin density SVG with discrete legend.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "radius": {"type": "number"},
                "metric": {"type": "string", "enum": ["count", "sum", "mean", "max"]},
                "bins": {"type": "integer"},
                "method": {"type": "string", "enum": ["quantile", "equal"]},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "title": {"type": "string"},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "show_points": {"type": "boolean"},
            },
            "required": ["points"],
        },
    },
    {
        "name": "export_hex_geojson",
        "description": "Export aggregated flat-top hex cells as a GeoJSON FeatureCollection dict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "radius": {"type": "number"},
            },
            "required": ["points"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_num(val: float) -> str:
    if abs(val) >= 100:
        return f"{val:.0f}"
    if abs(val) >= 10:
        return f"{val:.1f}"
    return f"{val:.2f}".rstrip("0").rstrip(".") or "0"


def _normalize_points(points: list[Any]) -> list[tuple[float, float, float]]:
    if not isinstance(points, list) or not points:
        raise ValueError("points must be a non-empty list")
    out: list[tuple[float, float, float]] = []
    for idx, pt in enumerate(points):
        if isinstance(pt, (list, tuple)) and len(pt) >= 2:
            x, y = float(pt[0]), float(pt[1])
            v = float(pt[2]) if len(pt) >= 3 and pt[2] is not None else 1.0
        elif isinstance(pt, dict) and "x" in pt and "y" in pt:
            x, y = float(pt["x"]), float(pt["y"])
            v = float(pt["value"]) if pt.get("value") is not None else 1.0
        else:
            raise ValueError(f"points[{idx}] must be [x, y, value?] or object with x/y")
        if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(v)):
            raise ValueError(f"points[{idx}] contains non-finite values")
        out.append((x, y, v))
    return out


def _cube_round(qf: float, rf: float) -> tuple[int, int]:
    sf = -qf - rf
    q, r, s = round(qf), round(rf), round(sf)
    qd, rd, sd = abs(q - qf), abs(r - rf), abs(s - sf)
    if qd > rd and qd > sd:
        q = -r - s
    elif rd > sd:
        r = -q - s
    return int(q), int(r)


def _pixel_to_axial(x: float, y: float, radius: float) -> tuple[int, int]:
    qf = (2.0 / 3.0 * x) / radius
    rf = (-1.0 / 3.0 * x + _SQRT3 / 3.0 * y) / radius
    return _cube_round(qf, rf)


def _axial_to_pixel(q: int, r: int, radius: float) -> tuple[float, float]:
    cx = radius * (1.5 * q)
    cy = radius * (_SQRT3 / 2.0 * q + _SQRT3 * r)
    return cx, cy


def _hex_corners(cx: float, cy: float, radius: float) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for i in range(6):
        ang = math.radians(60.0 * i)
        pts.append((cx + radius * math.cos(ang), cy + radius * math.sin(ang)))
    return pts


def aggregate_hexbins(points: list[Any], radius: float = 1.0) -> dict[str, Any]:
    """Aggregate 2D points into flat-top axial (q, r) hexagonal cells."""
    pts = _normalize_points(points)
    rad = float(radius)
    if not math.isfinite(rad) or rad <= 0:
        raise ValueError("radius must be a positive finite number")

    buckets: dict[tuple[int, int], list[float]] = {}
    for x, y, v in pts:
        key = _pixel_to_axial(x, y, rad)
        buckets.setdefault(key, []).append(v)

    cells: list[dict[str, Any]] = []
    for (q, r) in sorted(buckets.keys()):
        vals = buckets[(q, r)]
        cx, cy = _axial_to_pixel(q, r, rad)
        total = sum(vals)
        cells.append({
            "q": q,
            "r": r,
            "cx": round(cx, 4),
            "cy": round(cy, 4),
            "count": len(vals),
            "sum": round(total, 4),
            "mean": round(total / len(vals), 4),
            "max": round(max(vals), 4),
        })

    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return {
        "radius": rad,
        "point_count": len(pts),
        "cell_count": len(cells),
        "bounds": {"min_x": min(xs), "max_x": max(xs), "min_y": min(ys), "max_y": max(ys)},
        "cells": cells,
    }


def compute_quantile_ramps(
    values: list[float],
    bins: int = 5,
    method: str = "quantile",
    theme: str = "light",
) -> dict[str, Any]:
    """Compute discrete quantile or equal-interval bin edges and palette colors."""
    if not isinstance(values, list) or not values:
        raise ValueError("values must be a non-empty list")
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    m_key = (method or "quantile").strip().lower()
    if m_key not in {"quantile", "equal"}:
        raise ValueError("method must be 'quantile' or 'equal'")

    nums = sorted(float(v) for v in values)
    n_bins = max(2, min(len(_THEMES[t_key]["ramps"]), int(bins)))
    palette_src = _THEMES[t_key]["ramps"]
    if n_bins == len(palette_src):
        colors = list(palette_src)
    else:
        colors = [
            palette_src[round(i * (len(palette_src) - 1) / (n_bins - 1))]
            for i in range(n_bins)
        ]

    edges: list[float] = []
    if nums[0] == nums[-1]:
        edges = [nums[0]] * (n_bins + 1)
    elif m_key == "equal":
        step = (nums[-1] - nums[0]) / n_bins
        edges = [round(nums[0] + i * step, 4) for i in range(n_bins + 1)]
    else:
        for i in range(n_bins + 1):
            pos = (i / n_bins) * (len(nums) - 1)
            lo = int(math.floor(pos))
            hi = min(len(nums) - 1, lo + 1)
            frac = pos - lo
            edges.append(round(nums[lo] + frac * (nums[hi] - nums[lo]), 4))

    return {"method": m_key, "theme": t_key, "bins": n_bins, "edges": edges, "colors": colors}


def _color_for_value(val: float, edges: list[float], colors: list[str]) -> str:
    for i in range(len(colors) - 1):
        if val <= edges[i + 1]:
            return colors[i]
    return colors[-1]


def find_density_hotspots(
    points: list[Any],
    radius: float = 1.0,
    top_k: int = 5,
    metric: str = "count",
) -> dict[str, Any]:
    """Identify top-K densest hex cells and neighbor counts."""
    if metric not in {"count", "sum", "mean", "max"}:
        raise ValueError("metric must be 'count', 'sum', 'mean', or 'max'")
    agg = aggregate_hexbins(points, radius=radius)
    coord_set = {(c["q"], c["r"]) for c in agg["cells"]}
    total_pts = agg["point_count"]
    k = max(1, min(len(agg["cells"]), int(top_k)))

    ranked = sorted(agg["cells"], key=lambda c: (-c[metric], -c["count"], c["q"], c["r"]))[:k]
    hotspots = []
    for c in ranked:
        nbrs = sum(1 for dq, dr in _HEX_DIRS if (c["q"] + dq, c["r"] + dr) in coord_set)
        hotspots.append({
            **c,
            "neighbor_count": nbrs,
            "point_share": round(c["count"] / total_pts, 4),
        })
    return {"metric": metric, "point_count": total_pts, "hotspots": hotspots}


def export_hex_geojson(points: list[Any], radius: float = 1.0) -> dict[str, Any]:
    """Export aggregated flat-top hex cells as a GeoJSON FeatureCollection dict."""
    agg = aggregate_hexbins(points, radius=radius)
    rad = agg["radius"]
    features = []
    for c in agg["cells"]:
        ring = [[round(px, 4), round(py, 4)] for px, py in _hex_corners(c["cx"], c["cy"], rad)]
        ring.append(ring[0])
        features.append({
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": [ring]},
            "properties": {
                "q": c["q"], "r": c["r"],
                "count": c["count"], "sum": c["sum"],
                "mean": c["mean"], "max": c["max"],
            },
        })
    return {"type": "FeatureCollection", "features": features}


def render_hexbin_svg(
    points: list[Any],
    radius: float = 1.0,
    metric: str = "count",
    bins: int = 5,
    method: str = "quantile",
    theme: str = "light",
    title: str = "Hexbin Density Map",
    width: int = 680,
    height: int = 440,
    show_points: bool = False,
) -> dict[str, Any]:
    """Render an accessible dark/light flat-top hexbin density SVG."""
    if metric not in {"count", "sum", "mean", "max"}:
        raise ValueError("metric must be 'count', 'sum', 'mean', or 'max'")
    agg = aggregate_hexbins(points, radius=radius)
    ramp = compute_quantile_ramps([c[metric] for c in agg["cells"]], bins=bins, method=method, theme=theme)
    th = _THEMES[ramp["theme"]]
    rad = agg["radius"]
    w, h = max(320, int(width)), max(260, int(height))
    pad_l, pad_r, pad_t, pad_b = 44.0, 44.0, 62.0, 66.0

    # Determine full bounding box over hex polygons
    all_corners = [pt for c in agg["cells"] for pt in _hex_corners(c["cx"], c["cy"], rad)]
    min_x = min(p[0] for p in all_corners)
    max_x = max(p[0] for p in all_corners)
    min_y = min(p[1] for p in all_corners)
    max_y = max(p[1] for p in all_corners)
    span_x = max(1e-6, max_x - min_x)
    span_y = max(1e-6, max_y - min_y)
    scale = min((w - pad_l - pad_r) / span_x, (h - pad_t - pad_b) / span_y)
    ox = pad_l + ((w - pad_l - pad_r) - span_x * scale) * 0.5
    oy = pad_t + ((h - pad_t - pad_b) - span_y * scale) * 0.5

    def to_svg(px: float, py: float) -> tuple[float, float]:
        return ox + (px - min_x) * scale, oy + (max_y - py) * scale

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="hx-title hx-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="hx-title">{_esc(title)}</title>',
        f'<desc id="hx-desc">Hexbin density map with {agg["cell_count"]} cells from {agg["point_count"]} points colored by {metric}.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{agg["point_count"]} points | {agg["cell_count"]} hex cells | metric: {metric} ({ramp["method"]})</text>',
        f'<rect x="{pad_l - 8:.1f}" y="{pad_t - 8:.1f}" width="{w - pad_l - pad_r + 16:.1f}" height="{h - pad_t - pad_b + 16:.1f}" fill="none" stroke="{th["axis"]}" stroke-width="1" rx="4"/>',
    ]

    for c in agg["cells"]:
        col = _color_for_value(c[metric], ramp["edges"], ramp["colors"])
        poly_pts = " ".join(f"{sx:.1f},{sy:.1f}" for px, py in _hex_corners(c["cx"], c["cy"], rad) for sx, sy in [to_svg(px, py)])
        tip = f"cell ({c['q']},{c['r']}) count={c['count']} sum={_fmt_num(c['sum'])} mean={_fmt_num(c['mean'])}"
        parts.append(
            f'<polygon points="{poly_pts}" fill="{col}" stroke="{th["stroke"]}" stroke-width="1.4"><title>{_esc(tip)}</title></polygon>'
        )

    if show_points:
        for x, y, _v in _normalize_points(points):
            sx, sy = to_svg(x, y)
            parts.append(f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="2.0" fill="{th["dot"]}" fill-opacity="0.55"/>')

    # Discrete quantile legend bar
    leg_x = 24.0
    leg_y = h - 30.0
    sw_w = 42.0
    parts.append(f'<text x="{leg_x:.1f}" y="{leg_y - 6:.1f}" fill="{th["muted"]}" font-size="9.5">{metric} ({ramp["method"]}):</text>')
    for i, col in enumerate(ramp["colors"]):
        bx = leg_x + i * (sw_w + 4)
        parts.append(f'<rect x="{bx:.1f}" y="{leg_y:.1f}" width="{sw_w:.1f}" height="10" rx="2" fill="{col}"/>')
        if i == 0:
            parts.append(f'<text x="{bx:.1f}" y="{leg_y + 21:.1f}" fill="{th["muted"]}" font-size="9">{_fmt_num(ramp["edges"][0])}</text>')
        if i == len(ramp["colors"]) - 1:
            parts.append(f'<text x="{bx + sw_w:.1f}" y="{leg_y + 21:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="9">{_fmt_num(ramp["edges"][-1])}</text>')

    parts.append("</svg>")
    return {
        "point_count": agg["point_count"],
        "cell_count": agg["cell_count"],
        "metric": metric,
        "edges": ramp["edges"],
        "width": w,
        "height": h,
        "theme": ramp["theme"],
        "accessible": True,
        "svg": "\n".join(parts),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "aggregate_hexbins":
            res = aggregate_hexbins(payload["points"], radius=float(payload.get("radius", 1.0)))
        elif name == "compute_quantile_ramps":
            res = compute_quantile_ramps(
                payload["values"],
                bins=int(payload.get("bins", 5)),
                method=str(payload.get("method", "quantile")),
                theme=str(payload.get("theme", "light")),
            )
        elif name == "find_density_hotspots":
            res = find_density_hotspots(
                payload["points"],
                radius=float(payload.get("radius", 1.0)),
                top_k=int(payload.get("top_k", 5)),
                metric=str(payload.get("metric", "count")),
            )
        elif name == "render_hexbin_svg":
            res = render_hexbin_svg(
                payload["points"],
                radius=float(payload.get("radius", 1.0)),
                metric=str(payload.get("metric", "count")),
                bins=int(payload.get("bins", 5)),
                method=str(payload.get("method", "quantile")),
                theme=str(payload.get("theme", "light")),
                title=str(payload.get("title", "Hexbin Density Map")),
                width=int(payload.get("width", 680)),
                height=int(payload.get("height", 440)),
                show_points=bool(payload.get("show_points", False)),
            )
        elif name == "export_hex_geojson":
            res = export_hex_geojson(payload["points"], radius=float(payload.get("radius", 1.0)))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SVG hexbin density map generator")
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
