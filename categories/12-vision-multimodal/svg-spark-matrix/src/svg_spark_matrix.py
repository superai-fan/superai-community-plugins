"""Pure-stdlib small-multiples trellis / sparkline grid SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-svg-spark-matrix"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "card": "#f8fafc",
        "border": "#e2e8f0",
        "line": "#2563eb",
        "area": "#2563eb",
        "up": "#059669",
        "down": "#dc2626",
        "anom": "#d97706",
        "text": "#0f172a",
        "muted": "#64748b",
        "dot_stroke": "#ffffff",
    },
    "dark": {
        "bg": "#0f172a",
        "card": "#1e293b",
        "border": "#334155",
        "line": "#60a5fa",
        "area": "#60a5fa",
        "up": "#34d399",
        "down": "#f87171",
        "anom": "#fbbf24",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "dot_stroke": "#1e293b",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_facet_stats",
        "description": "Compute min, max, mean, last value, delta %, volatility, and anomaly indices per facet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "facets": {"type": "object"},
                "z_threshold": {"type": "number"},
            },
            "required": ["facets"],
        },
    },
    {
        "name": "detect_shared_scale",
        "description": "Evaluate unified global bounds vs per-facet scales and range skew ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {"facets": {"type": "object"}},
            "required": ["facets"],
        },
    },
    {
        "name": "rank_facet_movers",
        "description": "Sort facets by abs_delta, volatility, or anomaly count.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "facets": {"type": "object"},
                "by": {"type": "string", "enum": ["abs_delta", "volatility", "anomalies"]},
                "z_threshold": {"type": "number"},
            },
            "required": ["facets"],
        },
    },
    {
        "name": "render_spark_matrix_svg",
        "description": "Render an accessible dark/light small-multiples sparkline grid SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "facets": {"type": "object"},
                "cols": {"type": "integer"},
                "shared_scale": {"type": "boolean"},
                "z_threshold": {"type": "number"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
            },
            "required": ["facets"],
        },
    },
    {
        "name": "export_facet_markdown",
        "description": "Export facet summary stats as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {"facets": {"type": "object"}},
            "required": ["facets"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_num(val: float) -> str:
    if abs(val) >= 100:
        return f"{val:.0f}"
    return f"{val:.2f}".rstrip("0").rstrip(".") or "0"


def _normalize_facets(facets: dict[str, Any]) -> dict[str, list[float]]:
    if not isinstance(facets, dict) or not facets:
        raise ValueError("facets must be a non-empty object mapping name -> numeric list")
    out: dict[str, list[float]] = {}
    for k, vals in facets.items():
        name = str(k).strip()
        if not name:
            raise ValueError("facet name cannot be empty")
        if not isinstance(vals, list) or len(vals) < 2:
            raise ValueError(f"facet {name!r} must contain at least 2 numeric values")
        nums = [float(v) for v in vals]
        if not all(math.isfinite(x) for x in nums):
            raise ValueError(f"facet {name!r} contains non-finite values")
        out[name] = nums
    return out


def compute_facet_stats(facets: dict[str, Any], z_threshold: float = 1.8) -> dict[str, Any]:
    """Compute per-facet min/max/mean/last/delta % and z-score anomaly indices."""
    norm = _normalize_facets(facets)
    zt = max(0.5, float(z_threshold))
    rows = []
    for name, vals in norm.items():
        mean = sum(vals) / len(vals)
        sd = statistics.pstdev(vals)
        mn, mx = min(vals), max(vals)
        min_i = vals.index(mn)
        max_i = vals.index(mx)
        delta = vals[-1] - vals[0]
        delta_pct = ((delta / abs(vals[0])) * 100.0) if abs(vals[0]) > 1e-12 else None
        anoms = []
        if sd > 1e-12:
            for idx, v in enumerate(vals):
                if abs((v - mean) / sd) >= zt:
                    anoms.append(idx)
        rows.append({
            "name": name,
            "count": len(vals),
            "min": round(mn, 4),
            "max": round(mx, 4),
            "min_idx": min_i,
            "max_idx": max_i,
            "mean": round(mean, 4),
            "stdev": round(sd, 4),
            "first": round(vals[0], 4),
            "last": round(vals[-1], 4),
            "delta": round(delta, 4),
            "delta_pct": round(delta_pct, 2) if delta_pct is not None else None,
            "anomaly_indices": anoms,
            "anomaly_count": len(anoms),
        })
    return {"facet_count": len(rows), "z_threshold": zt, "facets": rows}


def detect_shared_scale(facets: dict[str, Any]) -> dict[str, Any]:
    """Compare global y bounds against local per-facet spans."""
    norm = _normalize_facets(facets)
    g_min = min(min(vs) for vs in norm.values())
    g_max = max(max(vs) for vs in norm.values())
    spans = [max(vs) - min(vs) for vs in norm.values()]
    pos_spans = [s for s in spans if s > 1e-9]
    skew = (max(pos_spans) / min(pos_spans)) if len(pos_spans) >= 2 else 1.0
    recommend_shared = skew <= 8.0
    return {
        "global_min": round(g_min, 4),
        "global_max": round(g_max, 4),
        "range_skew_ratio": round(skew, 3),
        "recommend_shared_scale": recommend_shared,
    }


def rank_facet_movers(
    facets: dict[str, Any],
    by: str = "abs_delta",
    z_threshold: float = 1.8,
) -> dict[str, Any]:
    """Sort facets by absolute % change, volatility, or anomaly count."""
    if by not in {"abs_delta", "volatility", "anomalies"}:
        raise ValueError("by must be 'abs_delta', 'volatility', or 'anomalies'")
    stats = compute_facet_stats(facets, z_threshold=z_threshold)["facets"]
    if by == "abs_delta":
        ordered = sorted(stats, key=lambda r: (-(abs(r["delta_pct"]) if r["delta_pct"] is not None else abs(r["delta"])), r["name"]))
    elif by == "volatility":
        ordered = sorted(stats, key=lambda r: (-r["stdev"], r["name"]))
    else:
        ordered = sorted(stats, key=lambda r: (-r["anomaly_count"], -r["stdev"], r["name"]))
    return {"by": by, "order": [r["name"] for r in ordered], "facets": ordered}


def export_facet_markdown(facets: dict[str, Any]) -> dict[str, Any]:
    """Export facet KPI metrics as Markdown table."""
    st = compute_facet_stats(facets)["facets"]
    md = ["| Metric | Min | Max | Last | Delta | Anomalies |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for r in st:
        d_str = f"{r['delta_pct']:+.1f}%" if r["delta_pct"] is not None else f"{r['delta']:+g}"
        md.append(f"| {r['name']} | {_fmt_num(r['min'])} | {_fmt_num(r['max'])} | {_fmt_num(r['last'])} | {d_str} | {r['anomaly_count']} |")
    return {"facet_count": len(st), "markdown": "\n".join(md)}


def render_spark_matrix_svg(
    facets: dict[str, Any],
    cols: int = 3,
    shared_scale: bool = True,
    z_threshold: float = 1.8,
    title: str = "Small-Multiples Spark Grid",
    theme: str = "light",
    width: int = 760,
) -> dict[str, Any]:
    """Render an accessible dark/light small-multiples trellis sparkline grid SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    norm = _normalize_facets(facets)
    st_list = compute_facet_stats(facets, z_threshold=z_threshold)["facets"]
    sc = detect_shared_scale(facets)

    n = len(st_list)
    n_cols = max(1, min(6, min(int(cols), n)))
    n_rows = math.ceil(n / n_cols)
    w = max(440, int(width))
    pad_x, top, gap, bot = 20.0, 62.0, 12.0, 22.0
    card_w = (w - pad_x * 2 - gap * (n_cols - 1)) / n_cols
    card_h = 104.0
    h = int(top + n_rows * card_h + max(0, n_rows - 1) * gap + bot)
    scale_mode = "shared" if shared_scale else "local"

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="smx-title smx-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="smx-title">{_esc(title)}</title>',
        f'<desc id="smx-desc">Small-multiples grid of {n} sparklines using {scale_mode} scale.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{n} metrics | {n_cols} cols | scale: {scale_mode} | z-anom: {z_threshold:g}</text>',
    ]

    for idx, st in enumerate(st_list):
        ri = idx // n_cols
        ci = idx % n_cols
        cx0 = pad_x + ci * (card_w + gap)
        cy0 = top + ri * (card_h + gap)
        vals = norm[st["name"]]
        y_lo = sc["global_min"] if shared_scale else st["min"]
        y_hi = sc["global_max"] if shared_scale else st["max"]
        span = max(1e-6, y_hi - y_lo)

        px0, px1 = cx0 + 12.0, cx0 + card_w - 12.0
        py0, py1 = cy0 + 36.0, cy0 + card_h - 14.0
        pw = px1 - px0
        ph = py1 - py0

        def map_pt(i: int, v: float) -> tuple[float, float]:
            return px0 + (i / max(1, len(vals) - 1)) * pw, py1 - ((v - y_lo) / span) * ph

        d_str = f"{st['delta_pct']:+.1f}%" if st["delta_pct"] is not None else f"{st['delta']:+g}"
        d_col = th["up"] if st["delta"] >= 0 else th["down"]
        lbl = st["name"] if len(st["name"]) <= 16 else st["name"][:15] + "…"
        tip = f"{st['name']}: last={_fmt_num(st['last'])} ({d_str}), min={_fmt_num(st['min'])}, max={_fmt_num(st['max'])}, anomalies={st['anomaly_count']}"

        parts.append(f'<g><title>{_esc(tip)}</title>')
        parts.append(f'<rect x="{cx0:.1f}" y="{cy0:.1f}" width="{card_w:.1f}" height="{card_h:.1f}" rx="6" fill="{th["card"]}" stroke="{th["border"]}" stroke-width="1"/>')
        parts.append(f'<text x="{cx0 + 10:.1f}" y="{cy0 + 18:.1f}" fill="{th["text"]}" font-size="10.5" font-weight="600">{_esc(lbl)}</text>')
        parts.append(f'<text x="{cx0 + card_w - 10:.1f}" y="{cy0 + 18:.1f}" text-anchor="end" fill="{d_col}" font-size="9.5" font-weight="600">{_esc(d_str)}</text>')
        parts.append(f'<text x="{cx0 + 10:.1f}" y="{cy0 + 30:.1f}" fill="{th["muted"]}" font-size="9">last {_fmt_num(st["last"])}</text>')

        coords = [map_pt(i, v) for i, v in enumerate(vals)]
        line_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
        area_str = f"{coords[0][0]:.1f},{py1:.1f} {line_str} {coords[-1][0]:.1f},{py1:.1f}"
        parts.append(f'<polygon points="{area_str}" fill="{th["area"]}" fill-opacity="0.12"/>')
        parts.append(f'<polyline points="{line_str}" fill="none" stroke="{th["line"]}" stroke-width="1.8" stroke-linejoin="round"/>')

        # Min / max dots
        mx_x, mx_y = coords[st["max_idx"]]
        mn_x, mn_y = coords[st["min_idx"]]
        parts.append(f'<circle cx="{mx_x:.1f}" cy="{mx_y:.1f}" r="2.8" fill="{th["up"]}" stroke="{th["dot_stroke"]}" stroke-width="0.9"/>')
        parts.append(f'<circle cx="{mn_x:.1f}" cy="{mn_y:.1f}" r="2.8" fill="{th["down"]}" stroke="{th["dot_stroke"]}" stroke-width="0.9"/>')

        # Anomaly highlight rings
        for ai in st["anomaly_indices"]:
            ax, ay = coords[ai]
            parts.append(f'<circle cx="{ax:.1f}" cy="{ay:.1f}" r="4.8" fill="none" stroke="{th["anom"]}" stroke-width="1.4"/>')
        parts.append("</g>")

    parts.append("</svg>")
    return {
        "facet_count": n,
        "cols": n_cols,
        "rows": n_rows,
        "shared_scale": bool(shared_scale),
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
        if name == "compute_facet_stats":
            res = compute_facet_stats(payload["facets"], z_threshold=float(payload.get("z_threshold", 1.8)))
        elif name == "detect_shared_scale":
            res = detect_shared_scale(payload["facets"])
        elif name == "rank_facet_movers":
            res = rank_facet_movers(
                payload["facets"], by=str(payload.get("by", "abs_delta")), z_threshold=float(payload.get("z_threshold", 1.8))
            )
        elif name == "render_spark_matrix_svg":
            res = render_spark_matrix_svg(
                payload["facets"],
                cols=int(payload.get("cols", 3)),
                shared_scale=bool(payload.get("shared_scale", True)),
                z_threshold=float(payload.get("z_threshold", 1.8)),
                title=str(payload.get("title", "Small-Multiples Spark Grid")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 760)),
            )
        elif name == "export_facet_markdown":
            res = export_facet_markdown(payload["facets"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Small-multiples sparkline grid SVG generator")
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
