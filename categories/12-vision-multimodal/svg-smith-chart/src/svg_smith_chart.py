"""Pure-stdlib RF Smith chart and Nyquist polar phase-magnitude SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-smith-chart"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#cbd5e1",
        "axis": "#475569",
        "unit": "#0f172a",
        "trace": "#2563eb",
        "dot": "#059669",
        "crit": "#dc2626",
        "text": "#0f172a",
        "muted": "#64748b",
        "dot_stroke": "#ffffff",
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "axis": "#94a3b8",
        "unit": "#e2e8f0",
        "trace": "#60a5fa",
        "dot": "#34d399",
        "crit": "#f87171",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "dot_stroke": "#0f172a",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "impedance_to_gamma",
        "description": "Convert normalized impedances (r + jx) into Gamma, VSWR, return loss (dB), and phase.",
        "inputSchema": {
            "type": "object",
            "properties": {"points": {"type": "array"}},
            "required": ["points"],
        },
    },
    {
        "name": "gamma_to_impedance",
        "description": "Convert reflection coefficients Gamma (re, im) back to normalized impedance and admittance.",
        "inputSchema": {
            "type": "object",
            "properties": {"gammas": {"type": "array"}},
            "required": ["gammas"],
        },
    },
    {
        "name": "summarize_rf_match",
        "description": "Summarize best/worst VSWR, min return loss, matched share, and mismatch loss.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "vswr_target": {"type": "number"},
            },
            "required": ["points"],
        },
    },
    {
        "name": "render_smith_svg",
        "description": "Render an accessible dark/light Smith chart or Nyquist polar locus SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {"type": "array"},
                "mode": {"type": "string", "enum": ["smith", "nyquist"]},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["points"],
        },
    },
    {
        "name": "export_rf_markdown",
        "description": "Export RF sweep impedance and matching metrics as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {"points": {"type": "array"}},
            "required": ["points"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _parse_z_points(points: list[Any]) -> list[tuple[str, float, float]]:
    if not isinstance(points, list) or not points:
        raise ValueError("points must be a non-empty list")
    out: list[tuple[str, float, float]] = []
    for idx, raw in enumerate(points):
        if isinstance(raw, dict) and "r" in raw and "x" in raw:
            lbl = str(raw.get("label") or raw.get("freq") or f"P{idx + 1}").strip()
            r, x = float(raw["r"]), float(raw["x"])
        elif isinstance(raw, (list, tuple)) and len(raw) >= 2:
            if len(raw) >= 3 and isinstance(raw[0], str):
                lbl, r, x = str(raw[0]), float(raw[1]), float(raw[2])
            else:
                lbl, r, x = f"P{idx + 1}", float(raw[0]), float(raw[1])
        else:
            raise ValueError(f"points[{idx}] must be {{'r': num, 'x': num}} or [r, x]")
        if not (math.isfinite(r) and math.isfinite(x)):
            raise ValueError(f"points[{idx}] contains non-finite values")
        out.append((lbl, r, x))
    return out


def impedance_to_gamma(points: list[Any]) -> dict[str, Any]:
    """Convert normalized impedances z = r + jx to reflection coefficient Gamma."""
    pts = _parse_z_points(points)
    results = []
    for lbl, r, x in pts:
        z = complex(r, x)
        if abs(z + 1.0) < 1e-12:
            raise ValueError(f"Point {lbl!r}: z = -1 causes division by zero")
        g = (z - 1.0) / (z + 1.0)
        mag = abs(g)
        phase_deg = math.degrees(math.atan2(g.imag, g.real))
        vswr = ((1.0 + mag) / (1.0 - mag)) if mag < 0.999999 else 9999.0
        rl_db = (-20.0 * math.log10(mag)) if mag > 1e-9 else 180.0
        ml_db = (-10.0 * math.log10(max(1e-9, 1.0 - mag * mag))) if mag < 0.999999 else 90.0
        results.append({
            "label": lbl,
            "r": round(r, 4),
            "x": round(x, 4),
            "gamma_re": round(g.real, 5),
            "gamma_im": round(g.imag, 5),
            "gamma_mag": round(mag, 5),
            "phase_deg": round(phase_deg, 2),
            "vswr": round(vswr, 4),
            "return_loss_db": round(rl_db, 2),
            "mismatch_loss_db": round(ml_db, 3),
        })
    return {"point_count": len(results), "points": results}


def gamma_to_impedance(gammas: list[Any]) -> dict[str, Any]:
    """Inverse transform Gamma back to normalized impedance and admittance."""
    if not isinstance(gammas, list) or not gammas:
        raise ValueError("gammas must be a non-empty list")
    out = []
    for idx, raw in enumerate(gammas):
        if isinstance(raw, dict) and "re" in raw and "im" in raw:
            lbl = str(raw.get("label") or f"G{idx + 1}").strip()
            g = complex(float(raw["re"]), float(raw["im"]))
        elif isinstance(raw, (list, tuple)) and len(raw) >= 2:
            lbl = f"G{idx + 1}"
            g = complex(float(raw[0]), float(raw[1]))
        else:
            raise ValueError(f"gammas[{idx}] must be {{'re': num, 'im': num}} or [re, im]")
        if abs(1.0 - g) < 1e-12:
            raise ValueError(f"Gamma {lbl!r} = 1+0j corresponds to open-circuit infinity")
        z = (1.0 + g) / (1.0 - g)
        y = (1.0 / z) if abs(z) > 1e-12 else None
        out.append({
            "label": lbl,
            "gamma_re": round(g.real, 5),
            "gamma_im": round(g.imag, 5),
            "r": round(z.real, 4),
            "x": round(z.imag, 4),
            "g": round(y.real, 4) if y is not None else None,
            "b": round(y.imag, 4) if y is not None else None,
        })
    return {"point_count": len(out), "points": out}


def summarize_rf_match(points: list[Any], vswr_target: float = 2.0) -> dict[str, Any]:
    """Summarize VSWR range, return loss, and match compliance ratio."""
    vt = max(1.0, float(vswr_target))
    data = impedance_to_gamma(points)["points"]
    best = min(data, key=lambda p: p["vswr"])
    worst = max(data, key=lambda p: p["vswr"])
    matched = sum(1 for p in data if p["vswr"] <= vt)
    return {
        "point_count": len(data),
        "vswr_target": vt,
        "best_match": best["label"],
        "best_vswr": best["vswr"],
        "worst_match": worst["label"],
        "worst_vswr": worst["vswr"],
        "min_return_loss_db": min(p["return_loss_db"] for p in data),
        "mean_mismatch_loss_db": round(sum(p["mismatch_loss_db"] for p in data) / len(data), 3),
        "matched_count": matched,
        "matched_pct": round((matched / len(data)) * 100.0, 2),
    }


def export_rf_markdown(points: list[Any]) -> dict[str, Any]:
    """Export RF sweep impedance and Gamma metrics as Markdown table."""
    data = impedance_to_gamma(points)["points"]
    md = ["| Label | z = r + jx | |Gamma| | Phase | VSWR | RL (dB) |", "| --- | --- | ---: | ---: | ---: | ---: |"]
    for p in data:
        sign = "+" if p["x"] >= 0 else "-"
        md.append(f"| {p['label']} | {p['r']:.2f}{sign}j{abs(p['x']):.2f} | {p['gamma_mag']:.3f} | {p['phase_deg']:.1f}° | {p['vswr']:.2f} | {p['return_loss_db']:.1f} |")
    return {"point_count": len(data), "markdown": "\n".join(md)}


def render_smith_svg(
    points: list[Any],
    mode: str = "smith",
    title: str = "Smith Chart",
    theme: str = "light",
    width: int = 580,
    height: int = 520,
) -> dict[str, Any]:
    """Render an accessible dark/light Smith chart or Nyquist polar locus SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    m_key = (mode or "smith").strip().lower()
    if m_key not in {"smith", "nyquist"}:
        raise ValueError("mode must be 'smith' or 'nyquist'")
    th = _THEMES[t_key]
    w, h = max(380, int(width)), max(360, int(height))
    cx, cy = w * 0.5, h * 0.54
    rad = min(w, h) * 0.36

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="sm-title sm-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="sm-title">{_esc(title)}</title>',
        '<defs>',
        f'<clipPath id="unit-clip"><circle cx="{cx:.1f}" cy="{cy:.1f}" r="{rad:.1f}"/></clipPath>',
        '</defs>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
    ]

    if m_key == "smith":
        data = impedance_to_gamma(points)["points"]
        sm = summarize_rf_match(points)
        sub = f"{len(data)} points | best VSWR: {sm['best_vswr']:.2f} ({sm['best_match']}) | worst: {sm['worst_vswr']:.2f}"
        parts.append(f'<desc id="sm-desc">Smith chart: {_esc(sub)}</desc>')
        parts.append(f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{_esc(sub)}</text>')
        parts.append(f'<g clip-path="url(#unit-clip)">')
        # Horizontal real axis
        parts.append(f'<line x1="{cx - rad:.1f}" y1="{cy:.1f}" x2="{cx + rad:.1f}" y2="{cy:.1f}" stroke="{th["axis"]}" stroke-width="1"/>')
        # Constant resistance circles: center = (r/(1+r), 0), radius = 1/(1+r)
        for r_val in (0.2, 0.5, 1.0, 2.0, 5.0):
            rc_x = cx + (r_val / (1.0 + r_val)) * rad
            rc_r = (1.0 / (1.0 + r_val)) * rad
            parts.append(f'<circle cx="{rc_x:.1f}" cy="{cy:.1f}" r="{rc_r:.1f}" fill="none" stroke="{th["grid"]}" stroke-width="1"/>')
        # Constant reactance circles (clipped to unit circle): center = (1, 1/x), radius = 1/|x|
        for x_val in (0.2, 0.5, 1.0, 2.0, 5.0, -0.2, -0.5, -1.0, -2.0, -5.0):
            xc_x = cx + rad
            xc_y = cy - (1.0 / x_val) * rad
            xc_r = abs(1.0 / x_val) * rad
            parts.append(f'<circle cx="{xc_x:.1f}" cy="{xc_y:.1f}" r="{xc_r:.1f}" fill="none" stroke="{th["grid"]}" stroke-width="0.9" stroke-dasharray="3 2"/>')
        parts.append('</g>')
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{rad:.1f}" fill="none" stroke="{th["unit"]}" stroke-width="1.8"/>')
        # Key labels on real axis
        parts.append(f'<text x="{cx - rad - 6:.1f}" y="{cy + 4:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="9">0</text>')
        parts.append(f'<text x="{cx + rad + 6:.1f}" y="{cy + 4:.1f}" text-anchor="start" fill="{th["muted"]}" font-size="9">∞</text>')
        parts.append(f'<text x="{cx:.1f}" y="{cy + 14:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="9">1.0</text>')
        coords = [(cx + p["gamma_re"] * rad, cy - p["gamma_im"] * rad, p) for p in data]
        if len(coords) >= 2:
            pts_str = " ".join(f"{px:.1f},{py:.1f}" for px, py, _ in coords)
            parts.append(f'<polyline points="{pts_str}" fill="none" stroke="{th["trace"]}" stroke-width="2.2" stroke-linejoin="round"/>')
        for px, py, p in coords:
            tip = f"{p['label']}: z={p['r']:.2f}+{p['x']:.2f}j, VSWR={p['vswr']:.2f}, RL={p['return_loss_db']:.1f}dB"
            parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.5" fill="{th["dot"]}" stroke="{th["dot_stroke"]}" stroke-width="1.2"><title>{_esc(tip)}</title></circle>')
    else:
        raw_pts = _parse_z_points(points)
        max_m = max(1.0, max(math.hypot(r, x) for _, r, x in raw_pts))
        sub = f"{len(raw_pts)} frequency points | polar scale max={max_m:.2f}"
        parts.append(f'<desc id="sm-desc">Nyquist polar plot: {_esc(sub)}</desc>')
        parts.append(f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{_esc(sub)}</text>')
        for frac in (0.25, 0.5, 0.75, 1.0):
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{rad * frac:.1f}" fill="none" stroke="{th["grid"]}" stroke-width="1" stroke-dasharray="3 3"/>')
        parts.append(f'<line x1="{cx - rad:.1f}" y1="{cy:.1f}" x2="{cx + rad:.1f}" y2="{cy:.1f}" stroke="{th["axis"]}" stroke-width="1"/>')
        parts.append(f'<line x1="{cx:.1f}" y1="{cy - rad:.1f}" x2="{cx:.1f}" y2="{cy + rad:.1f}" stroke="{th["axis"]}" stroke-width="1"/>')
        # Critical (-1, 0) stability point
        cx_crit = cx - (1.0 / max_m) * rad
        parts.append(f'<circle cx="{cx_crit:.1f}" cy="{cy:.1f}" r="5.0" fill="none" stroke="{th["crit"]}" stroke-width="2"><title>Critical point (-1, 0)</title></circle>')
        coords_n = [(cx + (r / max_m) * rad, cy - (x / max_m) * rad, lbl, r, x) for lbl, r, x in raw_pts]
        if len(coords_n) >= 2:
            pts_str = " ".join(f"{px:.1f},{py:.1f}" for px, py, *_ in coords_n)
            parts.append(f'<polyline points="{pts_str}" fill="none" stroke="{th["trace"]}" stroke-width="2.2" stroke-linejoin="round"/>')
        for px, py, lbl, r, x in coords_n:
            tip = f"{lbl}: ({r:.2f}, {x:.2f}j), |G|={math.hypot(r, x):.2f}"
            parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.2" fill="{th["dot"]}" stroke="{th["dot_stroke"]}" stroke-width="1.2"><title>{_esc(tip)}</title></circle>')

    parts.append("</svg>")
    return {
        "mode": m_key,
        "point_count": len(points),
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
        if name == "impedance_to_gamma":
            res = impedance_to_gamma(payload["points"])
        elif name == "gamma_to_impedance":
            res = gamma_to_impedance(payload["gammas"])
        elif name == "summarize_rf_match":
            res = summarize_rf_match(payload["points"], vswr_target=float(payload.get("vswr_target", 2.0)))
        elif name == "render_smith_svg":
            res = render_smith_svg(
                payload["points"],
                mode=str(payload.get("mode", "smith")),
                title=str(payload.get("title", "Smith Chart")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 580)), height=int(payload.get("height", 520)),
            )
        elif name == "export_rf_markdown":
            res = export_rf_markdown(payload["points"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Smith chart and Nyquist SVG generator")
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
