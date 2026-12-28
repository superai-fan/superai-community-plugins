"""Pure-stdlib multi-team resource-utilization heatmap + allocation bar SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-gantt-heat"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "text": "#0f172a",
        "muted": "#64748b",
        "over": "#dc2626",
        "over_bg": "#fee2e2",
        "bar": "#2563eb",
        "cap_line": "#0f172a",
        "ramp": [(239, 246, 255), (147, 197, 253), (37, 99, 235)],
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "over": "#f87171",
        "over_bg": "#7f1d1d",
        "bar": "#60a5fa",
        "cap_line": "#fbbf24",
        "ramp": [(30, 41, 59), (29, 78, 216), (56, 189, 248)],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_utilization_matrix",
        "description": "Compute per-team per-period utilization %, headroom, and overallocation flags.",
        "inputSchema": {
            "type": "object",
            "properties": {"periods": {"type": "array"}, "teams": {"type": "array"}},
            "required": ["periods", "teams"],
        },
    },
    {
        "name": "find_overallocations",
        "description": "Return all overloaded (team, period) cells ranked by excess load.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "periods": {"type": "array"},
                "teams": {"type": "array"},
                "threshold_pct": {"type": "number"},
            },
            "required": ["periods", "teams"],
        },
    },
    {
        "name": "suggest_load_rebalance",
        "description": "Recommend shifting excess load from overloaded teams to underutilized peers per period.",
        "inputSchema": {
            "type": "object",
            "properties": {"periods": {"type": "array"}, "teams": {"type": "array"}},
            "required": ["periods", "teams"],
        },
    },
    {
        "name": "render_resource_heat_svg",
        "description": "Render an accessible dark/light team utilization heatmap with bottom capacity bar strip.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "periods": {"type": "array"},
                "teams": {"type": "array"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["periods", "teams"],
        },
    },
    {
        "name": "export_utilization_markdown",
        "description": "Export utilization percentage matrix as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {"periods": {"type": "array"}, "teams": {"type": "array"}},
            "required": ["periods", "teams"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _lerp_rgb(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    u = max(0.0, min(1.0, t))
    return (
        int(round(c1[0] + (c2[0] - c1[0]) * u)),
        int(round(c1[1] + (c2[1] - c1[1]) * u)),
        int(round(c1[2] + (c2[2] - c1[2]) * u)),
    )


def _rgb_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def _contrast_text(rgb: tuple[int, int, int]) -> str:
    lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    return "#0f172a" if lum > 142 else "#f8fafc"


def _normalize(periods: list[Any], teams: list[Any]) -> tuple[list[str], list[dict[str, Any]]]:
    if not isinstance(periods, list) or not periods:
        raise ValueError("periods must be a non-empty list")
    if not isinstance(teams, list) or not teams:
        raise ValueError("teams must be a non-empty list")
    p_lbls = [str(p).strip() or f"P{i + 1}" for i, p in enumerate(periods)]
    n_p = len(p_lbls)
    norm_t = []
    for idx, raw in enumerate(teams):
        if not isinstance(raw, dict):
            raise ValueError(f"teams[{idx}] must be an object")
        name = str(raw.get("name") or f"Team {idx + 1}").strip()
        cap = float(raw.get("capacity", 0.0))
        alloc = raw.get("alloc")
        if not math.isfinite(cap) or cap <= 0:
            raise ValueError(f"Team {name!r} capacity must be positive")
        if not isinstance(alloc, list) or len(alloc) != n_p:
            raise ValueError(f"Team {name!r} alloc must match periods length ({n_p})")
        vals = [float(v) for v in alloc]
        if any((not math.isfinite(v) or v < 0) for v in vals):
            raise ValueError(f"Team {name!r} alloc values must be non-negative")
        norm_t.append({"name": name, "capacity": cap, "alloc": vals})
    return p_lbls, norm_t


def compute_utilization_matrix(periods: list[Any], teams: list[Any]) -> dict[str, Any]:
    """Compute per-team per-period utilization %, headroom, and overload flags."""
    p_lbls, norm_t = _normalize(periods, teams)
    rows = []
    total_cap = sum(t["capacity"] for t in norm_t)
    period_totals = [0.0] * len(p_lbls)

    for t in norm_t:
        cells = []
        for pi, v in enumerate(t["alloc"]):
            period_totals[pi] += v
            pct = (v / t["capacity"]) * 100.0
            cells.append({
                "period": p_lbls[pi],
                "alloc": round(v, 2),
                "capacity": round(t["capacity"], 2),
                "util_pct": round(pct, 1),
                "headroom": round(t["capacity"] - v, 2),
                "overallocated": v > t["capacity"],
            })
        avg_pct = sum(c["util_pct"] for c in cells) / len(cells)
        rows.append({"team": t["name"], "capacity": round(t["capacity"], 2), "avg_util_pct": round(avg_pct, 1), "cells": cells})

    return {
        "periods": p_lbls,
        "team_count": len(rows),
        "total_capacity": round(total_cap, 2),
        "period_totals": [round(x, 2) for x in period_totals],
        "rows": rows,
    }


def find_overallocations(
    periods: list[Any],
    teams: list[Any],
    threshold_pct: float = 100.0,
) -> dict[str, Any]:
    """Return overloaded team-period cells ranked by severity."""
    mat = compute_utilization_matrix(periods, teams)
    th = float(threshold_pct)
    alerts = []
    for r in mat["rows"]:
        for c in r["cells"]:
            if c["util_pct"] > th:
                alerts.append({
                    "team": r["team"],
                    "period": c["period"],
                    "util_pct": c["util_pct"],
                    "excess": round(c["alloc"] - c["capacity"], 2),
                })
    alerts.sort(key=lambda a: (-a["util_pct"], a["team"], a["period"]))
    return {
        "threshold_pct": th,
        "overallocation_count": len(alerts),
        "peak_alert": alerts[0] if alerts else None,
        "alerts": alerts,
    }


def suggest_load_rebalance(periods: list[Any], teams: list[Any]) -> dict[str, Any]:
    """Recommend greedy load transfers per period from overloaded to underutilized teams."""
    p_lbls, norm_t = _normalize(periods, teams)
    suggestions = []
    for pi, pl in enumerate(p_lbls):
        over = [(t["name"], t["alloc"][pi] - t["capacity"]) for t in norm_t if t["alloc"][pi] > t["capacity"]]
        under = [(t["name"], t["capacity"] - t["alloc"][pi]) for t in norm_t if t["alloc"][pi] < t["capacity"]]
        over.sort(key=lambda kv: -kv[1])
        under.sort(key=lambda kv: -kv[1])
        oi, ui = 0, 0
        while oi < len(over) and ui < len(under):
            src, excess = over[oi]
            dst, free = under[ui]
            move = min(excess, free)
            if move > 1e-6:
                suggestions.append({"period": pl, "from_team": src, "to_team": dst, "shift_units": round(move, 2)})
            over[oi] = (src, excess - move)
            under[ui] = (dst, free - move)
            if over[oi][1] <= 1e-6:
                oi += 1
            if under[ui][1] <= 1e-6:
                ui += 1
    return {"suggestion_count": len(suggestions), "suggestions": suggestions}


def export_utilization_markdown(periods: list[Any], teams: list[Any]) -> dict[str, Any]:
    """Export utilization percentage matrix as Markdown."""
    mat = compute_utilization_matrix(periods, teams)
    md = ["| Team | Cap | " + " | ".join(mat["periods"]) + " | Avg |", "| --- | ---: | " + " | ".join("---:" for _ in mat["periods"]) + " | ---: |"]
    for r in mat["rows"]:
        vals = " | ".join(f"{c['util_pct']:.0f}%" + ("!" if c["overallocated"] else "") for c in r["cells"])
        md.append(f"| {r['team']} | {r['capacity']:g} | {vals} | {r['avg_util_pct']:.0f}% |")
    return {"team_count": mat["team_count"], "markdown": "\n".join(md)}


def render_resource_heat_svg(
    periods: list[Any],
    teams: list[Any],
    title: str = "Resource Utilization Heatmap",
    theme: str = "light",
    width: int = 740,
    height: int = 420,
) -> dict[str, Any]:
    """Render an accessible dark/light utilization heatmap + capacity bar strip SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    mat = compute_utilization_matrix(periods, teams)
    ov = find_overallocations(periods, teams, threshold_pct=100.0)
    p_lbls = mat["periods"]
    rows = mat["rows"]
    n_p, n_t = len(p_lbls), len(rows)

    w = max(460, int(width))
    left, right, top = 128.0, 42.0, 74.0
    bar_strip_h = 88.0
    cell_h = max(30.0, min(46.0, (max(320, int(height)) - top - bar_strip_h - 48.0) / n_t))
    heat_h = cell_h * n_t
    h = int(top + heat_h + 26.0 + bar_strip_h + 28.0)
    plot_w = w - left - right
    cell_w = plot_w / n_p

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="gh-title gh-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="gh-title">{_esc(title)}</title>',
        f'<desc id="gh-desc">Resource heatmap for {n_t} teams across {n_p} periods with {ov["overallocation_count"]} overallocations.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{n_t} teams | {n_p} periods | total cap: {mat["total_capacity"]:g} | overloaded cells: {ov["overallocation_count"]}</text>',
    ]

    for pi, pl in enumerate(p_lbls):
        cx = left + (pi + 0.5) * cell_w
        parts.append(f'<text x="{cx:.1f}" y="{top - 10:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="10" font-weight="600">{_esc(pl)}</text>')

    ramp = th["ramp"]
    for ri, r in enumerate(rows):
        y = top + ri * cell_h
        lbl = r["team"] if len(r["team"]) <= 15 else r["team"][:14] + "…"
        parts.append(f'<text x="{left - 10:.1f}" y="{y + cell_h * 0.5 + 3.5:.1f}" text-anchor="end" fill="{th["text"]}" font-size="10.5" font-weight="600">{_esc(lbl)}</text>')
        for pi, c in enumerate(r["cells"]):
            x = left + pi * cell_w
            if c["overallocated"]:
                fill = th["over_bg"]
                stroke = th["over"]
                sw = "2.2"
                txt_col = th["over"] if t_key == "light" else "#fecaca"
            else:
                u = max(0.0, min(1.0, c["util_pct"] / 100.0))
                rgb = _lerp_rgb(ramp[0], ramp[1], u * 2.0) if u < 0.5 else _lerp_rgb(ramp[1], ramp[2], (u - 0.5) * 2.0)
                fill = _rgb_hex(rgb)
                stroke = th["grid"]
                sw = "1.0"
                txt_col = _contrast_text(rgb)
            tip = f"{r['team']} @ {c['period']}: {c['alloc']:g}/{c['capacity']:g} ({c['util_pct']:.0f}%)"
            parts.append(f'<rect x="{x + 2:.1f}" y="{y + 2:.1f}" width="{cell_w - 4:.1f}" height="{cell_h - 4:.1f}" rx="4" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"><title>{_esc(tip)}</title></rect>')
            parts.append(f'<text x="{x + cell_w * 0.5:.1f}" y="{y + cell_h * 0.5 + 4:.1f}" text-anchor="middle" fill="{txt_col}" font-size="10.5" font-weight="600">{c["util_pct"]:.0f}%</text>')

    # Bottom aggregate allocation-vs-capacity bar strip
    bar_top = top + heat_h + 26.0
    bar_base = bar_top + bar_strip_h - 14.0
    bar_max_h = bar_strip_h - 22.0
    max_tot = max(mat["total_capacity"], max(mat["period_totals"])) * 1.1
    parts.append(f'<text x="{left - 10:.1f}" y="{bar_base - bar_max_h * 0.5:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="9.5">Total Load</text>')
    cap_y = bar_base - (mat["total_capacity"] / max_tot) * bar_max_h
    for pi, tot in enumerate(mat["period_totals"]):
        cx = left + (pi + 0.5) * cell_w
        bw = max(10.0, cell_w * 0.54)
        bh = (tot / max_tot) * bar_max_h
        col = th["over"] if tot > mat["total_capacity"] else th["bar"]
        parts.append(f'<rect x="{cx - bw * 0.5:.1f}" y="{bar_base - bh:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="2" fill="{col}" fill-opacity="0.82"><title>{_esc(p_lbls[pi])}: {tot:g}/{mat["total_capacity"]:g}</title></rect>')
    parts.append(f'<line x1="{left:.1f}" y1="{cap_y:.1f}" x2="{left + plot_w:.1f}" y2="{cap_y:.1f}" stroke="{th["cap_line"]}" stroke-width="1.4" stroke-dasharray="5 3"/>')
    parts.append(f'<text x="{left + plot_w + 4:.1f}" y="{cap_y + 3:.1f}" fill="{th["muted"]}" font-size="8.5">cap</text>')
    parts.append("</svg>")
    return {
        "team_count": n_t,
        "period_count": n_p,
        "overallocation_count": ov["overallocation_count"],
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
        if name == "compute_utilization_matrix":
            res = compute_utilization_matrix(payload["periods"], payload["teams"])
        elif name == "find_overallocations":
            res = find_overallocations(
                payload["periods"], payload["teams"], threshold_pct=float(payload.get("threshold_pct", 100.0))
            )
        elif name == "suggest_load_rebalance":
            res = suggest_load_rebalance(payload["periods"], payload["teams"])
        elif name == "render_resource_heat_svg":
            res = render_resource_heat_svg(
                payload["periods"], payload["teams"],
                title=str(payload.get("title", "Resource Utilization Heatmap")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 740)), height=int(payload.get("height", 420)),
            )
        elif name == "export_utilization_markdown":
            res = export_utilization_markdown(payload["periods"], payload["teams"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Resource utilization heatmap SVG generator")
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
