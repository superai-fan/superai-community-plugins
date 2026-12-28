"""Pure-stdlib dual-sample ECDF step-curve and KS-distance SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-ecdf-step"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "axis": "#475569",
        "base": "#2563eb",
        "treat": "#059669",
        "ks": "#dc2626",
        "guide": "#94a3b8",
        "text": "#0f172a",
        "muted": "#64748b",
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "axis": "#94a3b8",
        "base": "#60a5fa",
        "treat": "#34d399",
        "ks": "#f87171",
        "guide": "#64748b",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_ecdf_curve",
        "description": "Compute exact ECDF step coordinates and p50/p90/p95/p99 quantiles.",
        "inputSchema": {
            "type": "object",
            "properties": {"values": {"type": "array"}},
            "required": ["values"],
        },
    },
    {
        "name": "compute_ks_distance",
        "description": "Compute two-sample Kolmogorov-Smirnov D statistic, location, and asymptotic p-value.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "array"},
                "treatment": {"type": "array"},
            },
            "required": ["baseline", "treatment"],
        },
    },
    {
        "name": "compare_percentile_shift",
        "description": "Compare p10/p25/p50/p75/p90/p95/p99 shifts between baseline and treatment.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "array"},
                "treatment": {"type": "array"},
            },
            "required": ["baseline", "treatment"],
        },
    },
    {
        "name": "render_ecdf_svg",
        "description": "Render an accessible dark/light dual-sample ECDF step-curve SVG with KS connector.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "array"},
                "treatment": {"type": "array"},
                "baseline_label": {"type": "string"},
                "treatment_label": {"type": "string"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["baseline"],
        },
    },
    {
        "name": "export_ecdf_markdown",
        "description": "Export percentile comparison between baseline and treatment as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "array"},
                "treatment": {"type": "array"},
            },
            "required": ["baseline", "treatment"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_num(val: float) -> str:
    if abs(val) >= 100:
        return f"{val:.1f}".rstrip("0").rstrip(".") or "0"
    return f"{val:.2f}".rstrip("0").rstrip(".") or "0"


def _validate(values: list[Any], name: str = "values") -> list[float]:
    if not isinstance(values, list) or len(values) < 2:
        raise ValueError(f"{name} must contain at least 2 numeric observations")
    nums = sorted(float(v) for v in values)
    if not all(math.isfinite(x) for x in nums):
        raise ValueError(f"{name} contains non-finite values")
    return nums


def _quantile(sv: list[float], q: float) -> float:
    pos = q * (len(sv) - 1)
    lo = int(math.floor(pos))
    hi = min(len(sv) - 1, lo + 1)
    return sv[lo] + (pos - lo) * (sv[hi] - sv[lo])


def _ecdf_at(sv: list[float], x: float) -> float:
    cnt = 0
    for v in sv:
        if v <= x:
            cnt += 1
        else:
            break
    return cnt / len(sv)


def compute_ecdf_curve(values: list[Any]) -> dict[str, Any]:
    """Compute exact empirical CDF points and key percentiles."""
    sv = _validate(values, "values")
    n = len(sv)
    pts: list[dict[str, float]] = []
    i = 0
    while i < n:
        val = sv[i]
        while i + 1 < n and sv[i + 1] == val:
            i += 1
        pts.append({"x": round(val, 4), "p": round((i + 1) / n, 4)})
        i += 1
    pcts = {k: round(_quantile(sv, q), 4) for k, q in (("p50", 0.5), ("p90", 0.9), ("p95", 0.95), ("p99", 0.99))}
    return {"count": n, "min": sv[0], "max": sv[-1], "percentiles": pcts, "points": pts}


def compute_ks_distance(baseline: list[Any], treatment: list[Any]) -> dict[str, Any]:
    """Compute exact two-sample KS distance D, max-gap x, and asymptotic p-value."""
    s1 = _validate(baseline, "baseline")
    s2 = _validate(treatment, "treatment")
    grid = sorted(set(s1) | set(s2))
    best_d = 0.0
    best_x = grid[0]
    p1_at, p2_at = 0.0, 0.0
    for x in grid:
        f1 = _ecdf_at(s1, x)
        f2 = _ecdf_at(s2, x)
        d = abs(f1 - f2)
        if d > best_d:
            best_d = d
            best_x = x
            p1_at, p2_at = f1, f2

    n1, n2 = len(s1), len(s2)
    en = math.sqrt((n1 * n2) / (n1 + n2))
    lam = (en + 0.12 + 0.11 / max(1.0, en)) * best_d
    # Kolmogorov survival series approximation
    p_val = 0.0
    for k in range(1, 12):
        p_val += 2.0 * ((-1) ** (k - 1)) * math.exp(-2.0 * (k * k) * (lam * lam))
    p_val = max(0.0, min(1.0, p_val))
    crit = 1.36 / en
    return {
        "n_baseline": n1,
        "n_treatment": n2,
        "ks_d": round(best_d, 4),
        "x_at_max": round(best_x, 4),
        "cdf_baseline": round(p1_at, 4),
        "cdf_treatment": round(p2_at, 4),
        "critical_05": round(crit, 4),
        "p_value_approx": round(p_val, 5),
        "significant_05": best_d > crit,
    }


def compare_percentile_shift(baseline: list[Any], treatment: list[Any]) -> dict[str, Any]:
    """Compare key percentile shifts between baseline and treatment."""
    s1 = _validate(baseline, "baseline")
    s2 = _validate(treatment, "treatment")
    rows = []
    for label, q in (("p10", 0.1), ("p25", 0.25), ("p50", 0.5), ("p75", 0.75), ("p90", 0.9), ("p95", 0.95), ("p99", 0.99)):
        b = _quantile(s1, q)
        t = _quantile(s2, q)
        d = t - b
        pct = ((d / abs(b)) * 100.0) if abs(b) > 1e-12 else None
        rows.append({"percentile": label, "baseline": round(b, 4), "treatment": round(t, 4), "delta": round(d, 4), "delta_pct": round(pct, 2) if pct is not None else None})
    return {"rows": rows}


def export_ecdf_markdown(baseline: list[Any], treatment: list[Any]) -> dict[str, Any]:
    """Export percentile comparison as Markdown table."""
    ks = compute_ks_distance(baseline, treatment)
    sh = compare_percentile_shift(baseline, treatment)
    md = ["| Percentile | Baseline | Treatment | Delta | Delta % |", "| --- | ---: | ---: | ---: | ---: |"]
    for r in sh["rows"]:
        dp = f"{r['delta_pct']:+.1f}%" if r["delta_pct"] is not None else "-"
        md.append(f"| {r['percentile']} | {_fmt_num(r['baseline'])} | {_fmt_num(r['treatment'])} | {r['delta']:+g} | {dp} |")
    return {"ks_d": ks["ks_d"], "markdown": "\n".join(md)}


def _step_polyline(pts: list[dict[str, float]], x_lo: float, x_hi: float, sx, sy) -> str:
    coords = [f"{sx(x_lo):.1f},{sy(0.0):.1f}"]
    prev_p = 0.0
    for pt in pts:
        coords.append(f"{sx(pt['x']):.1f},{sy(prev_p):.1f}")
        coords.append(f"{sx(pt['x']):.1f},{sy(pt['p']):.1f}")
        prev_p = pt["p"]
    coords.append(f"{sx(x_hi):.1f},{sy(1.0):.1f}")
    return " ".join(coords)


def render_ecdf_svg(
    baseline: list[Any],
    treatment: list[Any] | None = None,
    baseline_label: str = "Baseline",
    treatment_label: str = "Treatment",
    title: str = "ECDF & KS Comparison",
    theme: str = "light",
    width: int = 720,
    height: int = 420,
) -> dict[str, Any]:
    """Render an accessible dark/light dual-sample ECDF step-curve SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    c1 = compute_ecdf_curve(baseline)
    c2 = compute_ecdf_curve(treatment) if treatment is not None else None
    ks = compute_ks_distance(baseline, treatment) if treatment is not None else None

    x_lo = min(c1["min"], c2["min"] if c2 else c1["min"])
    x_hi = max(c1["max"], c2["max"] if c2 else c1["max"])
    pad_x = max(1e-3, (x_hi - x_lo) * 0.06)
    x_lo -= pad_x
    x_hi += pad_x

    w, h = max(440, int(width)), max(300, int(height))
    left, right, top, bottom = 58.0, 36.0, 62.0, 56.0
    plot_w = w - left - right
    plot_h = h - top - bottom

    def sx(v: float) -> float:
        return left + ((v - x_lo) / (x_hi - x_lo)) * plot_w

    def sy(p: float) -> float:
        return top + (1.0 - p) * plot_h

    sub = f"n={c1['count']}" + (f" vs {c2['count']} | KS D={ks['ks_d']:.3f} @ {_fmt_num(ks['x_at_max'])}" if c2 and ks else f" | p50={_fmt_num(c1['percentiles']['p50'])} | p90={_fmt_num(c1['percentiles']['p90'])}")
    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="ec-title ec-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="ec-title">{_esc(title)}</title>',
        f'<desc id="ec-desc">ECDF step curve: {_esc(sub)}</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{_esc(sub)}</text>',
    ]

    # X grid
    for ti in range(5):
        xv = x_lo + (ti / 4.0) * (x_hi - x_lo)
        gx = sx(xv)
        parts.append(f'<line x1="{gx:.1f}" y1="{top:.1f}" x2="{gx:.1f}" y2="{top + plot_h:.1f}" stroke="{th["grid"]}" stroke-width="1"/>')
        parts.append(f'<text x="{gx:.1f}" y="{top + plot_h + 16:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="9.5">{_fmt_num(xv)}</text>')

    # p50 / p90 / p99 horizontal crosshair guides
    for lbl, p_val in (("p50", 0.5), ("p90", 0.9), ("p99", 0.99)):
        gy = sy(p_val)
        parts.append(f'<line x1="{left:.1f}" y1="{gy:.1f}" x2="{left + plot_w:.1f}" y2="{gy:.1f}" stroke="{th["guide"]}" stroke-width="1" stroke-dasharray="4 3"/>')
        parts.append(f'<text x="{left - 8:.1f}" y="{gy + 3.5:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="9">{lbl}</text>')

    # Curves
    parts.append(f'<polyline points="{_step_polyline(c1["points"], x_lo, x_hi, sx, sy)}" fill="none" stroke="{th["base"]}" stroke-width="2.4"><title>{_esc(baseline_label)} (n={c1["count"]}, p50={_fmt_num(c1["percentiles"]["p50"])})</title></polyline>')
    if c2:
        parts.append(f'<polyline points="{_step_polyline(c2["points"], x_lo, x_hi, sx, sy)}" fill="none" stroke="{th["treat"]}" stroke-width="2.4"><title>{_esc(treatment_label)} (n={c2["count"]}, p50={_fmt_num(c2["percentiles"]["p50"])})</title></polyline>')
    if ks and ks["ks_d"] > 0:
        kx = sx(ks["x_at_max"])
        ky1, ky2 = sy(ks["cdf_baseline"]), sy(ks["cdf_treatment"])
        parts.append(f'<line x1="{kx:.1f}" y1="{ky1:.1f}" x2="{kx:.1f}" y2="{ky2:.1f}" stroke="{th["ks"]}" stroke-width="2.2"><title>KS D={ks["ks_d"]:.4f} at x={_fmt_num(ks["x_at_max"])}</title></line>')
        parts.append(f'<circle cx="{kx:.1f}" cy="{ky1:.1f}" r="3.4" fill="{th["ks"]}"/>')
        parts.append(f'<circle cx="{kx:.1f}" cy="{ky2:.1f}" r="3.4" fill="{th["ks"]}"/>')
        parts.append(f'<text x="{kx + 6:.1f}" y="{(ky1 + ky2) * 0.5 + 3:.1f}" fill="{th["ks"]}" font-size="9.5" font-weight="700">D={ks["ks_d"]:.2f}</text>')

    parts.append(f'<line x1="{left:.1f}" y1="{top:.1f}" x2="{left:.1f}" y2="{top + plot_h:.1f}" stroke="{th["axis"]}" stroke-width="1.2"/>')
    parts.append(f'<line x1="{left:.1f}" y1="{top + plot_h:.1f}" x2="{left + plot_w:.1f}" y2="{top + plot_h:.1f}" stroke="{th["axis"]}" stroke-width="1.2"/>')
    ly = h - 16.0
    parts.append(f'<line x1="24" y1="{ly - 4:.1f}" x2="40" y2="{ly - 4:.1f}" stroke="{th["base"]}" stroke-width="2.4"/>')
    parts.append(f'<text x="45" y="{ly:.1f}" fill="{th["text"]}" font-size="10">{_esc(baseline_label)}</text>')
    if c2:
        parts.append(f'<line x1="138" y1="{ly - 4:.1f}" x2="154" y2="{ly - 4:.1f}" stroke="{th["treat"]}" stroke-width="2.4"/>')
        parts.append(f'<text x="159" y="{ly:.1f}" fill="{th["text"]}" font-size="10">{_esc(treatment_label)}</text>')
    parts.append("</svg>")
    return {
        "n_baseline": c1["count"],
        "n_treatment": c2["count"] if c2 else 0,
        "ks_d": ks["ks_d"] if ks else None,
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
        if name == "compute_ecdf_curve":
            res = compute_ecdf_curve(payload["values"])
        elif name == "compute_ks_distance":
            res = compute_ks_distance(payload["baseline"], payload["treatment"])
        elif name == "compare_percentile_shift":
            res = compare_percentile_shift(payload["baseline"], payload["treatment"])
        elif name == "render_ecdf_svg":
            res = render_ecdf_svg(
                payload["baseline"],
                treatment=payload.get("treatment"),
                baseline_label=str(payload.get("baseline_label", "Baseline")),
                treatment_label=str(payload.get("treatment_label", "Treatment")),
                title=str(payload.get("title", "ECDF & KS Comparison")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 720)), height=int(payload.get("height", 420)),
            )
        elif name == "export_ecdf_markdown":
            res = export_ecdf_markdown(payload["baseline"], payload["treatment"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="ECDF step-curve and KS SVG generator")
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
