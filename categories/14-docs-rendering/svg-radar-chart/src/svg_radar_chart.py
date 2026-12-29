"""Multi-axis spider/radar chart normalizer, comparator, and pure-SVG renderer."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-radar-chart"

_PALETTES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "text": "#0f172a",
        "muted": "#475569",
        "grid": "#cbd5e1",
        "series": ["#2563eb", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6"],
    },
    "dark": {
        "bg": "#0f172a",
        "text": "#f8fafc",
        "muted": "#94a3b8",
        "grid": "#334155",
        "series": ["#60a5fa", "#34d399", "#fbbf24", "#f87171", "#a78bfa"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_radar_metrics",
        "description": "Normalize multi-series axis values, compute averages, and rank series overall.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "axes": {"type": "array", "items": {"type": "string"}},
                "series": {"type": "array", "items": {"type": "object"}},
                "max_value": {"type": "number"},
            },
            "required": ["axes", "series"],
        },
    },
    {
        "name": "render_radar_svg",
        "description": "Render a zero-CDN multi-series radar/spider chart SVG with concentric grid rings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "axes": {"type": "array", "items": {"type": "string"}},
                "series": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "max_value": {"type": "number"},
                "rings": {"type": "integer"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
            },
            "required": ["axes", "series"],
        },
    },
    {
        "name": "render_radar_markdown",
        "description": "Emit a Markdown multi-axis comparison table highlighting leaders per dimension.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "axes": {"type": "array", "items": {"type": "string"}},
                "series": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
            },
            "required": ["axes", "series"],
        },
    },
    {
        "name": "compare_two_series",
        "description": "Compute axis-by-axis score deltas between two radar series.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "axes": {"type": "array", "items": {"type": "string"}},
                "baseline": {"type": "object"},
                "candidate": {"type": "object"},
            },
            "required": ["axes", "baseline", "candidate"],
        },
    },
]


def _validate_inputs(
    axes: list[str],
    series: list[dict[str, Any]],
    max_value: float | None = None,
) -> tuple[list[str], list[dict[str, Any]], float]:
    if not isinstance(axes, list) or len(axes) < 3:
        raise ValueError("axes must be a list with at least 3 dimensions")
    if not isinstance(series, list) or not series:
        raise ValueError("series must be a non-empty list")
    axis_labels = [str(a).strip() for a in axes]
    norm_series: list[dict[str, Any]] = []
    observed_max = 0.0
    for idx, s in enumerate(series):
        if not isinstance(s, dict):
            raise ValueError(f"series entry {idx} must be a dict")
        vals = s.get("values")
        if not isinstance(vals, list) or len(vals) != len(axis_labels):
            raise ValueError(f"series '{s.get('name', idx)}' values length must match axes")
        fvals = [float(v) for v in vals]
        if any(v < 0 for v in fvals):
            raise ValueError("radar values must be >= 0")
        observed_max = max(observed_max, max(fvals, default=0.0))
        norm_series.append({"name": str(s.get("name") or f"Series {idx + 1}").strip(), "values": fvals})

    cap = float(max_value) if max_value is not None else max(observed_max, 1.0)
    if cap <= 0:
        raise ValueError("max_value must be positive")
    return axis_labels, norm_series, cap


def _polar(cx: float, cy: float, radius: float, angle: float) -> tuple[float, float]:
    return (cx + radius * math.cos(angle), cy + radius * math.sin(angle))


def compute_radar_metrics(
    axes: list[str],
    series: list[dict[str, Any]],
    max_value: float | None = None,
) -> dict[str, Any]:
    """Normalize series values to [0, 1], compute means, and rank series."""
    axis_labels, norm_series, cap = _validate_inputs(axes, series, max_value=max_value)
    ranked: list[dict[str, Any]] = []
    for s in norm_series:
        vals = s["values"]
        normed = [round(min(1.0, v / cap), 4) for v in vals]
        mean_score = round(sum(vals) / len(vals), 2)
        strongest_idx = max(range(len(vals)), key=lambda i: vals[i])
        weakest_idx = min(range(len(vals)), key=lambda i: vals[i])
        ranked.append(
            {
                "name": s["name"],
                "mean_value": mean_score,
                "normalized_mean": round(sum(normed) / len(normed), 4),
                "strongest_axis": axis_labels[strongest_idx],
                "weakest_axis": axis_labels[weakest_idx],
                "normalized_values": normed,
            }
        )
    ranked.sort(key=lambda r: r["mean_value"], reverse=True)
    return {
        "axis_count": len(axis_labels),
        "max_value": cap,
        "series_count": len(ranked),
        "leader": ranked[0]["name"],
        "series": ranked,
    }


def render_radar_svg(
    axes: list[str],
    series: list[dict[str, Any]],
    title: str = "Multi-Axis Comparison",
    max_value: float | None = None,
    rings: int = 4,
    theme: str = "light",
) -> dict[str, Any]:
    """Render a standalone zero-CDN SVG radar/spider chart."""
    if theme not in _PALETTES:
        raise ValueError(f"Unsupported theme: {theme}")
    if rings < 2 or rings > 10:
        raise ValueError("rings must be between 2 and 10")
    axis_labels, norm_series, cap = _validate_inputs(axes, series, max_value=max_value)
    pal = _PALETTES[theme]
    colors = pal["series"]
    esc = html.escape

    n = len(axis_labels)
    width = 620
    height = 470
    cx = 260.0
    cy = 240.0
    radius = 150.0
    angles = [(-math.pi / 2.0) + (2.0 * math.pi * i / n) for i in range(n)]

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{esc(title)}">',
        f'<rect width="{width}" height="{height}" rx="12" fill="{pal["bg"]}"/>',
        f'<text x="24" y="34" font-family="system-ui, sans-serif" font-size="18" font-weight="700" fill="{pal["text"]}">{esc(title)}</text>',
    ]

    # Concentric polygon grid rings.
    for r_idx in range(1, rings + 1):
        rr = radius * (r_idx / rings)
        pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in (_polar(cx, cy, rr, a) for a in angles))
        parts.append(f'<polygon points="{pts}" fill="none" stroke="{pal["grid"]}" stroke-width="1"/>')
        ring_val = (cap * r_idx) / rings
        parts.append(
            f'<text x="{cx + 4:.1f}" y="{cy - rr + 11:.1f}" font-family="monospace" font-size="9" fill="{pal["muted"]}">{ring_val:g}</text>'
        )

    # Radial spokes and axis labels.
    for idx, ang in enumerate(angles):
        ex, ey = _polar(cx, cy, radius, ang)
        lx, ly = _polar(cx, cy, radius + 22.0, ang)
        parts.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="{pal["grid"]}" stroke-width="1"/>')
        anchor = "middle"
        if math.cos(ang) > 0.25:
            anchor = "start"
        elif math.cos(ang) < -0.25:
            anchor = "end"
        parts.append(
            f'<text x="{lx:.1f}" y="{ly + 4:.1f}" text-anchor="{anchor}" font-family="system-ui, sans-serif" '
            f'font-size="11" font-weight="600" fill="{pal["text"]}">{esc(axis_labels[idx][:16])}</text>'
        )

    # Series polygons and vertex dots.
    for s_idx, s in enumerate(norm_series):
        color = colors[s_idx % len(colors)]
        pts_xy = [
            _polar(cx, cy, min(1.0, s["values"][i] / cap) * radius, angles[i])
            for i in range(n)
        ]
        pts_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts_xy)
        parts.append(
            f'<polygon points="{pts_str}" fill="{color}" fill-opacity="0.22" stroke="{color}" stroke-width="2.2"/>'
        )
        for i, (vx, vy) in enumerate(pts_xy):
            tip = f"{s['name']} - {axis_labels[i]}: {s['values'][i]:g}"
            parts.append(f'<circle cx="{vx:.1f}" cy="{vy:.1f}" r="3.5" fill="{color}"><title>{esc(tip)}</title></circle>')

    # Legend on the right.
    lx = 468
    ly = 110
    parts.append(f'<text x="{lx}" y="{ly - 16}" font-family="system-ui, sans-serif" font-size="12" font-weight="700" fill="{pal["muted"]}">Legend</text>')
    for s_idx, s in enumerate(norm_series):
        color = colors[s_idx % len(colors)]
        ry = ly + s_idx * 24
        parts.append(f'<rect x="{lx}" y="{ry - 10}" width="12" height="12" rx="3" fill="{color}"/>')
        parts.append(
            f'<text x="{lx + 18}" y="{ry}" font-family="system-ui, sans-serif" font-size="12" fill="{pal["text"]}">{esc(s["name"][:16])}</text>'
        )

    parts.append("</svg>")
    return {
        "width": width,
        "height": height,
        "theme": theme,
        "series_count": len(norm_series),
        "svg": "\n".join(parts),
    }


def render_radar_markdown(
    axes: list[str],
    series: list[dict[str, Any]],
    title: str = "Multi-Axis Comparison",
) -> dict[str, Any]:
    """Render a Markdown table comparing all series across dimensions."""
    axis_labels, norm_series, _ = _validate_inputs(axes, series)
    lines = [
        f"# {title}",
        "",
        "| Axis | " + " | ".join(s["name"] for s in norm_series) + " | Leader |",
        "| --- | " + " | ".join("---:" for _ in norm_series) + " | :---: |",
    ]
    for i, ax in enumerate(axis_labels):
        vals = [s["values"][i] for s in norm_series]
        best_val = max(vals)
        leaders = [s["name"] for s, v in zip(norm_series, vals) if v == best_val]
        val_cells = [f"{v:g}" for v in vals]
        lines.append(f"| {ax} | " + " | ".join(val_cells) + f" | {', '.join(leaders)} |")
    return {"axis_count": len(axis_labels), "markdown": "\n".join(lines) + "\n"}


def compare_two_series(
    axes: list[str],
    baseline: dict[str, Any],
    candidate: dict[str, Any],
) -> dict[str, Any]:
    """Compute per-axis deltas between baseline and candidate radar series."""
    axis_labels, norm_series, _ = _validate_inputs(axes, [baseline, candidate])
    b, c = norm_series[0], norm_series[1]
    deltas = []
    wins = 0
    losses = 0
    for i, ax in enumerate(axis_labels):
        d = round(c["values"][i] - b["values"][i], 2)
        if d > 0:
            wins += 1
        elif d < 0:
            losses += 1
        deltas.append({"axis": ax, "baseline": b["values"][i], "candidate": c["values"][i], "delta": d})
    return {
        "baseline_name": b["name"],
        "candidate_name": c["name"],
        "wins": wins,
        "losses": losses,
        "ties": len(axis_labels) - wins - losses,
        "deltas": deltas,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "compute_radar_metrics":
        return compute_radar_metrics(args.get("axes", []), args.get("series", []), max_value=args.get("max_value"))
    if name == "render_radar_svg":
        return render_radar_svg(
            args.get("axes", []),
            args.get("series", []),
            title=str(args.get("title", "Multi-Axis Comparison")),
            max_value=args.get("max_value"),
            rings=int(args.get("rings", 4)),
            theme=str(args.get("theme", "light")),
        )
    if name == "render_radar_markdown":
        return render_radar_markdown(
            args.get("axes", []),
            args.get("series", []),
            title=str(args.get("title", "Multi-Axis Comparison")),
        )
    if name == "compare_two_series":
        return compare_two_series(args.get("axes", []), args.get("baseline", {}), args.get("candidate", {}))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SVG radar chart lab CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments payload")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")
    payload = json.loads(ns.args)
    print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
