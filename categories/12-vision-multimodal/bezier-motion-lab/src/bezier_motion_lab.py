"""Pure-stdlib cubic-bezier easing and damped-spring physics curve toolkit."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-bezier-motion-lab"
_SVG_NS = "http://www.w3.org/2000/svg"

_PRESETS: dict[str, tuple[float, float, float, float]] = {
    "linear": (0.0, 0.0, 1.0, 1.0),
    "ease": (0.25, 0.1, 0.25, 1.0),
    "ease-in": (0.42, 0.0, 1.0, 1.0),
    "ease-out": (0.0, 0.0, 0.58, 1.0),
    "ease-in-out": (0.42, 0.0, 0.58, 1.0),
    "spring-pop": (0.34, 1.56, 0.64, 1.0),
    "anticipate": (0.36, 0.0, 0.66, -0.56),
}

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "panel": "#f8fafc",
        "grid": "#e2e8f0",
        "axis": "#94a3b8",
        "text": "#0f172a",
        "muted": "#64748b",
        "curve": "#2563eb",
        "handle": "#d97706",
    },
    "dark": {
        "bg": "#0f172a",
        "panel": "#1e293b",
        "grid": "#334155",
        "axis": "#64748b",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "curve": "#60a5fa",
        "handle": "#fbbf24",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "sample_bezier",
        "description": "Sample a cubic-bezier easing curve (x1, y1, x2, y2) with velocity and overshoot stats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "x1": {"type": "number"},
                "y1": {"type": "number"},
                "x2": {"type": "number"},
                "y2": {"type": "number"},
                "steps": {"type": "integer"},
            },
            "required": ["x1", "y1", "x2", "y2"],
        },
    },
    {
        "name": "classify_curve",
        "description": "Classify cubic-bezier monotonicity, overshoot, anticipation, and nearest CSS preset.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "x1": {"type": "number"},
                "y1": {"type": "number"},
                "x2": {"type": "number"},
                "y2": {"type": "number"},
            },
            "required": ["x1", "y1", "x2", "y2"],
        },
    },
    {
        "name": "simulate_spring",
        "description": "Simulate a damped harmonic spring and output settling time, keyframes, and CSS linear().",
        "inputSchema": {
            "type": "object",
            "properties": {
                "stiffness": {"type": "number"},
                "damping": {"type": "number"},
                "mass": {"type": "number"},
                "initial_velocity": {"type": "number"},
                "steps": {"type": "integer"},
            },
        },
    },
    {
        "name": "render_curve_svg",
        "description": "Render an accessible dark/light SVG preview for a cubic-bezier or spring curve.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "x1": {"type": "number"},
                "y1": {"type": "number"},
                "x2": {"type": "number"},
                "y2": {"type": "number"},
                "mode": {"type": "string", "enum": ["bezier", "spring"]},
                "stiffness": {"type": "number"},
                "damping": {"type": "number"},
                "mass": {"type": "number"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "title": {"type": "string"},
                "size": {"type": "integer"},
            },
        },
    },
    {
        "name": "generate_css_snippets",
        "description": "Generate CSS transition/animation timing snippets and keyframes for a curve.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "x1": {"type": "number"},
                "y1": {"type": "number"},
                "x2": {"type": "number"},
                "y2": {"type": "number"},
                "duration_ms": {"type": "integer"},
                "property": {"type": "string"},
            },
            "required": ["x1", "y1", "x2", "y2"],
        },
    },
]


def _validate_bezier(x1: float, y1: float, x2: float, y2: float) -> tuple[float, float, float, float]:
    vals = [float(x1), float(y1), float(x2), float(y2)]
    if any(not math.isfinite(v) for v in vals):
        raise ValueError("Bezier control points must be finite numbers")
    if not (0.0 <= vals[0] <= 1.0 and 0.0 <= vals[2] <= 1.0):
        raise ValueError("x1 and x2 must be within [0, 1] per CSS easing specification")
    return vals[0], vals[1], vals[2], vals[3]


def _cubic(p1: float, p2: float, t: float) -> float:
    mt = 1.0 - t
    return 3.0 * mt * mt * t * p1 + 3.0 * mt * t * t * p2 + t * t * t


def _cubic_deriv(p1: float, p2: float, t: float) -> float:
    mt = 1.0 - t
    return 3.0 * mt * mt * p1 + 6.0 * mt * t * (p2 - p1) + 3.0 * t * t * (1.0 - p2)


def _solve_t_for_x(x1: float, x2: float, x_target: float) -> float:
    if x_target <= 0.0:
        return 0.0
    if x_target >= 1.0:
        return 1.0
    t = x_target
    for _ in range(10):
        err = _cubic(x1, x2, t) - x_target
        if abs(err) < 1e-7:
            return t
        dx = _cubic_deriv(x1, x2, t)
        if abs(dx) < 1e-7:
            break
        t = max(0.0, min(1.0, t - err / dx))
    lo, hi = 0.0, 1.0
    t = x_target
    for _ in range(24):
        x = _cubic(x1, x2, t)
        if abs(x - x_target) < 1e-7:
            return t
        if x < x_target:
            lo = t
        else:
            hi = t
        t = (lo + hi) / 2.0
    return t


def sample_bezier(x1: float, y1: float, x2: float, y2: float, steps: int = 20) -> dict[str, Any]:
    """Sample a cubic-bezier easing curve at evenly spaced progress times."""
    cx1, cy1, cx2, cy2 = _validate_bezier(x1, y1, x2, y2)
    n = max(4, min(120, int(steps)))
    points: list[dict[str, float]] = []
    for i in range(n + 1):
        x = i / n
        t = _solve_t_for_x(cx1, cx2, x)
        y = _cubic(cy1, cy2, t)
        points.append({"x": round(x, 4), "y": round(y, 4)})
    ys = [p["y"] for p in points]
    velocities = [round((ys[i + 1] - ys[i]) * n, 3) for i in range(n)]
    return {
        "control_points": [cx1, cy1, cx2, cy2],
        "css": f"cubic-bezier({cx1:g}, {cy1:g}, {cx2:g}, {cy2:g})",
        "min_y": round(min(ys), 4),
        "max_y": round(max(ys), 4),
        "has_overshoot": max(ys) > 1.001,
        "has_anticipation": min(ys) < -0.001,
        "peak_velocity": round(max(abs(v) for v in velocities), 3),
        "points": points,
    }


def classify_curve(x1: float, y1: float, x2: float, y2: float) -> dict[str, Any]:
    """Classify a cubic-bezier curve and identify the nearest standard preset."""
    sampled = sample_bezier(x1, y1, x2, y2, steps=32)
    ys = [p["y"] for p in sampled["points"]]
    monotonic = all(ys[i + 1] >= ys[i] - 1e-4 for i in range(len(ys) - 1))
    cx1, cy1, cx2, cy2 = sampled["control_points"]
    best_name = "custom"
    best_dist = float("inf")
    for pname, (px1, py1, px2, py2) in _PRESETS.items():
        d = math.sqrt((cx1 - px1) ** 2 + (cy1 - py1) ** 2 + (cx2 - px2) ** 2 + (cy2 - py2) ** 2)
        if d < best_dist:
            best_dist = d
            best_name = pname

    if sampled["has_overshoot"] and sampled["has_anticipation"]:
        family = "anticipate_and_overshoot"
    elif sampled["has_overshoot"]:
        family = "overshoot_bounce"
    elif sampled["has_anticipation"]:
        family = "anticipation"
    elif cy1 / max(cx1, 0.01) > 1.3 and (1.0 - cy2) / max(1.0 - cx2, 0.01) < 0.7:
        family = "decelerating_ease_out"
    elif cy1 / max(cx1, 0.01) < 0.7 and (1.0 - cy2) / max(1.0 - cx2, 0.01) > 1.3:
        family = "accelerating_ease_in"
    elif best_name == "linear":
        family = "linear"
    else:
        family = "symmetric_ease"

    return {
        "css": sampled["css"],
        "family": family,
        "monotonic": monotonic,
        "has_overshoot": sampled["has_overshoot"],
        "has_anticipation": sampled["has_anticipation"],
        "peak_velocity": sampled["peak_velocity"],
        "nearest_preset": best_name,
        "preset_distance": round(best_dist, 4),
    }


def simulate_spring(
    stiffness: float = 180.0,
    damping: float = 18.0,
    mass: float = 1.0,
    initial_velocity: float = 0.0,
    steps: int = 30,
) -> dict[str, Any]:
    """Simulate a damped harmonic spring moving from 0 -> 1."""
    k = float(stiffness)
    c = float(damping)
    m = float(mass)
    v0 = float(initial_velocity)
    if k <= 0 or m <= 0 or c < 0:
        raise ValueError("stiffness and mass must be > 0, damping must be >= 0")

    omega0 = math.sqrt(k / m)
    zeta = c / (2.0 * math.sqrt(k * m))
    if zeta < 1.0 - 1e-6:
        regime = "underdamped"
    elif zeta <= 1.0 + 1e-6:
        regime = "critically_damped"
    else:
        regime = "overdamped"

    def pos_at(t: float) -> float:
        x0 = -1.0  # displacement from target (0 -> 1 means start at -1 relative to target 1)
        if regime == "underdamped":
            wd = omega0 * math.sqrt(1.0 - zeta * zeta)
            a = x0
            b = (zeta * omega0 * x0 + v0) / wd
            return 1.0 + math.exp(-zeta * omega0 * t) * (a * math.cos(wd * t) + b * math.sin(wd * t))
        if regime == "critically_damped":
            a = x0
            b = v0 + omega0 * x0
            return 1.0 + math.exp(-omega0 * t) * (a + b * t)
        s = math.sqrt(zeta * zeta - 1.0)
        r1 = -omega0 * (zeta - s)
        r2 = -omega0 * (zeta + s)
        c2 = (v0 - r1 * x0) / (r2 - r1)
        c1 = x0 - c2
        return 1.0 + c1 * math.exp(r1 * t) + c2 * math.exp(r2 * t)

    # Determine settling time (within 0.002 of target 1.0 for 0.05s window).
    dt_step = 0.01
    settling_t = 3.0
    max_t = 5.0
    last_unsettled = 0.0
    t = 0.0
    while t <= max_t:
        if abs(pos_at(t) - 1.0) > 0.002:
            last_unsettled = t
        t += dt_step
    settling_t = round(min(max_t, max(0.15, last_unsettled + 0.04)), 3)

    n = max(6, min(80, int(steps)))
    points: list[dict[str, float]] = []
    for i in range(n + 1):
        frac = i / n
        y = pos_at(frac * settling_t)
        points.append({"x": round(frac, 4), "y": round(y, 4)})
    points[0]["y"] = 0.0
    points[-1]["y"] = 1.0
    overshoot_pct = round(max(0.0, (max(p["y"] for p in points) - 1.0) * 100.0), 2)
    linear_stops = ", ".join(f"{p['y']:.3f}".rstrip("0").rstrip(".") or "0" for p in points[::max(1, n // 12)])
    return {
        "regime": regime,
        "damping_ratio": round(zeta, 4),
        "settling_time_s": settling_t,
        "overshoot_percent": overshoot_pct,
        "css_linear": f"linear({linear_stops})",
        "points": points,
    }


def render_curve_svg(
    x1: float = 0.25,
    y1: float = 0.1,
    x2: float = 0.25,
    y2: float = 1.0,
    mode: str = "bezier",
    stiffness: float = 180.0,
    damping: float = 18.0,
    mass: float = 1.0,
    theme: str = "light",
    title: str = "Motion Easing Curve",
    size: int = 360,
) -> dict[str, Any]:
    """Render an accessible dark/light SVG preview for a bezier or spring curve."""
    if mode not in ("bezier", "spring"):
        raise ValueError("mode must be 'bezier' or 'spring'")
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    sz = max(220, min(900, int(size)))

    if mode == "bezier":
        data = sample_bezier(x1, y1, x2, y2, steps=40)
        subtitle = data["css"]
        pts = data["points"]
        handles: list[tuple[float, float]] = [(x1, y1), (x2, y2)]
    else:
        data = simulate_spring(stiffness=stiffness, damping=damping, mass=mass, steps=40)
        subtitle = f"spring k={stiffness:g} c={damping:g} m={mass:g} ({data['settling_time_s']}s)"
        pts = data["points"]
        handles = []

    y_min = min(0.0, min(p["y"] for p in pts), min((h[1] for h in handles), default=0.0)) - 0.08
    y_max = max(1.0, max(p["y"] for p in pts), max((h[1] for h in handles), default=1.0)) + 0.08
    pad_l, pad_r, pad_t, pad_b = 46.0, 26.0, 56.0, 36.0
    pw = sz - pad_l - pad_r
    ph = sz - pad_t - pad_b

    def sx(x: float) -> float:
        return pad_l + x * pw

    def sy(y: float) -> float:
        return pad_t + ph - ((y - y_min) / (y_max - y_min)) * ph

    path_d = " ".join(f"{'M' if i == 0 else 'L'} {sx(p['x']):.1f} {sy(p['y']):.1f}" for i, p in enumerate(pts))
    esc = lambda s: html.escape(str(s), quote=True)
    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {sz} {sz}" width="{sz}" height="{sz}" '
        f'role="img" aria-labelledby="motion-title motion-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="motion-title">{esc(title)}</title>',
        f'<desc id="motion-desc">{esc(subtitle)}</desc>',
        f'<rect x="0" y="0" width="{sz}" height="{sz}" fill="{th["bg"]}"/>',
        f'<text x="20" y="26" fill="{th["text"]}" font-size="15" font-weight="700">{esc(title)}</text>',
        f'<text x="20" y="42" fill="{th["muted"]}" font-size="11">{esc(subtitle)}</text>',
        f'<rect x="{pad_l}" y="{pad_t}" width="{pw}" height="{ph}" fill="{th["panel"]}" stroke="{th["grid"]}"/>',
        # Unit box [0,1]x[0,1] reference rectangle
        f'<rect x="{sx(0):.1f}" y="{sy(1):.1f}" width="{sx(1) - sx(0):.1f}" height="{sy(0) - sy(1):.1f}" fill="none" stroke="{th["axis"]}" stroke-dasharray="3,3"/>',
        f'<line x1="{sx(0):.1f}" y1="{sy(0):.1f}" x2="{sx(1):.1f}" y2="{sy(1):.1f}" stroke="{th["grid"]}" stroke-width="1"/>',
    ]
    if handles:
        p1, p2 = handles
        parts.append(f'<line x1="{sx(0):.1f}" y1="{sy(0):.1f}" x2="{sx(p1[0]):.1f}" y2="{sy(p1[1]):.1f}" stroke="{th["handle"]}" stroke-width="1.3"/>')
        parts.append(f'<line x1="{sx(1):.1f}" y1="{sy(1):.1f}" x2="{sx(p2[0]):.1f}" y2="{sy(p2[1]):.1f}" stroke="{th["handle"]}" stroke-width="1.3"/>')
        parts.append(f'<circle cx="{sx(p1[0]):.1f}" cy="{sy(p1[1]):.1f}" r="4.5" fill="{th["handle"]}"><title>P1 ({p1[0]:g}, {p1[1]:g})</title></circle>')
        parts.append(f'<circle cx="{sx(p2[0]):.1f}" cy="{sy(p2[1]):.1f}" r="4.5" fill="{th["handle"]}"><title>P2 ({p2[0]:g}, {p2[1]:g})</title></circle>')

    parts.append(f'<path d="{path_d}" fill="none" stroke="{th["curve"]}" stroke-width="2.6" stroke-linecap="round"/>')
    parts.append(f'<circle cx="{sx(0):.1f}" cy="{sy(0):.1f}" r="3.5" fill="{th["curve"]}"/>')
    parts.append(f'<circle cx="{sx(1):.1f}" cy="{sy(1):.1f}" r="3.5" fill="{th["curve"]}"/>')
    parts.append(f'<text x="{pad_l + pw / 2:.1f}" y="{sz - 12}" text-anchor="middle" fill="{th["muted"]}" font-size="11">time (0 → 1)</text>')
    parts.append("</svg>")
    return {
        "mode": mode,
        "theme": t_key,
        "size": sz,
        "accessible": True,
        "svg": "\n".join(parts),
    }


def generate_css_snippets(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    name: str = "custom-ease",
    duration_ms: int = 300,
    css_property: str = "transform",
) -> dict[str, Any]:
    """Emit CSS transition/animation timing snippets."""
    cx1, cy1, cx2, cy2 = _validate_bezier(x1, y1, x2, y2)
    dur = max(1, int(duration_ms))
    fn = f"cubic-bezier({cx1:g}, {cy1:g}, {cx2:g}, {cy2:g})"
    cls = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in name).strip("-") or "custom-ease"
    prop = "".join(ch if ch.isalnum() or ch in "-," or ch == " " else "" for ch in css_property).strip() or "transform"
    css = "\n".join([
        ":root {",
        f"  --ease-{cls}: {fn};",
        "}",
        f".motion-{cls} {{",
        f"  transition: {prop} {dur}ms var(--ease-{cls});",
        f"  animation-timing-function: var(--ease-{cls});",
        "}",
    ])
    return {"name": cls, "timing_function": fn, "duration_ms": dur, "css": css}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "sample_bezier":
            res = sample_bezier(payload["x1"], payload["y1"], payload["x2"], payload["y2"], steps=int(payload.get("steps", 20)))
        elif name == "classify_curve":
            res = classify_curve(payload["x1"], payload["y1"], payload["x2"], payload["y2"])
        elif name == "simulate_spring":
            res = simulate_spring(
                stiffness=float(payload.get("stiffness", 180.0)),
                damping=float(payload.get("damping", 18.0)),
                mass=float(payload.get("mass", 1.0)),
                initial_velocity=float(payload.get("initial_velocity", 0.0)),
                steps=int(payload.get("steps", 30)),
            )
        elif name == "render_curve_svg":
            res = render_curve_svg(
                x1=float(payload.get("x1", 0.25)),
                y1=float(payload.get("y1", 0.1)),
                x2=float(payload.get("x2", 0.25)),
                y2=float(payload.get("y2", 1.0)),
                mode=str(payload.get("mode", "bezier")),
                stiffness=float(payload.get("stiffness", 180.0)),
                damping=float(payload.get("damping", 18.0)),
                mass=float(payload.get("mass", 1.0)),
                theme=str(payload.get("theme", "light")),
                title=str(payload.get("title", "Motion Easing Curve")),
                size=int(payload.get("size", 360)),
            )
        elif name == "generate_css_snippets":
            res = generate_css_snippets(
                payload["x1"],
                payload["y1"],
                payload["x2"],
                payload["y2"],
                name=str(payload.get("name", "custom-ease")),
                duration_ms=int(payload.get("duration_ms", 300)),
                css_property=str(payload.get("property", "transform")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Bezier easing and spring physics curve toolkit")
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
