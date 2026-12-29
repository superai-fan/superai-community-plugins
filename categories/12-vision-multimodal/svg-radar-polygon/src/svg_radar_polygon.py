"""Pure-stdlib multi-series normalized radar/spider chart SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-radar-polygon"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#cbd5e1",
        "spoke": "#e2e8f0",
        "text": "#0f172a",
        "muted": "#64748b",
        "palette": ["#2563eb", "#059669", "#d97706", "#dc2626", "#7c3aed", "#0891b2"],
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#475569",
        "spoke": "#334155",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "palette": ["#60a5fa", "#34d399", "#fbbf24", "#f87171", "#a78bfa", "#22d3ee"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_radar_spec",
        "description": "Validate radar chart axes (>= 3), bounds, and series lengths.",
        "inputSchema": {
            "type": "object",
            "properties": {"axes": {"type": "array"}, "series": {"type": "array"}},
            "required": ["axes", "series"],
        },
    },
    {
        "name": "normalize_radar_data",
        "description": "Normalize multi-series axis values onto [0, 1] with optional axis inversion.",
        "inputSchema": {
            "type": "object",
            "properties": {"axes": {"type": "array"}, "series": {"type": "array"}},
            "required": ["axes", "series"],
        },
    },
    {
        "name": "compute_radar_metrics",
        "description": "Compute normalized polygon area ratio, mean score, and strongest/weakest axes.",
        "inputSchema": {
            "type": "object",
            "properties": {"axes": {"type": "array"}, "series": {"type": "array"}},
            "required": ["axes", "series"],
        },
    },
    {
        "name": "compare_profiles",
        "description": "Compute per-axis deltas between two radar series highlighting advantage and gap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "axes": {"type": "array"},
                "series": {"type": "array"},
                "series_a": {"type": "string"},
                "series_b": {"type": "string"},
            },
            "required": ["axes", "series"],
        },
    },
    {
        "name": "render_radar_svg",
        "description": "Render an accessible dark/light multi-series radar/spider chart SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "axes": {"type": "array"},
                "series": {"type": "array"},
                "title": {"type": "string"},
                "grid_shape": {"type": "string", "enum": ["polygon", "circle"]},
                "rings": {"type": "integer"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["axes", "series"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _normalize_inputs(axes: list[Any], series: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not isinstance(axes, list) or len(axes) < 3:
        raise ValueError("axes must contain at least 3 dimensions")
    if not isinstance(series, list) or not series:
        raise ValueError("series must be a non-empty list")

    norm_axes: list[dict[str, Any]] = []
    for idx, ax in enumerate(axes):
        if isinstance(ax, str):
            norm_axes.append({"label": ax, "min": 0.0, "max": None, "invert": False})
        elif isinstance(ax, dict) and ax.get("label"):
            lo = float(ax.get("min", 0.0))
            hi = float(ax["max"]) if ax.get("max") is not None else None
            if hi is not None and hi <= lo:
                raise ValueError(f"Axis '{ax['label']}': max must be > min")
            norm_axes.append({"label": str(ax["label"]), "min": lo, "max": hi, "invert": bool(ax.get("invert", False))})
        else:
            raise ValueError(f"axes[{idx}] must be a string or object with 'label'")

    norm_series: list[dict[str, Any]] = []
    for idx, ser in enumerate(series):
        if not isinstance(ser, dict) or "values" not in ser:
            raise ValueError(f"series[{idx}] must be an object with 'values'")
        vals = ser["values"]
        if not isinstance(vals, list) or len(vals) != len(norm_axes):
            raise ValueError(f"series[{idx}].values must match axes length ({len(norm_axes)})")
        nums = [float(v) for v in vals]
        if any(not math.isfinite(v) for v in nums):
            raise ValueError(f"series[{idx}].values must be finite")
        norm_series.append({"name": str(ser.get("name") or f"Series {idx + 1}"), "values": nums, "color": ser.get("color")})
    return norm_axes, norm_series


def validate_radar_spec(axes: list[Any], series: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate radar axes and series definitions."""
    try:
        ax, ser = _normalize_inputs(axes, series)
        return {"valid": True, "axis_count": len(ax), "series_count": len(ser), "issues": []}
    except (TypeError, ValueError) as exc:
        return {"valid": False, "axis_count": 0, "series_count": 0, "issues": [str(exc)]}


def normalize_radar_data(axes: list[Any], series: list[dict[str, Any]]) -> dict[str, Any]:
    """Normalize series values onto [0, 1] per axis with optional inversion."""
    norm_axes, norm_series = _normalize_inputs(axes, series)
    resolved_axes: list[dict[str, Any]] = []
    for ai, ax in enumerate(norm_axes):
        lo = ax["min"]
        hi = ax["max"]
        if hi is None:
            col_max = max(s["values"][ai] for s in norm_series)
            hi = col_max if col_max > lo else lo + 1.0
        resolved_axes.append({**ax, "min": lo, "max": hi})

    out_series: list[dict[str, Any]] = []
    for ser in norm_series:
        norm_vals: list[float] = []
        for ai, ax in enumerate(resolved_axes):
            raw_v = ser["values"][ai]
            t = max(0.0, min(1.0, (raw_v - ax["min"]) / max(1e-12, ax["max"] - ax["min"])))
            if ax["invert"]:
                t = 1.0 - t
            norm_vals.append(round(t, 4))
        out_series.append({"name": ser["name"], "raw": ser["values"], "normalized": norm_vals, "color": ser["color"]})
    return {"axes": resolved_axes, "series": out_series}


def _polygon_area_ratio(norm_vals: list[float]) -> float:
    n = len(norm_vals)
    step = 2.0 * math.pi / n
    area = 0.0
    for i in range(n):
        j = (i + 1) % n
        area += 0.5 * norm_vals[i] * norm_vals[j] * math.sin(step)
    max_area = 0.5 * n * math.sin(step)
    return area / max(1e-12, max_area)


def compute_radar_metrics(axes: list[Any], series: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute polygon area ratio, mean score, and strongest/weakest axis per series."""
    data = normalize_radar_data(axes, series)
    labels = [a["label"] for a in data["axes"]]
    out: list[dict[str, Any]] = []
    for ser in data["series"]:
        nv = ser["normalized"]
        best_i = max(range(len(nv)), key=lambda i: nv[i])
        worst_i = min(range(len(nv)), key=lambda i: nv[i])
        out.append({
            "name": ser["name"],
            "area_ratio": round(_polygon_area_ratio(nv), 4),
            "mean_score": round(sum(nv) / len(nv), 4),
            "strongest_axis": labels[best_i],
            "weakest_axis": labels[worst_i],
            "normalized": nv,
        })
    leader = max(out, key=lambda x: x["area_ratio"])["name"]
    return {"leader_by_area": leader, "series": out}


def compare_profiles(
    axes: list[Any],
    series: list[dict[str, Any]],
    series_a: str | None = None,
    series_b: str | None = None,
) -> dict[str, Any]:
    """Compare two radar series per axis."""
    data = normalize_radar_data(axes, series)
    if len(data["series"]) < 2:
        raise ValueError("compare_profiles requires at least 2 series")
    by_name = {s["name"]: s for s in data["series"]}
    sa = by_name[series_a] if series_a and series_a in by_name else data["series"][0]
    sb = by_name[series_b] if series_b and series_b in by_name else data["series"][1]
    deltas: list[dict[str, Any]] = []
    for ai, ax in enumerate(data["axes"]):
        d = sb["normalized"][ai] - sa["normalized"][ai]
        deltas.append({
            "axis": ax["label"],
            "a_norm": sa["normalized"][ai],
            "b_norm": sb["normalized"][ai],
            "delta_b_minus_a": round(d, 4),
        })
    top_gain = max(deltas, key=lambda x: x["delta_b_minus_a"])
    top_gap = min(deltas, key=lambda x: x["delta_b_minus_a"])
    return {
        "series_a": sa["name"],
        "series_b": sb["name"],
        "biggest_gain": top_gain["axis"],
        "biggest_gap": top_gap["axis"],
        "deltas": deltas,
    }


def render_radar_svg(
    axes: list[Any],
    series: list[dict[str, Any]],
    title: str = "Radar Chart",
    grid_shape: str = "polygon",
    rings: int = 4,
    theme: str = "light",
    width: int = 580,
    height: int = 460,
) -> dict[str, Any]:
    """Render an accessible dark/light multi-series radar/spider chart SVG."""
    if grid_shape not in ("polygon", "circle"):
        raise ValueError("grid_shape must be 'polygon' or 'circle'")
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    data = normalize_radar_data(axes, series)
    ax_list = data["axes"]
    n = len(ax_list)
    w, h = max(320, int(width)), max(280, int(height))
    cx, cy = w / 2.0, 56.0 + (h - 108.0) / 2.0
    radius = max(60.0, min(w - 170.0, h - 165.0) / 2.0)

    def pt_at(idx: int, frac: float) -> tuple[float, float]:
        ang = -math.pi / 2.0 + (2.0 * math.pi * idx) / n
        return cx + radius * frac * math.cos(ang), cy + radius * frac * math.sin(ang)

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="rd-title rd-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="rd-title">{_esc(title)}</title>',
        f'<desc id="rd-desc">Radar chart with {n} axes and {len(data["series"])} series.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="30" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
    ]

    r_cnt = max(2, min(8, int(rings)))
    for ri in range(1, r_cnt + 1):
        frac = ri / r_cnt
        if grid_shape == "circle":
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius * frac:.1f}" fill="none" stroke="{th["grid"]}" stroke-width="0.8"/>')
        else:
            poly = " ".join(f"{pt_at(i, frac)[0]:.1f},{pt_at(i, frac)[1]:.1f}" for i in range(n))
            parts.append(f'<polygon points="{poly}" fill="none" stroke="{th["grid"]}" stroke-width="0.8"/>')

    for i, ax in enumerate(ax_list):
        px, py = pt_at(i, 1.0)
        parts.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{px:.1f}" y2="{py:.1f}" stroke="{th["spoke"]}" stroke-width="1"/>')
        lx, ly = pt_at(i, 1.16)
        anchor = "middle" if abs(lx - cx) < 12 else ("start" if lx > cx else "end")
        parts.append(f'<text x="{lx:.1f}" y="{ly + 4:.1f}" text-anchor="{anchor}" fill="{th["text"]}" font-size="11.5" font-weight="500">{_esc(ax["label"])}</text>')

    legend_entries: list[tuple[str, str]] = []
    for si, ser in enumerate(data["series"]):
        col = ser["color"] or th["palette"][si % len(th["palette"])]
        legend_entries.append((ser["name"], col))
        coords = [pt_at(i, ser["normalized"][i]) for i in range(n)]
        poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
        parts.append(f'<polygon points="{poly}" fill="{col}" fill-opacity="0.22" stroke="{col}" stroke-width="2.2"><title>{_esc(ser["name"])}</title></polygon>')
        for i, (x, y) in enumerate(coords):
            tip = f"{ser['name']} - {ax_list[i]['label']}: {ser['raw'][i]:g} ({ser['normalized'][i] * 100:.0f}%)"
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.4" fill="{col}"><title>{_esc(tip)}</title></circle>')

    lx_cur = 24.0
    ly_cur = h - 18.0
    for name, col in legend_entries:
        parts.append(f'<rect x="{lx_cur:.1f}" y="{ly_cur - 9:.1f}" width="11" height="11" rx="2" fill="{col}"/>')
        parts.append(f'<text x="{lx_cur + 16:.1f}" y="{ly_cur + 1:.1f}" fill="{th["text"]}" font-size="11">{_esc(name)}</text>')
        lx_cur += max(72.0, len(name) * 7.5 + 30.0)

    parts.append("</svg>")
    return {
        "axis_count": n,
        "series_count": len(data["series"]),
        "theme": t_key,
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
        if name == "validate_radar_spec":
            res = validate_radar_spec(payload["axes"], payload["series"])
        elif name == "normalize_radar_data":
            res = normalize_radar_data(payload["axes"], payload["series"])
        elif name == "compute_radar_metrics":
            res = compute_radar_metrics(payload["axes"], payload["series"])
        elif name == "compare_profiles":
            res = compare_profiles(payload["axes"], payload["series"], payload.get("series_a"), payload.get("series_b"))
        elif name == "render_radar_svg":
            res = render_radar_svg(
                payload["axes"],
                payload["series"],
                title=str(payload.get("title", "Radar Chart")),
                grid_shape=str(payload.get("grid_shape", "polygon")),
                rings=int(payload.get("rings", 4)),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 580)),
                height=int(payload.get("height", 460)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-series radar/spider chart SVG generator")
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
