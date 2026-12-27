"""Pure-stdlib Gaussian/Epanechnikov KDE density and ridgeline SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-chart-density-kde"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "text": "#0f172a",
        "muted": "#64748b",
        "palette": ["#2563eb", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777"],
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "palette": ["#60a5fa", "#34d399", "#fbbf24", "#a78bfa", "#22d3ee", "#f472b6"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_bandwidth",
        "description": "Estimate KDE bandwidth using Silverman's rule and Scott's rule.",
        "inputSchema": {
            "type": "object",
            "properties": {"values": {"type": "array", "items": {"type": "number"}}},
            "required": ["values"],
        },
    },
    {
        "name": "compute_kde_curve",
        "description": "Evaluate Gaussian or Epanechnikov KDE curve, peak mode, and integral.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}},
                "kernel": {"type": "string", "enum": ["gaussian", "epanechnikov"]},
                "bandwidth": {"type": "number"},
                "steps": {"type": "integer"},
            },
            "required": ["values"],
        },
    },
    {
        "name": "compare_distributions_kde",
        "description": "Compute overlap coefficient (OVL) and mode shift between two samples.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values_a": {"type": "array", "items": {"type": "number"}},
                "values_b": {"type": "array", "items": {"type": "number"}},
                "kernel": {"type": "string", "enum": ["gaussian", "epanechnikov"]},
            },
            "required": ["values_a", "values_b"],
        },
    },
    {
        "name": "render_kde_svg",
        "description": "Render an accessible dark/light filled KDE density curve SVG with rug ticks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}},
                "kernel": {"type": "string", "enum": ["gaussian", "epanechnikov"]},
                "bandwidth": {"type": "number"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "show_rug": {"type": "boolean"},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["values"],
        },
    },
    {
        "name": "render_ridgeline_svg",
        "description": "Render an accessible dark/light stacked ridgeline/joyplot SVG for multiple groups.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "groups": {"type": "array", "items": {"type": "object"}},
                "kernel": {"type": "string", "enum": ["gaussian", "epanechnikov"]},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
            },
            "required": ["groups"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _norm_values(values: list[Any], name: str = "values") -> list[float]:
    if not isinstance(values, list) or len(values) < 2:
        raise ValueError(f"{name} must contain at least 2 numeric values")
    nums = [float(v) for v in values]
    if any(not math.isfinite(v) for v in nums):
        raise ValueError(f"{name} must contain finite numbers")
    return nums


def _quantile(sv: list[float], q: float) -> float:
    pos = q * (len(sv) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    return sv[lo] * (1.0 - (pos - lo)) + sv[hi] * (pos - lo)


def estimate_bandwidth(values: list[float]) -> dict[str, Any]:
    """Estimate Silverman and Scott KDE bandwidths."""
    nums = _norm_values(values)
    sv = sorted(nums)
    n = len(nums)
    sd = statistics.stdev(nums)
    iqr = _quantile(sv, 0.75) - _quantile(sv, 0.25)
    scale = min(sd, iqr / 1.34) if iqr > 1e-12 else sd
    if scale <= 1e-12:
        scale = max(abs(sv[0]) * 0.05, 1.0)
    silverman = 0.9 * scale * (n ** -0.2)
    scott = 1.06 * (sd if sd > 1e-12 else scale) * (n ** -0.2)
    return {
        "n": n,
        "stdev": round(sd, 4),
        "iqr": round(iqr, 4),
        "silverman": round(max(1e-6, silverman), 5),
        "scott": round(max(1e-6, scott), 5),
    }


def _eval_density(nums: list[float], xs: list[float], bw: float, kernel: str) -> list[float]:
    n = len(nums)
    inv_nbw = 1.0 / (n * bw)
    out: list[float] = []
    if kernel == "gaussian":
        c = 1.0 / math.sqrt(2.0 * math.pi)
        for x in xs:
            s = sum(math.exp(-0.5 * ((x - xi) / bw) ** 2) for xi in nums)
            out.append(inv_nbw * c * s)
    elif kernel == "epanechnikov":
        for x in xs:
            s = 0.0
            for xi in nums:
                u = (x - xi) / bw
                if abs(u) <= 1.0:
                    s += 0.75 * (1.0 - u * u)
            out.append(inv_nbw * s)
    else:
        raise ValueError("kernel must be 'gaussian' or 'epanechnikov'")
    return out


def compute_kde_curve(
    values: list[float],
    kernel: str = "gaussian",
    bandwidth: float | None = None,
    steps: int = 60,
    x_min: float | None = None,
    x_max: float | None = None,
) -> dict[str, Any]:
    """Evaluate a KDE density curve over a uniform grid."""
    nums = _norm_values(values)
    bw = float(bandwidth) if bandwidth is not None else estimate_bandwidth(nums)["silverman"]
    if bw <= 0:
        raise ValueError("bandwidth must be > 0")
    lo = float(x_min) if x_min is not None else min(nums) - 2.5 * bw
    hi = float(x_max) if x_max is not None else max(nums) + 2.5 * bw
    if hi <= lo:
        hi = lo + 1.0
    n_steps = max(16, min(240, int(steps)))
    dx = (hi - lo) / n_steps
    xs = [lo + i * dx for i in range(n_steps + 1)]
    ys = _eval_density(nums, xs, bw, kernel)
    integral = sum((ys[i] + ys[i + 1]) * 0.5 * dx for i in range(n_steps))
    peak_i = max(range(len(ys)), key=lambda i: ys[i])
    return {
        "kernel": kernel,
        "bandwidth": round(bw, 5),
        "mode_x": round(xs[peak_i], 4),
        "peak_density": round(ys[peak_i], 6),
        "integral": round(integral, 4),
        "points": [{"x": round(x, 4), "y": round(y, 6)} for x, y in zip(xs, ys)],
    }


def compare_distributions_kde(
    values_a: list[float],
    values_b: list[float],
    kernel: str = "gaussian",
) -> dict[str, Any]:
    """Compute KDE overlap coefficient (OVL) and mode shift between two samples."""
    na = _norm_values(values_a, "values_a")
    nb = _norm_values(values_b, "values_b")
    bwa = estimate_bandwidth(na)["silverman"]
    bwb = estimate_bandwidth(nb)["silverman"]
    pad = 2.5 * max(bwa, bwb)
    lo = min(min(na), min(nb)) - pad
    hi = max(max(na), max(nb)) + pad
    ca = compute_kde_curve(na, kernel=kernel, bandwidth=bwa, steps=80, x_min=lo, x_max=hi)
    cb = compute_kde_curve(nb, kernel=kernel, bandwidth=bwb, steps=80, x_min=lo, x_max=hi)
    dx = (hi - lo) / 80.0
    ovl = sum(min(pa["y"], pb["y"]) * dx for pa, pb in zip(ca["points"], cb["points"]))
    return {
        "kernel": kernel,
        "overlap_coefficient": round(max(0.0, min(1.0, ovl)), 4),
        "mode_a": ca["mode_x"],
        "mode_b": cb["mode_x"],
        "mode_shift": round(cb["mode_x"] - ca["mode_x"], 4),
    }


def render_kde_svg(
    values: list[float],
    kernel: str = "gaussian",
    bandwidth: float | None = None,
    title: str = "Density Distribution (KDE)",
    theme: str = "light",
    show_rug: bool = True,
    width: int = 660,
    height: int = 380,
) -> dict[str, Any]:
    """Render an accessible dark/light filled KDE density SVG with rug ticks."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    nums = _norm_values(values)
    kde = compute_kde_curve(nums, kernel=kernel, bandwidth=bandwidth, steps=64)
    pts = kde["points"]
    w, h = max(320, int(width)), max(220, int(height))
    left, right, top, bottom = 52.0, 24.0, 56.0, 48.0
    pw, ph = w - left - right, h - top - bottom
    x_lo, x_hi = pts[0]["x"], pts[-1]["x"]
    y_hi = max(p["y"] for p in pts) * 1.12 or 1.0

    sx = lambda x: left + ((x - x_lo) / max(1e-12, x_hi - x_lo)) * pw
    sy = lambda y: top + ph - (y / y_hi) * ph
    col = th["palette"][0]
    line_d = " ".join(f"{'M' if i == 0 else 'L'} {sx(p['x']):.1f} {sy(p['y']):.1f}" for i, p in enumerate(pts))
    area_d = f"{line_d} L {sx(x_hi):.1f} {top + ph:.1f} L {sx(x_lo):.1f} {top + ph:.1f} Z"
    mx = sx(kde["mode_x"])

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="kde-title kde-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="kde-title">{_esc(title)}</title>',
        f'<desc id="kde-desc">{kernel} KDE of {len(nums)} samples, mode {kde["mode_x"]:g}, bandwidth {kde["bandwidth"]:g}.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="44" fill="{th["muted"]}" font-size="10.5">{kernel} | bw={kde["bandwidth"]:g} | mode={kde["mode_x"]:g}</text>',
        f'<path d="{area_d}" fill="{col}" fill-opacity="0.22"/>',
        f'<path d="{line_d}" fill="none" stroke="{col}" stroke-width="2.4"/>',
        f'<line x1="{mx:.1f}" y1="{sy(kde["peak_density"]):.1f}" x2="{mx:.1f}" y2="{top + ph:.1f}" stroke="{col}" stroke-dasharray="4,3" stroke-width="1.2"/>',
        f'<line x1="{left}" y1="{top + ph}" x2="{left + pw}" y2="{top + ph}" stroke="{th["grid"]}" stroke-width="1.2"/>',
    ]
    if show_rug:
        for v in nums:
            rx = sx(v)
            parts.append(f'<line x1="{rx:.1f}" y1="{top + ph:.1f}" x2="{rx:.1f}" y2="{top + ph + 8:.1f}" stroke="{col}" stroke-opacity="0.7" stroke-width="1.3"/>')
    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        tv = x_lo + frac * (x_hi - x_lo)
        parts.append(f'<text x="{sx(tv):.1f}" y="{top + ph + 24:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="10">{tv:.1f}</text>')
    parts.append("</svg>")
    return {
        "kernel": kernel,
        "mode_x": kde["mode_x"],
        "bandwidth": kde["bandwidth"],
        "width": w,
        "height": h,
        "theme": t_key,
        "accessible": True,
        "svg": "\n".join(parts),
    }


def render_ridgeline_svg(
    groups: list[dict[str, Any]],
    kernel: str = "gaussian",
    title: str = "Ridgeline Distributions",
    theme: str = "light",
    width: int = 680,
) -> dict[str, Any]:
    """Render an accessible dark/light stacked ridgeline/joyplot SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    if not isinstance(groups, list) or not groups:
        raise ValueError("groups must be a non-empty list")
    parsed = [(str(g.get("name") or f"G{i + 1}"), _norm_values(g["values"], f"groups[{i}].values")) for i, g in enumerate(groups)]
    all_v = [v for _, vals in parsed for v in vals]
    bw_max = max(estimate_bandwidth(vals)["silverman"] for _, vals in parsed)
    x_lo, x_hi = min(all_v) - 2.0 * bw_max, max(all_v) + 2.0 * bw_max
    curves = [compute_kde_curve(vals, kernel=kernel, steps=56, x_min=x_lo, x_max=x_hi) for _, vals in parsed]
    max_d = max(c["peak_density"] for c in curves) or 1.0

    w = max(360, int(width))
    left, right, top = 112.0, 24.0, 62.0
    row_step = 46.0
    ridge_h = 58.0
    h = int(top + len(parsed) * row_step + 48)
    pw = w - left - right
    sx = lambda x: left + ((x - x_lo) / max(1e-12, x_hi - x_lo)) * pw

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="rl-title rl-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="rl-title">{_esc(title)}</title>',
        f'<desc id="rl-desc">Ridgeline plot comparing {len(parsed)} distributions.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="30" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
    ]
    for i, ((gname, _), curve) in enumerate(zip(parsed, curves)):
        base_y = top + 20.0 + i * row_step
        col = th["palette"][i % len(th["palette"])]
        pts = curve["points"]
        line_d = " ".join(f"{'M' if pi == 0 else 'L'} {sx(p['x']):.1f} {base_y - (p['y'] / max_d) * ridge_h:.1f}" for pi, p in enumerate(pts))
        area_d = f"{line_d} L {sx(x_hi):.1f} {base_y:.1f} L {sx(x_lo):.1f} {base_y:.1f} Z"
        tip = f"{gname}: mode {curve['mode_x']:g}"
        parts.append(f'<text x="{left - 12}" y="{base_y - 2:.1f}" text-anchor="end" fill="{th["text"]}" font-size="11.5">{_esc(gname)}</text>')
        parts.append(f'<path d="{area_d}" fill="{col}" fill-opacity="0.55" stroke="{col}" stroke-width="1.6"><title>{_esc(tip)}</title></path>')
        parts.append(f'<line x1="{left}" y1="{base_y:.1f}" x2="{left + pw}" y2="{base_y:.1f}" stroke="{th["grid"]}" stroke-width="0.8"/>')
    parts.append("</svg>")
    return {"group_count": len(parsed), "width": w, "height": h, "theme": t_key, "accessible": True, "svg": "\n".join(parts)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "estimate_bandwidth":
            res = estimate_bandwidth(payload["values"])
        elif name == "compute_kde_curve":
            res = compute_kde_curve(
                payload["values"],
                kernel=str(payload.get("kernel", "gaussian")),
                bandwidth=payload.get("bandwidth"),
                steps=int(payload.get("steps", 60)),
            )
        elif name == "compare_distributions_kde":
            res = compare_distributions_kde(payload["values_a"], payload["values_b"], kernel=str(payload.get("kernel", "gaussian")))
        elif name == "render_kde_svg":
            res = render_kde_svg(
                payload["values"],
                kernel=str(payload.get("kernel", "gaussian")),
                bandwidth=payload.get("bandwidth"),
                title=str(payload.get("title", "Density Distribution (KDE)")),
                theme=str(payload.get("theme", "light")),
                show_rug=bool(payload.get("show_rug", True)),
                width=int(payload.get("width", 660)),
                height=int(payload.get("height", 380)),
            )
        elif name == "render_ridgeline_svg":
            res = render_ridgeline_svg(
                payload["groups"],
                kernel=str(payload.get("kernel", "gaussian")),
                title=str(payload.get("title", "Ridgeline Distributions")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 680)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="KDE density and ridgeline SVG generator")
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
