"""Pure-stdlib Marimekko/mosaic variable-width stacked bar chart SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-marimekko-gen"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "text": "#0f172a",
        "muted": "#64748b",
        "border": "#ffffff",
        "palette": ["#2563eb", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777", "#65a30d"],
    },
    "dark": {
        "bg": "#0f172a",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "border": "#0f172a",
        "palette": ["#3b82f6", "#10b981", "#f59e0b", "#8b5cf6", "#06b6d4", "#ec4899", "#84cc16"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_marimekko_stats",
        "description": "Compute column totals, category shares, segment shares, and grand total.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "categories": {"type": "array", "items": {"type": "string"}},
                "series": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["categories", "series"],
        },
    },
    {
        "name": "compute_mosaic_layout",
        "description": "Compute pixel rectangles for variable-width stacked mosaic bars.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "categories": {"type": "array", "items": {"type": "string"}},
                "series": {"type": "array", "items": {"type": "object"}},
                "width": {"type": "number"},
                "height": {"type": "number"},
            },
            "required": ["categories", "series"],
        },
    },
    {
        "name": "render_marimekko_svg",
        "description": "Render an accessible dark/light Marimekko/mosaic chart SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "categories": {"type": "array", "items": {"type": "string"}},
                "series": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["categories", "series"],
        },
    },
    {
        "name": "compute_independence_residuals",
        "description": "Compute expected counts and Pearson standardized residuals for cross-tab cells.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "categories": {"type": "array", "items": {"type": "string"}},
                "series": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["categories", "series"],
        },
    },
    {
        "name": "export_mosaic_markdown",
        "description": "Export a GFM Markdown cross-tab table with shares.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "categories": {"type": "array", "items": {"type": "string"}},
                "series": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["categories", "series"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _normalize(categories: list[str], series: list[dict[str, Any]]) -> tuple[list[str], list[dict[str, Any]]]:
    if not isinstance(categories, list) or not categories:
        raise ValueError("categories must be a non-empty list")
    if not isinstance(series, list) or not series:
        raise ValueError("series must be a non-empty list")
    cats = [str(c) for c in categories]
    n_cat = len(cats)
    norm_s: list[dict[str, Any]] = []
    for idx, raw in enumerate(series):
        if not isinstance(raw, dict) or "values" not in raw:
            raise ValueError(f"series[{idx}] must be an object with 'values'")
        vals = raw["values"]
        if not isinstance(vals, list) or len(vals) != n_cat:
            raise ValueError(f"series[{idx}].values must match categories length ({n_cat})")
        nums = [float(v) for v in vals]
        if any(not math.isfinite(v) or v < 0 for v in nums):
            raise ValueError(f"series[{idx}].values must be non-negative finite numbers")
        norm_s.append({"name": str(raw.get("name") or f"Series {idx + 1}"), "values": nums})
    return cats, norm_s


def compute_marimekko_stats(categories: list[str], series: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute column totals, category shares, segment shares, and grand total."""
    cats, norm_s = _normalize(categories, series)
    col_totals = [sum(s["values"][ci] for s in norm_s) for ci in range(len(cats))]
    grand = sum(col_totals)
    if grand <= 0:
        raise ValueError("Grand total must be positive")
    row_totals = {s["name"]: round(sum(s["values"]), 4) for s in norm_s}
    columns = []
    largest_cell: dict[str, Any] | None = None
    for ci, cname in enumerate(cats):
        ct = col_totals[ci]
        segs = []
        for s in norm_s:
            v = s["values"][ci]
            seg_pct = (v / ct * 100.0) if ct > 0 else 0.0
            entry = {"series": s["name"], "value": v, "segment_pct": round(seg_pct, 2), "global_pct": round(v / grand * 100.0, 2)}
            segs.append(entry)
            if largest_cell is None or v > largest_cell["value"]:
                largest_cell = {"category": cname, "series": s["name"], "value": v}
        columns.append({"category": cname, "total": round(ct, 4), "width_pct": round(ct / grand * 100.0, 2), "segments": segs})
    return {
        "grand_total": round(grand, 4),
        "category_count": len(cats),
        "series_count": len(norm_s),
        "largest_cell": largest_cell,
        "row_totals": row_totals,
        "columns": columns,
    }


def compute_independence_residuals(categories: list[str], series: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute expected counts under independence and Pearson standardized residuals."""
    cats, norm_s = _normalize(categories, series)
    stats = compute_marimekko_stats(cats, norm_s)
    grand = stats["grand_total"]
    cells = []
    for ci, col in enumerate(stats["columns"]):
        ct = col["total"]
        for s in norm_s:
            rt = stats["row_totals"][s["name"]]
            obs = s["values"][ci]
            exp = (ct * rt) / grand
            resid = (obs - exp) / math.sqrt(max(exp, 1e-12))
            cells.append({
                "category": col["category"],
                "series": s["name"],
                "observed": obs,
                "expected": round(exp, 3),
                "residual": round(resid, 3),
                "notable": abs(resid) >= 2.0,
            })
    strongest = max(cells, key=lambda c: abs(c["residual"]))
    return {"strongest_deviation": strongest, "cells": cells}


def compute_mosaic_layout(
    categories: list[str],
    series: list[dict[str, Any]],
    width: float = 640.0,
    height: float = 320.0,
) -> dict[str, Any]:
    """Compute pixel rectangles for variable-width stacked mosaic bars."""
    w, h = float(width), float(height)
    if w <= 0 or h <= 0:
        raise ValueError("width and height must be positive")
    stats = compute_marimekko_stats(categories, series)
    rects: list[dict[str, Any]] = []
    cx = 0.0
    col_headers: list[dict[str, Any]] = []
    for col in stats["columns"]:
        cw = (col["total"] / stats["grand_total"]) * w
        col_headers.append({"category": col["category"], "x": round(cx, 2), "width": round(cw, 2), "width_pct": col["width_pct"], "total": col["total"]})
        cy = 0.0
        for seg in col["segments"]:
            sh = (seg["value"] / max(col["total"], 1e-12)) * h if col["total"] > 0 else 0.0
            rects.append({
                "category": col["category"],
                "series": seg["series"],
                "value": seg["value"],
                "segment_pct": seg["segment_pct"],
                "global_pct": seg["global_pct"],
                "x": round(cx, 2),
                "y": round(cy, 2),
                "width": round(cw, 2),
                "height": round(sh, 2),
            })
            cy += sh
        cx += cw
    return {"width": w, "height": h, "grand_total": stats["grand_total"], "columns": col_headers, "rects": rects}


def export_mosaic_markdown(categories: list[str], series: list[dict[str, Any]]) -> dict[str, Any]:
    """Export GFM Markdown cross-tab table with percentages."""
    cats, norm_s = _normalize(categories, series)
    stats = compute_marimekko_stats(cats, norm_s)
    header = "| Series | " + " | ".join(cats) + " | Total |"
    sep = "| --- | " + " | ".join(["---:"] * (len(cats) + 1)) + " |"
    lines = [header, sep]
    for s in norm_s:
        vals_str = []
        for ci in range(len(cats)):
            ct = stats["columns"][ci]["total"]
            pct = (s["values"][ci] / ct * 100.0) if ct > 0 else 0.0
            vals_str.append(f"{s['values'][ci]:g} ({pct:.0f}%)")
        lines.append(f"| {s['name']} | " + " | ".join(vals_str) + f" | {stats['row_totals'][s['name']]:g} |")
    return {"row_count": len(norm_s), "markdown": "\n".join(lines)}


def render_marimekko_svg(
    categories: list[str],
    series: list[dict[str, Any]],
    title: str = "Marimekko Chart",
    theme: str = "light",
    width: int = 720,
    height: int = 440,
) -> dict[str, Any]:
    """Render an accessible dark/light Marimekko/mosaic chart SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    w, h = max(360, int(width)), max(280, int(height))
    left, right, top, bottom = 46.0, 24.0, 62.0, 68.0
    pw, ph = w - left - right, h - top - bottom
    lay = compute_mosaic_layout(categories, series, width=pw, height=ph)
    names = [s["name"] for s in series]
    cmap = {nm: th["palette"][i % len(th["palette"])] for i, nm in enumerate(names)}

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="mk-title mk-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="mk-title">{_esc(title)}</title>',
        f'<desc id="mk-desc">Marimekko chart with {len(categories)} categories and {len(series)} series totaling {lay["grand_total"]:g}.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="30" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
    ]
    for pct in (0, 25, 50, 75, 100):
        yt = top + ph - (pct / 100.0) * ph
        parts.append(f'<text x="{left - 8}" y="{yt + 3.5:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="9.5">{pct}%</text>')

    for r in lay["rects"]:
        if r["width"] <= 0 or r["height"] <= 0:
            continue
        rx, ry = left + r["x"], top + r["y"]
        col = cmap[r["series"]]
        tip = f"{r['category']} / {r['series']}: {r['value']:g} ({r['segment_pct']:.1f}% col, {r['global_pct']:.1f}% total)"
        parts.append(f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{r["width"]:.1f}" height="{r["height"]:.1f}" fill="{col}" fill-opacity="0.88" stroke="{th["border"]}" stroke-width="1.5"><title>{_esc(tip)}</title></rect>')
        if r["width"] >= 46 and r["height"] >= 26:
            parts.append(f'<text x="{rx + r["width"] / 2:.1f}" y="{ry + r["height"] / 2 + 3.5:.1f}" text-anchor="middle" fill="#ffffff" font-size="10.5" font-weight="600">{r["segment_pct"]:.0f}%</text>')

    for col in lay["columns"]:
        cx = left + col["x"] + col["width"] / 2.0
        parts.append(f'<text x="{cx:.1f}" y="{top + ph + 18:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="11" font-weight="600">{_esc(col["category"])}</text>')
        parts.append(f'<text x="{cx:.1f}" y="{top + ph + 32:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="9.5">{col["width_pct"]:.1f}%</text>')

    lx = left
    ly = h - 18.0
    for nm in names:
        parts.append(f'<rect x="{lx:.1f}" y="{ly - 9:.1f}" width="11" height="11" rx="2" fill="{cmap[nm]}"/>')
        parts.append(f'<text x="{lx + 16:.1f}" y="{ly + 1:.1f}" fill="{th["text"]}" font-size="10.5">{_esc(nm)}</text>')
        lx += max(72.0, len(nm) * 7.2 + 28.0)

    parts.append("</svg>")
    return {"cell_count": len(lay["rects"]), "width": w, "height": h, "theme": t_key, "accessible": True, "svg": "\n".join(parts)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "compute_marimekko_stats":
            res = compute_marimekko_stats(payload["categories"], payload["series"])
        elif name == "compute_mosaic_layout":
            res = compute_mosaic_layout(payload["categories"], payload["series"], width=float(payload.get("width", 640)), height=float(payload.get("height", 320)))
        elif name == "render_marimekko_svg":
            res = render_marimekko_svg(
                payload["categories"], payload["series"],
                title=str(payload.get("title", "Marimekko Chart")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 720)), height=int(payload.get("height", 440)),
            )
        elif name == "compute_independence_residuals":
            res = compute_independence_residuals(payload["categories"], payload["series"])
        elif name == "export_mosaic_markdown":
            res = export_mosaic_markdown(payload["categories"], payload["series"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Marimekko mosaic chart SVG generator")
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
