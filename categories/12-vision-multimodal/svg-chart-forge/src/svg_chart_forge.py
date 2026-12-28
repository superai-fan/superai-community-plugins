"""Pure-stdlib accessible SVG chart generator for SuperAI."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-chart-forge"
_SVG_NS = "http://www.w3.org/2000/svg"
_FONT = "system-ui, -apple-system, Segoe UI, Roboto, sans-serif"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "text": "#1f2937",
        "muted": "#6b7280",
        "grid": "#e5e7eb",
        "axis": "#9ca3af",
        "border": "#d1d5db",
        "palette": [
            "#2563eb", "#059669", "#d97706", "#dc2626",
            "#7c3aed", "#0891b2", "#db2777", "#65a30d",
        ],
    },
    "dark": {
        "bg": "#111827",
        "text": "#f3f4f6",
        "muted": "#9ca3af",
        "grid": "#374151",
        "axis": "#6b7280",
        "border": "#4b5563",
        "palette": [
            "#60a5fa", "#34d399", "#fbbf24", "#f87171",
            "#a78bfa", "#22d3ee", "#f472b6", "#a3e635",
        ],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_bar_chart",
        "description": "Render an accessible vertical or horizontal bar chart (single or grouped series) as SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "labels": {"type": "array", "items": {"type": "string"}},
                "series": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "subtitle": {"type": "string"},
                "orientation": {"type": "string", "enum": ["vertical", "horizontal"]},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "show_values": {"type": "boolean"},
                "show_legend": {"type": "boolean"},
            },
            "required": ["labels", "series"],
        },
    },
    {
        "name": "render_line_chart",
        "description": "Render an accessible single or multi-series line/area chart as SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "labels": {"type": "array", "items": {"type": "string"}},
                "series": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "subtitle": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "show_area": {"type": "boolean"},
                "show_markers": {"type": "boolean"},
                "show_legend": {"type": "boolean"},
            },
            "required": ["labels", "series"],
        },
    },
    {
        "name": "render_scatter_chart",
        "description": "Render an accessible X/Y scatter or bubble chart as SVG with optional grouping.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "x_label": {"type": "string"},
                "y_label": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "show_legend": {"type": "boolean"},
            },
            "required": ["points"],
        },
    },
    {
        "name": "render_pie_chart",
        "description": "Render an accessible pie or donut chart as SVG with percentages and legend.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "donut_ratio": {"type": "number"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "show_legend": {"type": "boolean"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "render_sparkline",
        "description": "Render a compact accessible inline sparkline SVG (line, area, or bar).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}},
                "variant": {"type": "string", "enum": ["line", "area", "bar"]},
                "color": {"type": "string"},
                "threshold": {"type": "number"},
                "label": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["values"],
        },
    },
]


def _esc(text: Any) -> str:
    return html.escape(str(text), quote=True)


def _finite(value: Any, name: str = "value") -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a finite number")
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not math.isfinite(num):
        raise ValueError(f"{name} must be finite (got {value!r})")
    return num


def _theme(name: str | None) -> tuple[str, dict[str, Any]]:
    key = (name or "light").strip().lower()
    if key not in _THEMES:
        raise ValueError(f"theme must be 'light' or 'dark', got {name!r}")
    return key, _THEMES[key]


def _safe_color(color: Any, fallback: str) -> str:
    if not isinstance(color, str):
        return fallback
    val = color.strip()
    if len(val) in (4, 7, 9) and val.startswith("#") and all(c in "0123456789abcdefABCDEF" for c in val[1:]):
        return val
    return fallback


def _dims(width: Any, height: Any, def_w: int = 680, def_h: int = 400, min_w: int = 120, min_h: int = 40) -> tuple[int, int]:
    w = int(width) if width is not None else def_w
    h = int(height) if height is not None else def_h
    if w < min_w or w > 4096 or h < min_h or h > 4096:
        raise ValueError(f"width/height out of bounds: {w}x{h}")
    return w, h


def _fmt_num(val: float) -> str:
    if abs(val) >= 1_000_000:
        return f"{val / 1_000_000:.2g}M"
    if abs(val) >= 10_000:
        return f"{val / 1_000:.2g}k"
    if abs(val - round(val)) < 1e-9:
        return str(int(round(val)))
    return f"{val:.2f}".rstrip("0").rstrip(".")


def _nice_num(value: float, round_val: bool) -> float:
    if value <= 0:
        return 1.0
    exp = math.floor(math.log10(value))
    frac = value / (10 ** exp)
    if round_val:
        nice = 1.0 if frac < 1.5 else 2.0 if frac < 3.0 else 5.0 if frac < 7.0 else 10.0
    else:
        nice = 1.0 if frac <= 1.0 else 2.0 if frac <= 2.0 else 5.0 if frac <= 5.0 else 10.0
    return nice * (10 ** exp)


def _nice_ticks(lo: float, hi: float, max_ticks: int = 6, include_zero: bool = False) -> tuple[float, float, list[float]]:
    if include_zero:
        lo = min(lo, 0.0)
        hi = max(hi, 0.0)
    if math.isclose(lo, hi, abs_tol=1e-12):
        lo -= 1.0
        hi += 1.0
    span = _nice_num(hi - lo, False)
    step = _nice_num(span / max(1, max_ticks - 1), True)
    nice_lo = math.floor(lo / step) * step
    nice_hi = math.ceil(hi / step) * step
    ticks: list[float] = []
    cur = nice_lo
    guard = 0
    while cur <= nice_hi + step * 1e-6 and guard < 64:
        ticks.append(0.0 if abs(cur) < step * 1e-9 else round(cur, 10))
        cur += step
        guard += 1
    return nice_lo, nice_hi, ticks


def _svg_open(w: int, h: int, title: str, desc: str, theme: dict[str, Any], chart_id: str) -> list[str]:
    t_id = f"{chart_id}-title"
    d_id = f"{chart_id}-desc"
    return [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'role="img" aria-labelledby="{t_id} {d_id}" style="font-family:{_FONT};background:{theme["bg"]}">',
        f'<title id="{t_id}">{_esc(title)}</title>',
        f'<desc id="{d_id}">{_esc(desc)}</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{theme["bg"]}"/>',
    ]


def _render_header(title: str, subtitle: str, w: int, theme: dict[str, Any]) -> list[str]:
    parts: list[str] = []
    if title:
        parts.append(
            f'<text x="20" y="28" fill="{theme["text"]}" font-size="16" font-weight="600">{_esc(title)}</text>'
        )
    if subtitle:
        parts.append(
            f'<text x="20" y="46" fill="{theme["muted"]}" font-size="12">{_esc(subtitle)}</text>'
        )
    return parts


def _render_legend(entries: list[tuple[str, str]], x_start: float, y_top: float, max_w: float, theme: dict[str, Any]) -> list[str]:
    parts: list[str] = ['<g class="legend">']
    cx = x_start
    cy = y_top
    for name, color in entries:
        item_w = max(64.0, len(name) * 7.2 + 28.0)
        if cx + item_w > x_start + max_w and cx > x_start:
            cx = x_start
            cy += 20.0
        parts.append(f'<rect x="{cx:.1f}" y="{cy - 9:.1f}" width="12" height="12" rx="2" fill="{color}"/>')
        parts.append(f'<text x="{cx + 17:.1f}" y="{cy + 1:.1f}" fill="{theme["text"]}" font-size="11">{_esc(name)}</text>')
        cx += item_w
    parts.append("</g>")
    return parts


def _normalize_series(series: Any, expected_len: int, palette: list[str]) -> list[dict[str, Any]]:
    if not isinstance(series, list) or not series:
        raise ValueError("series must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(series):
        if not isinstance(item, dict):
            raise ValueError("each series entry must be an object")
        vals = item.get("values")
        if not isinstance(vals, list) or len(vals) != expected_len:
            raise ValueError(f"series[{idx}].values must have length {expected_len}")
        out.append({
            "name": str(item.get("name") or f"Series {idx + 1}"),
            "values": [_finite(v, f"series[{idx}].values") for v in vals],
            "color": _safe_color(item.get("color"), palette[idx % len(palette)]),
        })
    return out


def _result(chart_type: str, svg_lines: list[str], w: int, h: int, theme_name: str, series_count: int) -> dict[str, Any]:
    svg_lines.append("</svg>")
    return {
        "chart_type": chart_type,
        "width": w,
        "height": h,
        "theme": theme_name,
        "series_count": series_count,
        "accessible": True,
        "svg": "\n".join(svg_lines),
    }


def render_bar_chart(
    labels: list[str],
    series: list[dict[str, Any]],
    title: str = "Bar Chart",
    subtitle: str = "",
    orientation: str = "vertical",
    theme: str = "light",
    width: int = 680,
    height: int = 400,
    show_values: bool = False,
    show_legend: bool = True,
) -> dict[str, Any]:
    """Render vertical or horizontal single/grouped bar chart SVG."""
    if not isinstance(labels, list) or not labels:
        raise ValueError("labels must be a non-empty list")
    if orientation not in ("vertical", "horizontal"):
        raise ValueError("orientation must be 'vertical' or 'horizontal'")
    t_name, th = _theme(theme)
    w, h = _dims(width, height, min_w=240, min_h=160)
    norm = _normalize_series(series, len(labels), th["palette"])

    all_vals = [v for s in norm for v in s["values"]]
    lo, hi, ticks = _nice_ticks(min(all_vals), max(all_vals), max_ticks=6, include_zero=True)
    span = hi - lo

    top = 64 if subtitle else (46 if title else 24)
    legend_h = 28 if (show_legend and len(norm) > 1) else 0
    left = max(64, min(140, max(len(str(lb)) for lb in labels) * 7 + 16)) if orientation == "horizontal" else 58
    right = 28
    bottom = 44 + legend_h
    pw = max(60.0, w - left - right)
    ph = max(60.0, h - top - bottom)

    desc = f"{orientation.title()} bar chart with {len(labels)} categories and {len(norm)} series."
    lines = _svg_open(w, h, title, desc, th, "bar-chart")
    lines.extend(_render_header(title, subtitle, w, th))
    n_cat = len(labels)
    n_ser = len(norm)

    if orientation == "vertical":
        def y_pos(val: float) -> float:
            return top + ph - ((val - lo) / span) * ph

        y0 = y_pos(0.0)
        for tk in ticks:
            yt = y_pos(tk)
            lines.append(f'<line x1="{left}" y1="{yt:.1f}" x2="{left + pw:.1f}" y2="{yt:.1f}" stroke="{th["grid"]}" stroke-width="1"/>')
            lines.append(f'<text x="{left - 8}" y="{yt + 4:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="11">{_fmt_num(tk)}</text>')
        lines.append(f'<line x1="{left}" y1="{y0:.1f}" x2="{left + pw:.1f}" y2="{y0:.1f}" stroke="{th["axis"]}" stroke-width="1.2"/>')

        slot = pw / n_cat
        group_w = slot * 0.78
        bar_w = max(2.0, (group_w / n_ser) - (2.0 if n_ser > 1 else 0.0))
        for ci, lbl in enumerate(labels):
            gx = left + ci * slot + (slot - group_w) / 2.0
            for si, ser in enumerate(norm):
                val = ser["values"][ci]
                bx = gx + si * (group_w / n_ser)
                by = y_pos(max(0.0, val))
                bh = max(0.5, abs(y_pos(val) - y0))
                tip = f"{ser['name']} - {lbl}: {_fmt_num(val)}"
                lines.append(
                    f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="2" fill="{ser["color"]}">'
                    f'<title>{_esc(tip)}</title></rect>'
                )
                if show_values:
                    vy = by - 5 if val >= 0 else y0 + bh + 12
                    lines.append(f'<text x="{bx + bar_w / 2:.1f}" y="{vy:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="10">{_fmt_num(val)}</text>')
            lines.append(f'<text x="{left + (ci + 0.5) * slot:.1f}" y="{top + ph + 18:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="11">{_esc(lbl)}</text>')
        chart_type = "bar"
    else:
        def x_pos(val: float) -> float:
            return left + ((val - lo) / span) * pw

        x0 = x_pos(0.0)
        for tk in ticks:
            xt = x_pos(tk)
            lines.append(f'<line x1="{xt:.1f}" y1="{top}" x2="{xt:.1f}" y2="{top + ph:.1f}" stroke="{th["grid"]}" stroke-width="1"/>')
            lines.append(f'<text x="{xt:.1f}" y="{top + ph + 16:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="11">{_fmt_num(tk)}</text>')
        lines.append(f'<line x1="{x0:.1f}" y1="{top}" x2="{x0:.1f}" y2="{top + ph:.1f}" stroke="{th["axis"]}" stroke-width="1.2"/>')

        slot = ph / n_cat
        group_h = slot * 0.78
        bar_h = max(2.0, (group_h / n_ser) - (2.0 if n_ser > 1 else 0.0))
        for ci, lbl in enumerate(labels):
            gy = top + ci * slot + (slot - group_h) / 2.0
            for si, ser in enumerate(norm):
                val = ser["values"][ci]
                bx = x_pos(min(0.0, val))
                bw = max(0.5, abs(x_pos(val) - x0))
                by = gy + si * (group_h / n_ser)
                tip = f"{ser['name']} - {lbl}: {_fmt_num(val)}"
                lines.append(
                    f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bar_h:.1f}" rx="2" fill="{ser["color"]}">'
                    f'<title>{_esc(tip)}</title></rect>'
                )
                if show_values:
                    vx = bx + bw + 5 if val >= 0 else bx - 5
                    anchor = "start" if val >= 0 else "end"
                    lines.append(f'<text x="{vx:.1f}" y="{by + bar_h / 2 + 3.5:.1f}" text-anchor="{anchor}" fill="{th["text"]}" font-size="10">{_fmt_num(val)}</text>')
            lines.append(f'<text x="{left - 8}" y="{top + (ci + 0.5) * slot + 4:.1f}" text-anchor="end" fill="{th["text"]}" font-size="11">{_esc(lbl)}</text>')
        chart_type = "horizontal_bar"

    if show_legend and len(norm) > 1:
        lines.extend(_render_legend([(s["name"], s["color"]) for s in norm], left, h - 14, pw, th))
    return _result(chart_type, lines, w, h, t_name, len(norm))


def render_line_chart(
    labels: list[str],
    series: list[dict[str, Any]],
    title: str = "Line Chart",
    subtitle: str = "",
    theme: str = "light",
    width: int = 680,
    height: int = 400,
    show_area: bool = False,
    show_markers: bool = True,
    show_legend: bool = True,
) -> dict[str, Any]:
    """Render single or multi-series line/area chart SVG."""
    if not isinstance(labels, list) or not labels:
        raise ValueError("labels must be a non-empty list")
    t_name, th = _theme(theme)
    w, h = _dims(width, height, min_w=240, min_h=160)
    norm = _normalize_series(series, len(labels), th["palette"])

    all_vals = [v for s in norm for v in s["values"]]
    lo, hi, ticks = _nice_ticks(min(all_vals), max(all_vals), max_ticks=6, include_zero=show_area)
    span = hi - lo

    top = 64 if subtitle else (46 if title else 24)
    legend_h = 28 if (show_legend and len(norm) > 1) else 0
    left, right, bottom = 58, 24, 44 + legend_h
    pw = max(60.0, w - left - right)
    ph = max(60.0, h - top - bottom)

    def x_pos(idx: int) -> float:
        return left + pw / 2.0 if len(labels) == 1 else left + (idx / (len(labels) - 1)) * pw

    def y_pos(val: float) -> float:
        return top + ph - ((val - lo) / span) * ph

    desc = f"Line chart with {len(labels)} points and {len(norm)} series."
    lines = _svg_open(w, h, title, desc, th, "line-chart")
    lines.extend(_render_header(title, subtitle, w, th))

    for tk in ticks:
        yt = y_pos(tk)
        lines.append(f'<line x1="{left}" y1="{yt:.1f}" x2="{left + pw:.1f}" y2="{yt:.1f}" stroke="{th["grid"]}" stroke-width="1"/>')
        lines.append(f'<text x="{left - 8}" y="{yt + 4:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="11">{_fmt_num(tk)}</text>')
    lines.append(f'<line x1="{left}" y1="{top + ph:.1f}" x2="{left + pw:.1f}" y2="{top + ph:.1f}" stroke="{th["axis"]}" stroke-width="1.2"/>')

    step = max(1, math.ceil(len(labels) / 10))
    for i, lbl in enumerate(labels):
        if i % step == 0 or i == len(labels) - 1:
            lines.append(f'<text x="{x_pos(i):.1f}" y="{top + ph + 18:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="11">{_esc(lbl)}</text>')

    baseline_y = y_pos(max(lo, min(hi, 0.0)))
    for ser in norm:
        coords = [(x_pos(i), y_pos(v)) for i, v in enumerate(ser["values"])]
        path_d = " ".join(f"{'M' if i == 0 else 'L'} {cx:.1f} {cy:.1f}" for i, (cx, cy) in enumerate(coords))
        if show_area and len(coords) > 1:
            area_d = f"{path_d} L {coords[-1][0]:.1f} {baseline_y:.1f} L {coords[0][0]:.1f} {baseline_y:.1f} Z"
            lines.append(f'<path d="{area_d}" fill="{ser["color"]}" fill-opacity="0.16"/>')
        lines.append(f'<path d="{path_d}" fill="none" stroke="{ser["color"]}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>')
        if show_markers:
            for i, (cx, cy) in enumerate(coords):
                tip = f"{ser['name']} ({labels[i]}): {_fmt_num(ser['values'][i])}"
                lines.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.6" fill="{ser["color"]}" stroke="{th["bg"]}" stroke-width="1.4"><title>{_esc(tip)}</title></circle>')

    if show_legend and len(norm) > 1:
        lines.extend(_render_legend([(s["name"], s["color"]) for s in norm], left, h - 14, pw, th))
    return _result("line", lines, w, h, t_name, len(norm))


def render_scatter_chart(
    points: list[dict[str, Any]],
    title: str = "Scatter Chart",
    x_label: str = "X",
    y_label: str = "Y",
    theme: str = "light",
    width: int = 680,
    height: int = 400,
    show_legend: bool = True,
) -> dict[str, Any]:
    """Render an accessible X/Y scatter or bubble chart SVG."""
    if not isinstance(points, list) or not points:
        raise ValueError("points must be a non-empty list")
    t_name, th = _theme(theme)
    w, h = _dims(width, height, min_w=240, min_h=160)

    parsed: list[dict[str, Any]] = []
    groups: list[str] = []
    for idx, pt in enumerate(points):
        if not isinstance(pt, dict):
            raise ValueError(f"points[{idx}] must be an object")
        grp = str(pt.get("group") or "Default")
        if grp not in groups:
            groups.append(grp)
        size = max(2.5, min(28.0, _finite(pt.get("size", 5.0), "size")))
        parsed.append({
            "x": _finite(pt["x"], "x"),
            "y": _finite(pt["y"], "y"),
            "size": size,
            "group": grp,
            "label": str(pt.get("label") or f"Point {idx + 1}"),
        })

    x_lo, x_hi, x_ticks = _nice_ticks(min(p["x"] for p in parsed), max(p["x"] for p in parsed), max_ticks=6)
    y_lo, y_hi, y_ticks = _nice_ticks(min(p["y"] for p in parsed), max(p["y"] for p in parsed), max_ticks=6)
    color_map = {g: th["palette"][i % len(th["palette"])] for i, g in enumerate(groups)}

    top = 46 if title else 24
    legend_h = 28 if (show_legend and len(groups) > 1) else 0
    left, right, bottom = 62, 26, 52 + legend_h
    pw = max(60.0, w - left - right)
    ph = max(60.0, h - top - bottom)

    def xp(val: float) -> float:
        return left + ((val - x_lo) / (x_hi - x_lo)) * pw

    def yp(val: float) -> float:
        return top + ph - ((val - y_lo) / (y_hi - y_lo)) * ph

    desc = f"Scatter chart with {len(parsed)} points across {len(groups)} groups."
    lines = _svg_open(w, h, title, desc, th, "scatter-chart")
    lines.extend(_render_header(title, "", w, th))

    for tk in y_ticks:
        yt = yp(tk)
        lines.append(f'<line x1="{left}" y1="{yt:.1f}" x2="{left + pw:.1f}" y2="{yt:.1f}" stroke="{th["grid"]}" stroke-width="1"/>')
        lines.append(f'<text x="{left - 8}" y="{yt + 4:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="11">{_fmt_num(tk)}</text>')
    for tk in x_ticks:
        xt = xp(tk)
        lines.append(f'<line x1="{xt:.1f}" y1="{top}" x2="{xt:.1f}" y2="{top + ph:.1f}" stroke="{th["grid"]}" stroke-width="1"/>')
        lines.append(f'<text x="{xt:.1f}" y="{top + ph + 16:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="11">{_fmt_num(tk)}</text>')

    lines.append(f'<text x="{left + pw / 2:.1f}" y="{top + ph + 34:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="12">{_esc(x_label)}</text>')
    lines.append(
        f'<text x="18" y="{top + ph / 2:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="12" '
        f'transform="rotate(-90 18 {top + ph / 2:.1f})">{_esc(y_label)}</text>'
    )

    for p in parsed:
        col = color_map[p["group"]]
        tip = f"{p['label']} [{p['group']}]: ({_fmt_num(p['x'])}, {_fmt_num(p['y'])})"
        lines.append(
            f'<circle cx="{xp(p["x"]):.1f}" cy="{yp(p["y"]):.1f}" r="{p["size"]:.1f}" '
            f'fill="{col}" fill-opacity="0.78" stroke="{col}" stroke-width="1.2"><title>{_esc(tip)}</title></circle>'
        )

    if show_legend and len(groups) > 1:
        lines.extend(_render_legend([(g, color_map[g]) for g in groups], left, h - 14, pw, th))
    return _result("scatter", lines, w, h, t_name, len(groups))


def render_pie_chart(
    items: list[dict[str, Any]],
    title: str = "Pie Chart",
    donut_ratio: float = 0.0,
    theme: str = "light",
    width: int = 560,
    height: int = 380,
    show_legend: bool = True,
) -> dict[str, Any]:
    """Render an accessible pie or donut chart SVG."""
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")
    ratio = _finite(donut_ratio, "donut_ratio")
    if ratio < 0.0 or ratio > 0.85:
        raise ValueError("donut_ratio must be between 0.0 and 0.85")
    t_name, th = _theme(theme)
    w, h = _dims(width, height, def_w=560, def_h=380, min_w=220, min_h=180)

    slices: list[dict[str, Any]] = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"items[{idx}] must be an object")
        val = _finite(item["value"], f"items[{idx}].value")
        if val < 0:
            raise ValueError("pie/donut item values must be non-negative")
        slices.append({
            "label": str(item.get("label") or f"Slice {idx + 1}"),
            "value": val,
            "color": _safe_color(item.get("color"), th["palette"][idx % len(th["palette"])]),
        })
    total = sum(s["value"] for s in slices)
    if total <= 0:
        raise ValueError("sum of item values must be positive")

    top = 44 if title else 16
    legend_w = 175 if show_legend else 0
    cx = (w - legend_w) / 2.0
    cy = top + (h - top - 16) / 2.0
    r_out = max(36.0, min(w - legend_w - 40, h - top - 40) / 2.0)
    r_in = r_out * ratio

    chart_type = "donut" if ratio > 0 else "pie"
    desc = f"{chart_type.title()} chart with {len(slices)} slices totaling {_fmt_num(total)}."
    lines = _svg_open(w, h, title, desc, th, f"{chart_type}-chart")
    lines.extend(_render_header(title, "", w, th))

    angle = -math.pi / 2.0
    for s in slices:
        if s["value"] <= 0:
            continue
        frac = s["value"] / total
        pct = frac * 100.0
        tip = f"{s['label']}: {_fmt_num(s['value'])} ({pct:.1f}%)"
        if frac >= 0.999999:
            lines.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r_out:.1f}" fill="{s["color"]}"><title>{_esc(tip)}</title></circle>')
            if r_in > 0:
                lines.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r_in:.1f}" fill="{th["bg"]}"/>')
        else:
            a1 = angle
            a2 = angle + frac * 2.0 * math.pi
            large = 1 if frac > 0.5 else 0
            x1, y1 = cx + r_out * math.cos(a1), cy + r_out * math.sin(a1)
            x2, y2 = cx + r_out * math.cos(a2), cy + r_out * math.sin(a2)
            if r_in > 0:
                ix2, iy2 = cx + r_in * math.cos(a2), cy + r_in * math.sin(a2)
                ix1, iy1 = cx + r_in * math.cos(a1), cy + r_in * math.sin(a1)
                d = (
                    f"M {x1:.2f} {y1:.2f} A {r_out:.2f} {r_out:.2f} 0 {large} 1 {x2:.2f} {y2:.2f} "
                    f"L {ix2:.2f} {iy2:.2f} A {r_in:.2f} {r_in:.2f} 0 {large} 0 {ix1:.2f} {iy1:.2f} Z"
                )
            else:
                d = f"M {cx:.2f} {cy:.2f} L {x1:.2f} {y1:.2f} A {r_out:.2f} {r_out:.2f} 0 {large} 1 {x2:.2f} {y2:.2f} Z"
            lines.append(f'<path d="{d}" fill="{s["color"]}" stroke="{th["bg"]}" stroke-width="1.5"><title>{_esc(tip)}</title></path>')
            angle = a2

    if r_in > 0:
        lines.append(f'<text x="{cx:.1f}" y="{cy - 2:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="18" font-weight="600">{_fmt_num(total)}</text>')
        lines.append(f'<text x="{cx:.1f}" y="{cy + 15:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="11">Total</text>')

    if show_legend:
        lx = w - legend_w + 8
        ly = max(top + 20, cy - len(slices) * 11)
        for idx, s in enumerate(slices):
            pct = (s["value"] / total) * 100.0
            row_y = ly + idx * 22
            if row_y > h - 12:
                break
            lines.append(f'<rect x="{lx}" y="{row_y - 9}" width="11" height="11" rx="2" fill="{s["color"]}"/>')
            lines.append(f'<text x="{lx + 16}" y="{row_y + 1}" fill="{th["text"]}" font-size="11">{_esc(s["label"])} ({pct:.1f}%)</text>')

    return _result(chart_type, lines, w, h, t_name, len(slices))


def render_sparkline(
    values: list[float],
    variant: str = "line",
    color: str | None = None,
    threshold: float | None = None,
    label: str = "Sparkline",
    theme: str = "light",
    width: int = 180,
    height: int = 48,
) -> dict[str, Any]:
    """Render a compact accessible inline sparkline SVG."""
    if not isinstance(values, list) or not values:
        raise ValueError("values must be a non-empty list")
    if variant not in ("line", "area", "bar"):
        raise ValueError("variant must be 'line', 'area', or 'bar'")
    t_name, th = _theme(theme)
    w, h = _dims(width, height, def_w=180, def_h=48, min_w=48, min_h=20)
    nums = [_finite(v, "values") for v in values]
    stroke = _safe_color(color, th["palette"][0])

    pad = 5.0
    pw = max(10.0, w - pad * 2)
    ph = max(8.0, h - pad * 2)
    lo, hi = min(nums), max(nums)
    if variant == "bar":
        lo = min(lo, 0.0)
    if threshold is not None:
        thr = _finite(threshold, "threshold")
        lo, hi = min(lo, thr), max(hi, thr)
    else:
        thr = None
    span = hi - lo if not math.isclose(hi, lo) else 1.0

    def yp(v: float) -> float:
        return pad + ph - ((v - lo) / span) * ph

    desc = f"{label}: {len(nums)} points, min {_fmt_num(min(nums))}, max {_fmt_num(max(nums))}, last {_fmt_num(nums[-1])}."
    lines = _svg_open(w, h, label, desc, th, "sparkline")

    if thr is not None:
        yt = yp(thr)
        lines.append(f'<line x1="{pad}" y1="{yt:.1f}" x2="{w - pad}" y2="{yt:.1f}" stroke="{th["muted"]}" stroke-dasharray="3,2" stroke-width="1"/>')

    if variant == "bar":
        bw = max(1.5, pw / len(nums) - 1.5)
        y0 = yp(0.0)
        for i, v in enumerate(nums):
            bx = pad + i * (pw / len(nums))
            by = yp(max(0.0, v))
            bh = max(0.8, abs(yp(v) - y0))
            lines.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" fill="{stroke}"/>')
    else:
        coords = [(pad + (pw / 2 if len(nums) == 1 else i * pw / (len(nums) - 1)), yp(v)) for i, v in enumerate(nums)]
        path_d = " ".join(f"{'M' if i == 0 else 'L'} {cx:.1f} {cy:.1f}" for i, (cx, cy) in enumerate(coords))
        if variant == "area" and len(coords) > 1:
            area_d = f"{path_d} L {coords[-1][0]:.1f} {h - pad:.1f} L {coords[0][0]:.1f} {h - pad:.1f} Z"
            lines.append(f'<path d="{area_d}" fill="{stroke}" fill-opacity="0.2"/>')
        lines.append(f'<path d="{path_d}" fill="none" stroke="{stroke}" stroke-width="1.8" stroke-linejoin="round"/>')
        last_x, last_y = coords[-1]
        lines.append(f'<circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="2.6" fill="{stroke}"/>')

    return _result("sparkline", lines, w, h, t_name, 1)


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "render_bar_chart":
            res = render_bar_chart(
                payload["labels"],
                payload["series"],
                title=str(payload.get("title", "Bar Chart")),
                subtitle=str(payload.get("subtitle", "")),
                orientation=str(payload.get("orientation", "vertical")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 680)),
                height=int(payload.get("height", 400)),
                show_values=bool(payload.get("show_values", False)),
                show_legend=bool(payload.get("show_legend", True)),
            )
        elif name == "render_line_chart":
            res = render_line_chart(
                payload["labels"],
                payload["series"],
                title=str(payload.get("title", "Line Chart")),
                subtitle=str(payload.get("subtitle", "")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 680)),
                height=int(payload.get("height", 400)),
                show_area=bool(payload.get("show_area", False)),
                show_markers=bool(payload.get("show_markers", True)),
                show_legend=bool(payload.get("show_legend", True)),
            )
        elif name == "render_scatter_chart":
            res = render_scatter_chart(
                payload["points"],
                title=str(payload.get("title", "Scatter Chart")),
                x_label=str(payload.get("x_label", "X")),
                y_label=str(payload.get("y_label", "Y")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 680)),
                height=int(payload.get("height", 400)),
                show_legend=bool(payload.get("show_legend", True)),
            )
        elif name == "render_pie_chart":
            res = render_pie_chart(
                payload["items"],
                title=str(payload.get("title", "Pie Chart")),
                donut_ratio=float(payload.get("donut_ratio", 0.0)),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 560)),
                height=int(payload.get("height", 380)),
                show_legend=bool(payload.get("show_legend", True)),
            )
        elif name == "render_sparkline":
            res = render_sparkline(
                payload["values"],
                variant=str(payload.get("variant", "line")),
                color=payload.get("color"),
                threshold=payload.get("threshold"),
                label=str(payload.get("label", "Sparkline")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 180)),
                height=int(payload.get("height", 48)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Accessible SVG chart generator")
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
