"""Pure-stdlib Lorenz inequality curve and Gini coefficient SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-lorenz-curve"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "axis": "#475569",
        "diag": "#94a3b8",
        "text": "#0f172a",
        "muted": "#64748b",
        "palette": ["#2563eb", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777"],
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "axis": "#94a3b8",
        "diag": "#64748b",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "palette": ["#60a5fa", "#34d399", "#fbbf24", "#a78bfa", "#22d3ee", "#f472b6"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_lorenz_points",
        "description": "Compute Lorenz (p, L(p)) coordinates, Gini coefficient, Hoover index, and Palma ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {"values": {"type": "array"}},
            "required": ["values"],
        },
    },
    {
        "name": "compute_quantile_shares",
        "description": "Compute exact share of total value held by each quantile bin (default quintiles).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array"},
                "bins": {"type": "integer"},
            },
            "required": ["values"],
        },
    },
    {
        "name": "compare_lorenz_cohorts",
        "description": "Compare multiple cohorts by Gini coefficient, Hoover index, and Palma ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {"cohorts": {"type": "object"}},
            "required": ["cohorts"],
        },
    },
    {
        "name": "render_lorenz_svg",
        "description": "Render an accessible dark/light Lorenz curve SVG with equality diagonal and shaded Gini area.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cohorts": {"type": "object"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "shade_primary": {"type": "boolean"},
            },
            "required": ["cohorts"],
        },
    },
    {
        "name": "export_lorenz_markdown",
        "description": "Export cohort inequality metrics as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {"cohorts": {"type": "object"}},
            "required": ["cohorts"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _validate_values(values: list[Any]) -> list[float]:
    if not isinstance(values, list) or len(values) < 2:
        raise ValueError("values must contain at least 2 numeric entries")
    nums = sorted(float(v) for v in values)
    if any((not math.isfinite(x) or x < 0) for x in nums):
        raise ValueError("values must be non-negative finite numbers")
    if sum(nums) <= 0:
        raise ValueError("Sum of values must be greater than zero")
    return nums


def _interp_lorenz(pts: list[tuple[float, float]], target_p: float) -> float:
    for i in range(len(pts) - 1):
        p0, y0 = pts[i]
        p1, y1 = pts[i + 1]
        if p0 <= target_p <= p1:
            if p1 == p0:
                return y1
            return y0 + ((target_p - p0) / (p1 - p0)) * (y1 - y0)
    return 1.0


def compute_lorenz_points(values: list[Any]) -> dict[str, Any]:
    """Compute Lorenz curve coordinates, Gini coefficient, Hoover index, and Palma ratio."""
    nums = _validate_values(values)
    n = len(nums)
    total = sum(nums)
    pts: list[tuple[float, float]] = [(0.0, 0.0)]
    cum = 0.0
    for idx, v in enumerate(nums, start=1):
        cum += v
        pts.append((idx / n, cum / total))

    # Area under Lorenz curve via trapezoidal rule
    auc = 0.0
    for i in range(len(pts) - 1):
        auc += 0.5 * (pts[i][1] + pts[i + 1][1]) * (pts[i + 1][0] - pts[i][0])
    gini = max(0.0, min(1.0, 1.0 - 2.0 * auc))
    hoover = max(p - y for p, y in pts)
    bottom_40 = _interp_lorenz(pts, 0.4)
    top_10 = 1.0 - _interp_lorenz(pts, 0.9)
    palma = (top_10 / bottom_40) if bottom_40 > 1e-9 else None

    return {
        "count": n,
        "total": round(total, 4),
        "gini": round(gini, 4),
        "hoover_index": round(max(0.0, hoover), 4),
        "palma_ratio": round(palma, 4) if palma is not None else None,
        "top_10_share_pct": round(top_10 * 100.0, 2),
        "bottom_40_share_pct": round(bottom_40 * 100.0, 2),
        "points": [{"p": round(p, 4), "lorenz": round(y, 4)} for p, y in pts],
    }


def compute_quantile_shares(values: list[Any], bins: int = 5) -> dict[str, Any]:
    """Compute value shares held by each equal-population quantile bin."""
    data = compute_lorenz_points(values)
    pts = [(pt["p"], pt["lorenz"]) for pt in data["points"]]
    b = max(2, min(10, int(bins)))
    shares = []
    prev_y = 0.0
    for i in range(1, b + 1):
        p_hi = i / b
        cur_y = _interp_lorenz(pts, p_hi)
        shares.append({
            "bin": f"Q{i}",
            "p_from": round((i - 1) / b, 4),
            "p_to": round(p_hi, 4),
            "share_pct": round((cur_y - prev_y) * 100.0, 2),
        })
        prev_y = cur_y
    return {"bins": b, "gini": data["gini"], "shares": shares}


def compare_lorenz_cohorts(cohorts: dict[str, Any]) -> dict[str, Any]:
    """Compare multiple cohorts by Gini coefficient, Hoover index, and Palma ratio."""
    if not isinstance(cohorts, dict) or not cohorts:
        raise ValueError("cohorts must be a non-empty object mapping name -> numeric list")
    rows = []
    for k, vals in cohorts.items():
        name = str(k).strip()
        if not name:
            raise ValueError("cohort name cannot be empty")
        lz = compute_lorenz_points(vals)
        rows.append({
            "cohort": name,
            "count": lz["count"],
            "gini": lz["gini"],
            "hoover_index": lz["hoover_index"],
            "palma_ratio": lz["palma_ratio"],
            "top_10_share_pct": lz["top_10_share_pct"],
            "bottom_40_share_pct": lz["bottom_40_share_pct"],
        })
    ranked = sorted(rows, key=lambda r: (r["gini"], r["cohort"]))
    return {
        "cohort_count": len(ranked),
        "most_equal": ranked[0]["cohort"],
        "most_unequal": ranked[-1]["cohort"],
        "cohorts": ranked,
    }


def export_lorenz_markdown(cohorts: dict[str, Any]) -> dict[str, Any]:
    """Export cohort inequality summary as Markdown."""
    comp = compare_lorenz_cohorts(cohorts)
    md = ["| Cohort | N | Gini | Hoover | Top 10% | Bottom 40% |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for r in comp["cohorts"]:
        md.append(f"| {r['cohort']} | {r['count']} | {r['gini']:.4f} | {r['hoover_index']:.4f} | {r['top_10_share_pct']:.1f}% | {r['bottom_40_share_pct']:.1f}% |")
    return {"cohort_count": comp["cohort_count"], "markdown": "\n".join(md)}


def render_lorenz_svg(
    cohorts: dict[str, Any],
    title: str = "Lorenz Inequality Curve",
    theme: str = "light",
    width: int = 640,
    height: int = 440,
    shade_primary: bool = True,
) -> dict[str, Any]:
    """Render an accessible dark/light Lorenz curve SVG with shaded Gini area."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    if not isinstance(cohorts, dict) or not cohorts:
        raise ValueError("cohorts must be a non-empty object")
    th = _THEMES[t_key]
    names = list(cohorts.keys())
    computed = {str(k).strip(): compute_lorenz_points(v) for k, v in cohorts.items()}
    primary = str(names[0]).strip()

    w, h = max(420, int(width)), max(320, int(height))
    left, right, top, bottom = 58.0, 150.0, 62.0, 52.0
    size = min(w - left - right, h - top - bottom)
    ox, oy = left, top + size

    def to_svg(p: float, y: float) -> tuple[float, float]:
        return ox + p * size, oy - y * size

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="lz-title lz-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="lz-title">{_esc(title)}</title>',
        f'<desc id="lz-desc">Lorenz curve comparing {len(computed)} cohorts; primary Gini {computed[primary]["gini"]:.3f}.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{len(computed)} cohorts | primary ({_esc(primary)}) Gini: {computed[primary]["gini"]:.3f}</text>',
    ]

    # Quantile grid (0%, 20%, ..., 100%)
    for ti in range(6):
        frac = ti / 5.0
        gx, gy = to_svg(frac, frac)
        parts.append(f'<line x1="{gx:.1f}" y1="{top:.1f}" x2="{gx:.1f}" y2="{oy:.1f}" stroke="{th["grid"]}" stroke-width="1"/>')
        parts.append(f'<line x1="{ox:.1f}" y1="{gy:.1f}" x2="{ox + size:.1f}" y2="{gy:.1f}" stroke="{th["grid"]}" stroke-width="1"/>')
        lbl = f"{int(round(frac * 100))}%"
        parts.append(f'<text x="{gx:.1f}" y="{oy + 16:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="9.5">{lbl}</text>')
        parts.append(f'<text x="{ox - 8:.1f}" y="{gy + 3.5:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="9.5">{lbl}</text>')

    # Equality diagonal
    d0x, d0y = to_svg(0.0, 0.0)
    d1x, d1y = to_svg(1.0, 1.0)
    parts.append(f'<line x1="{d0x:.1f}" y1="{d0y:.1f}" x2="{d1x:.1f}" y2="{d1y:.1f}" stroke="{th["diag"]}" stroke-width="1.5" stroke-dasharray="5 4"><title>Line of equality (Gini = 0)</title></line>')

    # Shaded Gini area between equality line and primary Lorenz curve
    if shade_primary:
        prim_pts = [to_svg(pt["p"], pt["lorenz"]) for pt in computed[primary]["points"]]
        area_pts = [f"{d0x:.1f},{d0y:.1f}", f"{d1x:.1f},{d1y:.1f}"] + [f"{px:.1f},{py:.1f}" for px, py in reversed(prim_pts)]
        parts.append(f'<polygon points="{" ".join(area_pts)}" fill="{th["palette"][0]}" fill-opacity="0.18"><title>Gini area ({_esc(primary)}): {computed[primary]["gini"]:.4f}</title></polygon>')

    # Cohort curves & right-side legend
    lx = ox + size + 22.0
    ly = top + 20.0
    for idx, (name, lz) in enumerate(computed.items()):
        col = th["palette"][idx % len(th["palette"])]
        pts_str = " ".join(f"{sx:.1f},{sy:.1f}" for pt in lz["points"] for sx, sy in [to_svg(pt["p"], pt["lorenz"])])
        tip = f"{name}: Gini={lz['gini']:.4f}, Hoover={lz['hoover_index']:.4f}, Top 10%={lz['top_10_share_pct']:.1f}%"
        parts.append(f'<polyline points="{pts_str}" fill="none" stroke="{col}" stroke-width="2.4" stroke-linejoin="round"><title>{_esc(tip)}</title></polyline>')
        parts.append(f'<rect x="{lx:.1f}" y="{ly - 9:.1f}" width="10" height="10" rx="2" fill="{col}"/>')
        parts.append(f'<text x="{lx + 15:.1f}" y="{ly:.1f}" fill="{th["text"]}" font-size="10.5" font-weight="600">{_esc(name)}</text>')
        parts.append(f'<text x="{lx + 15:.1f}" y="{ly + 13:.1f}" fill="{th["muted"]}" font-size="9.2">Gini {lz["gini"]:.3f} · H {lz["hoover_index"]:.2f}</text>')
        ly += 34.0

    # Axes border
    parts.append(f'<line x1="{ox:.1f}" y1="{top:.1f}" x2="{ox:.1f}" y2="{oy:.1f}" stroke="{th["axis"]}" stroke-width="1.3"/>')
    parts.append(f'<line x1="{ox:.1f}" y1="{oy:.1f}" x2="{ox + size:.1f}" y2="{oy:.1f}" stroke="{th["axis"]}" stroke-width="1.3"/>')
    parts.append(f'<text x="{ox + size * 0.5:.1f}" y="{h - 14:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="10">Cumulative population share</text>')
    parts.append("</svg>")
    return {
        "cohort_count": len(computed),
        "primary_gini": computed[primary]["gini"],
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
        if name == "compute_lorenz_points":
            res = compute_lorenz_points(payload["values"])
        elif name == "compute_quantile_shares":
            res = compute_quantile_shares(payload["values"], bins=int(payload.get("bins", 5)))
        elif name == "compare_lorenz_cohorts":
            res = compare_lorenz_cohorts(payload["cohorts"])
        elif name == "render_lorenz_svg":
            res = render_lorenz_svg(
                payload["cohorts"],
                title=str(payload.get("title", "Lorenz Inequality Curve")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 640)), height=int(payload.get("height", 440)),
                shade_primary=bool(payload.get("shade_primary", True)),
            )
        elif name == "export_lorenz_markdown":
            res = export_lorenz_markdown(payload["cohorts"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Lorenz curve and Gini SVG generator")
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
