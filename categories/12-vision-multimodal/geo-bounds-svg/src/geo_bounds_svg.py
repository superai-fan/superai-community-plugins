"""Pure-math GeoJSON-lite geometry toolkit and SVG map preview renderer."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-geo-bounds-svg"
_SVG_NS = "http://www.w3.org/2000/svg"
_EARTH_RADIUS_KM = 6371.0088

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_bounds_centroid",
        "description": "Compute bounding box, span, center, and centroid for GeoJSON-lite geometry or FeatureCollection.",
        "inputSchema": {
            "type": "object",
            "properties": {"geojson": {"type": "object"}},
            "required": ["geojson"],
        },
    },
    {
        "name": "haversine_distance",
        "description": "Compute Haversine great-circle distance and initial bearing for a coordinate sequence.",
        "inputSchema": {
            "type": "object",
            "properties": {"coords": {"type": "array"}},
            "required": ["coords"],
        },
    },
    {
        "name": "polygon_area",
        "description": "Compute approximate spherical polygon area in km^2 and winding direction (CCW/CW).",
        "inputSchema": {
            "type": "object",
            "properties": {"ring": {"type": "array"}},
            "required": ["ring"],
        },
    },
    {
        "name": "simplify_polyline",
        "description": "Simplify a coordinate polyline using Douglas-Peucker algorithm.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "coords": {"type": "array"},
                "tolerance": {"type": "number"},
            },
            "required": ["coords", "tolerance"],
        },
    },
    {
        "name": "render_geo_svg",
        "description": "Render an accessible dark/light equirectangular or Mercator SVG map preview.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "geojson": {"type": "object"},
                "projection": {"type": "string", "enum": ["equirectangular", "mercator"]},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "title": {"type": "string"},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["geojson"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _check_coord(pt: Any) -> tuple[float, float]:
    if not isinstance(pt, (list, tuple)) or len(pt) < 2:
        raise ValueError(f"Invalid coordinate: {pt!r}")
    lon, lat = float(pt[0]), float(pt[1])
    if not (math.isfinite(lon) and math.isfinite(lat)):
        raise ValueError("Coordinates must be finite")
    if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
        raise ValueError(f"Coordinate out of lon/lat range: [{lon}, {lat}]")
    return lon, lat


def _iter_features(obj: dict[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(obj, dict) or "type" not in obj:
        raise ValueError("geojson must be an object with 'type'")
    t = obj["type"]
    if t == "FeatureCollection":
        feats = obj.get("features", [])
        if not isinstance(feats, list):
            raise ValueError("FeatureCollection.features must be a list")
        return [f for f in feats if isinstance(f, dict) and isinstance(f.get("geometry"), dict)]
    if t == "Feature":
        geom = obj.get("geometry")
        if not isinstance(geom, dict):
            raise ValueError("Feature must contain a geometry object")
        return [obj]
    return [{"type": "Feature", "geometry": obj, "properties": {}}]


def _extract_all_points(obj: dict[str, Any]) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for feat in _iter_features(obj):
        geom = feat["geometry"]
        gt = geom.get("type")
        coords = geom.get("coordinates")
        if gt == "Point":
            pts.append(_check_coord(coords))
        elif gt == "LineString":
            pts.extend(_check_coord(c) for c in coords)
        elif gt == "Polygon":
            for ring in coords:
                pts.extend(_check_coord(c) for c in ring)
        elif gt == "MultiPoint":
            pts.extend(_check_coord(c) for c in coords)
        elif gt == "MultiLineString":
            for line in coords:
                pts.extend(_check_coord(c) for c in line)
        else:
            raise ValueError(f"Unsupported geometry type: {gt!r}")
    if not pts:
        raise ValueError("No coordinates found in geojson")
    return pts


def compute_bounds_centroid(geojson: dict[str, Any]) -> dict[str, Any]:
    """Compute bounding box, spans, bbox center, and vertex centroid."""
    pts = _extract_all_points(geojson)
    lons = [p[0] for p in pts]
    lats = [p[1] for p in pts]
    min_lon, max_lon = min(lons), max(lons)
    min_lat, max_lat = min(lats), max(lats)
    return {
        "point_count": len(pts),
        "bbox": [round(min_lon, 6), round(min_lat, 6), round(max_lon, 6), round(max_lat, 6)],
        "span_deg": [round(max_lon - min_lon, 6), round(max_lat - min_lat, 6)],
        "bbox_center": [round((min_lon + max_lon) / 2.0, 6), round((min_lat + max_lat) / 2.0, 6)],
        "centroid": [round(sum(lons) / len(lons), 6), round(sum(lats) / len(lats), 6)],
    }


def _hav_pair(p1: tuple[float, float], p2: tuple[float, float]) -> tuple[float, float]:
    lon1, lat1 = math.radians(p1[0]), math.radians(p1[1])
    lon2, lat2 = math.radians(p2[0]), math.radians(p2[1])
    dlon, dlat = lon2 - lon1, lat2 - lat1
    a = math.sin(dlat / 2.0) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2.0) ** 2
    dist_km = 2.0 * _EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))
    y = math.sin(dlon) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    bearing = (math.degrees(math.atan2(y, x)) + 360.0) % 360.0
    return dist_km, bearing


def haversine_distance(coords: list[list[float]]) -> dict[str, Any]:
    """Compute great-circle distance and initial bearing for a coordinate sequence."""
    if not isinstance(coords, list) or len(coords) < 2:
        raise ValueError("coords must contain at least 2 [lon, lat] points")
    pts = [_check_coord(c) for c in coords]
    total_km = 0.0
    segments: list[float] = []
    first_bearing = 0.0
    for i in range(len(pts) - 1):
        dkm, brg = _hav_pair(pts[i], pts[i + 1])
        if i == 0:
            first_bearing = brg
        segments.append(round(dkm, 4))
        total_km += dkm
    return {
        "segment_count": len(segments),
        "distance_km": round(total_km, 4),
        "distance_miles": round(total_km * 0.621371, 4),
        "distance_meters": round(total_km * 1000.0, 2),
        "initial_bearing_deg": round(first_bearing, 2),
        "segments_km": segments,
    }


def polygon_area(ring: list[list[float]]) -> dict[str, Any]:
    """Compute approximate spherical polygon area in km^2 and winding direction."""
    if not isinstance(ring, list) or len(ring) < 3:
        raise ValueError("ring must contain at least 3 [lon, lat] coordinates")
    pts = [_check_coord(c) for c in ring]
    if pts[0] != pts[-1]:
        pts.append(pts[0])
    # Shoelace signed area in degrees for winding order + spherical excess approx.
    signed_deg = 0.0
    sph_sum = 0.0
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        signed_deg += x1 * y2 - x2 * y1
        sph_sum += (math.radians(x2) - math.radians(x1)) * (2.0 + math.sin(math.radians(y1)) + math.sin(math.radians(y2)))
    area_km2 = abs(sph_sum) * (_EARTH_RADIUS_KM ** 2) / 2.0
    winding = "CCW" if signed_deg > 0 else ("CW" if signed_deg < 0 else "degenerate")
    return {
        "vertex_count": len(pts) - 1,
        "area_km2": round(area_km2, 4),
        "area_hectares": round(area_km2 * 100.0, 2),
        "winding": winding,
    }


def _perp_dist(pt: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    if abs(dx) < 1e-12 and abs(dy) < 1e-12:
        return math.hypot(pt[0] - a[0], pt[1] - a[1])
    num = abs(dy * pt[0] - dx * pt[1] + b[0] * a[1] - b[1] * a[0])
    return num / math.hypot(dx, dy)


def _dp_simplify(pts: list[tuple[float, float]], tol: float) -> list[tuple[float, float]]:
    if len(pts) <= 2:
        return pts
    max_d = -1.0
    idx = 0
    for i in range(1, len(pts) - 1):
        d = _perp_dist(pts[i], pts[0], pts[-1])
        if d > max_d:
            max_d = d
            idx = i
    if max_d > tol:
        left = _dp_simplify(pts[:idx + 1], tol)
        right = _dp_simplify(pts[idx:], tol)
        return left[:-1] + right
    return [pts[0], pts[-1]]


def simplify_polyline(coords: list[list[float]], tolerance: float) -> dict[str, Any]:
    """Simplify a coordinate polyline using Douglas-Peucker."""
    if not isinstance(coords, list) or len(coords) < 2:
        raise ValueError("coords must contain at least 2 points")
    tol = float(tolerance)
    if tol < 0 or not math.isfinite(tol):
        raise ValueError("tolerance must be a non-negative finite number")
    pts = [_check_coord(c) for c in coords]
    kept = _dp_simplify(pts, tol)
    return {
        "original_count": len(pts),
        "simplified_count": len(kept),
        "reduction_ratio": round(1.0 - len(kept) / len(pts), 4),
        "coords": [[round(p[0], 6), round(p[1], 6)] for p in kept],
    }


def _merc_y(lat: float) -> float:
    clamped = max(-85.0511, min(85.0511, lat))
    rad = math.radians(clamped)
    return math.degrees(math.log(math.tan(math.pi / 4.0 + rad / 2.0)))


def render_geo_svg(
    geojson: dict[str, Any],
    projection: str = "equirectangular",
    theme: str = "light",
    title: str = "GeoJSON Map Preview",
    width: int = 640,
    height: int = 420,
) -> dict[str, Any]:
    """Render an accessible dark/light SVG map preview."""
    if projection not in ("equirectangular", "mercator"):
        raise ValueError("projection must be 'equirectangular' or 'mercator'")
    if theme not in ("light", "dark"):
        raise ValueError("theme must be 'light' or 'dark'")
    feats = _iter_features(geojson)
    pts = _extract_all_points(geojson)
    w = max(240, min(2048, int(width)))
    h = max(180, min(1600, int(height)))
    pad_l, pad_r, pad_t, pad_b = 40.0, 28.0, 56.0, 32.0
    pw, ph = w - pad_l - pad_r, h - pad_t - pad_b

    proj_fn = (lambda lon, lat: (lon, _merc_y(lat))) if projection == "mercator" else (lambda lon, lat: (lon, lat))
    p_pts = [proj_fn(lon, lat) for lon, lat in pts]
    x_min, x_max = min(p[0] for p in p_pts), max(p[0] for p in p_pts)
    y_min, y_max = min(p[1] for p in p_pts), max(p[1] for p in p_pts)
    dx = max(0.01, x_max - x_min)
    dy = max(0.01, y_max - y_min)
    x_min -= dx * 0.1
    x_max += dx * 0.1
    y_min -= dy * 0.1
    y_max += dy * 0.1
    scale = min(pw / (x_max - x_min), ph / (y_max - y_min))
    ox = pad_l + (pw - (x_max - x_min) * scale) / 2.0
    oy = pad_t + (ph - (y_max - y_min) * scale) / 2.0

    def to_xy(lon: float, lat: float) -> tuple[float, float]:
        px, py = proj_fn(lon, lat)
        return ox + (px - x_min) * scale, oy + (y_max - py) * scale

    bg = "#ffffff" if theme == "light" else "#0f172a"
    panel = "#f8fafc" if theme == "light" else "#1e293b"
    grid = "#e2e8f0" if theme == "light" else "#334155"
    txt = "#0f172a" if theme == "light" else "#f1f5f9"
    muted = "#64748b" if theme == "light" else "#94a3b8"
    accent = "#2563eb" if theme == "light" else "#60a5fa"

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="geo-title geo-desc" style="font-family:system-ui,sans-serif;background:{bg}">',
        f'<title id="geo-title">{_esc(title)}</title>',
        f'<desc id="geo-desc">{projection} preview of {len(feats)} features ({len(pts)} vertices).</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{bg}"/>',
        f'<text x="20" y="28" fill="{txt}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="44" fill="{muted}" font-size="11">{projection} | {len(feats)} features</text>',
        f'<rect x="{pad_l}" y="{pad_t}" width="{pw}" height="{ph}" rx="4" fill="{panel}" stroke="{grid}"/>',
    ]
    for i in range(1, 4):
        gx = pad_l + pw * i / 4.0
        gy = pad_t + ph * i / 4.0
        parts.append(f'<line x1="{gx:.1f}" y1="{pad_t}" x2="{gx:.1f}" y2="{pad_t + ph}" stroke="{grid}" stroke-dasharray="3,3"/>')
        parts.append(f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{pad_l + pw}" y2="{gy:.1f}" stroke="{grid}" stroke-dasharray="3,3"/>')

    for idx, feat in enumerate(feats):
        geom = feat["geometry"]
        gt = geom["type"]
        props = feat.get("properties") or {}
        label = str(props.get("name") or f"{gt} {idx + 1}")
        coords = geom["coordinates"]
        if gt == "Point":
            cx, cy = to_xy(*_check_coord(coords))
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="5" fill="{accent}" stroke="{bg}" stroke-width="1.5"><title>{_esc(label)}</title></circle>')
        elif gt == "LineString":
            d = " ".join(f"{'M' if i == 0 else 'L'} {to_xy(*_check_coord(c))[0]:.1f} {to_xy(*_check_coord(c))[1]:.1f}" for i, c in enumerate(coords))
            parts.append(f'<path d="{d}" fill="none" stroke="{accent}" stroke-width="2.2" stroke-linecap="round"><title>{_esc(label)}</title></path>')
        elif gt == "Polygon":
            ring = coords[0]
            d = " ".join(f"{'M' if i == 0 else 'L'} {to_xy(*_check_coord(c))[0]:.1f} {to_xy(*_check_coord(c))[1]:.1f}" for i, c in enumerate(ring)) + " Z"
            parts.append(f'<path d="{d}" fill="{accent}" fill-opacity="0.22" stroke="{accent}" stroke-width="1.8"><title>{_esc(label)}</title></path>')

    parts.append("</svg>")
    return {
        "projection": projection,
        "feature_count": len(feats),
        "width": w,
        "height": h,
        "accessible": True,
        "svg": "\n".join(parts),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "compute_bounds_centroid":
            res = compute_bounds_centroid(payload["geojson"])
        elif name == "haversine_distance":
            res = haversine_distance(payload["coords"])
        elif name == "polygon_area":
            res = polygon_area(payload["ring"])
        elif name == "simplify_polyline":
            res = simplify_polyline(payload["coords"], payload["tolerance"])
        elif name == "render_geo_svg":
            res = render_geo_svg(
                payload["geojson"],
                projection=str(payload.get("projection", "equirectangular")),
                theme=str(payload.get("theme", "light")),
                title=str(payload.get("title", "GeoJSON Map Preview")),
                width=int(payload.get("width", 640)),
                height=int(payload.get("height", 420)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="GeoJSON geometry toolkit and SVG map preview")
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
