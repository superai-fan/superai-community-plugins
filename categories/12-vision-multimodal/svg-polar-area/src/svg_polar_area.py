"""Pure-stdlib Nightingale rose / polar-area radial sector chart SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-polar-area"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "stroke": "#ffffff",
        "text": "#0f172a",
        "muted": "#64748b",
        "palette": ["#2563eb", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777", "#65a30d", "#dc2626"],
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "stroke": "#0f172a",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "palette": ["#60a5fa", "#34d399", "#fbbf24", "#a78bfa", "#22d3ee", "#f472b6", "#a3e635", "#f87171"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_polar_sectors",
        "description": "Compute equal-angle radial sector angles, scaled radii (area or linear), and share percentages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": ["object", "array"]},
                "scale": {"type": "string", "enum": ["area", "linear"]},
            },
            "required": ["items"],
        },
    },
    {
        "name": "summarize_polar_balance",
        "description": "Summarize dominant sector, min/max ratio, and normalized concentration index.",
        "inputSchema": {
            "type": "object",
            "properties": {"items": {"type": ["object", "array"]}},
            "required": ["items"],
        },
    },
    {
        "name": "compare_polar_series",
        "description": "Compare two equal-label polar series and report deltas and biggest shifts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": ["object", "array"]},
                "current": {"type": ["object", "array"]},
            },
            "required": ["baseline", "current"],
        },
    },
    {
        "name": "render_polar_svg",
        "description": "Render an accessible dark/light Nightingale rose / polar-area chart SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": ["object", "array"]},
                "scale": {"type": "string", "enum": ["area", "linear"]},
                "inner_ratio": {"type": "number"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "export_polar_markdown",
        "description": "Export polar sector metrics as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": ["object", "array"]},
                "scale": {"type": "string", "enum": ["area", "linear"]},
            },
            "required": ["items"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_num(val: float) -> str:
    if abs(val) >= 100:
        return f"{val:.0f}"
    return f"{val:.2f}".rstrip("0").rstrip(".") or "0"


def _normalize_items(items: Any) -> list[tuple[str, float]]:
    pairs: list[tuple[str, float]] = []
    if isinstance(items, dict):
        for k, v in items.items():
            lbl, val = str(k).strip(), float(v)
            if not lbl or not math.isfinite(val) or val < 0:
                raise ValueError(f"Invalid item {k!r}: label must be non-empty and value non-negative")
            pairs.append((lbl, val))
    elif isinstance(items, list):
        for idx, raw in enumerate(items):
            if isinstance(raw, dict) and "label" in raw and "value" in raw:
                lbl, val = str(raw["label"]).strip(), float(raw["value"])
            elif isinstance(raw, (list, tuple)) and len(raw) >= 2:
                lbl, val = str(raw[0]).strip(), float(raw[1])
            else:
                raise ValueError(f"items[{idx}] must be [label, value] or object with label/value")
            if not lbl or not math.isfinite(val) or val < 0:
                raise ValueError(f"items[{idx}] has invalid label or negative value")
            pairs.append((lbl, val))
    else:
        raise ValueError("items must be an object or array of [label, value] pairs")
    if len(pairs) < 2:
        raise ValueError("items must contain at least 2 sectors")
    return pairs


def compute_polar_sectors(items: Any, scale: str = "area") -> dict[str, Any]:
    """Compute equal-angle sectors with area-proportional or linear radius ratios."""
    s_key = (scale or "area").strip().lower()
    if s_key not in {"area", "linear"}:
        raise ValueError("scale must be 'area' or 'linear'")
    pairs = _normalize_items(items)
    total = sum(v for _, v in pairs)
    max_v = max(v for _, v in pairs)
    if total <= 0 or max_v <= 0:
        raise ValueError("At least one sector value must be positive")
    n = len(pairs)
    angle_step = 360.0 / n
    sectors = []
    for i, (lbl, val) in enumerate(pairs):
        a0 = -90.0 + i * angle_step
        a1 = a0 + angle_step
        r_ratio = math.sqrt(val / max_v) if s_key == "area" else (val / max_v)
        sectors.append({
            "index": i,
            "label": lbl,
            "value": round(val, 4),
            "share_pct": round((val / total) * 100.0, 2),
            "radius_ratio": round(r_ratio, 4),
            "start_deg": round(a0, 2),
            "end_deg": round(a1, 2),
            "mid_deg": round((a0 + a1) * 0.5, 2),
        })
    return {"scale": s_key, "sector_count": n, "total": round(total, 4), "max_value": round(max_v, 4), "sectors": sectors}


def summarize_polar_balance(items: Any) -> dict[str, Any]:
    """Summarize dominant sector, spread ratio, and normalized concentration."""
    data = compute_polar_sectors(items, scale="area")
    secs = data["sectors"]
    n = len(secs)
    top = max(secs, key=lambda s: s["value"])
    low = min(secs, key=lambda s: s["value"])
    hhi = sum((s["share_pct"] / 100.0) ** 2 for s in secs)
    norm_conc = (hhi - 1.0 / n) / (1.0 - 1.0 / n) if n > 1 else 1.0
    ratio = (top["value"] / low["value"]) if low["value"] > 0 else None
    return {
        "sector_count": n,
        "total": data["total"],
        "dominant_sector": top["label"],
        "dominant_value": top["value"],
        "weakest_sector": low["label"],
        "weakest_value": low["value"],
        "max_min_ratio": round(ratio, 3) if ratio is not None else None,
        "concentration_index": round(max(0.0, min(1.0, norm_conc)), 4),
    }


def compare_polar_series(baseline: Any, current: Any) -> dict[str, Any]:
    """Compare two equal-label polar series."""
    b_map = dict(_normalize_items(baseline))
    c_map = dict(_normalize_items(current))
    if set(b_map.keys()) != set(c_map.keys()):
        raise ValueError("baseline and current must share the same sector labels")
    changes = []
    for lbl in b_map:
        bv, cv = b_map[lbl], c_map[lbl]
        delta = cv - bv
        pct = ((delta / bv) * 100.0) if bv > 0 else None
        changes.append({
            "label": lbl,
            "baseline": round(bv, 4),
            "current": round(cv, 4),
            "delta": round(delta, 4),
            "delta_pct": round(pct, 2) if pct is not None else None,
        })
    biggest_gain = max(changes, key=lambda c: c["delta"])["label"]
    biggest_drop = min(changes, key=lambda c: c["delta"])["label"]
    return {
        "baseline_total": round(sum(b_map.values()), 4),
        "current_total": round(sum(c_map.values()), 4),
        "biggest_gain": biggest_gain,
        "biggest_drop": biggest_drop,
        "changes": changes,
    }


def export_polar_markdown(items: Any, scale: str = "area") -> dict[str, Any]:
    """Export polar sector metrics as a Markdown table."""
    data = compute_polar_sectors(items, scale=scale)
    lines = ["| Sector | Value | Share | Radius Ratio |", "| --- | ---: | ---: | ---: |"]
    for s in data["sectors"]:
        lines.append(f"| {s['label']} | {_fmt_num(s['value'])} | {s['share_pct']:.2f}% | {s['radius_ratio']:.3f} |")
    return {"total": data["total"], "markdown": "\n".join(lines)}


def _sector_path(cx: float, cy: float, r_in: float, r_out: float, a0_deg: float, a1_deg: float) -> str:
    a0, a1 = math.radians(a0_deg), math.radians(a1_deg)
    large = 1 if (a1_deg - a0_deg) > 180.0 else 0
    x1, y1 = cx + r_out * math.cos(a0), cy + r_out * math.sin(a0)
    x2, y2 = cx + r_out * math.cos(a1), cy + r_out * math.sin(a1)
    if r_in <= 0.1:
        return f"M{cx:.2f} {cy:.2f} L{x1:.2f} {y1:.2f} A{r_out:.2f} {r_out:.2f} 0 {large} 1 {x2:.2f} {y2:.2f} Z"
    x3, y3 = cx + r_in * math.cos(a1), cy + r_in * math.sin(a1)
    x4, y4 = cx + r_in * math.cos(a0), cy + r_in * math.sin(a0)
    return (
        f"M{x1:.2f} {y1:.2f} A{r_out:.2f} {r_out:.2f} 0 {large} 1 {x2:.2f} {y2:.2f} "
        f"L{x3:.2f} {y3:.2f} A{r_in:.2f} {r_in:.2f} 0 {large} 0 {x4:.2f} {y4:.2f} Z"
    )


def render_polar_svg(
    items: Any,
    scale: str = "area",
    inner_ratio: float = 0.14,
    title: str = "Nightingale Rose Chart",
    theme: str = "light",
    width: int = 620,
    height: int = 500,
) -> dict[str, Any]:
    """Render an accessible dark/light Nightingale rose polar-area SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    data = compute_polar_sectors(items, scale=scale)
    ir_frac = max(0.0, min(0.5, float(inner_ratio)))
    w, h = max(380, int(width)), max(340, int(height))
    cx, cy = w * 0.5, h * 0.54
    max_r = min(w, h) * 0.34
    inner_r = max_r * ir_frac

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="pa-title pa-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="pa-title">{_esc(title)}</title>',
        f'<desc id="pa-desc">Polar area chart with {data["sector_count"]} sectors totaling {data["total"]} using {data["scale"]} scaling.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{data["sector_count"]} sectors | total: {_fmt_num(data["total"])} | scale: {data["scale"]}</text>',
    ]

    # Concentric grid circles
    for frac in (0.25, 0.5, 0.75, 1.0):
        gr = inner_r + frac * (max_r - inner_r)
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{gr:.1f}" fill="none" stroke="{th["grid"]}" stroke-width="1" stroke-dasharray="3 3"/>')

    # Radial spokes & wedges
    for s in data["sectors"]:
        ang = math.radians(s["start_deg"])
        parts.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{cx + max_r * math.cos(ang):.1f}" y2="{cy + max_r * math.sin(ang):.1f}" stroke="{th["grid"]}" stroke-width="0.9"/>')
        r_out = inner_r + s["radius_ratio"] * (max_r - inner_r)
        col = th["palette"][s["index"] % len(th["palette"])]
        d_attr = _sector_path(cx, cy, inner_r, r_out, s["start_deg"], s["end_deg"])
        tip = f"{s['label']}: {_fmt_num(s['value'])} ({s['share_pct']:.1f}%)"
        parts.append(f'<path d="{d_attr}" fill="{col}" fill-opacity="0.86" stroke="{th["stroke"]}" stroke-width="1.6"><title>{_esc(tip)}</title></path>')
        # Outer label
        mid_rad = math.radians(s["mid_deg"])
        lr = max_r + 18.0
        lx = cx + lr * math.cos(mid_rad)
        ly = cy + lr * math.sin(mid_rad)
        anchor = "middle"
        if math.cos(mid_rad) > 0.25:
            anchor = "start"
        elif math.cos(mid_rad) < -0.25:
            anchor = "end"
        parts.append(f'<text x="{lx:.1f}" y="{ly + 3.5:.1f}" text-anchor="{anchor}" fill="{th["text"]}" font-size="10.5" font-weight="600">{_esc(s["label"])}</text>')
        parts.append(f'<text x="{lx:.1f}" y="{ly + 15:.1f}" text-anchor="{anchor}" fill="{th["muted"]}" font-size="9">{_fmt_num(s["value"])}</text>')

    parts.append("</svg>")
    return {
        "sector_count": data["sector_count"],
        "total": data["total"],
        "scale": data["scale"],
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
        if name == "compute_polar_sectors":
            res = compute_polar_sectors(payload["items"], scale=str(payload.get("scale", "area")))
        elif name == "summarize_polar_balance":
            res = summarize_polar_balance(payload["items"])
        elif name == "compare_polar_series":
            res = compare_polar_series(payload["baseline"], payload["current"])
        elif name == "render_polar_svg":
            res = render_polar_svg(
                payload["items"],
                scale=str(payload.get("scale", "area")),
                inner_ratio=float(payload.get("inner_ratio", 0.14)),
                title=str(payload.get("title", "Nightingale Rose Chart")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 620)), height=int(payload.get("height", 500)),
            )
        elif name == "export_polar_markdown":
            res = export_polar_markdown(payload["items"], scale=str(payload.get("scale", "area")))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Nightingale rose polar-area SVG generator")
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
