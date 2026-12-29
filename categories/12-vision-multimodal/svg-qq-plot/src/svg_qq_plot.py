"""Pure-stdlib statistical Q-Q and P-P normality probability-plot SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-svg-qq-plot"
_SVG_NS = "http://www.w3.org/2000/svg"
_SQRT2 = math.sqrt(2.0)

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "axis": "#475569",
        "ref_line": "#dc2626",
        "envelope": "#2563eb",
        "dot": "#2563eb",
        "text": "#0f172a",
        "muted": "#64748b",
        "dot_stroke": "#ffffff",
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "axis": "#94a3b8",
        "ref_line": "#fb7185",
        "envelope": "#60a5fa",
        "dot": "#38bdf8",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "dot_stroke": "#0f172a",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_qq_points",
        "description": "Compute theoretical normal vs sample quantiles, OLS reference line, and 95% envelope.",
        "inputSchema": {
            "type": "object",
            "properties": {"values": {"type": "array"}},
            "required": ["values"],
        },
    },
    {
        "name": "compute_pp_points",
        "description": "Compute empirical vs theoretical normal CDF points and max deviation (D statistic).",
        "inputSchema": {
            "type": "object",
            "properties": {"values": {"type": "array"}},
            "required": ["values"],
        },
    },
    {
        "name": "assess_normality_stats",
        "description": "Compute mean, stdev, skewness, excess kurtosis, Q-Q R^2, D stat, and normality verdict.",
        "inputSchema": {
            "type": "object",
            "properties": {"values": {"type": "array"}},
            "required": ["values"],
        },
    },
    {
        "name": "render_qq_svg",
        "description": "Render an accessible dark/light Q-Q or P-P normality probability-plot SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array"},
                "mode": {"type": "string", "enum": ["qq", "pp"]},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["values"],
        },
    },
    {
        "name": "export_qq_markdown",
        "description": "Export sample quantile diagnostics as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {"values": {"type": "array"}},
            "required": ["values"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_num(val: float) -> str:
    return f"{val:.3f}".rstrip("0").rstrip(".") or "0"


def _norm_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / _SQRT2))


def _norm_ppf(p: float) -> float:
    """Standard normal inverse CDF via bisection on math.erf."""
    target = max(1e-6, min(1.0 - 1e-6, p))
    lo, hi = -6.0, 6.0
    for _ in range(48):
        mid = 0.5 * (lo + hi)
        if _norm_cdf(mid) < target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _norm_pdf(z: float) -> float:
    return math.exp(-0.5 * z * z) / math.sqrt(2.0 * math.pi)


def _validate_values(values: list[Any]) -> list[float]:
    if not isinstance(values, list) or len(values) < 4:
        raise ValueError("values must contain at least 4 numeric observations")
    nums = sorted(float(v) for v in values)
    if not all(math.isfinite(x) for x in nums):
        raise ValueError("values must be finite numbers")
    return nums


def compute_qq_points(values: list[Any]) -> dict[str, Any]:
    """Compute theoretical normal quantiles vs sample quantiles and 95% envelope."""
    sv = _validate_values(values)
    n = len(sv)
    mean = sum(sv) / n
    sd = statistics.stdev(sv) if n >= 2 else 1.0
    if sd <= 1e-12:
        sd = 1.0

    # Blom plotting position (i - 0.375) / (n + 0.25)
    zs = [_norm_ppf((i + 0.625) / (n + 0.25)) for i in range(n)]
    mz = sum(zs) / n
    szz = sum((z - mz) ** 2 for z in zs)
    slope = sum((z - mz) * (y - mean) for z, y in zip(zs, sv)) / szz if szz > 0 else sd
    intercept = mean - slope * mz

    y_hat = [intercept + slope * z for z in zs]
    ss_res = sum((y - yh) ** 2 for y, yh in zip(sv, y_hat))
    ss_tot = sum((y - mean) ** 2 for y in sv)
    r2 = (1.0 - ss_res / ss_tot) if ss_tot > 0 else 1.0

    points = []
    for i, (z, y, yh) in enumerate(zip(zs, sv, y_hat)):
        p = (i + 0.625) / (n + 0.25)
        se = (slope / max(1e-4, _norm_pdf(z))) * math.sqrt(p * (1.0 - p) / n)
        margin = 1.96 * se
        points.append({
            "index": i,
            "theoretical": round(z, 4),
            "sample": round(y, 4),
            "fit": round(yh, 4),
            "lower": round(yh - margin, 4),
            "upper": round(yh + margin, 4),
            "residual": round(y - yh, 4),
        })

    return {
        "count": n,
        "slope": round(slope, 4),
        "intercept": round(intercept, 4),
        "r_squared": round(max(0.0, min(1.0, r2)), 4),
        "points": points,
    }


def compute_pp_points(values: list[Any]) -> dict[str, Any]:
    """Compute empirical CDF vs theoretical normal CDF pairs and max deviation."""
    sv = _validate_values(values)
    n = len(sv)
    mean = sum(sv) / n
    sd = statistics.stdev(sv) if n >= 2 else 1.0
    if sd <= 1e-12:
        sd = 1.0
    points = []
    max_d = 0.0
    for i, x in enumerate(sv):
        p_emp = (i + 0.5) / n
        p_theo = _norm_cdf((x - mean) / sd)
        diff = abs(p_emp - p_theo)
        max_d = max(max_d, diff)
        points.append({"index": i, "sample": round(x, 4), "theoretical_cdf": round(p_theo, 4), "empirical_cdf": round(p_emp, 4), "diff": round(diff, 4)})
    return {"count": n, "d_stat": round(max_d, 4), "points": points}


def assess_normality_stats(values: list[Any]) -> dict[str, Any]:
    """Compute skewness, excess kurtosis, Q-Q R^2, D statistic, and heuristic verdict."""
    sv = _validate_values(values)
    n = len(sv)
    mean = sum(sv) / n
    sd = statistics.pstdev(sv)
    if sd <= 1e-12:
        skew = 0.0
        ex_kurt = 0.0
    else:
        skew = sum(((x - mean) / sd) ** 3 for x in sv) / n
        ex_kurt = (sum(((x - mean) / sd) ** 4 for x in sv) / n) - 3.0
    qq = compute_qq_points(sv)
    pp = compute_pp_points(sv)
    r2 = qq["r_squared"]
    d_stat = pp["d_stat"]
    crit_approx = 1.36 / math.sqrt(n)
    if r2 >= 0.94 and d_stat <= crit_approx:
        verdict = "consistent_with_normal"
    elif r2 >= 0.88:
        verdict = "mild_departure"
    else:
        verdict = "non_normal"
    return {
        "count": n,
        "mean": round(mean, 4),
        "stdev": round(sd, 4),
        "skewness": round(skew, 4),
        "excess_kurtosis": round(ex_kurt, 4),
        "qq_r_squared": r2,
        "ks_d_stat": d_stat,
        "ks_critical_95": round(crit_approx, 4),
        "verdict": verdict,
    }


def export_qq_markdown(values: list[Any]) -> dict[str, Any]:
    """Export quantile diagnostics as a Markdown table."""
    qq = compute_qq_points(values)
    md = ["| # | Theoretical Z | Sample | Fit | Residual |", "| ---: | ---: | ---: | ---: | ---: |"]
    for p in qq["points"]:
        md.append(f"| {p['index'] + 1} | {p['theoretical']:.3f} | {_fmt_num(p['sample'])} | {_fmt_num(p['fit'])} | {_fmt_num(p['residual'])} |")
    return {"r_squared": qq["r_squared"], "markdown": "\n".join(md)}


def render_qq_svg(
    values: list[Any],
    mode: str = "qq",
    title: str = "Normality Probability Plot",
    theme: str = "light",
    width: int = 640,
    height: int = 440,
) -> dict[str, Any]:
    """Render an accessible dark/light Q-Q or P-P normality probability-plot SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    m_key = (mode or "qq").strip().lower()
    if m_key not in {"qq", "pp"}:
        raise ValueError("mode must be 'qq' or 'pp'")
    th = _THEMES[t_key]
    diag = assess_normality_stats(values)
    w, h = max(420, int(width)), max(320, int(height))
    left, right, top, bottom = 62.0, 30.0, 62.0, 48.0
    plot_w = w - left - right
    plot_h = h - top - bottom

    sub = f"n={diag['count']} | R²={diag['qq_r_squared']:.3f} | skew={diag['skewness']:.2f} | {diag['verdict']}"
    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="qq-title qq-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="qq-title">{_esc(title)}</title>',
        f'<desc id="qq-desc">{m_key.upper()} probability plot: {_esc(sub)}</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{_esc(sub)}</text>',
    ]

    if m_key == "qq":
        data = compute_qq_points(values)
        pts = data["points"]
        x_lo = min(p["theoretical"] for p in pts)
        x_hi = max(p["theoretical"] for p in pts)
        pad_x = max(0.1, (x_hi - x_lo) * 0.08)
        x_lo -= pad_x
        x_hi += pad_x
        all_y = [p["sample"] for p in pts] + [p["fit"] for p in pts]
        y_lo, y_hi = min(all_y), max(all_y)
        pad_y = max(0.1, (y_hi - y_lo) * 0.12)
        y_lo -= pad_y
        y_hi += pad_y

        def sx(x: float) -> float:
            return left + ((x - x_lo) / (x_hi - x_lo)) * plot_w

        def sy(y: float) -> float:
            return top + (y_hi - y) / (y_hi - y_lo) * plot_h

        for ti in range(5):
            f = ti / 4.0
            xv, yv = x_lo + f * (x_hi - x_lo), y_lo + f * (y_hi - y_lo)
            gx, gy = sx(xv), sy(yv)
            parts.append(f'<line x1="{gx:.1f}" y1="{top:.1f}" x2="{gx:.1f}" y2="{top + plot_h:.1f}" stroke="{th["grid"]}" stroke-width="1"/>')
            parts.append(f'<line x1="{left:.1f}" y1="{gy:.1f}" x2="{left + plot_w:.1f}" y2="{gy:.1f}" stroke="{th["grid"]}" stroke-width="1"/>')
            parts.append(f'<text x="{gx:.1f}" y="{top + plot_h + 16:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="9">{_fmt_num(xv)}</text>')
            parts.append(f'<text x="{left - 8:.1f}" y="{gy + 3.5:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="9">{_fmt_num(yv)}</text>')

        # 95% confidence envelope polygon (clamped to plot vertical bounds)
        up_pts = [(sx(p["theoretical"]), sy(max(y_lo, min(y_hi, p["upper"])))) for p in pts]
        lo_pts = [(sx(p["theoretical"]), sy(max(y_lo, min(y_hi, p["lower"])))) for p in reversed(pts)]
        env = " ".join(f"{px:.1f},{py:.1f}" for px, py in up_pts + lo_pts)
        parts.append(f'<polygon points="{env}" fill="{th["envelope"]}" fill-opacity="0.14"><title>95% confidence envelope</title></polygon>')
        # OLS reference line
        rx0, ry0 = sx(x_lo), sy(data["intercept"] + data["slope"] * x_lo)
        rx1, ry1 = sx(x_hi), sy(data["intercept"] + data["slope"] * x_hi)
        parts.append(f'<line x1="{rx0:.1f}" y1="{ry0:.1f}" x2="{rx1:.1f}" y2="{ry1:.1f}" stroke="{th["ref_line"]}" stroke-width="1.8" stroke-dasharray="5 3"/>')
        for p in pts:
            tip = f"z={p['theoretical']:.2f}, sample={_fmt_num(p['sample'])}, resid={_fmt_num(p['residual'])}"
            parts.append(f'<circle cx="{sx(p["theoretical"]):.1f}" cy="{sy(p["sample"]):.1f}" r="4.0" fill="{th["dot"]}" stroke="{th["dot_stroke"]}" stroke-width="1.1"><title>{_esc(tip)}</title></circle>')
        parts.append(f'<text x="{left + plot_w * 0.5:.1f}" y="{h - 12:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="10">Theoretical Normal Quantiles</text>')
    else:
        pp = compute_pp_points(values)
        def px(v: float) -> float:
            return left + v * plot_w
        def py(v: float) -> float:
            return top + (1.0 - v) * plot_h
        for ti in range(5):
            f = ti / 4.0
            parts.append(f'<line x1="{px(f):.1f}" y1="{top:.1f}" x2="{px(f):.1f}" y2="{top + plot_h:.1f}" stroke="{th["grid"]}" stroke-width="1"/>')
            parts.append(f'<line x1="{left:.1f}" y1="{py(f):.1f}" x2="{left + plot_w:.1f}" y2="{py(f):.1f}" stroke="{th["grid"]}" stroke-width="1"/>')
            parts.append(f'<text x="{px(f):.1f}" y="{top + plot_h + 16:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="9">{f:.2f}</text>')
            parts.append(f'<text x="{left - 8:.1f}" y="{py(f) + 3.5:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="9">{f:.2f}</text>')
        parts.append(f'<line x1="{px(0):.1f}" y1="{py(0):.1f}" x2="{px(1):.1f}" y2="{py(1):.1f}" stroke="{th["ref_line"]}" stroke-width="1.8" stroke-dasharray="5 3"/>')
        for p in pp["points"]:
            tip = f"theo={p['theoretical_cdf']:.3f}, emp={p['empirical_cdf']:.3f}, diff={p['diff']:.3f}"
            parts.append(f'<circle cx="{px(p["theoretical_cdf"]):.1f}" cy="{py(p["empirical_cdf"]):.1f}" r="4.0" fill="{th["dot"]}" stroke="{th["dot_stroke"]}" stroke-width="1.1"><title>{_esc(tip)}</title></circle>')
        parts.append(f'<text x="{left + plot_w * 0.5:.1f}" y="{h - 12:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="10">Theoretical Normal CDF</text>')

    parts.append(f'<line x1="{left:.1f}" y1="{top:.1f}" x2="{left:.1f}" y2="{top + plot_h:.1f}" stroke="{th["axis"]}" stroke-width="1.2"/>')
    parts.append(f'<line x1="{left:.1f}" y1="{top + plot_h:.1f}" x2="{left + plot_w:.1f}" y2="{top + plot_h:.1f}" stroke="{th["axis"]}" stroke-width="1.2"/>')
    parts.append("</svg>")
    return {
        "mode": m_key,
        "count": diag["count"],
        "qq_r_squared": diag["qq_r_squared"],
        "verdict": diag["verdict"],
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
        if name == "compute_qq_points":
            res = compute_qq_points(payload["values"])
        elif name == "compute_pp_points":
            res = compute_pp_points(payload["values"])
        elif name == "assess_normality_stats":
            res = assess_normality_stats(payload["values"])
        elif name == "render_qq_svg":
            res = render_qq_svg(
                payload["values"],
                mode=str(payload.get("mode", "qq")),
                title=str(payload.get("title", "Normality Probability Plot")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 640)), height=int(payload.get("height", 440)),
            )
        elif name == "export_qq_markdown":
            res = export_qq_markdown(payload["values"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Q-Q and P-P normality plot SVG generator")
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
