"""Pure-SVG Data Report Chart Engine (纯 SVG 数据报表图表引擎).

Pure Python 3.12 standard-library plugin providing:
- Heckbert nice-tick axis scaling and accessible SVG primitives
- Bar, grouped bar, and horizontal bar SVG charts
- Multi-series line and area (optional stacked/smooth) SVG charts
- Donut and pie SVG charts with center KPI text and percentage legend
- Scatter and bubble SVG charts with optional OLS trendline and R-squared
"""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-report-chart-svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "text": "#0f172a",
        "muted": "#64748b",
        "grid": "#e2e8f0",
        "axis": "#94a3b8",
        "palette": ["#2563eb", "#0d9488", "#d97706", "#7c3aed", "#dc2626", "#059669", "#db2777", "#4f46e5"],
    },
    "dark": {
        "bg": "#0f172a",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "grid": "#1e293b",
        "axis": "#475569",
        "palette": ["#38bdf8", "#2dd4bf", "#fbbf24", "#a78bfa", "#f87171", "#34d399", "#f472b6", "#818cf8"],
    },
    "slate": {
        "bg": "#f8fafc",
        "text": "#1e293b",
        "muted": "#475569",
        "grid": "#cbd5e1",
        "axis": "#64748b",
        "palette": ["#0f766e", "#1d4ed8", "#b45309", "#be123c", "#4338ca", "#15803d", "#6d28d9", "#0369a1"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_bar_chart",
        "description": "Render a vertical or horizontal bar / grouped bar chart as pure SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "Bar Chart"},
                "subtitle": {"type": "string", "default": ""},
                "labels": {"type": "array", "items": {"type": "string"}},
                "series": {"type": "array", "items": {"type": "object"}},
                "orientation": {"type": "string", "enum": ["vertical", "horizontal"], "default": "vertical"},
                "theme": {"type": "string", "enum": ["light", "dark", "slate"], "default": "light"},
                "width": {"type": "integer", "default": 720},
                "height": {"type": "integer", "default": 420},
                "show_values": {"type": "boolean", "default": True},
            },
            "required": ["labels", "series"],
        },
    },
    {
        "name": "render_line_area_chart",
        "description": "Render a multi-series line or area chart as pure SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "Line Chart"},
                "subtitle": {"type": "string", "default": ""},
                "labels": {"type": "array", "items": {"type": "string"}},
                "series": {"type": "array", "items": {"type": "object"}},
                "mode": {"type": "string", "enum": ["line", "area"], "default": "line"},
                "stacked": {"type": "boolean", "default": False},
                "smooth": {"type": "boolean", "default": False},
                "show_markers": {"type": "boolean", "default": True},
                "theme": {"type": "string", "enum": ["light", "dark", "slate"], "default": "light"},
                "width": {"type": "integer", "default": 720},
                "height": {"type": "integer", "default": 420},
            },
            "required": ["labels", "series"],
        },
    },
    {
        "name": "render_donut_chart",
        "description": "Render a donut or pie chart with center KPI label and legend as pure SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "Donut Chart"},
                "subtitle": {"type": "string", "default": ""},
                "slices": {"type": "array", "items": {"type": "object"}},
                "inner_ratio": {"type": "number", "default": 0.58},
                "center_label": {"type": "string", "default": "Total"},
                "center_value": {"type": "string", "default": ""},
                "theme": {"type": "string", "enum": ["light", "dark", "slate"], "default": "light"},
                "width": {"type": "integer", "default": 680},
                "height": {"type": "integer", "default": 400},
            },
            "required": ["slices"],
        },
    },
    {
        "name": "render_scatter_chart",
        "description": "Render a scatter or bubble chart with optional OLS trendline as pure SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "Scatter Chart"},
                "subtitle": {"type": "string", "default": ""},
                "x_label": {"type": "string", "default": "X"},
                "y_label": {"type": "string", "default": "Y"},
                "series": {"type": "array", "items": {"type": "object"}},
                "show_trendline": {"type": "boolean", "default": False},
                "theme": {"type": "string", "enum": ["light", "dark", "slate"], "default": "light"},
                "width": {"type": "integer", "default": 720},
                "height": {"type": "integer", "default": 440},
            },
            "required": ["series"],
        },
    },
]


def _get_theme(theme: str) -> dict[str, Any]:
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme: {theme}")
    return _THEMES[theme]


def _nice_number(value: float, round_val: bool) -> float:
    if value <= 0:
        return 1.0
    exp = math.floor(math.log10(value))
    frac = value / (10.0**exp)
    if round_val:
        if frac < 1.5:
            nf = 1.0
        elif frac < 3.0:
            nf = 2.0
        elif frac < 7.0:
            nf = 5.0
        else:
            nf = 10.0
    else:
        if frac <= 1.0:
            nf = 1.0
        elif frac <= 2.0:
            nf = 2.0
        elif frac <= 5.0:
            nf = 5.0
        else:
            nf = 10.0
    return nf * (10.0**exp)


def _nice_ticks(min_v: float, max_v: float, max_ticks: int = 5) -> tuple[float, float, float, list[float]]:
    if math.isclose(min_v, max_v):
        if math.isclose(min_v, 0.0):
            min_v, max_v = 0.0, 10.0
        else:
            span = abs(min_v) * 0.2 or 1.0
            min_v -= span
            max_v += span
    raw_range = _nice_number(max_v - min_v, False)
    step = _nice_number(raw_range / max(1, max_ticks - 1), True)
    nice_min = math.floor(min_v / step) * step
    nice_max = math.ceil(max_v / step) * step
    ticks: list[float] = []
    cur = nice_min
    guard = 0
    while cur <= nice_max + step * 1e-6 and guard < 30:
        ticks.append(round(cur, 6))
        cur += step
        guard += 1
    return nice_min, nice_max, step, ticks


def _fmt_num(val: float) -> str:
    if abs(val) >= 1e6:
        return f"{val / 1e6:.2f}M".rstrip("0").rstrip(".")
    if abs(val) >= 1e4:
        return f"{val / 1e3:.1f}k".rstrip("0").rstrip(".")
    if math.isclose(val, round(val), abs_tol=1e-6):
        return str(int(round(val)))
    return f"{val:.2f}".rstrip("0").rstrip(".")


def _svg_header(width: int, height: int, title: str, subtitle: str, pal: dict[str, Any]) -> list[str]:
    safe_t = html.escape(title)
    safe_s = html.escape(subtitle)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'role="img" aria-label="{safe_t}" font-family="Segoe UI, PingFang SC, Microsoft YaHei, sans-serif">',
        f"<title>{safe_t}</title>",
        f"<desc>{safe_s or safe_t}</desc>",
        f'<rect width="{width}" height="{height}" rx="8" fill="{pal["bg"]}"/>',
        f'<text x="24" y="34" font-size="18" font-weight="700" fill="{pal["text"]}">{safe_t}</text>',
    ]
    if subtitle:
        parts.append(f'<text x="24" y="54" font-size="12" fill="{pal["muted"]}">{safe_s}</text>')
    return parts


def _render_legend(items: list[tuple[str, str]], start_x: float, y: float, pal: dict[str, Any]) -> str:
    parts: list[str] = []
    cx = start_x
    for label, color in items:
        safe_l = html.escape(label)
        parts.append(f'<rect x="{cx:.1f}" y="{y - 9:.1f}" width="12" height="12" rx="2" fill="{color}"/>')
        parts.append(f'<text x="{cx + 17:.1f}" y="{y + 1:.1f}" font-size="12" fill="{pal["text"]}">{safe_l}</text>')
        cx += 28 + max(36, len(label) * 7.5)
    return "".join(parts)


def render_bar_chart(
    labels: list[str],
    series: list[dict[str, Any]],
    title: str = "Bar Chart",
    subtitle: str = "",
    orientation: str = "vertical",
    theme: str = "light",
    width: int = 720,
    height: int = 420,
    show_values: bool = True,
) -> dict[str, Any]:
    """Render a vertical or horizontal single/grouped bar chart as pure SVG."""
    if not labels or not series:
        raise ValueError("labels and series must be non-empty")
    if orientation not in ("vertical", "horizontal"):
        raise ValueError(f"Unsupported orientation: {orientation}")
    pal = _get_theme(theme)

    all_vals = [float(v) for s in series for v in s.get("values", [])]
    if not all_vals:
        raise ValueError("series must contain numeric values")
    raw_min = min(0.0, min(all_vals))
    raw_max = max(0.0, max(all_vals))
    n_min, n_max, _, ticks = _nice_ticks(raw_min, raw_max, 5)
    span = n_max - n_min or 1.0

    pad_left = 104 if orientation == "horizontal" else 64
    pad_right = 28
    pad_top = 82 if subtitle else 66
    pad_bottom = 66 if len(series) > 1 else 46
    plot_w = max(80, width - pad_left - pad_right)
    plot_h = max(80, height - pad_top - pad_bottom)

    parts = _svg_header(width, height, title, subtitle, pal)
    legend_items: list[tuple[str, str]] = []
    n_cats = len(labels)
    n_ser = len(series)

    if orientation == "vertical":
        for t in ticks:
            ty = pad_top + plot_h - ((t - n_min) / span) * plot_h
            parts.append(f'<line x1="{pad_left}" y1="{ty:.1f}" x2="{pad_left + plot_w}" y2="{ty:.1f}" stroke="{pal["grid"]}" stroke-dasharray="3 3"/>')
            parts.append(f'<text x="{pad_left - 8}" y="{ty + 4:.1f}" text-anchor="end" font-size="11" fill="{pal["muted"]}">{_fmt_num(t)}</text>')

        zero_y = pad_top + plot_h - ((0.0 - n_min) / span) * plot_h
        parts.append(f'<line x1="{pad_left}" y1="{zero_y:.1f}" x2="{pad_left + plot_w}" y2="{zero_y:.1f}" stroke="{pal["axis"]}" stroke-width="1.2"/>')

        group_w = plot_w / n_cats
        inner_w = group_w * 0.74
        bar_w = inner_w / n_ser
        for s_idx, ser in enumerate(series):
            color = str(ser.get("color") or pal["palette"][s_idx % len(pal["palette"])])
            sname = str(ser.get("name", f"Series {s_idx + 1}"))
            legend_items.append((sname, color))
            vals = ser.get("values", [])
            for c_idx in range(n_cats):
                val = float(vals[c_idx]) if c_idx < len(vals) else 0.0
                val_y = pad_top + plot_h - ((val - n_min) / span) * plot_h
                bx = pad_left + c_idx * group_w + (group_w - inner_w) / 2 + s_idx * bar_w
                by = min(val_y, zero_y)
                bh = max(1.0, abs(zero_y - val_y))
                parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{max(2.0, bar_w - 2):.1f}" height="{bh:.1f}" rx="2" fill="{color}"/>')
                if show_values:
                    ly = by - 5 if val >= 0 else by + bh + 12
                    parts.append(f'<text x="{bx + bar_w / 2 - 1:.1f}" y="{ly:.1f}" text-anchor="middle" font-size="10" fill="{pal["text"]}">{_fmt_num(val)}</text>')
        for c_idx, lbl in enumerate(labels):
            lx = pad_left + c_idx * group_w + group_w / 2
            parts.append(f'<text x="{lx:.1f}" y="{pad_top + plot_h + 18:.1f}" text-anchor="middle" font-size="11" fill="{pal["text"]}">{html.escape(str(lbl))}</text>')
    else:
        for t in ticks:
            tx = pad_left + ((t - n_min) / span) * plot_w
            parts.append(f'<line x1="{tx:.1f}" y1="{pad_top}" x2="{tx:.1f}" y2="{pad_top + plot_h}" stroke="{pal["grid"]}" stroke-dasharray="3 3"/>')
            parts.append(f'<text x="{tx:.1f}" y="{pad_top + plot_h + 16:.1f}" text-anchor="middle" font-size="11" fill="{pal["muted"]}">{_fmt_num(t)}</text>')

        zero_x = pad_left + ((0.0 - n_min) / span) * plot_w
        parts.append(f'<line x1="{zero_x:.1f}" y1="{pad_top}" x2="{zero_x:.1f}" y2="{pad_top + plot_h}" stroke="{pal["axis"]}" stroke-width="1.2"/>')

        group_h = plot_h / n_cats
        inner_h = group_h * 0.72
        bar_h = inner_h / n_ser
        for s_idx, ser in enumerate(series):
            color = str(ser.get("color") or pal["palette"][s_idx % len(pal["palette"])])
            sname = str(ser.get("name", f"Series {s_idx + 1}"))
            legend_items.append((sname, color))
            vals = ser.get("values", [])
            for c_idx in range(n_cats):
                val = float(vals[c_idx]) if c_idx < len(vals) else 0.0
                val_x = pad_left + ((val - n_min) / span) * plot_w
                by = pad_top + c_idx * group_h + (group_h - inner_h) / 2 + s_idx * bar_h
                bx = min(val_x, zero_x)
                bw = max(1.0, abs(val_x - zero_x))
                parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{max(2.0, bar_h - 2):.1f}" rx="2" fill="{color}"/>')
                if show_values:
                    tx = bx + bw + 5 if val >= 0 else bx - 5
                    anchor = "start" if val >= 0 else "end"
                    parts.append(f'<text x="{tx:.1f}" y="{by + bar_h / 2 + 3:.1f}" text-anchor="{anchor}" font-size="10" fill="{pal["text"]}">{_fmt_num(val)}</text>')
        for c_idx, lbl in enumerate(labels):
            ly = pad_top + c_idx * group_h + group_h / 2 + 4
            parts.append(f'<text x="{pad_left - 8}" y="{ly:.1f}" text-anchor="end" font-size="11" fill="{pal["text"]}">{html.escape(str(lbl))}</text>')

    if len(series) > 1:
        parts.append(_render_legend(legend_items, pad_left, height - 18, pal))
    parts.append("</svg>")
    svg = "\n".join(parts)
    return {"chart_type": "grouped_bar" if len(series) > 1 else "bar", "theme": theme, "svg_bytes": len(svg.encode("utf-8")), "svg": svg}


def _build_smooth_path(points: list[tuple[float, float]]) -> str:
    if len(points) < 2:
        return ""
    if len(points) == 2:
        return f"M {points[0][0]:.1f} {points[0][1]:.1f} L {points[1][0]:.1f} {points[1][1]:.1f}"
    d = [f"M {points[0][0]:.1f} {points[0][1]:.1f}"]
    for i in range(len(points) - 1):
        p0 = points[i - 1] if i > 0 else points[i]
        p1 = points[i]
        p2 = points[i + 1]
        p3 = points[i + 2] if i + 2 < len(points) else p2
        cp1x = p1[0] + (p2[0] - p0[0]) / 6.0
        cp1y = p1[1] + (p2[1] - p0[1]) / 6.0
        cp2x = p2[0] - (p3[0] - p1[0]) / 6.0
        cp2y = p2[1] - (p3[1] - p1[1]) / 6.0
        d.append(f"C {cp1x:.1f} {cp1y:.1f}, {cp2x:.1f} {cp2y:.1f}, {p2[0]:.1f} {p2[1]:.1f}")
    return " ".join(d)


def render_line_area_chart(
    labels: list[str],
    series: list[dict[str, Any]],
    title: str = "Line Chart",
    subtitle: str = "",
    mode: str = "line",
    stacked: bool = False,
    smooth: bool = False,
    show_markers: bool = True,
    theme: str = "light",
    width: int = 720,
    height: int = 420,
) -> dict[str, Any]:
    """Render a multi-series line or area chart (optionally stacked/smooth) as pure SVG."""
    if not labels or not series:
        raise ValueError("labels and series must be non-empty")
    if mode not in ("line", "area"):
        raise ValueError(f"Unsupported mode: {mode}")
    pal = _get_theme(theme)

    n_cats = len(labels)
    matrix = [[float(s.get("values", [])[i]) if i < len(s.get("values", [])) else 0.0 for i in range(n_cats)] for s in series]
    if stacked:
        cumulative: list[list[float]] = []
        running = [0.0] * n_cats
        for row in matrix:
            running = [running[i] + row[i] for i in range(n_cats)]
            cumulative.append(list(running))
        plot_series_vals = cumulative
        all_vals = [v for row in cumulative for v in row] + [0.0]
    else:
        plot_series_vals = matrix
        all_vals = [v for row in matrix for v in row]

    n_min, n_max, _, ticks = _nice_ticks(min(0.0, min(all_vals)) if mode == "area" else min(all_vals), max(all_vals), 5)
    span = n_max - n_min or 1.0

    pad_left, pad_right = 62, 28
    pad_top = 82 if subtitle else 66
    pad_bottom = 66 if len(series) > 1 else 46
    plot_w = max(80, width - pad_left - pad_right)
    plot_h = max(80, height - pad_top - pad_bottom)

    parts = _svg_header(width, height, title, subtitle, pal)
    if mode == "area":
        defs = ["<defs>"]
        for s_idx, ser in enumerate(series):
            color = str(ser.get("color") or pal["palette"][s_idx % len(pal["palette"])])
            defs.append(
                f'<linearGradient id="area-grad-{s_idx}" x1="0" y1="0" x2="0" y2="1">'
                f'<stop offset="0%" stop-color="{color}" stop-opacity="0.38"/>'
                f'<stop offset="100%" stop-color="{color}" stop-opacity="0.04"/></linearGradient>'
            )
        defs.append("</defs>")
        parts.append("".join(defs))

    for t in ticks:
        ty = pad_top + plot_h - ((t - n_min) / span) * plot_h
        parts.append(f'<line x1="{pad_left}" y1="{ty:.1f}" x2="{pad_left + plot_w}" y2="{ty:.1f}" stroke="{pal["grid"]}" stroke-dasharray="3 3"/>')
        parts.append(f'<text x="{pad_left - 8}" y="{ty + 4:.1f}" text-anchor="end" font-size="11" fill="{pal["muted"]}">{_fmt_num(t)}</text>')

    x_step = plot_w / max(1, n_cats - 1)
    for c_idx, lbl in enumerate(labels):
        lx = pad_left + c_idx * x_step if n_cats > 1 else pad_left + plot_w / 2
        parts.append(f'<text x="{lx:.1f}" y="{pad_top + plot_h + 18:.1f}" text-anchor="middle" font-size="11" fill="{pal["text"]}">{html.escape(str(lbl))}</text>')

    base_y = pad_top + plot_h - ((0.0 - n_min) / span) * plot_h if n_min <= 0.0 <= n_max else pad_top + plot_h
    parts.append(f'<line x1="{pad_left}" y1="{pad_top + plot_h}" x2="{pad_left + plot_w}" y2="{pad_top + plot_h}" stroke="{pal["axis"]}"/>')

    legend_items: list[tuple[str, str]] = []
    draw_order = list(range(len(series)))
    if stacked and mode == "area":
        draw_order = list(reversed(draw_order))

    for s_idx in draw_order:
        ser = series[s_idx]
        color = str(ser.get("color") or pal["palette"][s_idx % len(pal["palette"])])
        vals = plot_series_vals[s_idx]
        pts = [
            (
                pad_left + i * x_step if n_cats > 1 else pad_left + plot_w / 2,
                pad_top + plot_h - ((v - n_min) / span) * plot_h,
            )
            for i, v in enumerate(vals)
        ]
        line_d = _build_smooth_path(pts) if smooth else " ".join(
            (f"M {p[0]:.1f} {p[1]:.1f}" if i == 0 else f"L {p[0]:.1f} {p[1]:.1f}") for i, p in enumerate(pts)
        )
        if mode == "area" and len(pts) >= 2:
            area_d = f"{line_d} L {pts[-1][0]:.1f} {base_y:.1f} L {pts[0][0]:.1f} {base_y:.1f} Z"
            parts.append(f'<path d="{area_d}" fill="url(#area-grad-{s_idx})"/>')
        parts.append(f'<path d="{line_d}" fill="none" stroke="{color}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>')
        if show_markers:
            for px, py in pts:
                parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.6" fill="{pal["bg"]}" stroke="{color}" stroke-width="2"/>')

    for s_idx, ser in enumerate(series):
        color = str(ser.get("color") or pal["palette"][s_idx % len(pal["palette"])])
        legend_items.append((str(ser.get("name", f"Series {s_idx + 1}")), color))

    if len(series) > 1:
        parts.append(_render_legend(legend_items, pad_left, height - 18, pal))
    parts.append("</svg>")
    svg = "\n".join(parts)
    return {"chart_type": mode, "stacked": stacked, "theme": theme, "svg_bytes": len(svg.encode("utf-8")), "svg": svg}


def render_donut_chart(
    slices: list[dict[str, Any]],
    title: str = "Donut Chart",
    subtitle: str = "",
    inner_ratio: float = 0.58,
    center_label: str = "Total",
    center_value: str = "",
    theme: str = "light",
    width: int = 680,
    height: int = 400,
) -> dict[str, Any]:
    """Render a pure SVG donut or pie chart with center KPI label and percentage legend."""
    if not slices:
        raise ValueError("slices must be non-empty")
    if not (0.0 <= inner_ratio <= 0.85):
        raise ValueError("inner_ratio must be between 0.0 and 0.85")
    pal = _get_theme(theme)

    clean_slices = []
    for idx, sl in enumerate(slices):
        val = float(sl.get("value", 0.0))
        if val < 0:
            raise ValueError("slice values must be non-negative")
        color = str(sl.get("color") or pal["palette"][idx % len(pal["palette"])])
        clean_slices.append({"label": str(sl.get("label", f"Slice {idx + 1}")), "value": val, "color": color})

    total = sum(s["value"] for s in clean_slices)
    parts = _svg_header(width, height, title, subtitle, pal)
    cx = min(width * 0.34, height * 0.48) + 10
    cy = (height + (66 if subtitle else 48)) / 2
    outer_r = min(width * 0.28, (height - 100) / 2)
    inner_r = outer_r * inner_ratio

    if total <= 0:
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{outer_r:.1f}" fill="{pal["grid"]}"/>')
        if inner_r > 0:
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{inner_r:.1f}" fill="{pal["bg"]}"/>')
    else:
        angle = -math.pi / 2
        for sl in clean_slices:
            if sl["value"] <= 0:
                continue
            frac = sl["value"] / total
            sweep = frac * 2 * math.pi
            if frac >= 0.9999:
                parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{outer_r:.1f}" fill="{sl["color"]}"/>')
                if inner_r > 0:
                    parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{inner_r:.1f}" fill="{pal["bg"]}"/>')
            else:
                end_a = angle + sweep
                large_arc = 1 if sweep > math.pi else 0
                x1, y1 = cx + outer_r * math.cos(angle), cy + outer_r * math.sin(angle)
                x2, y2 = cx + outer_r * math.cos(end_a), cy + outer_r * math.sin(end_a)
                if inner_r > 0:
                    ix1, iy1 = cx + inner_r * math.cos(end_a), cy + inner_r * math.sin(end_a)
                    ix2, iy2 = cx + inner_r * math.cos(angle), cy + inner_r * math.sin(angle)
                    d = (
                        f"M {x1:.2f} {y1:.2f} A {outer_r:.2f} {outer_r:.2f} 0 {large_arc} 1 {x2:.2f} {y2:.2f} "
                        f"L {ix1:.2f} {iy1:.2f} A {inner_r:.2f} {inner_r:.2f} 0 {large_arc} 0 {ix2:.2f} {iy2:.2f} Z"
                    )
                else:
                    d = f"M {cx:.2f} {cy:.2f} L {x1:.2f} {y1:.2f} A {outer_r:.2f} {outer_r:.2f} 0 {large_arc} 1 {x2:.2f} {y2:.2f} Z"
                parts.append(f'<path d="{d}" fill="{sl["color"]}" stroke="{pal["bg"]}" stroke-width="1.5"/>')
            angle += sweep

    if inner_r > 0:
        cval = center_value or _fmt_num(total)
        parts.append(f'<text x="{cx:.1f}" y="{cy - 4:.1f}" text-anchor="middle" font-size="22" font-weight="700" fill="{pal["text"]}">{html.escape(cval)}</text>')
        parts.append(f'<text x="{cx:.1f}" y="{cy + 16:.1f}" text-anchor="middle" font-size="11" fill="{pal["muted"]}">{html.escape(center_label)}</text>')

    lx = cx + outer_r + 42
    ly = max(86.0, cy - (len(clean_slices) * 26) / 2)
    for sl in clean_slices:
        pct = (sl["value"] / total * 100.0) if total > 0 else 0.0
        parts.append(f'<rect x="{lx:.1f}" y="{ly - 10:.1f}" width="12" height="12" rx="2" fill="{sl["color"]}"/>')
        parts.append(f'<text x="{lx + 18:.1f}" y="{ly:.1f}" font-size="12" fill="{pal["text"]}">{html.escape(sl["label"])}</text>')
        parts.append(f'<text x="{lx + 18:.1f}" y="{ly + 14:.1f}" font-size="10.5" fill="{pal["muted"]}">{_fmt_num(sl["value"])} ({pct:.1f}%)</text>')
        ly += 34

    parts.append("</svg>")
    svg = "\n".join(parts)
    return {
        "chart_type": "pie" if inner_ratio == 0 else "donut",
        "total": round(total, 4),
        "theme": theme,
        "svg_bytes": len(svg.encode("utf-8")),
        "svg": svg,
    }


def _ols_regression(points: list[tuple[float, float]]) -> tuple[float, float, float] | None:
    n = len(points)
    if n < 2:
        return None
    mx = sum(p[0] for p in points) / n
    my = sum(p[1] for p in points) / n
    sxx = sum((p[0] - mx) ** 2 for p in points)
    if math.isclose(sxx, 0.0):
        return None
    sxy = sum((p[0] - mx) * (p[1] - my) for p in points)
    slope = sxy / sxx
    intercept = my - slope * mx
    sst = sum((p[1] - my) ** 2 for p in points)
    sse = sum((p[1] - (slope * p[0] + intercept)) ** 2 for p in points)
    r2 = 1.0 - (sse / sst) if sst > 0 else 1.0
    return slope, intercept, r2


def _marker_svg(shape: str, x: float, y: float, r: float, color: str) -> str:
    if shape == "square":
        return f'<rect x="{x - r:.1f}" y="{y - r:.1f}" width="{2 * r:.1f}" height="{2 * r:.1f}" fill="{color}" fill-opacity="0.82"/>'
    if shape == "diamond":
        return f'<polygon points="{x:.1f},{y - r * 1.2:.1f} {x + r * 1.2:.1f},{y:.1f} {x:.1f},{y + r * 1.2:.1f} {x - r * 1.2:.1f},{y:.1f}" fill="{color}" fill-opacity="0.82"/>'
    if shape == "triangle":
        return f'<polygon points="{x:.1f},{y - r * 1.2:.1f} {x + r * 1.1:.1f},{y + r:.1f} {x - r * 1.1:.1f},{y + r:.1f}" fill="{color}" fill-opacity="0.82"/>'
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{color}" fill-opacity="0.8"/>'


def render_scatter_chart(
    series: list[dict[str, Any]],
    title: str = "Scatter Chart",
    subtitle: str = "",
    x_label: str = "X",
    y_label: str = "Y",
    show_trendline: bool = False,
    theme: str = "light",
    width: int = 720,
    height: int = 440,
) -> dict[str, Any]:
    """Render a scatter or bubble chart with dual nice-tick axes and optional OLS trendline."""
    if not series:
        raise ValueError("series must be non-empty")
    pal = _get_theme(theme)
    all_pts = [(float(p["x"]), float(p["y"])) for s in series for p in s.get("points", [])]
    if not all_pts:
        raise ValueError("series must contain at least one {x, y} point")

    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    xn_min, xn_max, _, x_ticks = _nice_ticks(min(xs), max(xs), 6)
    yn_min, yn_max, _, y_ticks = _nice_ticks(min(ys), max(ys), 5)
    x_span = xn_max - xn_min or 1.0
    y_span = yn_max - yn_min or 1.0

    pad_left, pad_right = 66, 28
    pad_top = 82 if subtitle else 66
    pad_bottom = 82 if len(series) > 1 else 62
    plot_w = max(80, width - pad_left - pad_right)
    plot_h = max(80, height - pad_top - pad_bottom)

    parts = _svg_header(width, height, title, subtitle, pal)
    for t in y_ticks:
        ty = pad_top + plot_h - ((t - yn_min) / y_span) * plot_h
        parts.append(f'<line x1="{pad_left}" y1="{ty:.1f}" x2="{pad_left + plot_w}" y2="{ty:.1f}" stroke="{pal["grid"]}" stroke-dasharray="3 3"/>')
        parts.append(f'<text x="{pad_left - 8}" y="{ty + 4:.1f}" text-anchor="end" font-size="11" fill="{pal["muted"]}">{_fmt_num(t)}</text>')
    for t in x_ticks:
        tx = pad_left + ((t - xn_min) / x_span) * plot_w
        parts.append(f'<line x1="{tx:.1f}" y1="{pad_top}" x2="{tx:.1f}" y2="{pad_top + plot_h}" stroke="{pal["grid"]}" stroke-dasharray="3 3"/>')
        parts.append(f'<text x="{tx:.1f}" y="{pad_top + plot_h + 16:.1f}" text-anchor="middle" font-size="11" fill="{pal["muted"]}">{_fmt_num(t)}</text>')

    parts.append(f'<line x1="{pad_left}" y1="{pad_top}" x2="{pad_left}" y2="{pad_top + plot_h}" stroke="{pal["axis"]}"/>')
    parts.append(f'<line x1="{pad_left}" y1="{pad_top + plot_h}" x2="{pad_left + plot_w}" y2="{pad_top + plot_h}" stroke="{pal["axis"]}"/>')
    parts.append(f'<text x="{pad_left + plot_w / 2:.1f}" y="{pad_top + plot_h + 36:.1f}" text-anchor="middle" font-size="12" fill="{pal["text"]}">{html.escape(x_label)}</text>')
    parts.append(
        f'<text x="18" y="{pad_top + plot_h / 2:.1f}" transform="rotate(-90 18 {pad_top + plot_h / 2:.1f})" '
        f'text-anchor="middle" font-size="12" fill="{pal["text"]}">{html.escape(y_label)}</text>'
    )

    shapes = ("circle", "square", "diamond", "triangle")
    legend_items: list[tuple[str, str]] = []
    for s_idx, ser in enumerate(series):
        color = str(ser.get("color") or pal["palette"][s_idx % len(pal["palette"])])
        shape = str(ser.get("shape") or shapes[s_idx % len(shapes)])
        legend_items.append((str(ser.get("name", f"Series {s_idx + 1}")), color))
        for p in ser.get("points", []):
            px = pad_left + ((float(p["x"]) - xn_min) / x_span) * plot_w
            py = pad_top + plot_h - ((float(p["y"]) - yn_min) / y_span) * plot_h
            r = max(3.5, min(18.0, float(p.get("size", 5.0))))
            parts.append(_marker_svg(shape, px, py, r, color))

    regression: dict[str, float] | None = None
    if show_trendline:
        ols = _ols_regression(all_pts)
        if ols is not None:
            slope, intercept, r2 = ols
            y_start = slope * xn_min + intercept
            y_end = slope * xn_max + intercept
            sy1 = pad_top + plot_h - ((y_start - yn_min) / y_span) * plot_h
            sy2 = pad_top + plot_h - ((y_end - yn_min) / y_span) * plot_h
            parts.append(
                f'<line x1="{pad_left:.1f}" y1="{sy1:.1f}" x2="{pad_left + plot_w:.1f}" y2="{sy2:.1f}" '
                f'stroke="{pal["muted"]}" stroke-width="1.8" stroke-dasharray="6 4"/>'
            )
            parts.append(
                f'<text x="{pad_left + plot_w - 4:.1f}" y="{pad_top + 16:.1f}" text-anchor="end" font-size="11" '
                f'fill="{pal["muted"]}">R² = {r2:.3f}</text>'
            )
            regression = {"slope": round(slope, 5), "intercept": round(intercept, 5), "r_squared": round(r2, 4)}

    if len(series) > 1:
        parts.append(_render_legend(legend_items, pad_left, height - 16, pal))
    parts.append("</svg>")
    svg = "\n".join(parts)
    return {
        "chart_type": "scatter",
        "point_count": len(all_pts),
        "regression": regression,
        "theme": theme,
        "svg_bytes": len(svg.encode("utf-8")),
        "svg": svg,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "render_bar_chart":
        return render_bar_chart(
            labels=args.get("labels", []),
            series=args.get("series", []),
            title=args.get("title", "Bar Chart"),
            subtitle=args.get("subtitle", ""),
            orientation=args.get("orientation", "vertical"),
            theme=args.get("theme", "light"),
            width=int(args.get("width", 720)),
            height=int(args.get("height", 420)),
            show_values=bool(args.get("show_values", True)),
        )
    if name == "render_line_area_chart":
        return render_line_area_chart(
            labels=args.get("labels", []),
            series=args.get("series", []),
            title=args.get("title", "Line Chart"),
            subtitle=args.get("subtitle", ""),
            mode=args.get("mode", "line"),
            stacked=bool(args.get("stacked", False)),
            smooth=bool(args.get("smooth", False)),
            show_markers=bool(args.get("show_markers", True)),
            theme=args.get("theme", "light"),
            width=int(args.get("width", 720)),
            height=int(args.get("height", 420)),
        )
    if name == "render_donut_chart":
        return render_donut_chart(
            slices=args.get("slices", []),
            title=args.get("title", "Donut Chart"),
            subtitle=args.get("subtitle", ""),
            inner_ratio=float(args.get("inner_ratio", 0.58)),
            center_label=args.get("center_label", "Total"),
            center_value=args.get("center_value", ""),
            theme=args.get("theme", "light"),
            width=int(args.get("width", 680)),
            height=int(args.get("height", 400)),
        )
    if name == "render_scatter_chart":
        return render_scatter_chart(
            series=args.get("series", []),
            title=args.get("title", "Scatter Chart"),
            subtitle=args.get("subtitle", ""),
            x_label=args.get("x_label", "X"),
            y_label=args.get("y_label", "Y"),
            show_trendline=bool(args.get("show_trendline", False)),
            theme=args.get("theme", "light"),
            width=int(args.get("width", 720)),
            height=int(args.get("height", 440)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Pure-SVG Data Report Chart Engine CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, payload)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
