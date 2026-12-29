"""Pure-stdlib multi-group violin + median/IQR distribution SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-svg-violin-plot"
_SVG_NS = "http://www.w3.org/2000/svg"
_INV_SQRT_2PI = 1.0 / math.sqrt(2.0 * math.pi)

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "axis": "#475569",
        "text": "#0f172a",
        "muted": "#64748b",
        "iqr": "#1e293b",
        "median": "#ffffff",
        "mean": "#dc2626",
        "palette": ["#2563eb", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777"],
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "axis": "#94a3b8",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "iqr": "#e2e8f0",
        "median": "#0f172a",
        "mean": "#fbbf24",
        "palette": ["#60a5fa", "#34d399", "#fbbf24", "#a78bfa", "#22d3ee", "#f472b6"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_group_stats",
        "description": "Compute count, min, max, mean, median, Q1, Q3, IQR, stdev, and bandwidth per group.",
        "inputSchema": {
            "type": "object",
            "properties": {"groups": {"type": "object"}},
            "required": ["groups"],
        },
    },
    {
        "name": "estimate_violin_kde",
        "description": "Evaluate normalized Gaussian KDE density curves for each group.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "groups": {"type": "object"},
                "grid_points": {"type": "integer"},
                "bandwidth": {"type": "number"},
            },
            "required": ["groups"],
        },
    },
    {
        "name": "compare_group_distributions",
        "description": "Compare groups pairwise by median shift and IQR overlap ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {"groups": {"type": "object"}},
            "required": ["groups"],
        },
    },
    {
        "name": "render_violin_svg",
        "description": "Render an accessible dark/light mirrored violin + median/IQR distribution SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "groups": {"type": "object"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "grid_points": {"type": "integer"},
                "show_mean": {"type": "boolean"},
            },
            "required": ["groups"],
        },
    },
    {
        "name": "export_violin_markdown",
        "description": "Export per-group distribution summary stats as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {"groups": {"type": "object"}},
            "required": ["groups"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_num(val: float) -> str:
    if abs(val) >= 100:
        return f"{val:.1f}"
    return f"{val:.2f}".rstrip("0").rstrip(".") or "0"


def _quantile(sorted_vals: list[float], q: float) -> float:
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = q * (len(sorted_vals) - 1)
    lo = int(math.floor(pos))
    hi = min(len(sorted_vals) - 1, lo + 1)
    return sorted_vals[lo] + (pos - lo) * (sorted_vals[hi] - sorted_vals[lo])


def _normalize_groups(groups: dict[str, Any]) -> dict[str, list[float]]:
    if not isinstance(groups, dict) or not groups:
        raise ValueError("groups must be a non-empty object mapping name -> numeric list")
    out: dict[str, list[float]] = {}
    for k, vals in groups.items():
        name = str(k).strip()
        if not name:
            raise ValueError("group name cannot be empty")
        if not isinstance(vals, list) or len(vals) < 2:
            raise ValueError(f"group {name!r} must contain at least 2 numeric values")
        nums = [float(v) for v in vals]
        if not all(math.isfinite(x) for x in nums):
            raise ValueError(f"group {name!r} contains non-finite values")
        out[name] = sorted(nums)
    return out


def _silverman_bw(sorted_vals: list[float]) -> float:
    n = len(sorted_vals)
    sd = statistics.stdev(sorted_vals) if n >= 2 else 0.0
    iqr = _quantile(sorted_vals, 0.75) - _quantile(sorted_vals, 0.25)
    spread = min(sd, iqr / 1.34) if iqr > 0 else sd
    if spread <= 0:
        span = max(1e-3, sorted_vals[-1] - sorted_vals[0])
        return max(0.25, span * 0.15)
    return max(1e-3, 0.9 * spread * (n ** -0.2))


def compute_group_stats(groups: dict[str, Any]) -> dict[str, Any]:
    """Compute summary distribution statistics per group."""
    norm = _normalize_groups(groups)
    stats: dict[str, dict[str, Any]] = {}
    for name, sv in norm.items():
        q1 = _quantile(sv, 0.25)
        med = _quantile(sv, 0.5)
        q3 = _quantile(sv, 0.75)
        bw = _silverman_bw(sv)
        stats[name] = {
            "count": len(sv),
            "min": round(sv[0], 4),
            "max": round(sv[-1], 4),
            "mean": round(sum(sv) / len(sv), 4),
            "median": round(med, 4),
            "q1": round(q1, 4),
            "q3": round(q3, 4),
            "iqr": round(q3 - q1, 4),
            "stdev": round(statistics.stdev(sv), 4),
            "bandwidth": round(bw, 4),
        }
    return {"group_count": len(stats), "groups": stats}


def estimate_violin_kde(
    groups: dict[str, Any],
    grid_points: int = 36,
    bandwidth: float | None = None,
) -> dict[str, Any]:
    """Evaluate Gaussian KDE profiles normalized by peak density."""
    norm = _normalize_groups(groups)
    pts = max(16, min(80, int(grid_points)))
    curves: dict[str, list[dict[str, float]]] = {}
    global_min = min(sv[0] for sv in norm.values())
    global_max = max(sv[-1] for sv in norm.values())

    for name, sv in norm.items():
        bw = float(bandwidth) if (bandwidth is not None and float(bandwidth) > 0) else _silverman_bw(sv)
        lo = sv[0] - bw * 2.0
        hi = sv[-1] + bw * 2.0
        global_min = min(global_min, lo)
        global_max = max(global_max, hi)
        step = (hi - lo) / (pts - 1)
        raw_d: list[tuple[float, float]] = []
        n = len(sv)
        for i in range(pts):
            y = lo + i * step
            acc = sum(math.exp(-0.5 * ((y - x) / bw) ** 2) for x in sv)
            dens = (_INV_SQRT_2PI / (n * bw)) * acc
            raw_d.append((y, dens))
        peak = max(d for _, d in raw_d) or 1.0
        curves[name] = [{"y": round(y, 4), "density": round(d, 6), "norm": round(d / peak, 4)} for y, d in raw_d]

    return {
        "grid_points": pts,
        "y_min": round(global_min, 4),
        "y_max": round(global_max, 4),
        "curves": curves,
    }


def compare_group_distributions(groups: dict[str, Any]) -> dict[str, Any]:
    """Compare groups pairwise by median shift and IQR overlap ratio."""
    st = compute_group_stats(groups)["groups"]
    names = sorted(st.keys(), key=lambda k: st[k]["median"])
    pairs = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            sa, sb = st[a], st[b]
            ov = max(0.0, min(sa["q3"], sb["q3"]) - max(sa["q1"], sb["q1"]))
            union = max(sa["q3"], sb["q3"]) - min(sa["q1"], sb["q1"])
            pairs.append({
                "left": a,
                "right": b,
                "median_diff": round(sb["median"] - sa["median"], 4),
                "iqr_overlap_ratio": round(ov / union, 4) if union > 0 else 1.0,
            })
    return {"ordered_by_median": names, "pairs": pairs}


def export_violin_markdown(groups: dict[str, Any]) -> dict[str, Any]:
    """Export per-group distribution stats as a Markdown table."""
    st = compute_group_stats(groups)["groups"]
    md = ["| Group | N | Min | Q1 | Median | Q3 | Max | Mean |", "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for name, s in st.items():
        md.append(f"| {name} | {s['count']} | {_fmt_num(s['min'])} | {_fmt_num(s['q1'])} | {_fmt_num(s['median'])} | {_fmt_num(s['q3'])} | {_fmt_num(s['max'])} | {_fmt_num(s['mean'])} |")
    return {"group_count": len(st), "markdown": "\n".join(md)}


def render_violin_svg(
    groups: dict[str, Any],
    title: str = "Violin Distribution Plot",
    theme: str = "light",
    width: int = 720,
    height: int = 420,
    grid_points: int = 36,
    show_mean: bool = True,
) -> dict[str, Any]:
    """Render an accessible dark/light mirrored violin distribution SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    st = compute_group_stats(groups)["groups"]
    kde = estimate_violin_kde(groups, grid_points=grid_points)
    names = list(st.keys())
    w, h = max(420, int(width)), max(280, int(height))
    left, right, top, bottom = 58.0, 32.0, 62.0, 52.0
    plot_w = w - left - right
    plot_h = h - top - bottom
    y_min, y_max = kde["y_min"], kde["y_max"]
    span_y = max(1e-6, y_max - y_min)

    def sy(val: float) -> float:
        return top + (y_max - val) / span_y * plot_h

    slot_w = plot_w / len(names)
    half_max = min(56.0, slot_w * 0.36)

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="vl-title vl-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="vl-title">{_esc(title)}</title>',
        f'<desc id="vl-desc">Mirrored KDE violin distribution plot across {len(names)} groups.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="44" fill="{th["muted"]}" font-size="10.5">{len(names)} groups | mirrored Gaussian KDE + median &amp; IQR</text>',
    ]

    # Y grid
    for ti in range(5):
        yv = y_min + (ti / 4.0) * span_y
        gy = sy(yv)
        parts.append(f'<line x1="{left:.1f}" y1="{gy:.1f}" x2="{left + plot_w:.1f}" y2="{gy:.1f}" stroke="{th["grid"]}" stroke-width="1"/>')
        parts.append(f'<text x="{left - 8:.1f}" y="{gy + 3.5:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="9.5">{_fmt_num(yv)}</text>')

    for idx, name in enumerate(names):
        cx = left + (idx + 0.5) * slot_w
        col = th["palette"][idx % len(th["palette"])]
        curve = kde["curves"][name]
        s = st[name]
        right_edge = [(cx + pt["norm"] * half_max, sy(pt["y"])) for pt in curve]
        left_edge = [(cx - pt["norm"] * half_max, sy(pt["y"])) for pt in reversed(curve)]
        poly_pts = " ".join(f"{px:.1f},{py:.1f}" for px, py in right_edge + left_edge)
        tip = f"{name}: n={s['count']}, median={_fmt_num(s['median'])}, IQR={_fmt_num(s['q1'])}–{_fmt_num(s['q3'])}, mean={_fmt_num(s['mean'])}"
        parts.append(f'<polygon points="{poly_pts}" fill="{col}" fill-opacity="0.48" stroke="{col}" stroke-width="1.6"><title>{_esc(tip)}</title></polygon>')
        # Whisker range line + IQR thick bar + median dot
        parts.append(f'<line x1="{cx:.1f}" y1="{sy(s["min"]):.1f}" x2="{cx:.1f}" y2="{sy(s["max"]):.1f}" stroke="{th["iqr"]}" stroke-width="1.2"/>')
        parts.append(f'<line x1="{cx:.1f}" y1="{sy(s["q1"]):.1f}" x2="{cx:.1f}" y2="{sy(s["q3"]):.1f}" stroke="{th["iqr"]}" stroke-width="5.5" stroke-linecap="round"/>')
        parts.append(f'<circle cx="{cx:.1f}" cy="{sy(s["median"]):.1f}" r="3.4" fill="{th["median"]}" stroke="{th["iqr"]}" stroke-width="1.2"><title>Median: {_fmt_num(s["median"])}</title></circle>')
        if show_mean:
            my = sy(s["mean"])
            parts.append(f'<polygon points="{cx:.1f},{my - 4:.1f} {cx + 4:.1f},{my:.1f} {cx:.1f},{my + 4:.1f} {cx - 4:.1f},{my:.1f}" fill="{th["mean"]}"><title>Mean: {_fmt_num(s["mean"])}</title></polygon>')
        lbl = name if len(name) <= 14 else name[:13] + "…"
        parts.append(f'<text x="{cx:.1f}" y="{top + plot_h + 18:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="10.5" font-weight="600">{_esc(lbl)}</text>')
        parts.append(f'<text x="{cx:.1f}" y="{top + plot_h + 32:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="9">n={s["count"]}</text>')

    parts.append(f'<line x1="{left:.1f}" y1="{top:.1f}" x2="{left:.1f}" y2="{top + plot_h:.1f}" stroke="{th["axis"]}" stroke-width="1.2"/>')
    parts.append("</svg>")
    return {
        "group_count": len(names),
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
        if name == "compute_group_stats":
            res = compute_group_stats(payload["groups"])
        elif name == "estimate_violin_kde":
            res = estimate_violin_kde(
                payload["groups"],
                grid_points=int(payload.get("grid_points", 36)),
                bandwidth=payload.get("bandwidth"),
            )
        elif name == "compare_group_distributions":
            res = compare_group_distributions(payload["groups"])
        elif name == "render_violin_svg":
            res = render_violin_svg(
                payload["groups"],
                title=str(payload.get("title", "Violin Distribution Plot")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 720)), height=int(payload.get("height", 420)),
                grid_points=int(payload.get("grid_points", 36)),
                show_mean=bool(payload.get("show_mean", True)),
            )
        elif name == "export_violin_markdown":
            res = export_violin_markdown(payload["groups"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Violin distribution plot SVG generator")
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
