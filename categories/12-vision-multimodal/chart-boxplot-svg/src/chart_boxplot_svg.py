"""Pure-stdlib statistical boxplot and strip-distribution SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-chart-boxplot-svg"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "axis": "#94a3b8",
        "text": "#0f172a",
        "muted": "#64748b",
        "outlier": "#dc2626",
        "palette": ["#2563eb", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777"],
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "axis": "#64748b",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "outlier": "#f87171",
        "palette": ["#60a5fa", "#34d399", "#fbbf24", "#a78bfa", "#22d3ee", "#f472b6"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_boxplot_stats",
        "description": "Compute min, Q1, median, Q3, max, IQR, Tukey whiskers, mean, stdev, and outliers per group.",
        "inputSchema": {
            "type": "object",
            "properties": {"groups": {"type": "array", "items": {"type": "object"}}},
            "required": ["groups"],
        },
    },
    {
        "name": "render_boxplot_svg",
        "description": "Render an accessible dark/light boxplot and optional strip-distribution SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "groups": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "y_label": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "show_strip": {"type": "boolean"},
                "show_mean": {"type": "boolean"},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["groups"],
        },
    },
    {
        "name": "compare_groups",
        "description": "Rank groups by median and spread and compute pairwise median shifts.",
        "inputSchema": {
            "type": "object",
            "properties": {"groups": {"type": "array", "items": {"type": "object"}}},
            "required": ["groups"],
        },
    },
    {
        "name": "detect_skew_and_spread",
        "description": "Classify Bowley skewness and relative spread per group.",
        "inputSchema": {
            "type": "object",
            "properties": {"groups": {"type": "array", "items": {"type": "object"}}},
            "required": ["groups"],
        },
    },
    {
        "name": "export_summary_table",
        "description": "Export a GFM Markdown five-number summary table.",
        "inputSchema": {
            "type": "object",
            "properties": {"groups": {"type": "array", "items": {"type": "object"}}},
            "required": ["groups"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _quantile(sorted_vals: list[float], q: float) -> float:
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0]
    pos = q * (n - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    return sorted_vals[lo] * (1.0 - (pos - lo)) + sorted_vals[hi] * (pos - lo)


def _group_stats(name: str, values: list[Any]) -> dict[str, Any]:
    if not isinstance(values, list) or not values:
        raise ValueError(f"Group {name!r} must have non-empty values")
    nums = [float(v) for v in values]
    if any(not math.isfinite(v) for v in nums):
        raise ValueError(f"Group {name!r} contains non-finite value")
    sv = sorted(nums)
    q1 = _quantile(sv, 0.25)
    med = _quantile(sv, 0.50)
    q3 = _quantile(sv, 0.75)
    iqr = q3 - q1
    lo_fence = q1 - 1.5 * iqr
    hi_fence = q3 + 1.5 * iqr
    inliers = [v for v in sv if lo_fence <= v <= hi_fence]
    whisker_lo = min(inliers) if inliers else sv[0]
    whisker_hi = max(inliers) if inliers else sv[-1]
    outliers = [v for v in sv if v < lo_fence or v > hi_fence]
    mu = statistics.fmean(nums)
    sd = statistics.pstdev(nums) if len(nums) > 1 else 0.0
    return {
        "name": name,
        "count": len(nums),
        "min": round(sv[0], 4),
        "q1": round(q1, 4),
        "median": round(med, 4),
        "q3": round(q3, 4),
        "max": round(sv[-1], 4),
        "iqr": round(iqr, 4),
        "whisker_low": round(whisker_lo, 4),
        "whisker_high": round(whisker_hi, 4),
        "mean": round(mu, 4),
        "stdev": round(sd, 4),
        "outlier_count": len(outliers),
        "outliers": [round(o, 4) for o in outliers],
        "values": nums,
    }


def compute_boxplot_stats(groups: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute Tukey boxplot stats for each group."""
    if not isinstance(groups, list) or not groups:
        raise ValueError("groups must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, g in enumerate(groups):
        if not isinstance(g, dict) or "values" not in g:
            raise ValueError(f"groups[{idx}] must be an object with 'values'")
        st = _group_stats(str(g.get("name") or f"Group {idx + 1}"), g["values"])
        st_clean = {k: v for k, v in st.items() if k != "values"}
        out.append(st_clean)
    return {"group_count": len(out), "groups": out}


def compare_groups(groups: list[dict[str, Any]]) -> dict[str, Any]:
    """Rank groups by median and spread with pairwise median shifts."""
    stats = compute_boxplot_stats(groups)["groups"]
    by_med = sorted(stats, key=lambda g: g["median"], reverse=True)
    by_spread = sorted(stats, key=lambda g: g["iqr"], reverse=True)
    shifts: list[dict[str, Any]] = []
    for i in range(len(stats)):
        for j in range(i + 1, len(stats)):
            a, b = stats[i], stats[j]
            shifts.append({
                "from": a["name"],
                "to": b["name"],
                "median_delta": round(b["median"] - a["median"], 4),
            })
    return {
        "highest_median": by_med[0]["name"],
        "widest_iqr": by_spread[0]["name"],
        "ranking_by_median": [g["name"] for g in by_med],
        "pairwise_shifts": shifts,
    }


def detect_skew_and_spread(groups: list[dict[str, Any]]) -> dict[str, Any]:
    """Classify Bowley skewness and relative spread per group."""
    stats = compute_boxplot_stats(groups)["groups"]
    out: list[dict[str, Any]] = []
    for g in stats:
        bowley = ((g["q3"] + g["q1"] - 2.0 * g["median"]) / g["iqr"]) if g["iqr"] > 1e-12 else 0.0
        skew_cls = "right_skewed" if bowley > 0.15 else ("left_skewed" if bowley < -0.15 else "symmetric")
        cv = (g["stdev"] / abs(g["mean"])) if abs(g["mean"]) > 1e-12 else 0.0
        out.append({
            "name": g["name"],
            "bowley_skew": round(bowley, 4),
            "skew_class": skew_cls,
            "cv": round(cv, 4),
            "outlier_ratio": round(g["outlier_count"] / max(1, g["count"]), 4),
        })
    return {"groups": out}


def export_summary_table(groups: list[dict[str, Any]]) -> dict[str, Any]:
    """Export a GFM Markdown five-number summary table."""
    stats = compute_boxplot_stats(groups)["groups"]
    lines = [
        "| Group | N | Min | Q1 | Median | Q3 | Max | Outliers |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for g in stats:
        lines.append(
            f"| {g['name']} | {g['count']} | {g['min']:g} | {g['q1']:g} | {g['median']:g} | {g['q3']:g} | {g['max']:g} | {g['outlier_count']} |"
        )
    return {"group_count": len(stats), "markdown": "\n".join(lines)}


def _nice_bounds(lo: float, hi: float) -> tuple[float, float, list[float]]:
    if math.isclose(lo, hi, abs_tol=1e-12):
        lo -= 1.0
        hi += 1.0
    span = hi - lo
    exp = math.floor(math.log10(span / 5.0))
    frac = (span / 5.0) / (10.0 ** exp)
    step = (1.0 if frac < 1.5 else 2.0 if frac < 3.0 else 5.0 if frac < 7.0 else 10.0) * (10.0 ** exp)
    nlo = math.floor(lo / step) * step
    nhi = math.ceil(hi / step) * step
    ticks: list[float] = []
    cur = nlo
    guard = 0
    while cur <= nhi + step * 1e-6 and guard < 40:
        ticks.append(0.0 if abs(cur) < step * 1e-9 else round(cur, 8))
        cur += step
        guard += 1
    return nlo, nhi, ticks


def render_boxplot_svg(
    groups: list[dict[str, Any]],
    title: str = "Distribution Boxplot",
    y_label: str = "Value",
    theme: str = "light",
    show_strip: bool = True,
    show_mean: bool = True,
    width: int = 680,
    height: int = 400,
) -> dict[str, Any]:
    """Render an accessible dark/light boxplot and optional strip-distribution SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    if not isinstance(groups, list) or not groups:
        raise ValueError("groups must be a non-empty list")
    parsed = [_group_stats(str(g.get("name") or f"Group {i + 1}"), g["values"]) for i, g in enumerate(groups)]
    w, h = max(300, int(width)), max(220, int(height))
    left, right, top, bottom = 64, 28, 54, 48
    pw, ph = w - left - right, h - top - bottom

    all_vals = [v for p in parsed for v in p["values"]]
    lo, hi, ticks = _nice_bounds(min(all_vals), max(all_vals))
    span = hi - lo

    def y_pos(v: float) -> float:
        return top + ph - ((v - lo) / span) * ph

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="bp-title bp-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="bp-title">{_esc(title)}</title>',
        f'<desc id="bp-desc">Boxplot comparing {len(parsed)} groups.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="30" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="16" y="{top + ph / 2:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="11.5" transform="rotate(-90 16 {top + ph / 2:.1f})">{_esc(y_label)}</text>',
    ]
    for tk in ticks:
        yt = y_pos(tk)
        parts.append(f'<line x1="{left}" y1="{yt:.1f}" x2="{left + pw}" y2="{yt:.1f}" stroke="{th["grid"]}"/>')
        parts.append(f'<text x="{left - 8}" y="{yt + 4:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="10.5">{tk:g}</text>')

    slot = pw / len(parsed)
    box_w = min(64.0, slot * 0.48)
    for idx, p in enumerate(parsed):
        cx = left + (idx + 0.5) * slot
        col = th["palette"][idx % len(th["palette"])]
        yw_lo, yw_hi = y_pos(p["whisker_low"]), y_pos(p["whisker_high"])
        yq1, ym, yq3 = y_pos(p["q1"]), y_pos(p["median"]), y_pos(p["q3"])
        tip = f"{p['name']}: median {p['median']:g}, IQR {p['q1']:g}..{p['q3']:g}, outliers {p['outlier_count']}"
        parts.append(f'<g><title>{_esc(tip)}</title>')
        parts.append(f'<line x1="{cx:.1f}" y1="{yw_hi:.1f}" x2="{cx:.1f}" y2="{yw_lo:.1f}" stroke="{col}" stroke-width="1.6"/>')
        parts.append(f'<line x1="{cx - box_w * 0.3:.1f}" y1="{yw_hi:.1f}" x2="{cx + box_w * 0.3:.1f}" y2="{yw_hi:.1f}" stroke="{col}" stroke-width="1.6"/>')
        parts.append(f'<line x1="{cx - box_w * 0.3:.1f}" y1="{yw_lo:.1f}" x2="{cx + box_w * 0.3:.1f}" y2="{yw_lo:.1f}" stroke="{col}" stroke-width="1.6"/>')
        parts.append(f'<rect x="{cx - box_w / 2:.1f}" y="{yq3:.1f}" width="{box_w:.1f}" height="{max(2.0, yq1 - yq3):.1f}" rx="3" fill="{col}" fill-opacity="0.25" stroke="{col}" stroke-width="1.8"/>')
        parts.append(f'<line x1="{cx - box_w / 2:.1f}" y1="{ym:.1f}" x2="{cx + box_w / 2:.1f}" y2="{ym:.1f}" stroke="{th["text"]}" stroke-width="2.2"/>')
        if show_mean:
            ymean = y_pos(p["mean"])
            pts = f"{cx:.1f},{ymean - 5:.1f} {cx + 5:.1f},{ymean:.1f} {cx:.1f},{ymean + 5:.1f} {cx - 5:.1f},{ymean:.1f}"
            parts.append(f'<polygon points="{pts}" fill="{th["bg"]}" stroke="{th["text"]}" stroke-width="1.4"/>')
        if show_strip:
            for vi, val in enumerate(p["values"]):
                jitter = ((vi % 5) - 2) * (box_w * 0.14)
                parts.append(f'<circle cx="{cx + jitter:.1f}" cy="{y_pos(val):.1f}" r="2.2" fill="{col}" fill-opacity="0.55"/>')
        for ov in p["outliers"]:
            parts.append(f'<circle cx="{cx:.1f}" cy="{y_pos(ov):.1f}" r="3.8" fill="none" stroke="{th["outlier"]}" stroke-width="1.6"/>')
        parts.append(f'<text x="{cx:.1f}" y="{top + ph + 20}" text-anchor="middle" fill="{th["text"]}" font-size="11.5">{_esc(p["name"])}</text>')
        parts.append("</g>")

    parts.append("</svg>")
    return {
        "group_count": len(parsed),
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
        if name == "compute_boxplot_stats":
            res = compute_boxplot_stats(payload["groups"])
        elif name == "render_boxplot_svg":
            res = render_boxplot_svg(
                payload["groups"],
                title=str(payload.get("title", "Distribution Boxplot")),
                y_label=str(payload.get("y_label", "Value")),
                theme=str(payload.get("theme", "light")),
                show_strip=bool(payload.get("show_strip", True)),
                show_mean=bool(payload.get("show_mean", True)),
                width=int(payload.get("width", 680)),
                height=int(payload.get("height", 400)),
            )
        elif name == "compare_groups":
            res = compare_groups(payload["groups"])
        elif name == "detect_skew_and_spread":
            res = detect_skew_and_spread(payload["groups"])
        elif name == "export_summary_table":
            res = export_summary_table(payload["groups"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Statistical boxplot SVG generator")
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
