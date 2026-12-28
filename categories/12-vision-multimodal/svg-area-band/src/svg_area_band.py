"""Pure-stdlib forecast uncertainty-band fan chart SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-area-band"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "axis": "#475569",
        "band_outer": "#60a5fa",
        "band_inner": "#2563eb",
        "median": "#1d4ed8",
        "actual": "#0f172a",
        "text": "#0f172a",
        "muted": "#64748b",
        "dot_stroke": "#ffffff",
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "axis": "#94a3b8",
        "band_outer": "#38bdf8",
        "band_inner": "#60a5fa",
        "median": "#93c5fd",
        "actual": "#fbbf24",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "dot_stroke": "#0f172a",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_fan_quantiles",
        "description": "Validate P10<=P25<=P50<=P75<=P90 monotonicity and compute interval widths.",
        "inputSchema": {
            "type": "object",
            "properties": {"rows": {"type": "array"}},
            "required": ["rows"],
        },
    },
    {
        "name": "evaluate_forecast_coverage",
        "description": "Compare realized actuals against 50%/80% bands and compute MAE and bias.",
        "inputSchema": {
            "type": "object",
            "properties": {"rows": {"type": "array"}},
            "required": ["rows"],
        },
    },
    {
        "name": "summarize_fan_horizon",
        "description": "Report terminal P50 projection, upside/downside range, and fan skewness.",
        "inputSchema": {
            "type": "object",
            "properties": {"rows": {"type": "array"}},
            "required": ["rows"],
        },
    },
    {
        "name": "render_fan_svg",
        "description": "Render an accessible dark/light nested P10-P90 / P25-P75 forecast fan chart SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["rows"],
        },
    },
    {
        "name": "export_fan_markdown",
        "description": "Export forecast quantile rows as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {"rows": {"type": "array"}},
            "required": ["rows"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_num(val: float) -> str:
    if abs(val) >= 100:
        return f"{val:.1f}".rstrip("0").rstrip(".") or "0"
    return f"{val:.2f}".rstrip("0").rstrip(".") or "0"


def _parse_rows(rows: list[Any], strict: bool = True) -> tuple[list[dict[str, Any]], list[str]]:
    if not isinstance(rows, list) or len(rows) < 2:
        raise ValueError("rows must contain at least 2 forecast step objects")
    parsed: list[dict[str, Any]] = []
    issues: list[str] = []
    for idx, raw in enumerate(rows):
        if not isinstance(raw, dict):
            raise ValueError(f"rows[{idx}] must be an object")
        lbl = str(raw.get("label") or f"T{idx + 1}").strip()
        p50 = float(raw["p50"])
        p10 = float(raw.get("p10", p50))
        p25 = float(raw.get("p25", (p10 + p50) * 0.5))
        p90 = float(raw.get("p90", p50))
        p75 = float(raw.get("p75", (p50 + p90) * 0.5))
        actual = float(raw["actual"]) if raw.get("actual") is not None else None
        qs = (p10, p25, p50, p75, p90)
        if not all(math.isfinite(x) for x in qs):
            raise ValueError(f"rows[{idx}] contains non-finite quantiles")
        if not (p10 <= p25 <= p50 <= p75 <= p90):
            issues.append(f"rows[{idx}] ({lbl}): quantiles violate p10<=p25<=p50<=p75<=p90")
        parsed.append({"label": lbl, "p10": p10, "p25": p25, "p50": p50, "p75": p75, "p90": p90, "actual": actual})
    if strict and issues:
        raise ValueError("; ".join(issues[:3]))
    return parsed, issues


def validate_fan_quantiles(rows: list[Any]) -> dict[str, Any]:
    """Validate monotonicity and compute 50%/80% band widths."""
    parsed, issues = _parse_rows(rows, strict=False)
    w80 = [round(r["p90"] - r["p10"], 4) for r in parsed]
    w50 = [round(r["p75"] - r["p25"], 4) for r in parsed]
    expansion = (w80[-1] / w80[0]) if w80[0] > 1e-9 else None
    return {
        "valid": len(issues) == 0,
        "row_count": len(parsed),
        "issues": issues,
        "band_80_widths": w80,
        "band_50_widths": w50,
        "spread_expansion_ratio": round(expansion, 3) if expansion is not None else None,
    }


def evaluate_forecast_coverage(rows: list[Any]) -> dict[str, Any]:
    """Compare realized actuals against 50%/80% intervals and compute MAE/bias."""
    parsed, _ = _parse_rows(rows, strict=True)
    obs = [r for r in parsed if r["actual"] is not None]
    if not obs:
        return {"observed_count": 0, "coverage_80_pct": None, "coverage_50_pct": None, "mae": None, "bias": None}
    in80 = sum(1 for r in obs if r["p10"] <= r["actual"] <= r["p90"])
    in50 = sum(1 for r in obs if r["p25"] <= r["actual"] <= r["p75"])
    mae = sum(abs(r["actual"] - r["p50"]) for r in obs) / len(obs)
    bias = sum(r["actual"] - r["p50"] for r in obs) / len(obs)
    return {
        "observed_count": len(obs),
        "coverage_80_pct": round((in80 / len(obs)) * 100.0, 2),
        "coverage_50_pct": round((in50 / len(obs)) * 100.0, 2),
        "mae": round(mae, 4),
        "bias": round(bias, 4),
    }


def summarize_fan_horizon(rows: list[Any]) -> dict[str, Any]:
    """Summarize terminal projection, upside/downside range, and skew."""
    parsed, _ = _parse_rows(rows, strict=True)
    end = parsed[-1]
    up = end["p90"] - end["p50"]
    down = end["p50"] - end["p10"]
    total = up + down
    skew = ((up - down) / total) if total > 1e-9 else 0.0
    return {
        "horizon_label": end["label"],
        "p10": end["p10"],
        "p50": end["p50"],
        "p90": end["p90"],
        "upside": round(up, 4),
        "downside": round(down, 4),
        "skew_index": round(skew, 4),
    }


def export_fan_markdown(rows: list[Any]) -> dict[str, Any]:
    """Export quantile forecast rows as a Markdown table."""
    parsed, _ = _parse_rows(rows, strict=True)
    md = ["| Period | P10 | P25 | P50 | P75 | P90 | Actual |", "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for r in parsed:
        act = _fmt_num(r["actual"]) if r["actual"] is not None else "-"
        md.append(f"| {r['label']} | {_fmt_num(r['p10'])} | {_fmt_num(r['p25'])} | {_fmt_num(r['p50'])} | {_fmt_num(r['p75'])} | {_fmt_num(r['p90'])} | {act} |")
    return {"row_count": len(parsed), "markdown": "\n".join(md)}


def render_fan_svg(
    rows: list[Any],
    title: str = "Forecast Uncertainty Fan Chart",
    theme: str = "light",
    width: int = 740,
    height: int = 400,
) -> dict[str, Any]:
    """Render an accessible dark/light nested forecast uncertainty-band SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    parsed, _ = _parse_rows(rows, strict=True)
    cov = evaluate_forecast_coverage(rows)
    hor = summarize_fan_horizon(rows)

    all_y = [r["p10"] for r in parsed] + [r["p90"] for r in parsed]
    all_y += [r["actual"] for r in parsed if r["actual"] is not None]
    y_lo, y_hi = min(all_y), max(all_y)
    span_y = max(1e-3, y_hi - y_lo)
    y_lo -= span_y * 0.08
    y_hi += span_y * 0.08

    w, h = max(440, int(width)), max(300, int(height))
    left, right, top, bottom = 58.0, 32.0, 62.0, 56.0
    plot_w = w - left - right
    plot_h = h - top - bottom
    n = len(parsed)

    def sx(i: int) -> float:
        return left + (i / (n - 1)) * plot_w

    def sy(v: float) -> float:
        return top + (y_hi - v) / (y_hi - y_lo) * plot_h

    sub = f"{n} periods | end P50: {_fmt_num(hor['p50'])} (P10–P90: {_fmt_num(hor['p10'])}–{_fmt_num(hor['p90'])})"
    if cov["observed_count"] > 0:
        sub += f" | 80% cov: {cov['coverage_80_pct']:.0f}%"

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="fn-title fn-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="fn-title">{_esc(title)}</title>',
        f'<desc id="fn-desc">{_esc(sub)}</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{_esc(sub)}</text>',
    ]

    for ti in range(5):
        yv = y_lo + (ti / 4.0) * (y_hi - y_lo)
        gy = sy(yv)
        parts.append(f'<line x1="{left:.1f}" y1="{gy:.1f}" x2="{left + plot_w:.1f}" y2="{gy:.1f}" stroke="{th["grid"]}" stroke-width="1"/>')
        parts.append(f'<text x="{left - 8:.1f}" y="{gy + 3.5:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="9.5">{_fmt_num(yv)}</text>')

    # Outer P10-P90 ribbon
    p90_pts = [(sx(i), sy(r["p90"])) for i, r in enumerate(parsed)]
    p10_pts = [(sx(i), sy(r["p10"])) for i in range(n - 1, -1, -1) for r in [parsed[i]]]
    parts.append(f'<polygon points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in p90_pts + p10_pts)}" fill="{th["band_outer"]}" fill-opacity="0.22"><title>80% interval (P10–P90)</title></polygon>')

    # Inner P25-P75 ribbon
    p75_pts = [(sx(i), sy(r["p75"])) for i, r in enumerate(parsed)]
    p25_pts = [(sx(i), sy(r["p25"])) for i in range(n - 1, -1, -1) for r in [parsed[i]]]
    parts.append(f'<polygon points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in p75_pts + p25_pts)}" fill="{th["band_inner"]}" fill-opacity="0.34"><title>50% interval (P25–P75)</title></polygon>')

    # P50 median line
    med_str = " ".join(f"{sx(i):.1f},{sy(r['p50']):.1f}" for i, r in enumerate(parsed))
    parts.append(f'<polyline points="{med_str}" fill="none" stroke="{th["median"]}" stroke-width="2.4" stroke-linejoin="round"><title>Median (P50)</title></polyline>')

    # Actuals line + markers
    act_pts = [(i, r) for i, r in enumerate(parsed) if r["actual"] is not None]
    if len(act_pts) >= 2:
        act_str = " ".join(f"{sx(i):.1f},{sy(r['actual']):.1f}" for i, r in act_pts)
        parts.append(f'<polyline points="{act_str}" fill="none" stroke="{th["actual"]}" stroke-width="2.0" stroke-dasharray="4 3"/>')
    for i, r in act_pts:
        tip = f"{r['label']}: actual={_fmt_num(r['actual'])}, P50={_fmt_num(r['p50'])}, P10–P90={_fmt_num(r['p10'])}–{_fmt_num(r['p90'])}"
        parts.append(f'<circle cx="{sx(i):.1f}" cy="{sy(r["actual"]):.1f}" r="3.8" fill="{th["actual"]}" stroke="{th["dot_stroke"]}" stroke-width="1.2"><title>{_esc(tip)}</title></circle>')

    # X axis labels
    step = max(1, n // 7)
    for i, r in enumerate(parsed):
        if i % step == 0 or i == n - 1:
            parts.append(f'<text x="{sx(i):.1f}" y="{top + plot_h + 16:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="9.5">{_esc(r["label"])}</text>')

    parts.append(f'<line x1="{left:.1f}" y1="{top:.1f}" x2="{left:.1f}" y2="{top + plot_h:.1f}" stroke="{th["axis"]}" stroke-width="1.2"/>')
    parts.append(f'<line x1="{left:.1f}" y1="{top + plot_h:.1f}" x2="{left + plot_w:.1f}" y2="{top + plot_h:.1f}" stroke="{th["axis"]}" stroke-width="1.2"/>')
    ly = h - 16.0
    parts.append(f'<rect x="24" y="{ly - 9:.1f}" width="10" height="10" rx="2" fill="{th["band_outer"]}" fill-opacity="0.45"/>')
    parts.append(f'<text x="38" y="{ly:.1f}" fill="{th["muted"]}" font-size="9.5">P10–P90</text>')
    parts.append(f'<rect x="98" y="{ly - 9:.1f}" width="10" height="10" rx="2" fill="{th["band_inner"]}" fill-opacity="0.65"/>')
    parts.append(f'<text x="112" y="{ly:.1f}" fill="{th["muted"]}" font-size="9.5">P25–P75</text>')
    parts.append(f'<line x1="176" y1="{ly - 4:.1f}" x2="192" y2="{ly - 4:.1f}" stroke="{th["median"]}" stroke-width="2.2"/>')
    parts.append(f'<text x="197" y="{ly:.1f}" fill="{th["muted"]}" font-size="9.5">P50 median</text>')
    if act_pts:
        parts.append(f'<circle cx="272" cy="{ly - 4:.1f}" r="3.5" fill="{th["actual"]}"/>')
        parts.append(f'<text x="280" y="{ly:.1f}" fill="{th["muted"]}" font-size="9.5">Actual</text>')
    parts.append("</svg>")
    return {
        "row_count": n,
        "observed_count": cov["observed_count"],
        "coverage_80_pct": cov["coverage_80_pct"],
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
        if name == "validate_fan_quantiles":
            res = validate_fan_quantiles(payload["rows"])
        elif name == "evaluate_forecast_coverage":
            res = evaluate_forecast_coverage(payload["rows"])
        elif name == "summarize_fan_horizon":
            res = summarize_fan_horizon(payload["rows"])
        elif name == "render_fan_svg":
            res = render_fan_svg(
                payload["rows"],
                title=str(payload.get("title", "Forecast Uncertainty Fan Chart")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 740)), height=int(payload.get("height", 400)),
            )
        elif name == "export_fan_markdown":
            res = export_fan_markdown(payload["rows"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Forecast uncertainty fan chart SVG generator")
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
