"""Pure-stdlib multi-series ridgeline/joyplot overlapping distribution SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-svg-ridgeline-ui"
_SVG_NS = "http://www.w3.org/2000/svg"
_INV_SQRT_2PI = 1.0 / math.sqrt(2.0 * math.pi)

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "stroke": "#0f172a",
        "text": "#0f172a",
        "muted": "#64748b",
        "ramp": [(96, 165, 250), (37, 99, 235), (124, 58, 237), (217, 70, 239)],
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "stroke": "#f1f5f9",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "ramp": [(34, 211, 238), (96, 165, 250), (167, 139, 250), (244, 114, 182)],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_ridge_curves",
        "description": "Compute shared-grid normalized KDE or histogram ridge density curves.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "series": {"type": "object"},
                "method": {"type": "string", "enum": ["kde", "hist"]},
                "grid_points": {"type": "integer"},
            },
            "required": ["series"],
        },
    },
    {
        "name": "compute_ridge_metrics",
        "description": "Compute count, mean, median, IQR, stdev, and peak mode per series.",
        "inputSchema": {
            "type": "object",
            "properties": {"series": {"type": "object"}},
            "required": ["series"],
        },
    },
    {
        "name": "rank_ridge_order",
        "description": "Return series names ordered by input, median, mean, or peak mode.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "series": {"type": "object"},
                "sort_by": {"type": "string", "enum": ["input", "median", "mean", "peak"]},
            },
            "required": ["series"],
        },
    },
    {
        "name": "render_ridgeline_svg",
        "description": "Render an accessible dark/light overlapping ridgeline/joyplot SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "series": {"type": "object"},
                "method": {"type": "string", "enum": ["kde", "hist"]},
                "sort_by": {"type": "string", "enum": ["input", "median", "mean", "peak"]},
                "overlap": {"type": "number"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["series"],
        },
    },
    {
        "name": "export_ridge_markdown",
        "description": "Export multi-series distribution metrics as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {"series": {"type": "object"}},
            "required": ["series"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_num(val: float) -> str:
    if abs(val) >= 100:
        return f"{val:.0f}"
    return f"{val:.2f}".rstrip("0").rstrip(".") or "0"


def _lerp_color(ramp: list[tuple[int, int, int]], t: float) -> str:
    u = max(0.0, min(1.0, t)) * (len(ramp) - 1)
    lo = int(math.floor(u))
    hi = min(len(ramp) - 1, lo + 1)
    f = u - lo
    r = int(round(ramp[lo][0] + (ramp[hi][0] - ramp[lo][0]) * f))
    g = int(round(ramp[lo][1] + (ramp[hi][1] - ramp[lo][1]) * f))
    b = int(round(ramp[lo][2] + (ramp[hi][2] - ramp[lo][2]) * f))
    return f"#{r:02x}{g:02x}{b:02x}"


def _quantile(sv: list[float], q: float) -> float:
    if len(sv) == 1:
        return sv[0]
    pos = q * (len(sv) - 1)
    lo = int(math.floor(pos))
    hi = min(len(sv) - 1, lo + 1)
    return sv[lo] + (pos - lo) * (sv[hi] - sv[lo])


def _normalize_series(series: dict[str, Any]) -> dict[str, list[float]]:
    if not isinstance(series, dict) or not series:
        raise ValueError("series must be a non-empty object mapping name -> numeric list")
    out: dict[str, list[float]] = {}
    for k, vals in series.items():
        name = str(k).strip()
        if not name:
            raise ValueError("series name cannot be empty")
        if not isinstance(vals, list) or len(vals) < 2:
            raise ValueError(f"series[{name!r}] must contain at least 2 numeric values")
        nums = [float(v) for v in vals]
        if not all(math.isfinite(x) for x in nums):
            raise ValueError(f"series[{name!r}] contains non-finite values")
        out[name] = sorted(nums)
    return out


def _silverman_bw(sv: list[float]) -> float:
    sd = statistics.stdev(sv) if len(sv) >= 2 else 0.0
    iqr = _quantile(sv, 0.75) - _quantile(sv, 0.25)
    spread = min(sd, iqr / 1.34) if iqr > 0 else sd
    if spread <= 0:
        return max(0.25, (sv[-1] - sv[0]) * 0.12 or 0.5)
    return max(1e-3, 0.9 * spread * (len(sv) ** -0.2))


def compute_ridge_curves(
    series: dict[str, Any],
    method: str = "kde",
    grid_points: int = 44,
) -> dict[str, Any]:
    """Evaluate shared-grid normalized KDE or histogram curves."""
    m_key = (method or "kde").strip().lower()
    if m_key not in {"kde", "hist"}:
        raise ValueError("method must be 'kde' or 'hist'")
    norm = _normalize_series(series)
    pts = max(16, min(80, int(grid_points)))
    raw_min = min(sv[0] for sv in norm.values())
    raw_max = max(sv[-1] for sv in norm.values())
    span = max(1e-3, raw_max - raw_min)
    x_min = raw_min - span * 0.08
    x_max = raw_max + span * 0.08
    xs = [x_min + (i / (pts - 1)) * (x_max - x_min) for i in range(pts)]

    curves: dict[str, list[dict[str, float]]] = {}
    for name, sv in norm.items():
        if m_key == "kde":
            bw = _silverman_bw(sv)
            dens = [
                (_INV_SQRT_2PI / (len(sv) * bw)) * sum(math.exp(-0.5 * ((x - v) / bw) ** 2) for v in sv)
                for x in xs
            ]
        else:
            step = (x_max - x_min) / pts
            counts = [0.0] * pts
            for v in sv:
                bi = min(pts - 1, max(0, int((v - x_min) / max(1e-9, step))))
                counts[bi] += 1.0
            dens = counts
        peak = max(dens) or 1.0
        curves[name] = [{"x": round(x, 4), "density": round(d, 6), "norm": round(d / peak, 4)} for x, d in zip(xs, dens)]

    return {
        "method": m_key,
        "grid_points": pts,
        "x_min": round(x_min, 4),
        "x_max": round(x_max, 4),
        "curves": curves,
    }


def compute_ridge_metrics(series: dict[str, Any]) -> dict[str, Any]:
    """Compute summary stats and mode peak location per ridge series."""
    norm = _normalize_series(series)
    curves = compute_ridge_curves(series, method="kde", grid_points=44)["curves"]
    metrics: dict[str, dict[str, Any]] = {}
    for name, sv in norm.items():
        peak_pt = max(curves[name], key=lambda p: p["density"])
        q1, med, q3 = _quantile(sv, 0.25), _quantile(sv, 0.5), _quantile(sv, 0.75)
        metrics[name] = {
            "count": len(sv),
            "min": round(sv[0], 4),
            "max": round(sv[-1], 4),
            "mean": round(sum(sv) / len(sv), 4),
            "median": round(med, 4),
            "q1": round(q1, 4),
            "q3": round(q3, 4),
            "iqr": round(q3 - q1, 4),
            "stdev": round(statistics.stdev(sv), 4),
            "peak_x": round(peak_pt["x"], 4),
        }
    return {"series_count": len(metrics), "metrics": metrics}


def rank_ridge_order(series: dict[str, Any], sort_by: str = "median") -> dict[str, Any]:
    """Return series names ordered by input, median, mean, or peak mode."""
    sk = (sort_by or "median").strip().lower()
    if sk not in {"input", "median", "mean", "peak"}:
        raise ValueError("sort_by must be 'input', 'median', 'mean', or 'peak'")
    m = compute_ridge_metrics(series)["metrics"]
    names = list(m.keys())
    if sk == "median":
        ordered = sorted(names, key=lambda n: (m[n]["median"], n))
    elif sk == "mean":
        ordered = sorted(names, key=lambda n: (m[n]["mean"], n))
    elif sk == "peak":
        ordered = sorted(names, key=lambda n: (m[n]["peak_x"], n))
    else:
        ordered = names
    return {"sort_by": sk, "order": ordered}


def export_ridge_markdown(series: dict[str, Any]) -> dict[str, Any]:
    """Export ridge metrics as Markdown table."""
    m = compute_ridge_metrics(series)["metrics"]
    md = ["| Series | N | Mean | Median | IQR | Peak |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for name, s in m.items():
        md.append(f"| {name} | {s['count']} | {_fmt_num(s['mean'])} | {_fmt_num(s['median'])} | {_fmt_num(s['iqr'])} | {_fmt_num(s['peak_x'])} |")
    return {"series_count": len(m), "markdown": "\n".join(md)}


def render_ridgeline_svg(
    series: dict[str, Any],
    method: str = "kde",
    sort_by: str = "input",
    overlap: float = 0.45,
    title: str = "Ridgeline Distribution",
    theme: str = "light",
    width: int = 740,
    height: int = 420,
) -> dict[str, Any]:
    """Render an accessible dark/light overlapping ridgeline/joyplot SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    data = compute_ridge_curves(series, method=method, grid_points=44)
    metrics = compute_ridge_metrics(series)["metrics"]
    order = rank_ridge_order(series, sort_by=sort_by)["order"]
    ov = max(0.0, min(0.75, float(overlap)))
    n = len(order)

    w, h = max(440, int(width)), max(280, int(height))
    left, right, top, bottom = 112.0, 32.0, 74.0, 44.0
    plot_w = w - left - right
    plot_h = h - top - bottom
    step_y = plot_h / max(1, n)
    ridge_h = step_y * (1.0 + ov * 1.4)
    x_min, x_max = data["x_min"], data["x_max"]
    span_x = max(1e-6, x_max - x_min)

    def sx(val: float) -> float:
        return left + ((val - x_min) / span_x) * plot_w

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="rl-title rl-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="rl-title">{_esc(title)}</title>',
        f'<desc id="rl-desc">Overlapping ridgeline plot across {n} distributions using {data["method"]} density.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="44" fill="{th["muted"]}" font-size="10.5">{n} ridges | method: {data["method"]} | overlap: {ov:.2f}</text>',
    ]

    # Vertical ticks along X axis
    for ti in range(5):
        xv = x_min + (ti / 4.0) * span_x
        tx = sx(xv)
        parts.append(f'<line x1="{tx:.1f}" y1="{top - 10:.1f}" x2="{tx:.1f}" y2="{h - bottom:.1f}" stroke="{th["grid"]}" stroke-width="1" stroke-dasharray="3 3"/>')
        parts.append(f'<text x="{tx:.1f}" y="{h - bottom + 16:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="9.5">{_fmt_num(xv)}</text>')

    # Render back-to-front (top row first so lower rows overlap neatly)
    for idx, name in enumerate(order):
        base_y = top + (idx + 0.88) * step_y
        curve = data["curves"][name]
        s = metrics[name]
        col = _lerp_color(th["ramp"], idx / max(1, n - 1))
        pts = [f"{sx(curve[0]['x']):.1f},{base_y:.1f}"]
        for pt in curve:
            pts.append(f"{sx(pt['x']):.1f},{base_y - pt['norm'] * ridge_h:.1f}")
        pts.append(f"{sx(curve[-1]['x']):.1f},{base_y:.1f}")
        tip = f"{name}: n={s['count']}, median={_fmt_num(s['median'])}, IQR={_fmt_num(s['iqr'])}, peak={_fmt_num(s['peak_x'])}"
        parts.append(f'<g><title>{_esc(tip)}</title>')
        parts.append(f'<polygon points="{" ".join(pts)}" fill="{col}" fill-opacity="0.78" stroke="{th["stroke"]}" stroke-width="1.3"/>')
        mx = sx(s["median"])
        parts.append(f'<line x1="{mx:.1f}" y1="{base_y - 12:.1f}" x2="{mx:.1f}" y2="{base_y:.1f}" stroke="{th["stroke"]}" stroke-width="1.6"/>')
        lbl = name if len(name) <= 13 else name[:12] + "…"
        parts.append(f'<text x="{left - 10:.1f}" y="{base_y - 2:.1f}" text-anchor="end" fill="{th["text"]}" font-size="10.5" font-weight="600">{_esc(lbl)}</text>')
        parts.append("</g>")

    parts.append("</svg>")
    return {
        "series_count": n,
        "method": data["method"],
        "overlap": ov,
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
        if name == "compute_ridge_curves":
            res = compute_ridge_curves(
                payload["series"], method=str(payload.get("method", "kde")), grid_points=int(payload.get("grid_points", 44))
            )
        elif name == "compute_ridge_metrics":
            res = compute_ridge_metrics(payload["series"])
        elif name == "rank_ridge_order":
            res = rank_ridge_order(payload["series"], sort_by=str(payload.get("sort_by", "median")))
        elif name == "render_ridgeline_svg":
            res = render_ridgeline_svg(
                payload["series"],
                method=str(payload.get("method", "kde")),
                sort_by=str(payload.get("sort_by", "input")),
                overlap=float(payload.get("overlap", 0.45)),
                title=str(payload.get("title", "Ridgeline Distribution")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 740)), height=int(payload.get("height", 420)),
            )
        elif name == "export_ridge_markdown":
            res = export_ridge_markdown(payload["series"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Ridgeline joyplot SVG generator")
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
