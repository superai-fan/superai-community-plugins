"""Pure-stdlib Stephen Few KPI bullet-graph and radial-gauge SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-bullet-gauge"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "text": "#0f172a",
        "muted": "#64748b",
        "bar": "#1e293b",
        "marker": "#dc2626",
        "bands": ["#cbd5e1", "#e2e8f0", "#f1f5f9"],
        "gauge_bands": ["#ef4444", "#f59e0b", "#10b981"],
    },
    "dark": {
        "bg": "#0f172a",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "bar": "#60a5fa",
        "marker": "#f87171",
        "bands": ["#334155", "#475569", "#64748b"],
        "gauge_bands": ["#f87171", "#fbbf24", "#34d399"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_kpi_status",
        "description": "Evaluate an actual KPI value against qualitative bands [poor, satisfactory, good] and target.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "label": {"type": "string"},
                "actual": {"type": "number"},
                "target": {"type": "number"},
                "ranges": {"type": "array", "items": {"type": "number"}},
                "unit": {"type": "string"},
            },
            "required": ["label", "actual", "target", "ranges"],
        },
    },
    {
        "name": "batch_evaluate_kpis",
        "description": "Evaluate multiple KPI specs and summarize counts per qualitative band.",
        "inputSchema": {
            "type": "object",
            "properties": {"kpis": {"type": "array", "items": {"type": "object"}}},
            "required": ["kpis"],
        },
    },
    {
        "name": "render_bullet_svg",
        "description": "Render an accessible dark/light Stephen Few horizontal bullet-graph SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "label": {"type": "string"},
                "actual": {"type": "number"},
                "target": {"type": "number"},
                "ranges": {"type": "array", "items": {"type": "number"}},
                "unit": {"type": "string"},
                "subtitle": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
            },
            "required": ["label", "actual", "target", "ranges"],
        },
    },
    {
        "name": "render_radial_gauge_svg",
        "description": "Render an accessible dark/light semicircular radial-gauge SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "label": {"type": "string"},
                "actual": {"type": "number"},
                "target": {"type": "number"},
                "ranges": {"type": "array", "items": {"type": "number"}},
                "unit": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "size": {"type": "integer"},
            },
            "required": ["label", "actual", "target", "ranges"],
        },
    },
    {
        "name": "render_kpi_strip_svg",
        "description": "Render a stacked multi-row KPI bullet-graph strip SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kpis": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
            },
            "required": ["kpis"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt(v: float, unit: str = "") -> str:
    s = str(int(round(v))) if abs(v - round(v)) < 1e-9 else f"{v:.2f}".rstrip("0").rstrip(".")
    return f"{s}{unit}" if unit else s


def evaluate_kpi_status(
    label: str,
    actual: float,
    target: float,
    ranges: list[float],
    unit: str = "",
) -> dict[str, Any]:
    """Evaluate actual KPI value against three ascending band limits."""
    if not isinstance(ranges, list) or len(ranges) != 3:
        raise ValueError("ranges must be a list of exactly 3 ascending numbers [poor, satisfactory, good]")
    r0, r1, r2 = (float(x) for x in ranges)
    if not (r0 < r1 < r2):
        raise ValueError("ranges must be strictly ascending")
    act, tgt = float(actual), float(target)
    if not (math.isfinite(act) and math.isfinite(tgt)):
        raise ValueError("actual and target must be finite numbers")
    if act < r0:
        status = "poor"
    elif act < r1:
        status = "satisfactory"
    else:
        status = "good"
    delta = act - tgt
    attainment = round((act / tgt) * 100.0, 2) if abs(tgt) > 1e-12 else 0.0
    return {
        "label": str(label),
        "actual": act,
        "target": tgt,
        "ranges": [r0, r1, r2],
        "unit": str(unit),
        "status": status,
        "on_target": act >= tgt,
        "delta": round(delta, 4),
        "attainment_pct": attainment,
    }


def batch_evaluate_kpis(kpis: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate multiple KPI definitions and summarize status counts."""
    if not isinstance(kpis, list) or not kpis:
        raise ValueError("kpis must be a non-empty list")
    results = [
        evaluate_kpi_status(k["label"], k["actual"], k["target"], k["ranges"], unit=str(k.get("unit", "")))
        for k in kpis
    ]
    counts = {"poor": 0, "satisfactory": 0, "good": 0}
    for r in results:
        counts[r["status"]] += 1
    return {
        "total": len(results),
        "on_target_count": sum(1 for r in results if r["on_target"]),
        "band_counts": counts,
        "kpis": results,
    }


def _bullet_group(
    ev: dict[str, Any],
    subtitle: str,
    x_label: float,
    x_bar: float,
    bar_w: float,
    y_top: float,
    th: dict[str, Any],
) -> list[str]:
    r0, r1, r2 = ev["ranges"]
    max_scale = max(r2, ev["actual"], ev["target"])
    sx = lambda v: x_bar + max(0.0, min(bar_w, (v / max(max_scale, 1e-9)) * bar_w))
    bar_h = 28.0
    parts = [
        f'<text x="{x_label:.1f}" y="{y_top + 13:.1f}" fill="{th["text"]}" font-size="12.5" font-weight="600">{_esc(ev["label"])}</text>',
    ]
    if subtitle:
        parts.append(f'<text x="{x_label:.1f}" y="{y_top + 27:.1f}" fill="{th["muted"]}" font-size="10">{_esc(subtitle)}</text>')
    # Qualitative background bands
    parts.append(f'<rect x="{x_bar:.1f}" y="{y_top:.1f}" width="{sx(r2) - x_bar:.1f}" height="{bar_h}" fill="{th["bands"][2]}"/>')
    parts.append(f'<rect x="{x_bar:.1f}" y="{y_top:.1f}" width="{sx(r1) - x_bar:.1f}" height="{bar_h}" fill="{th["bands"][1]}"/>')
    parts.append(f'<rect x="{x_bar:.1f}" y="{y_top:.1f}" width="{sx(r0) - x_bar:.1f}" height="{bar_h}" fill="{th["bands"][0]}"/>')
    tip = f"{ev['label']}: {_fmt(ev['actual'], ev['unit'])} vs target {_fmt(ev['target'], ev['unit'])} ({ev['status']})"
    act_w = max(2.0, sx(ev["actual"]) - x_bar)
    parts.append(f'<rect x="{x_bar:.1f}" y="{y_top + 8:.1f}" width="{act_w:.1f}" height="12" fill="{th["bar"]}"><title>{_esc(tip)}</title></rect>')
    tx = sx(ev["target"])
    parts.append(f'<line x1="{tx:.1f}" y1="{y_top + 3:.1f}" x2="{tx:.1f}" y2="{y_top + bar_h - 3:.1f}" stroke="{th["marker"]}" stroke-width="2.6"/>')
    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        tv = max_scale * frac
        px = x_bar + frac * bar_w
        parts.append(f'<line x1="{px:.1f}" y1="{y_top + bar_h:.1f}" x2="{px:.1f}" y2="{y_top + bar_h + 4:.1f}" stroke="{th["muted"]}"/>')
        parts.append(f'<text x="{px:.1f}" y="{y_top + bar_h + 15:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="9.5">{_fmt(tv)}</text>')
    return parts


def render_bullet_svg(
    label: str,
    actual: float,
    target: float,
    ranges: list[float],
    unit: str = "",
    subtitle: str = "",
    theme: str = "light",
    width: int = 560,
) -> dict[str, Any]:
    """Render a single accessible horizontal Stephen Few bullet-graph SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    ev = evaluate_kpi_status(label, actual, target, ranges, unit=unit)
    w = max(360, int(width))
    h = 78
    x_bar = 132.0
    bar_w = w - x_bar - 28.0
    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{_esc(label)} bullet graph" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title>{_esc(label)}: {_fmt(ev["actual"], unit)} ({ev["status"]})</title>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
    ]
    sub = subtitle or f"{_fmt(ev['actual'], unit)} / {_fmt(ev['target'], unit)}"
    parts.extend(_bullet_group(ev, sub, 16.0, x_bar, bar_w, 16.0, th))
    parts.append("</svg>")
    return {"status": ev["status"], "attainment_pct": ev["attainment_pct"], "width": w, "height": h, "accessible": True, "svg": "\n".join(parts)}


def _arc_path(cx: float, cy: float, r: float, a_start: float, a_end: float) -> str:
    x1, y1 = cx + r * math.cos(a_start), cy + r * math.sin(a_start)
    x2, y2 = cx + r * math.cos(a_end), cy + r * math.sin(a_end)
    large = 1 if abs(a_end - a_start) > math.pi else 0
    return f"M {x1:.2f} {y1:.2f} A {r:.2f} {r:.2f} 0 {large} 1 {x2:.2f} {y2:.2f}"


def render_radial_gauge_svg(
    label: str,
    actual: float,
    target: float,
    ranges: list[float],
    unit: str = "",
    theme: str = "light",
    size: int = 280,
) -> dict[str, Any]:
    """Render an accessible semicircular radial-gauge SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    ev = evaluate_kpi_status(label, actual, target, ranges, unit=unit)
    r0, r1, r2 = ev["ranges"]
    w = max(200, int(size))
    h = int(w * 0.68)
    cx, cy = w / 2.0, h - 34.0
    rad = w * 0.36
    max_val = max(r2, ev["actual"], ev["target"])

    def angle_for(v: float) -> float:
        frac = max(0.0, min(1.0, v / max(max_val, 1e-9)))
        return math.pi + frac * math.pi

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{_esc(label)} radial gauge" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title>{_esc(label)}: {_fmt(ev["actual"], unit)} ({ev["status"]})</title>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<path d="{_arc_path(cx, cy, rad, angle_for(0), angle_for(r0))}" fill="none" stroke="{th["gauge_bands"][0]}" stroke-width="18" stroke-linecap="butt"/>',
        f'<path d="{_arc_path(cx, cy, rad, angle_for(r0), angle_for(r1))}" fill="none" stroke="{th["gauge_bands"][1]}" stroke-width="18" stroke-linecap="butt"/>',
        f'<path d="{_arc_path(cx, cy, rad, angle_for(r1), angle_for(r2))}" fill="none" stroke="{th["gauge_bands"][2]}" stroke-width="18" stroke-linecap="butt"/>',
    ]
    t_ang = angle_for(ev["target"])
    tx1, ty1 = cx + (rad - 14) * math.cos(t_ang), cy + (rad - 14) * math.sin(t_ang)
    tx2, ty2 = cx + (rad + 14) * math.cos(t_ang), cy + (rad + 14) * math.sin(t_ang)
    parts.append(f'<line x1="{tx1:.1f}" y1="{ty1:.1f}" x2="{tx2:.1f}" y2="{ty2:.1f}" stroke="{th["text"]}" stroke-width="3"/>')

    n_ang = angle_for(ev["actual"])
    nx, ny = cx + (rad - 8) * math.cos(n_ang), cy + (rad - 8) * math.sin(n_ang)
    parts.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{nx:.1f}" y2="{ny:.1f}" stroke="{th["text"]}" stroke-width="3" stroke-linecap="round"/>')
    parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="6" fill="{th["text"]}"/>')
    parts.append(f'<text x="{cx:.1f}" y="{cy - 20:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="22" font-weight="700">{_esc(_fmt(ev["actual"], unit))}</text>')
    parts.append(f'<text x="{cx:.1f}" y="{cy + 20:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="12">{_esc(label)} ({ev["status"]})</text>')
    parts.append("</svg>")
    return {"status": ev["status"], "attainment_pct": ev["attainment_pct"], "width": w, "height": h, "accessible": True, "svg": "\n".join(parts)}


def render_kpi_strip_svg(
    kpis: list[dict[str, Any]],
    title: str = "KPI Performance Strip",
    theme: str = "light",
    width: int = 620,
) -> dict[str, Any]:
    """Render a stacked multi-row KPI bullet-graph strip SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    batch = batch_evaluate_kpis(kpis)
    w = max(400, int(width))
    row_h = 64
    top = 52
    h = top + len(batch["kpis"]) * row_h + 16
    x_bar = 148.0
    bar_w = w - x_bar - 28.0
    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{_esc(title)}" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title>{_esc(title)}</title>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="16" y="30" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
    ]
    for i, ev in enumerate(batch["kpis"]):
        sub = f"{_fmt(ev['actual'], ev['unit'])} / {_fmt(ev['target'], ev['unit'])}"
        parts.extend(_bullet_group(ev, sub, 16.0, x_bar, bar_w, top + i * row_h, th))
    parts.append("</svg>")
    return {"total": batch["total"], "band_counts": batch["band_counts"], "width": w, "height": h, "accessible": True, "svg": "\n".join(parts)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "evaluate_kpi_status":
            res = evaluate_kpi_status(payload["label"], payload["actual"], payload["target"], payload["ranges"], unit=str(payload.get("unit", "")))
        elif name == "batch_evaluate_kpis":
            res = batch_evaluate_kpis(payload["kpis"])
        elif name == "render_bullet_svg":
            res = render_bullet_svg(
                payload["label"], payload["actual"], payload["target"], payload["ranges"],
                unit=str(payload.get("unit", "")), subtitle=str(payload.get("subtitle", "")),
                theme=str(payload.get("theme", "light")), width=int(payload.get("width", 560)),
            )
        elif name == "render_radial_gauge_svg":
            res = render_radial_gauge_svg(
                payload["label"], payload["actual"], payload["target"], payload["ranges"],
                unit=str(payload.get("unit", "")), theme=str(payload.get("theme", "light")),
                size=int(payload.get("size", 280)),
            )
        elif name == "render_kpi_strip_svg":
            res = render_kpi_strip_svg(
                payload["kpis"], title=str(payload.get("title", "KPI Performance Strip")),
                theme=str(payload.get("theme", "light")), width=int(payload.get("width", 620)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="KPI bullet and radial gauge SVG generator")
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
