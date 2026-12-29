"""Pure-stdlib ternary simplex 3-component mixture triangle SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-ternary-plot"
_SVG_NS = "http://www.w3.org/2000/svg"
_SQRT3_HALF = math.sqrt(3.0) * 0.5

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "tri_fill": "#f8fafc",
        "grid": "#e2e8f0",
        "border": "#334155",
        "text": "#0f172a",
        "muted": "#64748b",
        "dot_stroke": "#ffffff",
        "palette": ["#2563eb", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777"],
    },
    "dark": {
        "bg": "#0f172a",
        "tri_fill": "#1e293b",
        "grid": "#334155",
        "border": "#cbd5e1",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "dot_stroke": "#0f172a",
        "palette": ["#60a5fa", "#34d399", "#fbbf24", "#a78bfa", "#22d3ee", "#f472b6"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "normalize_barycentric",
        "description": "Normalize 3-component mixture points to sum to 1 and project to equilateral (x, y) coords.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "axes": {"type": "array"},
            },
            "required": ["points"],
        },
    },
    {
        "name": "compute_mixture_centroid",
        "description": "Compute overall and per-group barycentric centroids and dispersion.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "axes": {"type": "array"},
            },
            "required": ["points"],
        },
    },
    {
        "name": "classify_mixture_regions",
        "description": "Classify points into corner-dominant (>50%), binary-edge, or balanced-center zones.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "axes": {"type": "array"},
                "dominance": {"type": "number"},
            },
            "required": ["points"],
        },
    },
    {
        "name": "render_ternary_svg",
        "description": "Render an accessible dark/light ternary simplex scatter and grid SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "axes": {"type": "array"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "show_centroids": {"type": "boolean"},
            },
            "required": ["points"],
        },
    },
    {
        "name": "export_ternary_markdown",
        "description": "Export normalized ternary compositions as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "axes": {"type": "array"},
            },
            "required": ["points"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _bary_to_unit(a: float, b: float, c: float) -> tuple[float, float]:
    """Map barycentric (top=a, left=b, right=c) onto unit equilateral triangle."""
    x = c + 0.5 * a
    y = _SQRT3_HALF * a
    return x, y


def _parse_axes(axes: list[Any] | None) -> list[str]:
    if axes is None:
        return ["Component 1", "Component 2", "Component 3"]
    if not isinstance(axes, list) or len(axes) != 3:
        raise ValueError("axes must contain exactly 3 labels")
    return [str(x).strip() or f"C{i + 1}" for i, x in enumerate(axes)]


def normalize_barycentric(points: list[Any], axes: list[Any] | None = None) -> dict[str, Any]:
    """Normalize 3-component mixture points to sum to 1 and project to equilateral (x, y)."""
    if not isinstance(points, list) or not points:
        raise ValueError("points must be a non-empty list")
    ax = _parse_axes(axes)
    out: list[dict[str, Any]] = []

    for idx, raw in enumerate(points):
        if isinstance(raw, (list, tuple)) and len(raw) >= 3:
            v1, v2, v3 = float(raw[0]), float(raw[1]), float(raw[2])
            lbl = str(raw[3]) if len(raw) >= 4 else f"P{idx + 1}"
            grp = str(raw[4]) if len(raw) >= 5 else "default"
        elif isinstance(raw, dict):
            if "first" in raw and "second" in raw and "third" in raw:
                v1, v2, v3 = float(raw["first"]), float(raw["second"]), float(raw["third"])
            elif "a" in raw and "b" in raw and "c" in raw:
                v1, v2, v3 = float(raw["a"]), float(raw["b"]), float(raw["c"])
            else:
                raise ValueError(f"points[{idx}] requires first/second/third or a/b/c")
            lbl = str(raw.get("label") or f"P{idx + 1}").strip()
            grp = str(raw.get("group") or "default").strip()
        else:
            raise ValueError(f"points[{idx}] must be [v1, v2, v3] or dict")
        if any((not math.isfinite(v) or v < 0) for v in (v1, v2, v3)):
            raise ValueError(f"points[{idx}] components must be non-negative finite numbers")
        total = v1 + v2 + v3
        if total <= 0:
            raise ValueError(f"points[{idx}] component sum must be positive")
        na, nb, nc = v1 / total, v2 / total, v3 / total
        ux, uy = _bary_to_unit(na, nb, nc)
        out.append({
            "index": idx,
            "label": lbl,
            "group": grp,
            "a": round(na, 4),
            "b": round(nb, 4),
            "c": round(nc, 4),
            "x": round(ux, 4),
            "y": round(uy, 4),
        })

    return {"axes": ax, "point_count": len(out), "points": out}


def compute_mixture_centroid(points: list[Any], axes: list[Any] | None = None) -> dict[str, Any]:
    """Compute overall and per-group barycentric centroids and dispersion."""
    norm = normalize_barycentric(points, axes=axes)
    pts = norm["points"]

    def _stats(subset: list[dict[str, Any]]) -> dict[str, Any]:
        n = len(subset)
        ca = sum(p["a"] for p in subset) / n
        cb = sum(p["b"] for p in subset) / n
        cc = sum(p["c"] for p in subset) / n
        cx, cy = _bary_to_unit(ca, cb, cc)
        spread = sum(math.hypot(p["x"] - cx, p["y"] - cy) for p in subset) / n
        return {"count": n, "a": round(ca, 4), "b": round(cb, 4), "c": round(cc, 4), "x": round(cx, 4), "y": round(cy, 4), "mean_radius": round(spread, 4)}

    grouped: dict[str, list[dict[str, Any]]] = {}
    for p in pts:
        grouped.setdefault(p["group"], []).append(p)
    return {
        "axes": norm["axes"],
        "overall": _stats(pts),
        "groups": {g: _stats(v) for g, v in sorted(grouped.items())},
    }


def classify_mixture_regions(
    points: list[Any],
    axes: list[Any] | None = None,
    dominance: float = 0.5,
) -> dict[str, Any]:
    """Classify points as corner-dominant, binary-edge, or balanced-center."""
    norm = normalize_barycentric(points, axes=axes)
    ax = norm["axes"]
    dom = max(0.34, min(0.95, float(dominance)))
    classified = []
    zone_counts: dict[str, int] = {}
    for p in norm["points"]:
        comps = [(p["a"], ax[0]), (p["b"], ax[1]), (p["c"], ax[2])]
        comps.sort(key=lambda kv: -kv[0])
        if comps[0][0] >= dom:
            zone = f"{comps[0][1]}-dominant"
        elif comps[2][0] < 0.08:
            zone = "binary-edge"
        else:
            zone = "balanced-center"
        zone_counts[zone] = zone_counts.get(zone, 0) + 1
        classified.append({"label": p["label"], "zone": zone, "dominant_axis": comps[0][1], "dominant_share": round(comps[0][0] * 100.0, 2)})
    return {"axes": ax, "dominance_threshold": dom, "zone_counts": zone_counts, "points": classified}


def export_ternary_markdown(points: list[Any], axes: list[Any] | None = None) -> dict[str, Any]:
    """Export normalized ternary compositions as Markdown table."""
    norm = normalize_barycentric(points, axes=axes)
    ax = norm["axes"]
    md = [f"| Label | Group | {ax[0]} | {ax[1]} | {ax[2]} |", "| --- | --- | ---: | ---: | ---: |"]
    for p in norm["points"]:
        md.append(f"| {p['label']} | {p['group']} | {p['a']*100:.1f}% | {p['b']*100:.1f}% | {p['c']*100:.1f}% |")
    return {"point_count": norm["point_count"], "markdown": "\n".join(md)}


def render_ternary_svg(
    points: list[Any],
    axes: list[Any] | None = None,
    title: str = "Ternary Simplex Plot",
    theme: str = "light",
    width: int = 620,
    height: int = 500,
    show_centroids: bool = True,
) -> dict[str, Any]:
    """Render an accessible dark/light ternary simplex scatter and grid SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    norm = normalize_barycentric(points, axes=axes)
    cent = compute_mixture_centroid(points, axes=axes)
    ax = norm["axes"]
    w, h = max(420, int(width)), max(360, int(height))

    side = min(w - 180.0, (h - 140.0) / _SQRT3_HALF)
    ox = (w - side) * 0.5 - 32.0
    oy = h - 54.0

    def to_svg(ux: float, uy: float) -> tuple[float, float]:
        return ox + ux * side, oy - uy * side

    top_v = to_svg(*_bary_to_unit(1.0, 0.0, 0.0))
    left_v = to_svg(*_bary_to_unit(0.0, 1.0, 0.0))
    right_v = to_svg(*_bary_to_unit(0.0, 0.0, 1.0))

    groups = sorted({p["group"] for p in norm["points"]})
    g_col = {g: th["palette"][i % len(th["palette"])] for i, g in enumerate(groups)}

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="tn-title tn-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="tn-title">{_esc(title)}</title>',
        f'<desc id="tn-desc">Ternary mixture plot with {norm["point_count"]} points across {_esc(", ".join(ax))}.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{norm["point_count"]} points | {len(groups)} groups | 20% grid steps</text>',
        f'<polygon points="{top_v[0]:.1f},{top_v[1]:.1f} {left_v[0]:.1f},{left_v[1]:.1f} {right_v[0]:.1f},{right_v[1]:.1f}" fill="{th["tri_fill"]}" stroke="{th["border"]}" stroke-width="1.8"/>',
    ]

    # Internal 20% ternary grid lines
    for step in (0.2, 0.4, 0.6, 0.8):
        p1, p2 = to_svg(*_bary_to_unit(step, 1.0 - step, 0.0)), to_svg(*_bary_to_unit(step, 0.0, 1.0 - step))
        q1, q2 = to_svg(*_bary_to_unit(1.0 - step, step, 0.0)), to_svg(*_bary_to_unit(0.0, step, 1.0 - step))
        r1, r2 = to_svg(*_bary_to_unit(1.0 - step, 0.0, step)), to_svg(*_bary_to_unit(0.0, 1.0 - step, step))
        for (x1, y1), (x2, y2) in ((p1, p2), (q1, q2), (r1, r2)):
            parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{th["grid"]}" stroke-width="1"/>')

    # Corner labels
    parts.append(f'<text x="{top_v[0]:.1f}" y="{top_v[1] - 12:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="12" font-weight="700">{_esc(ax[0])} (100%)</text>')
    parts.append(f'<text x="{left_v[0] - 8:.1f}" y="{left_v[1] + 20:.1f}" text-anchor="start" fill="{th["text"]}" font-size="12" font-weight="700">{_esc(ax[1])} (100%)</text>')
    parts.append(f'<text x="{right_v[0] + 8:.1f}" y="{right_v[1] + 20:.1f}" text-anchor="end" fill="{th["text"]}" font-size="12" font-weight="700">{_esc(ax[2])} (100%)</text>')

    # Points
    for p in norm["points"]:
        sx, sy = to_svg(p["x"], p["y"])
        col = g_col[p["group"]]
        tip = f"{p['label']} [{p['group']}]: {ax[0]}={p['a']*100:.1f}%, {ax[1]}={p['b']*100:.1f}%, {ax[2]}={p['c']*100:.1f}%"
        parts.append(f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="5.5" fill="{col}" stroke="{th["dot_stroke"]}" stroke-width="1.3"><title>{_esc(tip)}</title></circle>')

    # Optional group centroid diamonds
    if show_centroids:
        for grp, c_stat in cent["groups"].items():
            cx, cy = to_svg(c_stat["x"], c_stat["y"])
            col = g_col[grp]
            tip = f"Centroid {grp}: {ax[0]}={c_stat['a']*100:.1f}%, {ax[1]}={c_stat['b']*100:.1f}%, {ax[2]}={c_stat['c']*100:.1f}%"
            parts.append(f'<polygon points="{cx:.1f},{cy - 7:.1f} {cx + 7:.1f},{cy:.1f} {cx:.1f},{cy + 7:.1f} {cx - 7:.1f},{cy:.1f}" fill="none" stroke="{col}" stroke-width="2"><title>{_esc(tip)}</title></polygon>')

    # Right legend
    lx = right_v[0] + 24.0
    ly = top_v[1] + 20.0
    for grp in groups:
        parts.append(f'<circle cx="{lx + 5:.1f}" cy="{ly - 4:.1f}" r="4.5" fill="{g_col[grp]}"/>')
        parts.append(f'<text x="{lx + 15:.1f}" y="{ly:.1f}" fill="{th["text"]}" font-size="10.5">{_esc(grp)}</text>')
        ly += 22.0

    parts.append("</svg>")
    return {
        "point_count": norm["point_count"],
        "group_count": len(groups),
        "axes": ax,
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
        if name == "normalize_barycentric":
            res = normalize_barycentric(payload["points"], axes=payload.get("axes"))
        elif name == "compute_mixture_centroid":
            res = compute_mixture_centroid(payload["points"], axes=payload.get("axes"))
        elif name == "classify_mixture_regions":
            res = classify_mixture_regions(
                payload["points"], axes=payload.get("axes"), dominance=float(payload.get("dominance", 0.5))
            )
        elif name == "render_ternary_svg":
            res = render_ternary_svg(
                payload["points"], axes=payload.get("axes"),
                title=str(payload.get("title", "Ternary Simplex Plot")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 620)), height=int(payload.get("height", 500)),
                show_centroids=bool(payload.get("show_centroids", True)),
            )
        elif name == "export_ternary_markdown":
            res = export_ternary_markdown(payload["points"], axes=payload.get("axes"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Ternary simplex triangle SVG generator")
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
