"""Pure-stdlib multi-band horizon chart SVG generator for dense dashboards."""

from __future__ import annotations

import argparse
import html
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-svg-spark-horizon"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "strip": "#f8fafc",
        "border": "#e2e8f0",
        "text": "#0f172a",
        "muted": "#64748b",
        "pos": "#2563eb",
        "neg": "#dc2626",
    },
    "dark": {
        "bg": "#0f172a",
        "strip": "#1e293b",
        "border": "#334155",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "pos": "#38bdf8",
        "neg": "#fb7185",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "fold_horizon_bands",
        "description": "Fold a numeric series around a baseline into stacked positive/negative intensity layers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array"},
                "bands": {"type": "integer"},
                "baseline": {"type": ["number", "string"]},
                "band_size": {"type": "number"},
            },
            "required": ["values"],
        },
    },
    {
        "name": "detect_horizon_anomalies",
        "description": "Detect extreme peaks/valleys exceeding band capacity or z-score threshold across series.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "series": {"type": "object"},
                "z_threshold": {"type": "number"},
            },
            "required": ["series"],
        },
    },
    {
        "name": "compare_series_range",
        "description": "Compute min, max, mean, stdev, net delta, and % time above baseline per series.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "series": {"type": "object"},
                "baseline": {"type": ["number", "string"]},
            },
            "required": ["series"],
        },
    },
    {
        "name": "render_horizon_svg",
        "description": "Render an accessible dark/light multi-row horizon chart SVG with mirrored folds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "series": {"type": "object"},
                "bands": {"type": "integer"},
                "baseline": {"type": ["number", "string"]},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "row_height": {"type": "integer"},
            },
            "required": ["series"],
        },
    },
    {
        "name": "export_horizon_markdown",
        "description": "Export horizon dashboard metrics as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "series": {"type": "object"},
                "baseline": {"type": ["number", "string"]},
            },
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


def _resolve_baseline(values: list[float], baseline: Any) -> float:
    if isinstance(baseline, str) and baseline.strip().lower() == "mean":
        return sum(values) / len(values)
    if isinstance(baseline, str) and baseline.strip().lower() == "median":
        return statistics.median(values)
    if baseline is None:
        return 0.0
    return float(baseline)


def _validate_series(series: dict[str, Any]) -> dict[str, list[float]]:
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
        out[name] = nums
    return out


def fold_horizon_bands(
    values: list[float],
    bands: int = 3,
    baseline: Any = 0.0,
    band_size: float | None = None,
) -> dict[str, Any]:
    """Fold a series around baseline into positive/negative intensity layers in [0, 1]."""
    if not isinstance(values, list) or len(values) < 2:
        raise ValueError("values must contain at least 2 numbers")
    nums = [float(v) for v in values]
    base = _resolve_baseline(nums, baseline)
    n_bands = max(1, min(5, int(bands)))
    devs = [x - base for x in nums]
    max_abs = max((abs(d) for d in devs), default=0.0)
    bs = float(band_size) if (band_size is not None and float(band_size) > 0) else (max_abs / n_bands if max_abs > 0 else 1.0)

    pos_layers: list[list[float]] = []
    neg_layers: list[list[float]] = []
    for b in range(n_bands):
        lo = b * bs
        pos_layers.append([round(max(0.0, min(1.0, (d - lo) / bs)), 4) for d in devs])
        neg_layers.append([round(max(0.0, min(1.0, (-d - lo) / bs)), 4) for d in devs])

    return {
        "bands": n_bands,
        "baseline": round(base, 4),
        "band_size": round(bs, 4),
        "max_abs_dev": round(max_abs, 4),
        "positive_layers": pos_layers,
        "negative_layers": neg_layers,
    }


def detect_horizon_anomalies(series: dict[str, Any], z_threshold: float = 2.0) -> dict[str, Any]:
    """Flag extreme points exceeding z_threshold across named series."""
    norm = _validate_series(series)
    zt = max(0.5, float(z_threshold))
    anomalies: list[dict[str, Any]] = []
    for name, vals in norm.items():
        mean = sum(vals) / len(vals)
        sd = statistics.pstdev(vals)
        if sd <= 1e-12:
            continue
        for idx, v in enumerate(vals):
            z = (v - mean) / sd
            if abs(z) >= zt:
                anomalies.append({
                    "series": name,
                    "index": idx,
                    "value": round(v, 4),
                    "z_score": round(z, 3),
                    "direction": "spike" if z > 0 else "dip",
                })
    return {"z_threshold": zt, "anomaly_count": len(anomalies), "anomalies": anomalies}


def compare_series_range(series: dict[str, Any], baseline: Any = 0.0) -> dict[str, Any]:
    """Compute range, mean, stdev, net delta, and % above baseline per series."""
    norm = _validate_series(series)
    rows = []
    for name, vals in norm.items():
        base = _resolve_baseline(vals, baseline)
        above = sum(1 for v in vals if v > base)
        rows.append({
            "series": name,
            "count": len(vals),
            "baseline": round(base, 4),
            "min": round(min(vals), 4),
            "max": round(max(vals), 4),
            "mean": round(sum(vals) / len(vals), 4),
            "stdev": round(statistics.pstdev(vals), 4),
            "net_delta": round(vals[-1] - vals[0], 4),
            "pct_above_baseline": round((above / len(vals)) * 100.0, 2),
        })
    return {"series_count": len(rows), "rows": rows}


def export_horizon_markdown(series: dict[str, Any], baseline: Any = 0.0) -> dict[str, Any]:
    """Export series dashboard summary as Markdown."""
    comp = compare_series_range(series, baseline=baseline)
    md = ["| Series | Min | Mean | Max | Delta | Above Base |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for r in comp["rows"]:
        md.append(f"| {r['series']} | {_fmt_num(r['min'])} | {_fmt_num(r['mean'])} | {_fmt_num(r['max'])} | {r['net_delta']:+g} | {r['pct_above_baseline']:.1f}% |")
    return {"series_count": comp["series_count"], "markdown": "\n".join(md)}


def _area_poly(xs: list[float], vals: list[float], base_y: float, height: float) -> str:
    pts = [f"{xs[0]:.1f},{base_y:.1f}"]
    for x, v in zip(xs, vals):
        pts.append(f"{x:.1f},{base_y - v * height:.1f}")
    pts.append(f"{xs[-1]:.1f},{base_y:.1f}")
    return " ".join(pts)


def render_horizon_svg(
    series: dict[str, Any],
    bands: int = 3,
    baseline: Any = 0.0,
    title: str = "Horizon Dashboard",
    theme: str = "light",
    width: int = 760,
    row_height: int = 38,
) -> dict[str, Any]:
    """Render an accessible dark/light multi-row horizon chart SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    norm = _validate_series(series)
    n_bands = max(1, min(5, int(bands)))
    rh = max(24, min(64, int(row_height)))
    gap = 8
    left, right, top, bottom = 132.0, 62.0, 60.0, 32.0
    w = max(440, int(width))
    h = int(top + len(norm) * rh + max(0, len(norm) - 1) * gap + bottom)
    plot_w = w - left - right

    # Shared band size across rows so magnitudes are visually comparable
    global_max = 0.0
    bases: dict[str, float] = {}
    for name, vals in norm.items():
        b = _resolve_baseline(vals, baseline)
        bases[name] = b
        global_max = max(global_max, max(abs(v - b) for v in vals))
    shared_bs = (global_max / n_bands) if global_max > 0 else 1.0

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="hz-title hz-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="hz-title">{_esc(title)}</title>',
        f'<desc id="hz-desc">Horizon chart with {len(norm)} metrics folded into {n_bands} positive/negative opacity bands.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="44" fill="{th["muted"]}" font-size="10.5">{len(norm)} series | {n_bands} folded bands | band step: {_fmt_num(shared_bs)}</text>',
    ]

    for idx, (name, vals) in enumerate(norm.items()):
        y0 = top + idx * (rh + gap)
        folded = fold_horizon_bands(vals, bands=n_bands, baseline=bases[name], band_size=shared_bs)
        xs = [left + (i / max(1, len(vals) - 1)) * plot_w for i in range(len(vals))]
        lbl = name if len(name) <= 16 else name[:15] + "…"
        tip = f"{name}: min={_fmt_num(min(vals))}, max={_fmt_num(max(vals))}, last={_fmt_num(vals[-1])}"
        parts.append(f'<g><title>{_esc(tip)}</title>')
        parts.append(f'<rect x="{left:.1f}" y="{y0:.1f}" width="{plot_w:.1f}" height="{rh:.1f}" fill="{th["strip"]}" stroke="{th["border"]}" stroke-width="0.9"/>')
        parts.append(f'<text x="{left - 10:.1f}" y="{y0 + rh * 0.5 + 3.5:.1f}" text-anchor="end" fill="{th["text"]}" font-size="10.5" font-weight="600">{_esc(lbl)}</text>')
        for b_i in range(n_bands):
            op = round(0.28 + (b_i / max(1, n_bands)) * 0.58, 2)
            pos_poly = _area_poly(xs, folded["positive_layers"][b_i], y0 + rh, float(rh))
            neg_poly = _area_poly(xs, folded["negative_layers"][b_i], y0 + rh, float(rh))
            parts.append(f'<polygon points="{pos_poly}" fill="{th["pos"]}" fill-opacity="{op}"/>')
            parts.append(f'<polygon points="{neg_poly}" fill="{th["neg"]}" fill-opacity="{op}"/>')
        parts.append(f'<text x="{left + plot_w + 8:.1f}" y="{y0 + rh * 0.5 + 3.5:.1f}" fill="{th["muted"]}" font-size="9.5">{_fmt_num(vals[-1])}</text>')
        parts.append("</g>")

    # Legend
    ly = h - 12.0
    parts.append(f'<rect x="{left:.1f}" y="{ly - 9:.1f}" width="10" height="10" rx="2" fill="{th["pos"]}" fill-opacity="0.75"/>')
    parts.append(f'<text x="{left + 14:.1f}" y="{ly:.1f}" fill="{th["muted"]}" font-size="9.5">Above baseline (darker = higher band)</text>')
    parts.append(f'<rect x="{left + 215:.1f}" y="{ly - 9:.1f}" width="10" height="10" rx="2" fill="{th["neg"]}" fill-opacity="0.75"/>')
    parts.append(f'<text x="{left + 229:.1f}" y="{ly:.1f}" fill="{th["muted"]}" font-size="9.5">Below baseline (mirrored)</text>')
    parts.append("</svg>")
    return {
        "series_count": len(norm),
        "bands": n_bands,
        "band_size": round(shared_bs, 4),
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
        if name == "fold_horizon_bands":
            res = fold_horizon_bands(
                payload["values"],
                bands=int(payload.get("bands", 3)),
                baseline=payload.get("baseline", 0.0),
                band_size=payload.get("band_size"),
            )
        elif name == "detect_horizon_anomalies":
            res = detect_horizon_anomalies(payload["series"], z_threshold=float(payload.get("z_threshold", 2.0)))
        elif name == "compare_series_range":
            res = compare_series_range(payload["series"], baseline=payload.get("baseline", 0.0))
        elif name == "render_horizon_svg":
            res = render_horizon_svg(
                payload["series"],
                bands=int(payload.get("bands", 3)),
                baseline=payload.get("baseline", 0.0),
                title=str(payload.get("title", "Horizon Dashboard")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 760)),
                row_height=int(payload.get("row_height", 38)),
            )
        elif name == "export_horizon_markdown":
            res = export_horizon_markdown(payload["series"], baseline=payload.get("baseline", 0.0))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-band horizon chart SVG generator")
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
