"""Pure-stdlib 2D scalar-field marching-squares contour map and elevation-band SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-svg-contour-grid"
_SVG_NS = "http://www.w3.org/2000/svg"

# Marching-squares edge intersection table (edges: 0=top, 1=right, 2=bottom, 3=left).
_MS_SEGMENTS: dict[int, list[tuple[int, int]]] = {
    0: [], 15: [],
    1: [(3, 2)], 14: [(3, 2)],
    2: [(2, 1)], 13: [(2, 1)],
    3: [(3, 1)], 12: [(3, 1)],
    4: [(0, 1)], 11: [(0, 1)],
    5: [(3, 0), (2, 1)],
    6: [(0, 2)], 9: [(0, 2)],
    7: [(3, 0)], 8: [(3, 0)],
    10: [(0, 1), (3, 2)],
}

_RAMPS: dict[str, list[str]] = {
    "terrain": ["#dbeafe", "#a7f3d0", "#fef08a", "#fdba74", "#fca5a5", "#e9d5ff"],
    "ocean": ["#eff6ff", "#bfdbfe", "#60a5fa", "#2563eb", "#1d4ed8", "#1e3a8a"],
    "viridis": ["#440154", "#3b528b", "#21918c", "#5ec962", "#b5de2b", "#fde725"],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_field_stats",
        "description": "Compute min/max/mean/range, auto contour levels, and steepest gradient cell.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "grid": {"type": "array"},
                "levels": {"type": "integer"},
            },
            "required": ["grid"],
        },
    },
    {
        "name": "extract_contour_segments",
        "description": "Extract marching-squares-lite isoline segments for each contour level.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "grid": {"type": "array"},
                "thresholds": {"type": "array", "items": {"type": "number"}},
                "levels": {"type": "integer"},
            },
            "required": ["grid"],
        },
    },
    {
        "name": "render_contour_svg",
        "description": "Render an accessible dark/light elevation-band and isoline contour SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "grid": {"type": "array"},
                "levels": {"type": "integer"},
                "palette": {"type": "string", "enum": list(_RAMPS)},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "title": {"type": "string"},
                "cell_size": {"type": "integer"},
            },
            "required": ["grid"],
        },
    },
    {
        "name": "sample_field_peaks",
        "description": "Detect local maxima (peaks) and local minima (valleys) in a 2D scalar grid.",
        "inputSchema": {
            "type": "object",
            "properties": {"grid": {"type": "array"}},
            "required": ["grid"],
        },
    },
    {
        "name": "smooth_field_grid",
        "description": "Apply 3x3 box smoothing pass(es) over a 2D scalar grid.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "grid": {"type": "array"},
                "passes": {"type": "integer"},
            },
            "required": ["grid"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _validate_grid(grid: Any) -> list[list[float]]:
    if not isinstance(grid, list) or len(grid) < 2:
        raise ValueError("grid must be a 2D list with at least 2 rows")
    out: list[list[float]] = []
    width: int | None = None
    for ri, row in enumerate(grid):
        if not isinstance(row, list) or len(row) < 2:
            raise ValueError(f"grid[{ri}] must have at least 2 columns")
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise ValueError("grid must be rectangular")
        vals = [float(v) for v in row]
        if any(not math.isfinite(v) for v in vals):
            raise ValueError("grid values must be finite numbers")
        out.append(vals)
    return out


def _auto_thresholds(lo: float, hi: float, levels: int) -> list[float]:
    n = max(1, min(16, int(levels)))
    if math.isclose(lo, hi, abs_tol=1e-12):
        return [round(lo, 6)]
    step = (hi - lo) / (n + 1)
    return [round(lo + step * (i + 1), 4) for i in range(n)]


def compute_field_stats(grid: list[list[float]], levels: int = 5) -> dict[str, Any]:
    """Compute scalar field summary stats, auto thresholds, and max gradient."""
    g = _validate_grid(grid)
    rows, cols = len(g), len(g[0])
    flat = [v for r in g for v in r]
    lo, hi = min(flat), max(flat)
    max_grad = 0.0
    max_cell = [0, 0]
    for r in range(rows):
        for c in range(cols):
            dx = abs(g[r][min(cols - 1, c + 1)] - g[r][max(0, c - 1)]) / 2.0
            dy = abs(g[min(rows - 1, r + 1)][c] - g[max(0, r - 1)][c]) / 2.0
            mag = math.hypot(dx, dy)
            if mag > max_grad:
                max_grad = mag
                max_cell = [r, c]
    return {
        "shape": [rows, cols],
        "min": round(lo, 4),
        "max": round(hi, 4),
        "mean": round(statistics.fmean(flat), 4),
        "range": round(hi - lo, 4),
        "max_gradient": round(max_grad, 4),
        "steepest_cell": max_cell,
        "auto_thresholds": _auto_thresholds(lo, hi, levels),
    }


def _interp_edge(edge: int, v_tl: float, v_tr: float, v_br: float, v_bl: float, thr: float, x: int, y: int) -> tuple[float, float]:
    def frac(a: float, b: float) -> float:
        d = b - a
        return 0.5 if abs(d) < 1e-12 else max(0.0, min(1.0, (thr - a) / d))

    if edge == 0:
        return x + frac(v_tl, v_tr), float(y)
    if edge == 1:
        return float(x + 1), y + frac(v_tr, v_br)
    if edge == 2:
        return x + frac(v_bl, v_br), float(y + 1)
    return float(x), y + frac(v_tl, v_bl)


def extract_contour_segments(
    grid: list[list[float]],
    thresholds: list[float] | None = None,
    levels: int = 5,
) -> dict[str, Any]:
    """Extract marching-squares isoline segments per threshold."""
    g = _validate_grid(grid)
    rows, cols = len(g), len(g[0])
    flat = [v for r in g for v in r]
    thrs = [float(t) for t in thresholds] if thresholds else _auto_thresholds(min(flat), max(flat), levels)
    by_level: list[dict[str, Any]] = []
    total_segs = 0
    for thr in thrs:
        segs: list[list[float]] = []
        for r in range(rows - 1):
            for c in range(cols - 1):
                v_tl, v_tr = g[r][c], g[r][c + 1]
                v_br, v_bl = g[r + 1][c + 1], g[r + 1][c]
                case = (8 if v_tl >= thr else 0) | (4 if v_tr >= thr else 0) | (2 if v_br >= thr else 0) | (1 if v_bl >= thr else 0)
                for e1, e2 in _MS_SEGMENTS.get(case, []):
                    p1 = _interp_edge(e1, v_tl, v_tr, v_br, v_bl, thr, c, r)
                    p2 = _interp_edge(e2, v_tl, v_tr, v_br, v_bl, thr, c, r)
                    segs.append([round(p1[0], 4), round(p1[1], 4), round(p2[0], 4), round(p2[1], 4)])
        total_segs += len(segs)
        by_level.append({"threshold": thr, "segment_count": len(segs), "segments": segs})
    return {"shape": [rows, cols], "level_count": len(thrs), "total_segments": total_segs, "contours": by_level}


def sample_field_peaks(grid: list[list[float]]) -> dict[str, Any]:
    """Detect local maxima (peaks) and local minima (valleys)."""
    g = _validate_grid(grid)
    rows, cols = len(g), len(g[0])
    peaks: list[dict[str, Any]] = []
    valleys: list[dict[str, Any]] = []
    for r in range(rows):
        for c in range(cols):
            val = g[r][c]
            neighbors = [
                g[nr][nc]
                for nr in range(max(0, r - 1), min(rows, r + 2))
                for nc in range(max(0, c - 1), min(cols, c + 2))
                if not (nr == r and nc == c)
            ]
            if all(val >= nb for nb in neighbors) and any(val > nb for nb in neighbors):
                peaks.append({"row": r, "col": c, "value": round(val, 4)})
            elif all(val <= nb for nb in neighbors) and any(val < nb for nb in neighbors):
                valleys.append({"row": r, "col": c, "value": round(val, 4)})
    peaks.sort(key=lambda x: x["value"], reverse=True)
    valleys.sort(key=lambda x: x["value"])
    return {"peak_count": len(peaks), "valley_count": len(valleys), "peaks": peaks, "valleys": valleys}


def smooth_field_grid(grid: list[list[float]], passes: int = 1) -> dict[str, Any]:
    """Apply 3x3 box smoothing pass(es) to a 2D scalar grid."""
    g = _validate_grid(grid)
    rows, cols = len(g), len(g[0])
    n_pass = max(1, min(5, int(passes)))
    cur = [list(r) for r in g]
    for _ in range(n_pass):
        nxt = [[0.0] * cols for _ in range(rows)]
        for r in range(rows):
            for c in range(cols):
                window = [
                    cur[nr][nc]
                    for nr in range(max(0, r - 1), min(rows, r + 2))
                    for nc in range(max(0, c - 1), min(cols, c + 2))
                ]
                nxt[r][c] = round(sum(window) / len(window), 4)
        cur = nxt
    return {"passes": n_pass, "shape": [rows, cols], "grid": cur}


def render_contour_svg(
    grid: list[list[float]],
    levels: int = 5,
    palette: str = "terrain",
    theme: str = "light",
    title: str = "Contour Map",
    cell_size: int = 44,
) -> dict[str, Any]:
    """Render an accessible dark/light elevation-band and isoline contour SVG."""
    if palette not in _RAMPS:
        raise ValueError(f"palette must be one of {list(_RAMPS)}")
    if theme not in ("light", "dark"):
        raise ValueError("theme must be 'light' or 'dark'")
    g = _validate_grid(grid)
    rows, cols = len(g), len(g[0])
    stats = compute_field_stats(g, levels=levels)
    contours = extract_contour_segments(g, thresholds=stats["auto_thresholds"])
    ramp = _RAMPS[palette]
    cs = max(20, min(90, int(cell_size)))
    left, top = 24, 56
    map_w = (cols - 1) * cs
    map_h = (rows - 1) * cs
    w = left + map_w + 96
    h = top + map_h + 28
    bg = "#ffffff" if theme == "light" else "#0f172a"
    txt = "#0f172a" if theme == "light" else "#f1f5f9"
    muted = "#64748b" if theme == "light" else "#94a3b8"
    line_col = "#0f172a" if palette != "viridis" else "#ffffff"
    lo, span = stats["min"], max(stats["range"], 1e-9)

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="ct-title ct-desc" style="font-family:system-ui,sans-serif;background:{bg}">',
        f'<title id="ct-title">{_esc(title)}</title>',
        f'<desc id="ct-desc">Contour map ({rows}x{cols}) with {contours["total_segments"]} isoline segments.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{bg}"/>',
        f'<text x="20" y="28" fill="{txt}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="44" fill="{muted}" font-size="10.5">Range {stats["min"]:g} to {stats["max"]:g} | {contours["level_count"]} levels</text>',
    ]
    for r in range(rows - 1):
        for c in range(cols - 1):
            avg = (g[r][c] + g[r][c + 1] + g[r + 1][c] + g[r + 1][c + 1]) / 4.0
            idx = min(len(ramp) - 1, int(((avg - lo) / span) * (len(ramp) - 1e-6)))
            parts.append(f'<rect x="{left + c * cs}" y="{top + r * cs}" width="{cs}" height="{cs}" fill="{ramp[idx]}"><title>({r},{c}) avg {avg:.2f}</title></rect>')

    for lvl in contours["contours"]:
        for x1, y1, x2, y2 in lvl["segments"]:
            parts.append(
                f'<line x1="{left + x1 * cs:.1f}" y1="{top + y1 * cs:.1f}" '
                f'x2="{left + x2 * cs:.1f}" y2="{top + y2 * cs:.1f}" '
                f'stroke="{line_col}" stroke-opacity="0.72" stroke-width="1.4" stroke-linecap="round"/>'
            )

    lx = left + map_w + 18
    for i, col in enumerate(reversed(ramp)):
        ly = top + i * 20
        parts.append(f'<rect x="{lx}" y="{ly}" width="14" height="16" rx="2" fill="{col}"/>')
        if i == 0:
            parts.append(f'<text x="{lx + 19}" y="{ly + 12}" fill="{muted}" font-size="9.5">{stats["max"]:g}</text>')
        elif i == len(ramp) - 1:
            parts.append(f'<text x="{lx + 19}" y="{ly + 12}" fill="{muted}" font-size="9.5">{stats["min"]:g}</text>')
    parts.append("</svg>")
    return {
        "shape": [rows, cols],
        "segment_count": contours["total_segments"],
        "level_count": contours["level_count"],
        "width": w,
        "height": h,
        "theme": theme,
        "accessible": True,
        "svg": "\n".join(parts),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "compute_field_stats":
            res = compute_field_stats(payload["grid"], levels=int(payload.get("levels", 5)))
        elif name == "extract_contour_segments":
            res = extract_contour_segments(payload["grid"], thresholds=payload.get("thresholds"), levels=int(payload.get("levels", 5)))
        elif name == "render_contour_svg":
            res = render_contour_svg(
                payload["grid"],
                levels=int(payload.get("levels", 5)),
                palette=str(payload.get("palette", "terrain")),
                theme=str(payload.get("theme", "light")),
                title=str(payload.get("title", "Contour Map")),
                cell_size=int(payload.get("cell_size", 44)),
            )
        elif name == "sample_field_peaks":
            res = sample_field_peaks(payload["grid"])
        elif name == "smooth_field_grid":
            res = smooth_field_grid(payload["grid"], passes=int(payload.get("passes", 1)))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="2D scalar-field contour map SVG generator")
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
