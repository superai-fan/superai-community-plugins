"""Pure-stdlib bounded 2D Voronoi partition and Lloyd relaxation SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-svg-voronoi-lite"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "border": "#334155",
        "cell_stroke": "#ffffff",
        "text": "#0f172a",
        "dot": "#0f172a",
        "palette": ["#93c5fd", "#6ee7b7", "#fcd34d", "#c4b5fd", "#67e8f9", "#f9a8d4", "#bef264", "#fdba74"],
    },
    "dark": {
        "bg": "#0f172a",
        "border": "#94a3b8",
        "cell_stroke": "#0f172a",
        "text": "#f8fafc",
        "dot": "#ffffff",
        "palette": ["#1d4ed8", "#047857", "#b45309", "#6d28d9", "#0e7490", "#be185d", "#4d7c0f", "#c2410c"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_voronoi_cells",
        "description": "Compute bounded Voronoi polygon cells via exact half-plane clipping.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sites": {"type": "array", "items": {"type": "object"}},
                "width": {"type": "number"},
                "height": {"type": "number"},
            },
            "required": ["sites"],
        },
    },
    {
        "name": "find_nearest_site",
        "description": "Query nearest Voronoi site and distance margin for test points.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sites": {"type": "array", "items": {"type": "object"}},
                "queries": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["sites", "queries"],
        },
    },
    {
        "name": "relax_lloyd_step",
        "description": "Run Lloyd centroidal relaxation iterations to equalize Voronoi cell areas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sites": {"type": "array", "items": {"type": "object"}},
                "width": {"type": "number"},
                "height": {"type": "number"},
                "iterations": {"type": "integer"},
            },
            "required": ["sites"],
        },
    },
    {
        "name": "compute_partition_stats",
        "description": "Compute area uniformity, CV, and minimum site separation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sites": {"type": "array", "items": {"type": "object"}},
                "width": {"type": "number"},
                "height": {"type": "number"},
            },
            "required": ["sites"],
        },
    },
    {
        "name": "render_voronoi_svg",
        "description": "Render an accessible dark/light Voronoi partition diagram SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sites": {"type": "array", "items": {"type": "object"}},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
            },
            "required": ["sites"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _norm_sites(sites: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(sites, list) or not sites:
        raise ValueError("sites must be a non-empty list")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(sites):
        if not isinstance(raw, dict):
            raise ValueError(f"sites[{idx}] must be an object")
        sid = str(raw.get("id") or raw.get("label") or f"S{idx + 1}").strip()
        if sid in seen:
            raise ValueError(f"Duplicate site id: {sid!r}")
        seen.add(sid)
        x, y = float(raw["x"]), float(raw["y"])
        if not (math.isfinite(x) and math.isfinite(y)):
            raise ValueError(f"Site {sid!r} coordinates must be finite")
        out.append({"id": sid, "label": str(raw.get("label") or sid), "x": x, "y": y})
    return out


def _clip_half_plane(
    poly: list[tuple[float, float]],
    ax: float,
    ay: float,
    bx: float,
    by: float,
) -> list[tuple[float, float]]:
    """Sutherland-Hodgman clip keeping points closer to (ax, ay) than (bx, by)."""
    if not poly:
        return []
    mx, my = (ax + bx) / 2.0, (ay + by) / 2.0
    nx, ny = ax - bx, ay - by  # points toward site A

    def inside(p: tuple[float, float]) -> float:
        return (p[0] - mx) * nx + (p[1] - my) * ny

    out: list[tuple[float, float]] = []
    n = len(poly)
    for i in range(n):
        p1, p2 = poly[i], poly[(i + 1) % n]
        d1, d2 = inside(p1), inside(p2)
        if d1 >= -1e-9:
            out.append(p1)
            if d2 < -1e-9:
                t = d1 / (d1 - d2)
                out.append((p1[0] + t * (p2[0] - p1[0]), p1[1] + t * (p2[1] - p1[1])))
        elif d2 >= -1e-9:
            t = d1 / (d1 - d2)
            out.append((p1[0] + t * (p2[0] - p1[0]), p1[1] + t * (p2[1] - p1[1])))
    return out


def _poly_area_centroid(poly: list[tuple[float, float]]) -> tuple[float, tuple[float, float]]:
    if len(poly) < 3:
        return 0.0, (0.0, 0.0)
    a2 = 0.0
    cx = 0.0
    cy = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        cross = x1 * y2 - x2 * y1
        a2 += cross
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    area = abs(a2) / 2.0
    if area < 1e-9:
        return 0.0, (sum(p[0] for p in poly) / n, sum(p[1] for p in poly) / n)
    return area, (cx / (3.0 * a2), cy / (3.0 * a2))


def compute_voronoi_cells(
    sites: list[dict[str, Any]],
    width: float = 500.0,
    height: float = 360.0,
) -> dict[str, Any]:
    """Compute bounded Voronoi polygons via exact half-plane clipping."""
    w, h = float(width), float(height)
    if w <= 0 or h <= 0:
        raise ValueError("width and height must be positive")
    norm = _norm_sites(sites)
    box = [(0.0, 0.0), (w, 0.0), (w, h), (0.0, h)]
    total_area = w * h
    cells: list[dict[str, Any]] = []
    for i, si in enumerate(norm):
        poly = list(box)
        for j, sj in enumerate(norm):
            if i == j:
                continue
            if abs(si["x"] - sj["x"]) < 1e-9 and abs(si["y"] - sj["y"]) < 1e-9:
                continue
            poly = _clip_half_plane(poly, si["x"], si["y"], sj["x"], sj["y"])
        area, (cx, cy) = _poly_area_centroid(poly)
        cells.append({
            "id": si["id"],
            "label": si["label"],
            "site": [round(si["x"], 2), round(si["y"], 2)],
            "centroid": [round(cx, 2), round(cy, 2)],
            "area": round(area, 2),
            "share_pct": round((area / total_area) * 100.0, 2),
            "polygon": [[round(p[0], 2), round(p[1], 2)] for p in poly],
        })
    return {"width": w, "height": h, "cell_count": len(cells), "cells": cells}


def find_nearest_site(sites: list[dict[str, Any]], queries: list[dict[str, Any]]) -> dict[str, Any]:
    """Find nearest Voronoi site and distance margin for each query point."""
    norm = _norm_sites(sites)
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    results = []
    for q in queries:
        qx, qy = float(q["x"]), float(q["y"])
        dists = sorted(((math.hypot(qx - s["x"], qy - s["y"]), s["id"]) for s in norm), key=lambda t: t[0])
        nearest_d, nearest_id = dists[0]
        margin = (dists[1][0] - nearest_d) if len(dists) > 1 else nearest_d
        results.append({
            "point": [qx, qy],
            "nearest_id": nearest_id,
            "distance": round(nearest_d, 4),
            "margin_to_second": round(margin, 4),
        })
    return {"query_count": len(results), "results": results}


def relax_lloyd_step(
    sites: list[dict[str, Any]],
    width: float = 500.0,
    height: float = 360.0,
    iterations: int = 2,
) -> dict[str, Any]:
    """Run Lloyd centroidal relaxation iterations."""
    cur = _norm_sites(sites)
    iters = max(1, min(20, int(iterations)))
    total_shift = 0.0
    for _ in range(iters):
        cells = compute_voronoi_cells(cur, width=width, height=height)["cells"]
        nxt = []
        for s, cell in zip(cur, cells):
            if cell["area"] > 0:
                nx, ny = cell["centroid"]
            else:
                nx, ny = s["x"], s["y"]
            total_shift += math.hypot(nx - s["x"], ny - s["y"])
            nxt.append({"id": s["id"], "label": s["label"], "x": round(nx, 2), "y": round(ny, 2)})
        cur = nxt
    stats = compute_partition_stats(cur, width=width, height=height)
    return {
        "iterations": iters,
        "total_shift": round(total_shift, 3),
        "uniformity_score": stats["uniformity_score"],
        "sites": cur,
    }


def compute_partition_stats(
    sites: list[dict[str, Any]],
    width: float = 500.0,
    height: float = 360.0,
) -> dict[str, Any]:
    """Compute cell area uniformity, CV, and minimum site separation."""
    norm = _norm_sites(sites)
    cells = compute_voronoi_cells(norm, width=width, height=height)["cells"]
    areas = [c["area"] for c in cells]
    mean_a = statistics.fmean(areas)
    sd_a = statistics.pstdev(areas) if len(areas) > 1 else 0.0
    cv = sd_a / max(mean_a, 1e-9)
    min_sep = float("inf")
    for i in range(len(norm)):
        for j in range(i + 1, len(norm)):
            min_sep = min(min_sep, math.hypot(norm[i]["x"] - norm[j]["x"], norm[i]["y"] - norm[j]["y"]))
    return {
        "cell_count": len(cells),
        "min_area": round(min(areas), 2),
        "max_area": round(max(areas), 2),
        "mean_area": round(mean_a, 2),
        "area_cv": round(cv, 4),
        "uniformity_score": round(max(0.0, 100.0 * (1.0 - min(1.0, cv))), 1),
        "min_site_separation": round(min_sep, 2) if math.isfinite(min_sep) else 0.0,
    }


def render_voronoi_svg(
    sites: list[dict[str, Any]],
    width: int = 560,
    height: int = 380,
    title: str = "Voronoi Partition",
    theme: str = "light",
) -> dict[str, Any]:
    """Render an accessible dark/light Voronoi partition diagram SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    w, h = max(240, int(width)), max(200, int(height))
    pad_x, pad_top, pad_bot = 24, 52, 20
    cw, ch = w - pad_x * 2, h - pad_top - pad_bot
    res = compute_voronoi_cells(sites, width=cw, height=ch)

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="vr-title vr-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="vr-title">{_esc(title)}</title>',
        f'<desc id="vr-desc">Voronoi diagram with {res["cell_count"]} bounded cells.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="{pad_x}" y="30" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
    ]
    for idx, cell in enumerate(res["cells"]):
        if len(cell["polygon"]) < 3:
            continue
        col = th["palette"][idx % len(th["palette"])]
        pts = " ".join(f"{pad_x + p[0]:.1f},{pad_top + p[1]:.1f}" for p in cell["polygon"])
        tip = f"{cell['label']}: {cell['share_pct']:.1f}% area"
        parts.append(f'<polygon points="{pts}" fill="{col}" fill-opacity="0.72" stroke="{th["cell_stroke"]}" stroke-width="2"><title>{_esc(tip)}</title></polygon>')
        sx, sy = pad_x + cell["site"][0], pad_top + cell["site"][1]
        parts.append(f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="4.2" fill="{th["dot"]}"/>')
        parts.append(f'<text x="{sx:.1f}" y="{sy - 8:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="10.5" font-weight="600">{_esc(cell["label"])}</text>')

    parts.append(f'<rect x="{pad_x}" y="{pad_top}" width="{cw}" height="{ch}" fill="none" stroke="{th["border"]}" stroke-width="1.4"/>')
    parts.append("</svg>")
    return {"cell_count": res["cell_count"], "width": w, "height": h, "theme": t_key, "accessible": True, "svg": "\n".join(parts)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "compute_voronoi_cells":
            res = compute_voronoi_cells(payload["sites"], width=float(payload.get("width", 500)), height=float(payload.get("height", 360)))
        elif name == "find_nearest_site":
            res = find_nearest_site(payload["sites"], payload["queries"])
        elif name == "relax_lloyd_step":
            res = relax_lloyd_step(payload["sites"], width=float(payload.get("width", 500)), height=float(payload.get("height", 360)), iterations=int(payload.get("iterations", 2)))
        elif name == "compute_partition_stats":
            res = compute_partition_stats(payload["sites"], width=float(payload.get("width", 500)), height=float(payload.get("height", 360)))
        elif name == "render_voronoi_svg":
            res = render_voronoi_svg(
                payload["sites"], width=int(payload.get("width", 560)), height=int(payload.get("height", 380)),
                title=str(payload.get("title", "Voronoi Partition")), theme=str(payload.get("theme", "light")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Bounded 2D Voronoi partition SVG generator")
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
