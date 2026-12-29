"""Pure-stdlib centered-silhouette streamgraph and stacked-area SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-stream-graph"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "text": "#0f172a",
        "muted": "#64748b",
        "stroke": "#ffffff",
        "palette": ["#2563eb", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777", "#65a30d"],
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "stroke": "#0f172a",
        "palette": ["#60a5fa", "#34d399", "#fbbf24", "#a78bfa", "#22d3ee", "#f472b6", "#a3e635"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_stream_baselines",
        "description": "Compute stacked (y0, y1) layer bands using silhouette, wiggle, zero, or expand baselines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "periods": {"type": "array"},
                "series": {"type": "object"},
                "offset": {"type": "string", "enum": ["silhouette", "wiggle", "zero", "expand"]},
            },
            "required": ["periods", "series"],
        },
    },
    {
        "name": "summarize_series_shares",
        "description": "Compute per-series totals, mean share %, peak period, and growth ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {"periods": {"type": "array"}, "series": {"type": "object"}},
            "required": ["periods", "series"],
        },
    },
    {
        "name": "find_period_leaders",
        "description": "Identify dominant series per period and count leadership transitions.",
        "inputSchema": {
            "type": "object",
            "properties": {"periods": {"type": "array"}, "series": {"type": "object"}},
            "required": ["periods", "series"],
        },
    },
    {
        "name": "render_stream_svg",
        "description": "Render an accessible dark/light smooth Bezier streamgraph SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "periods": {"type": "array"},
                "series": {"type": "object"},
                "offset": {"type": "string", "enum": ["silhouette", "wiggle", "zero", "expand"]},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["periods", "series"],
        },
    },
    {
        "name": "export_stream_markdown",
        "description": "Export stream summary statistics as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {"periods": {"type": "array"}, "series": {"type": "object"}},
            "required": ["periods", "series"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_num(val: float) -> str:
    if abs(val) >= 100:
        return f"{val:.0f}"
    return f"{val:.2f}".rstrip("0").rstrip(".") or "0"


def _validate(periods: list[Any], series: dict[str, Any]) -> tuple[list[str], list[str], list[list[float]]]:
    if not isinstance(periods, list) or len(periods) < 2:
        raise ValueError("periods must contain at least 2 labels")
    if not isinstance(series, dict) or not series:
        raise ValueError("series must be a non-empty object mapping name -> numeric list")
    p_labels = [str(p).strip() or f"T{i + 1}" for i, p in enumerate(periods)]
    s_names: list[str] = []
    matrix: list[list[float]] = []
    for k, vals in series.items():
        name = str(k).strip()
        if not name:
            raise ValueError("series name cannot be empty")
        if not isinstance(vals, list) or len(vals) != len(p_labels):
            raise ValueError(f"series[{name!r}] must match periods length ({len(p_labels)})")
        nums = [float(v) for v in vals]
        if any((not math.isfinite(x) or x < 0) for x in nums):
            raise ValueError(f"series[{name!r}] values must be non-negative finite numbers")
        s_names.append(name)
        matrix.append(nums)
    return p_labels, s_names, matrix


def compute_stream_baselines(
    periods: list[Any],
    series: dict[str, Any],
    offset: str = "silhouette",
) -> dict[str, Any]:
    """Compute stacked (y0, y1) layer bands across silhouette, wiggle, zero, or expand modes."""
    off = (offset or "silhouette").strip().lower()
    if off not in {"silhouette", "wiggle", "zero", "expand"}:
        raise ValueError("offset must be 'silhouette', 'wiggle', 'zero', or 'expand'")
    p_labels, s_names, mat = _validate(periods, series)
    m, t_len = len(s_names), len(p_labels)
    totals = [sum(mat[i][t] for i in range(m)) for t in range(t_len)]

    work = [[mat[i][t] for t in range(t_len)] for i in range(m)]
    if off == "expand":
        for t in range(t_len):
            denom = totals[t] or 1.0
            for i in range(m):
                work[i][t] = (work[i][t] / denom) * 100.0
        totals = [100.0 if sum(mat[i][t] for i in range(m)) > 0 else 0.0 for t in range(t_len)]

    if off in {"zero", "expand"}:
        baseline = [0.0] * t_len
    elif off == "silhouette":
        baseline = [-0.5 * totals[t] for t in range(t_len)]
    else:
        # Byron-Wattenberg wiggle baseline approximation
        baseline = [-0.5 * totals[0]]
        for t in range(1, t_len):
            denom = totals[t]
            if denom <= 0:
                baseline.append(baseline[-1])
                continue
            s1 = 0.0
            for i in range(m):
                df = work[i][t] - work[i][t - 1]
                s2 = sum(work[k][t] - work[k][t - 1] for k in range(i))
                s1 += (0.5 * df + s2) * work[i][t]
            baseline.append(baseline[-1] - (s1 / denom))

    layers: list[dict[str, Any]] = []
    y_min = min(baseline)
    y_max = max(baseline[t] + totals[t] for t in range(t_len))
    cur = list(baseline)
    for i, name in enumerate(s_names):
        bands = []
        for t in range(t_len):
            y0 = cur[t]
            y1 = y0 + work[i][t]
            bands.append({"period": p_labels[t], "y0": round(y0, 4), "y1": round(y1, 4), "value": round(mat[i][t], 4)})
            cur[t] = y1
        layers.append({"name": name, "bands": bands})

    return {
        "offset": off,
        "periods": p_labels,
        "series_count": m,
        "y_min": round(y_min, 4),
        "y_max": round(y_max, 4),
        "layers": layers,
    }


def summarize_series_shares(periods: list[Any], series: dict[str, Any]) -> dict[str, Any]:
    """Compute totals, share %, peak period, and growth ratio per series."""
    p_labels, s_names, mat = _validate(periods, series)
    grand = sum(sum(row) for row in mat)
    out = []
    for i, name in enumerate(s_names):
        vals = mat[i]
        tot = sum(vals)
        peak_i = max(range(len(vals)), key=lambda idx: vals[idx])
        growth = (vals[-1] / vals[0]) if vals[0] > 0 else None
        out.append({
            "name": name,
            "total": round(tot, 4),
            "share_pct": round((tot / grand) * 100.0, 2) if grand > 0 else 0.0,
            "peak_period": p_labels[peak_i],
            "peak_value": round(vals[peak_i], 4),
            "growth_ratio": round(growth, 3) if growth is not None else None,
        })
    return {"grand_total": round(grand, 4), "series": out}


def find_period_leaders(periods: list[Any], series: dict[str, Any]) -> dict[str, Any]:
    """Identify the leading series at each period and count transitions."""
    p_labels, s_names, mat = _validate(periods, series)
    leaders = []
    transitions = 0
    prev: str | None = None
    for t, pl in enumerate(p_labels):
        best_i = max(range(len(s_names)), key=lambda i: (mat[i][t], -i))
        lead = s_names[best_i]
        if prev is not None and lead != prev:
            transitions += 1
        prev = lead
        leaders.append({"period": pl, "leader": lead, "value": round(mat[best_i][t], 4)})
    return {"transition_count": transitions, "leaders": leaders}


def export_stream_markdown(periods: list[Any], series: dict[str, Any]) -> dict[str, Any]:
    """Export series share summary as Markdown."""
    sm = summarize_series_shares(periods, series)
    lines = ["| Series | Total | Share | Peak Period | Peak |", "| --- | ---: | ---: | --- | ---: |"]
    for s in sm["series"]:
        lines.append(f"| {s['name']} | {_fmt_num(s['total'])} | {s['share_pct']:.2f}% | {s['peak_period']} | {_fmt_num(s['peak_value'])} |")
    return {"grand_total": sm["grand_total"], "markdown": "\n".join(lines)}


def _ribbon_path(top_pts: list[tuple[float, float]], bot_pts: list[tuple[float, float]]) -> str:
    """Build a closed smooth cubic Bezier ribbon SVG path."""
    parts = [f"M{top_pts[0][0]:.1f} {top_pts[0][1]:.1f}"]
    for i in range(len(top_pts) - 1):
        x0, y0 = top_pts[i]
        x1, y1 = top_pts[i + 1]
        cx = (x0 + x1) * 0.5
        parts.append(f"C{cx:.1f} {y0:.1f} {cx:.1f} {y1:.1f} {x1:.1f} {y1:.1f}")
    parts.append(f"L{bot_pts[-1][0]:.1f} {bot_pts[-1][1]:.1f}")
    for i in range(len(bot_pts) - 1, 0, -1):
        x0, y0 = bot_pts[i]
        x1, y1 = bot_pts[i - 1]
        cx = (x0 + x1) * 0.5
        parts.append(f"C{cx:.1f} {y0:.1f} {cx:.1f} {y1:.1f} {x1:.1f} {y1:.1f}")
    parts.append("Z")
    return " ".join(parts)


def render_stream_svg(
    periods: list[Any],
    series: dict[str, Any],
    offset: str = "silhouette",
    title: str = "Streamgraph",
    theme: str = "light",
    width: int = 740,
    height: int = 400,
) -> dict[str, Any]:
    """Render an accessible dark/light smooth Bezier streamgraph SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    data = compute_stream_baselines(periods, series, offset=offset)
    sm = summarize_series_shares(periods, series)
    p_labels = data["periods"]
    w, h = max(420, int(width)), max(280, int(height))
    left, right, top, bottom = 36.0, 36.0, 62.0, 66.0
    plot_w = w - left - right
    plot_h = h - top - bottom
    span_y = max(1e-6, data["y_max"] - data["y_min"])
    step_x = plot_w / max(1, len(p_labels) - 1)

    def sy(val: float) -> float:
        return top + (data["y_max"] - val) / span_y * plot_h

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="st-title st-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="st-title">{_esc(title)}</title>',
        f'<desc id="st-desc">Streamgraph with {data["series_count"]} series across {len(p_labels)} periods using {data["offset"]} baseline.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{data["series_count"]} series | {len(p_labels)} periods | offset: {data["offset"]}</text>',
    ]

    # Period vertical guides
    for t, pl in enumerate(p_labels):
        px = left + t * step_x
        parts.append(f'<line x1="{px:.1f}" y1="{top:.1f}" x2="{px:.1f}" y2="{top + plot_h:.1f}" stroke="{th["grid"]}" stroke-width="1" stroke-dasharray="3 3"/>')
        parts.append(f'<text x="{px:.1f}" y="{top + plot_h + 18:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="9.5">{_esc(pl)}</text>')

    share_map = {s["name"]: s for s in sm["series"]}
    for idx, layer in enumerate(data["layers"]):
        col = th["palette"][idx % len(th["palette"])]
        top_pts = [(left + t * step_x, sy(b["y1"])) for t, b in enumerate(layer["bands"])]
        bot_pts = [(left + t * step_x, sy(b["y0"])) for t, b in enumerate(layer["bands"])]
        d_attr = _ribbon_path(top_pts, bot_pts)
        info = share_map[layer["name"]]
        tip = f"{layer['name']}: total {_fmt_num(info['total'])} ({info['share_pct']:.1f}%, peak {info['peak_period']})"
        parts.append(f'<path d="{d_attr}" fill="{col}" fill-opacity="0.85" stroke="{th["stroke"]}" stroke-width="0.9"><title>{_esc(tip)}</title></path>')

    # Bottom legend
    lx = 24.0
    ly = h - 18.0
    for idx, layer in enumerate(data["layers"]):
        col = th["palette"][idx % len(th["palette"])]
        parts.append(f'<rect x="{lx:.1f}" y="{ly - 9:.1f}" width="10" height="10" rx="2" fill="{col}"/>')
        parts.append(f'<text x="{lx + 14:.1f}" y="{ly:.1f}" fill="{th["text"]}" font-size="10">{_esc(layer["name"])}</text>')
        lx += max(74.0, len(layer["name"]) * 6.8 + 30.0)
        if lx > w - 80:
            break

    parts.append("</svg>")
    return {
        "series_count": data["series_count"],
        "period_count": len(p_labels),
        "offset": data["offset"],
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
        if name == "compute_stream_baselines":
            res = compute_stream_baselines(
                payload["periods"], payload["series"], offset=str(payload.get("offset", "silhouette"))
            )
        elif name == "summarize_series_shares":
            res = summarize_series_shares(payload["periods"], payload["series"])
        elif name == "find_period_leaders":
            res = find_period_leaders(payload["periods"], payload["series"])
        elif name == "render_stream_svg":
            res = render_stream_svg(
                payload["periods"], payload["series"],
                offset=str(payload.get("offset", "silhouette")),
                title=str(payload.get("title", "Streamgraph")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 740)), height=int(payload.get("height", 400)),
            )
        elif name == "export_stream_markdown":
            res = export_stream_markdown(payload["periods"], payload["series"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Streamgraph SVG generator")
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
