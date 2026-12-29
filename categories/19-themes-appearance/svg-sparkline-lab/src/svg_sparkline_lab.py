"""Inline Micro-Chart & Sparkline SVG Lab.

Clean-room pure Python 3.12 stdlib generator for ultra-compact accessible
inline SVG sparklines (line, area, bar, winloss, reference-band) with highlight
dots, ARIA descriptions, trend stats, and Unicode ASCII previews.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-svg-sparkline-lab"

SPARKLINE_TYPES: tuple[str, ...] = ("line", "area", "bar", "winloss", "band")
UNICODE_BARS: str = "▁▂▃▄▅▆▇█"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_sparkline_svg",
        "description": "Render a compact accessible inline SVG sparkline (line, area, bar, winloss, or reference-band).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}, "minItems": 2},
                "kind": {"type": "string", "enum": list(SPARKLINE_TYPES)},
                "width": {"type": "integer", "description": "SVG width in px (default 120)."},
                "height": {"type": "integer", "description": "SVG height in px (default 32)."},
                "color": {"type": "string", "description": "Primary stroke/fill hex color (default #2563eb)."},
                "positive_color": {"type": "string", "description": "Positive tick hex for winloss."},
                "negative_color": {"type": "string", "description": "Negative tick hex for winloss."},
                "band_low": {"type": "number", "description": "Lower reference band bound (for kind='band')."},
                "band_high": {"type": "number", "description": "Upper reference band bound (for kind='band')."},
                "show_dots": {"type": "boolean", "description": "Highlight min, max, and last points."},
                "label": {"type": "string", "description": "Accessible metric label."},
            },
            "required": ["values"],
        },
    },
    {
        "name": "compute_series_stats",
        "description": "Compute min, max, mean, delta %, trend direction, and Unicode sparkline preview for a series.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}, "minItems": 2},
            },
            "required": ["values"],
        },
    },
    {
        "name": "render_sparkline_grid_html",
        "description": "Render a zero-CDN HTML table pairing metric labels, delta stats, and inline SVG sparklines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {
                    "type": "array",
                    "items": {"type": "object"},
                    "minItems": 1,
                    "description": "List of dicts ({label, values, kind, color}).",
                },
                "title": {"type": "string"},
            },
            "required": ["rows"],
        },
    },
    {
        "name": "list_sparkline_types",
        "description": "List supported sparkline chart types and default rendering options.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _validate_values(values: list[float]) -> list[float]:
    if not isinstance(values, list) or len(values) < 2:
        raise ValueError("values must be a list of at least 2 numbers.")
    return [float(v) for v in values]


def compute_series_stats(values: list[float]) -> dict[str, Any]:
    """Compute summary statistics and a compact Unicode sparkline strip."""
    nums = _validate_values(values)
    lo = min(nums)
    hi = max(nums)
    span = hi - lo
    mean = sum(nums) / len(nums)
    first = nums[0]
    last = nums[-1]
    delta = last - first
    delta_pct = round((delta / abs(first)) * 100.0, 2) if abs(first) > 1e-9 else None
    direction = "up" if delta > 1e-9 else ("down" if delta < -1e-9 else "flat")

    if span < 1e-9:
        ascii_spark = UNICODE_BARS[3] * len(nums)
    else:
        ascii_spark = "".join(
            UNICODE_BARS[min(len(UNICODE_BARS) - 1, int(((v - lo) / span) * (len(UNICODE_BARS) - 1)))]
            for v in nums
        )

    return {
        "count": len(nums),
        "min": round(lo, 4),
        "max": round(hi, 4),
        "min_index": nums.index(lo),
        "max_index": nums.index(hi),
        "mean": round(mean, 4),
        "first": round(first, 4),
        "last": round(last, 4),
        "delta": round(delta, 4),
        "delta_pct": delta_pct,
        "trend": direction,
        "unicode_sparkline": ascii_spark,
    }


def render_sparkline_svg(
    values: list[float],
    kind: str = "line",
    width: int = 120,
    height: int = 32,
    color: str = "#2563eb",
    positive_color: str = "#16a34a",
    negative_color: str = "#dc2626",
    band_low: float | None = None,
    band_high: float | None = None,
    show_dots: bool = True,
    label: str = "Trend",
) -> dict[str, Any]:
    """Render an ultra-compact accessible inline SVG sparkline."""
    if kind not in SPARKLINE_TYPES:
        raise ValueError(f"Unsupported kind: {kind!r}. Choose from {list(SPARKLINE_TYPES)}.")
    if not (32 <= width <= 800 and 12 <= height <= 240):
        raise ValueError("width must be in [32, 800] and height in [12, 240].")

    nums = _validate_values(values)
    stats = compute_series_stats(nums)
    pad = 4.0
    plot_w = width - 2.0 * pad
    plot_h = height - 2.0 * pad
    lo = stats["min"]
    hi = stats["max"]
    if kind == "band" and band_low is not None and band_high is not None:
        lo = min(lo, float(band_low))
        hi = max(hi, float(band_high))
    span = (hi - lo) if (hi - lo) > 1e-9 else 1.0

    def _xy(idx: int, val: float) -> tuple[float, float]:
        x = pad + (idx / (len(nums) - 1)) * plot_w
        y = pad + plot_h - ((val - lo) / span) * plot_h
        return (x, y)

    aria_text = html.escape(
        f"{label}: {stats['count']} points, min {stats['min']:g}, max {stats['max']:g}, "
        f"latest {stats['last']:g}, trend {stats['trend']}"
    )
    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{aria_text}">',
        f"<title>{aria_text}</title>",
    ]

    if kind == "bar":
        slot = plot_w / len(nums)
        bar_w = max(1.0, slot * 0.7)
        for idx, val in enumerate(nums):
            bx = pad + idx * slot + (slot - bar_w) * 0.5
            bh = max(1.5, ((val - lo) / span) * plot_h) if (hi - lo) > 1e-9 else plot_h * 0.5
            by = pad + plot_h - bh
            fill = "#1d4ed8" if idx == stats["max_index"] else color
            parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="1.5" fill="{html.escape(fill)}"/>')
    elif kind == "winloss":
        mid_y = height * 0.5
        slot = plot_w / len(nums)
        bar_w = max(1.5, slot * 0.65)
        parts.append(f'<line x1="{pad:.1f}" y1="{mid_y:.1f}" x2="{width - pad:.1f}" y2="{mid_y:.1f}" stroke="#cbd5e1" stroke-width="1"/>')
        for idx, val in enumerate(nums):
            bx = pad + idx * slot + (slot - bar_w) * 0.5
            if val > 0:
                parts.append(f'<rect x="{bx:.1f}" y="{pad:.1f}" width="{bar_w:.1f}" height="{plot_h * 0.45:.1f}" rx="1" fill="{html.escape(positive_color)}"/>')
            elif val < 0:
                parts.append(f'<rect x="{bx:.1f}" y="{mid_y + 1:.1f}" width="{bar_w:.1f}" height="{plot_h * 0.45:.1f}" rx="1" fill="{html.escape(negative_color)}"/>')
    else:
        if kind == "band":
            b_lo = float(band_low if band_low is not None else lo + span * 0.25)
            b_hi = float(band_high if band_high is not None else lo + span * 0.75)
            _, y_hi = _xy(0, b_hi)
            _, y_lo = _xy(0, b_lo)
            parts.append(
                f'<rect x="{pad:.1f}" y="{min(y_hi, y_lo):.1f}" width="{plot_w:.1f}" '
                f'height="{max(1.0, abs(y_lo - y_hi)):.1f}" fill="{html.escape(color)}" fill-opacity="0.12"/>'
            )
        coords = [_xy(i, v) for i, v in enumerate(nums)]
        pt_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
        if kind == "area":
            area_pts = f"{coords[0][0]:.1f},{pad + plot_h:.1f} {pt_str} {coords[-1][0]:.1f},{pad + plot_h:.1f}"
            parts.append(f'<polygon points="{area_pts}" fill="{html.escape(color)}" fill-opacity="0.18"/>')
        parts.append(
            f'<polyline fill="none" stroke="{html.escape(color)}" stroke-width="1.8" '
            f'stroke-linecap="round" stroke-linejoin="round" points="{pt_str}"/>'
        )
        if show_dots:
            mx_x, mx_y = coords[stats["max_index"]]
            mn_x, mn_y = coords[stats["min_index"]]
            ls_x, ls_y = coords[-1]
            parts.append(f'<circle cx="{mn_x:.1f}" cy="{mn_y:.1f}" r="2.2" fill="#dc2626"/>')
            parts.append(f'<circle cx="{mx_x:.1f}" cy="{mx_y:.1f}" r="2.2" fill="#16a34a"/>')
            parts.append(f'<circle cx="{ls_x:.1f}" cy="{ls_y:.1f}" r="2.5" fill="{html.escape(color)}"/>')

    parts.append("</svg>")
    svg = "".join(parts)
    return {
        "kind": kind,
        "width": width,
        "height": height,
        "svg_bytes": len(svg.encode("utf-8")),
        "stats": stats,
        "svg": svg,
    }


def render_sparkline_grid_html(
    rows: list[dict[str, Any]],
    title: str = "Sparkline Metrics",
) -> dict[str, Any]:
    """Render a zero-CDN HTML metrics table with inline SVG sparklines."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("rows must be a non-empty list.")
    safe_title = html.escape(title.strip() or "Sparkline Metrics")
    body: list[str] = []
    for row in rows:
        lbl = html.escape(str(row.get("label", "Metric")))
        spark = render_sparkline_svg(
            values=row["values"],
            kind=str(row.get("kind", "area")),
            color=str(row.get("color", "#2563eb")),
            label=str(row.get("label", "Metric")),
        )
        st = spark["stats"]
        delta_txt = f"{st['delta_pct']:+.1f}%" if st["delta_pct"] is not None else f"{st['delta']:+g}"
        body.append(
            f"<tr><td><strong>{lbl}</strong></td>"
            f"<td>{st['last']:g}</td>"
            f"<td>{delta_txt} ({st['trend']})</td>"
            f"<td>{spark['svg']}</td></tr>"
        )
    doc = "\n".join([
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '  <meta charset="utf-8" />',
        f"  <title>{safe_title}</title>",
        "  <style>",
        "    body { font-family: system-ui, sans-serif; margin: 24px; background: #f8fafc; color: #0f172a; }",
        "    table { border-collapse: collapse; width: 100%; background: #ffffff; border: 1px solid #cbd5e1; }",
        "    th, td { padding: 10px 14px; border-bottom: 1px solid #e2e8f0; text-align: left; }",
        "    th { background: #f1f5f9; font-size: 12px; }",
        "  </style>",
        "</head>",
        "<body>",
        f"  <h1>{safe_title}</h1>",
        "  <table><thead><tr><th>Metric</th><th>Latest</th><th>Delta</th><th>Trend</th></tr></thead>",
        f"  <tbody>{''.join(body)}</tbody></table>",
        "</body>",
        "</html>",
    ])
    return {"row_count": len(body), "html": doc}


def list_sparkline_types() -> dict[str, Any]:
    """Return supported sparkline variants and defaults."""
    return {
        "types": list(SPARKLINE_TYPES),
        "defaults": {"width": 120, "height": 32, "color": "#2563eb", "show_dots": True},
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "render_sparkline_svg":
            data = render_sparkline_svg(
                values=args["values"],
                kind=args.get("kind", "line"),
                width=int(args.get("width", 120)),
                height=int(args.get("height", 32)),
                color=args.get("color", "#2563eb"),
                positive_color=args.get("positive_color", "#16a34a"),
                negative_color=args.get("negative_color", "#dc2626"),
                band_low=args.get("band_low"),
                band_high=args.get("band_high"),
                show_dots=bool(args.get("show_dots", True)),
                label=args.get("label", "Trend"),
            )
        elif name == "compute_series_stats":
            data = compute_series_stats(values=args["values"])
        elif name == "render_sparkline_grid_html":
            data = render_sparkline_grid_html(
                rows=args["rows"],
                title=args.get("title", "Sparkline Metrics"),
            )
        elif name == "list_sparkline_types":
            data = list_sparkline_types()
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inline Micro-Chart & Sparkline SVG Lab CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}), file=sys.stderr)
        return 2
    if not isinstance(arguments, dict):
        print(json.dumps({"ok": False, "error": "--args must be a JSON object."}), file=sys.stderr)
        return 2

    response = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(response, indent=2, ensure_ascii=False))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
