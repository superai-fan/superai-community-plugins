"""Pure-stdlib accessible SVG parallel-coordinates chart generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-parallel-coord"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "axis": "#475569",
        "tick": "#64748b",
        "text": "#0f172a",
        "muted": "#64748b",
        "dim_line": "#cbd5e1",
        "palette": ["#2563eb", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777", "#65a30d"],
    },
    "dark": {
        "bg": "#0f172a",
        "axis": "#94a3b8",
        "tick": "#cbd5e1",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "dim_line": "#334155",
        "palette": ["#60a5fa", "#34d399", "#fbbf24", "#a78bfa", "#22d3ee", "#f472b6", "#a3e635"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "normalize_dimensions",
        "description": "Normalize numeric row dimensions to [0, 1] with optional inverted axes and explicit ranges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array"},
                "dimensions": {"type": "array"},
                "invert": {"type": "array"},
                "ranges": {"type": "object"},
            },
            "required": ["rows", "dimensions"],
        },
    },
    {
        "name": "filter_cohort",
        "description": "Filter records by axis value bounds and/or group name, returning pass-rate statistics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array"},
                "filters": {"type": "object"},
                "group": {"type": "string"},
            },
            "required": ["rows"],
        },
    },
    {
        "name": "compute_axis_correlations",
        "description": "Compute Pearson correlations between adjacent axes and propose a lower-crossing order.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array"},
                "dimensions": {"type": "array"},
            },
            "required": ["rows", "dimensions"],
        },
    },
    {
        "name": "render_parallel_svg",
        "description": "Render an accessible dark/light parallel-coordinates SVG with cohort highlights and tooltips.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array"},
                "dimensions": {"type": "array"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "highlight_group": {"type": "string"},
                "filters": {"type": "object"},
                "invert": {"type": "array"},
                "ranges": {"type": "object"},
                "ticks": {"type": "integer"},
            },
            "required": ["rows", "dimensions"],
        },
    },
    {
        "name": "export_polyline_coords",
        "description": "Export normalized values and SVG screen-space coordinates for each polyline record.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array"},
                "dimensions": {"type": "array"},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "invert": {"type": "array"},
                "ranges": {"type": "object"},
            },
            "required": ["rows", "dimensions"],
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


def _validate_rows_dims(rows: list[Any], dimensions: list[Any]) -> tuple[list[dict[str, Any]], list[str]]:
    if not isinstance(rows, list) or not rows:
        raise ValueError("rows must be a non-empty list of objects")
    if not isinstance(dimensions, list) or len(dimensions) < 2:
        raise ValueError("dimensions must contain at least 2 axis names")
    dims: list[str] = []
    seen: set[str] = set()
    for raw in dimensions:
        name = str(raw).strip()
        if not name:
            raise ValueError("dimension name cannot be empty")
        if name in seen:
            raise ValueError(f"Duplicate dimension: {name!r}")
        seen.add(name)
        dims.append(name)
    norm_rows: list[dict[str, Any]] = []
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"rows[{idx}] must be an object")
        norm_rows.append(row)
    return norm_rows, dims


def _extract_numeric(row: dict[str, Any], dim: str) -> float | None:
    raw = row.get(dim)
    if raw is None or isinstance(raw, bool):
        return None
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(val):
        return None
    return val


def normalize_dimensions(
    rows: list[Any],
    dimensions: list[Any],
    invert: list[str] | None = None,
    ranges: dict[str, list[float]] | None = None,
) -> dict[str, Any]:
    """Normalize numeric dimensions to [0, 1] with optional axis inversion."""
    norm_rows, dims = _validate_rows_dims(rows, dimensions)
    inv_set = {str(x).strip() for x in (invert or [])}
    range_map = ranges or {}
    bounds: dict[str, dict[str, Any]] = {}

    for dim in dims:
        vals = [v for r in norm_rows if (v := _extract_numeric(r, dim)) is not None]
        if dim in range_map:
            pair = range_map[dim]
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                raise ValueError(f"ranges[{dim!r}] must be [min, max]")
            lo, hi = float(pair[0]), float(pair[1])
            if lo > hi:
                lo, hi = hi, lo
        elif vals:
            lo, hi = min(vals), max(vals)
        else:
            raise ValueError(f"Dimension {dim!r} has no valid numeric values")
        bounds[dim] = {
            "min": lo,
            "max": hi,
            "span": hi - lo,
            "inverted": dim in inv_set,
            "missing_count": len(norm_rows) - len(vals),
        }

    normalized: list[dict[str, Any]] = []
    for idx, row in enumerate(norm_rows):
        norm_vals: dict[str, float | None] = {}
        raw_vals: dict[str, float | None] = {}
        for dim in dims:
            v = _extract_numeric(row, dim)
            raw_vals[dim] = v
            if v is None:
                norm_vals[dim] = None
                continue
            b = bounds[dim]
            if b["span"] == 0:
                t = 0.5
            else:
                t = max(0.0, min(1.0, (v - b["min"]) / b["span"]))
            if b["inverted"]:
                t = 1.0 - t
            norm_vals[dim] = round(t, 6)
        normalized.append({
            "index": idx,
            "label": str(row.get("label") or row.get("name") or row.get("id") or f"Row {idx + 1}"),
            "group": str(row.get("group") or "default"),
            "raw": raw_vals,
            "norm": norm_vals,
        })

    return {"dimensions": dims, "bounds": bounds, "row_count": len(normalized), "rows": normalized}


def filter_cohort(
    rows: list[Any],
    filters: dict[str, list[float]] | None = None,
    group: str | None = None,
) -> dict[str, Any]:
    """Filter rows by numeric axis ranges and/or group label."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("rows must be a non-empty list")
    filt = filters or {}
    if not isinstance(filt, dict):
        raise ValueError("filters must be an object mapping dimension -> [min, max]")
    target_group = str(group).strip() if group else None

    matched_indices: list[int] = []
    matched_rows: list[dict[str, Any]] = []
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"rows[{idx}] must be an object")
        ok = True
        if target_group is not None and str(row.get("group") or "default") != target_group:
            ok = False
        if ok:
            for dim, pair in filt.items():
                if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                    raise ValueError(f"filters[{dim!r}] must be [min, max]")
                lo, hi = float(pair[0]), float(pair[1])
                v = _extract_numeric(row, dim)
                if v is None or v < min(lo, hi) or v > max(lo, hi):
                    ok = False
                    break
        if ok:
            matched_indices.append(idx)
            matched_rows.append(row)

    total = len(rows)
    return {
        "total_rows": total,
        "matched_count": len(matched_indices),
        "pass_rate": round(len(matched_indices) / total, 4),
        "matched_indices": matched_indices,
        "matched_rows": matched_rows,
    }


def _pearson(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if dx == 0 or dy == 0:
        return 0.0
    return num / (dx * dy)


def compute_axis_correlations(rows: list[Any], dimensions: list[Any]) -> dict[str, Any]:
    """Compute adjacent-axis Pearson correlations and a greedy high-correlation axis order."""
    norm_rows, dims = _validate_rows_dims(rows, dimensions)
    matrix: dict[str, dict[str, float]] = {d: {} for d in dims}
    for i, d1 in enumerate(dims):
        for j, d2 in enumerate(dims):
            if i == j:
                matrix[d1][d2] = 1.0
                continue
            xs: list[float] = []
            ys: list[float] = []
            for r in norm_rows:
                v1, v2 = _extract_numeric(r, d1), _extract_numeric(r, d2)
                if v1 is not None and v2 is not None:
                    xs.append(v1)
                    ys.append(v2)
            matrix[d1][d2] = round(_pearson(xs, ys), 4)

    adjacent = [
        {"left": dims[i], "right": dims[i + 1], "r": matrix[dims[i]][dims[i + 1]]}
        for i in range(len(dims) - 1)
    ]

    # Greedy nearest-neighbor chain maximizing |r| between consecutive axes
    remaining = set(dims[1:])
    suggested = [dims[0]]
    while remaining:
        cur = suggested[-1]
        nxt = max(sorted(remaining), key=lambda cand: abs(matrix[cur][cand]))
        suggested.append(nxt)
        remaining.remove(nxt)

    return {
        "dimensions": dims,
        "adjacent_correlations": adjacent,
        "mean_abs_adjacent": round(sum(abs(a["r"]) for a in adjacent) / max(1, len(adjacent)), 4),
        "suggested_order": suggested,
        "matrix": matrix,
    }


def _layout_metrics(width: int, height: int, dim_count: int) -> dict[str, float]:
    w = max(360, int(width))
    h = max(240, int(height))
    left, right, top, bottom = 58.0, 48.0, 68.0, 68.0
    plot_w = w - left - right
    plot_h = h - top - bottom
    step_x = plot_w / max(1, dim_count - 1)
    return {
        "width": float(w),
        "height": float(h),
        "left": left,
        "top": top,
        "plot_w": plot_w,
        "plot_h": plot_h,
        "step_x": step_x,
    }


def export_polyline_coords(
    rows: list[Any],
    dimensions: list[Any],
    width: int = 720,
    height: int = 420,
    invert: list[str] | None = None,
    ranges: dict[str, list[float]] | None = None,
) -> dict[str, Any]:
    """Export screen-space SVG coordinates for every record polyline."""
    norm = normalize_dimensions(rows, dimensions, invert=invert, ranges=ranges)
    dims = norm["dimensions"]
    m = _layout_metrics(width, height, len(dims))
    axes = [
        {"dimension": d, "x": round(m["left"] + i * m["step_x"], 2), "min": norm["bounds"][d]["min"], "max": norm["bounds"][d]["max"], "inverted": norm["bounds"][d]["inverted"]}
        for i, d in enumerate(dims)
    ]
    polylines: list[dict[str, Any]] = []
    for rec in norm["rows"]:
        pts: list[dict[str, Any]] = []
        for i, d in enumerate(dims):
            t = rec["norm"][d]
            if t is None:
                continue
            x = m["left"] + i * m["step_x"]
            y = m["top"] + (1.0 - t) * m["plot_h"]
            pts.append({"dimension": d, "x": round(x, 2), "y": round(y, 2), "raw": rec["raw"][d], "norm": t})
        polylines.append({"index": rec["index"], "label": rec["label"], "group": rec["group"], "points": pts})
    return {"width": int(m["width"]), "height": int(m["height"]), "axes": axes, "polylines": polylines}


def render_parallel_svg(
    rows: list[Any],
    dimensions: list[Any],
    title: str = "Parallel Coordinates",
    theme: str = "light",
    width: int = 720,
    height: int = 420,
    highlight_group: str | None = None,
    filters: dict[str, list[float]] | None = None,
    invert: list[str] | None = None,
    ranges: dict[str, list[float]] | None = None,
    ticks: int = 4,
) -> dict[str, Any]:
    """Render an accessible dark/light parallel-coordinates SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    coords = export_polyline_coords(rows, dimensions, width=width, height=height, invert=invert, ranges=ranges)
    m = _layout_metrics(coords["width"], coords["height"], len(coords["axes"]))
    has_filter = bool(highlight_group or filters)
    matched_set: set[int] | None = None
    if has_filter:
        matched_set = set(filter_cohort(rows, filters=filters, group=highlight_group)["matched_indices"])

    groups = sorted({pl["group"] for pl in coords["polylines"]})
    group_color = {g: th["palette"][i % len(th["palette"])] for i, g in enumerate(groups)}
    w, h = coords["width"], coords["height"]
    tick_count = max(2, min(8, int(ticks)))

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="pc-title pc-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="pc-title">{_esc(title)}</title>',
        f'<desc id="pc-desc">Parallel coordinates chart with {len(coords["polylines"])} records across {len(coords["axes"])} dimensions.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{len(coords["polylines"])} records | {len(coords["axes"])} axes'
        + (f' | {len(matched_set)} highlighted' if matched_set is not None else "")
        + "</text>",
    ]

    # Render dimmed background polylines first, then active polylines on top
    ordered = sorted(
        coords["polylines"],
        key=lambda pl: 1 if (matched_set is None or pl["index"] in matched_set) else 0,
    )
    for pl in ordered:
        if len(pl["points"]) < 2:
            continue
        active = matched_set is None or pl["index"] in matched_set
        col = group_color[pl["group"]] if active else th["dim_line"]
        opacity = "0.88" if active else "0.35"
        sw = "2.2" if (active and has_filter) else ("1.8" if active else "1.1")
        pts_str = " ".join(f"{p['x']},{p['y']}" for p in pl["points"])
        kv = ", ".join(f"{p['dimension']}={_fmt_num(p['raw'])}" for p in pl["points"])
        tip = f"{pl['label']} [{pl['group']}]: {kv}"
        parts.append(
            f'<polyline points="{pts_str}" fill="none" stroke="{col}" stroke-opacity="{opacity}" '
            f'stroke-width="{sw}" stroke-linejoin="round" stroke-linecap="round"><title>{_esc(tip)}</title></polyline>'
        )

    # Render vertical axes and ticks
    top_y = m["top"]
    bot_y = m["top"] + m["plot_h"]
    for ax in coords["axes"]:
        x = ax["x"]
        parts.append(f'<line x1="{x}" y1="{top_y:.1f}" x2="{x}" y2="{bot_y:.1f}" stroke="{th["axis"]}" stroke-width="1.4"/>')
        suffix = " (inv)" if ax["inverted"] else ""
        parts.append(f'<text x="{x}" y="{top_y - 10:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="11" font-weight="600">{_esc(ax["dimension"] + suffix)}</text>')
        for ti in range(tick_count + 1):
            frac = ti / tick_count
            ty = bot_y - frac * m["plot_h"]
            val_frac = (1.0 - frac) if ax["inverted"] else frac
            val = ax["min"] + val_frac * (ax["max"] - ax["min"])
            parts.append(f'<line x1="{x - 4:.1f}" y1="{ty:.1f}" x2="{x + 4:.1f}" y2="{ty:.1f}" stroke="{th["axis"]}" stroke-width="1"/>')
            parts.append(f'<text x="{x - 7:.1f}" y="{ty + 3.5:.1f}" text-anchor="end" fill="{th["tick"]}" font-size="9.5">{_fmt_num(val)}</text>')

    # Legend along the bottom
    lx = 24.0
    ly = h - 22.0
    for grp in groups:
        col = group_color[grp]
        parts.append(f'<rect x="{lx:.1f}" y="{ly - 9:.1f}" width="10" height="10" rx="2" fill="{col}"/>')
        parts.append(f'<text x="{lx + 15:.1f}" y="{ly:.1f}" fill="{th["text"]}" font-size="10.5">{_esc(grp)}</text>')
        lx += max(72.0, len(grp) * 7.2 + 34.0)
        if lx > w - 80:
            break

    parts.append("</svg>")
    return {
        "record_count": len(coords["polylines"]),
        "dimension_count": len(coords["axes"]),
        "highlighted_count": len(matched_set) if matched_set is not None else len(coords["polylines"]),
        "groups": groups,
        "width": w,
        "height": h,
        "theme": t_key,
        "accessible": True,
        "svg": "\n".join(parts),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "normalize_dimensions":
            res = normalize_dimensions(
                payload["rows"], payload["dimensions"],
                invert=payload.get("invert"), ranges=payload.get("ranges"),
            )
        elif name == "filter_cohort":
            res = filter_cohort(
                payload["rows"], filters=payload.get("filters"), group=payload.get("group"),
            )
        elif name == "compute_axis_correlations":
            res = compute_axis_correlations(payload["rows"], payload["dimensions"])
        elif name == "render_parallel_svg":
            res = render_parallel_svg(
                payload["rows"], payload["dimensions"],
                title=str(payload.get("title", "Parallel Coordinates")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 720)), height=int(payload.get("height", 420)),
                highlight_group=payload.get("highlight_group"), filters=payload.get("filters"),
                invert=payload.get("invert"), ranges=payload.get("ranges"),
                ticks=int(payload.get("ticks", 4)),
            )
        elif name == "export_polyline_coords":
            res = export_polyline_coords(
                payload["rows"], payload["dimensions"],
                width=int(payload.get("width", 720)), height=int(payload.get("height", 420)),
                invert=payload.get("invert"), ranges=payload.get("ranges"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SVG parallel-coordinates generator")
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
