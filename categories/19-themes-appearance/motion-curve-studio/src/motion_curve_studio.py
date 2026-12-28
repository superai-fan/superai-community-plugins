"""UI Motion & Spring Easing Studio.

Clean-room pure Python 3.12 stdlib solver for cubic-bezier easing curves and
analytical damped harmonic oscillator springs, with CSS linear(...), @keyframes,
and prefers-reduced-motion token export.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-motion-curve-studio"

BEZIER_PRESETS: dict[str, tuple[float, float, float, float]] = {
    "linear": (0.0, 0.0, 1.0, 1.0),
    "ease": (0.25, 0.1, 0.25, 1.0),
    "ease-in": (0.42, 0.0, 1.0, 1.0),
    "ease-out": (0.0, 0.0, 0.58, 1.0),
    "ease-in-out": (0.42, 0.0, 0.58, 1.0),
    "snappy": (0.2, 0.0, 0.0, 1.0),
    "emphasized": (0.2, 0.0, 0.0, 1.0),
    "emphasized-decelerate": (0.05, 0.7, 0.1, 1.0),
    "emphasized-accelerate": (0.3, 0.0, 0.8, 0.15),
    "anticipate": (0.36, -0.32, 0.68, 1.0),
    "overshoot": (0.34, 1.56, 0.64, 1.0),
}

SPRING_PRESETS: dict[str, dict[str, float]] = {
    "gentle": {"stiffness": 120.0, "damping": 18.0, "mass": 1.0, "initial_velocity": 0.0},
    "default": {"stiffness": 220.0, "damping": 24.0, "mass": 1.0, "initial_velocity": 0.0},
    "snappy": {"stiffness": 380.0, "damping": 30.0, "mass": 1.0, "initial_velocity": 0.0},
    "bouncy": {"stiffness": 320.0, "damping": 16.0, "mass": 1.0, "initial_velocity": 0.0},
    "wobbly": {"stiffness": 180.0, "damping": 10.0, "mass": 1.0, "initial_velocity": 0.0},
    "stiff": {"stiffness": 500.0, "damping": 38.0, "mass": 1.0, "initial_velocity": 0.0},
    "molasses": {"stiffness": 140.0, "damping": 28.0, "mass": 1.2, "initial_velocity": 0.0},
}

DEFAULT_DURATION_TOKENS: dict[str, int] = {
    "instant": 80,
    "fast": 140,
    "normal": 220,
    "moderate": 320,
    "slow": 460,
}

KEYFRAME_TEMPLATES: dict[str, tuple[str, str]] = {
    "fade": ("opacity: 0;", "opacity: 1;"),
    "rise": ("opacity: 0; transform: translateY(16px);", "opacity: 1; transform: translateY(0);"),
    "scale": ("opacity: 0; transform: scale(0.92);", "opacity: 1; transform: scale(1);"),
    "slide_right": ("opacity: 0; transform: translateX(-18px);", "opacity: 1; transform: translateX(0);"),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "sample_bezier",
        "description": "Sample a cubic-bezier easing curve (by points or preset) and compute overshoot, undershoot, and max slope.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "points": {
                    "type": "array",
                    "items": {"type": "number"},
                    "minItems": 4,
                    "maxItems": 4,
                    "description": "Control points [x1, y1, x2, y2] with x1, x2 in [0, 1].",
                },
                "preset": {"type": "string", "enum": list(BEZIER_PRESETS.keys())},
                "samples": {"type": "integer", "description": "Number of sample intervals (default 16)."},
            },
        },
    },
    {
        "name": "solve_spring",
        "description": "Compute analytical damped-spring physics (regime, damping ratio, settling time, overshoot %, peak time, samples).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": list(SPRING_PRESETS.keys())},
                "stiffness": {"type": "number", "description": "Spring constant k > 0."},
                "damping": {"type": "number", "description": "Damping coefficient c >= 0."},
                "mass": {"type": "number", "description": "Mass m > 0."},
                "initial_velocity": {"type": "number", "description": "Initial velocity v0 (units/sec)."},
                "duration_ms": {"type": "number", "description": "Perceptual duration in ms (paired with bounce)."},
                "bounce": {"type": "number", "description": "Perceptual bounce in [-0.9, 0.9]."},
                "samples": {"type": "integer", "description": "Sample count for returned points (default 20)."},
            },
        },
    },
    {
        "name": "emit_css_motion",
        "description": "Emit CSS linear(...), @keyframes animation, and prefers-reduced-motion fallback rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["spring", "bezier"]},
                "preset": {"type": "string"},
                "points": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4},
                "stiffness": {"type": "number"},
                "damping": {"type": "number"},
                "mass": {"type": "number"},
                "stops": {"type": "integer", "description": "Number of linear(...) stops (default 16)."},
                "duration_ms": {"type": "number", "description": "Override duration for bezier mode (default 280)."},
                "keyframe_name": {"type": "string", "description": "CSS @keyframes identifier."},
                "template": {"type": "string", "enum": list(KEYFRAME_TEMPLATES.keys())},
                "include_reduced_motion": {"type": "boolean"},
            },
        },
    },
    {
        "name": "export_motion_tokens",
        "description": "Export a full CSS custom-property or JSON motion token system with reduced-motion defaults.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "format": {"type": "string", "enum": ["css", "json"]},
                "prefix": {"type": "string", "description": "CSS variable prefix (default 'motion')."},
                "stops": {"type": "integer", "description": "Stops per spring linear(...) token (default 14)."},
            },
        },
    },
]


def _cubic_coord(u: float, p1: float, p2: float) -> float:
    inv = 1.0 - u
    return 3.0 * inv * inv * u * p1 + 3.0 * inv * u * u * p2 + u * u * u


def _cubic_derivative(u: float, p1: float, p2: float) -> float:
    inv = 1.0 - u
    return 3.0 * inv * inv * p1 + 6.0 * inv * u * (p2 - p1) + 3.0 * u * u * (1.0 - p2)


def _solve_bezier_u(target_x: float, x1: float, x2: float) -> float:
    if target_x <= 0.0:
        return 0.0
    if target_x >= 1.0:
        return 1.0

    # Try Newton-Raphson first, fall back cleanly to bisection when slope is flat.
    u = target_x
    for _ in range(10):
        x_err = _cubic_coord(u, x1, x2) - target_x
        if abs(x_err) < 1e-9:
            return u
        slope = _cubic_derivative(u, x1, x2)
        if abs(slope) < 1e-7:
            break
        next_u = u - x_err / slope
        if 0.0 <= next_u <= 1.0:
            u = next_u
        else:
            break

    low, high = 0.0, 1.0
    u = target_x
    for _ in range(42):
        x_val = _cubic_coord(u, x1, x2)
        if abs(x_val - target_x) < 1e-9:
            return u
        if x_val < target_x:
            low = u
        else:
            high = u
        u = 0.5 * (low + high)
    return u


def bezier_value_at(t: float, points: tuple[float, float, float, float]) -> float:
    """Return cubic-bezier eased progress at normalized time t in [0, 1]."""
    x1, y1, x2, y2 = points
    if not (0.0 <= x1 <= 1.0 and 0.0 <= x2 <= 1.0):
        raise ValueError("Cubic-bezier x1 and x2 must be within [0.0, 1.0].")
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    u = _solve_bezier_u(t, x1, x2)
    return _cubic_coord(u, y1, y2)


def _resolve_bezier_points(
    points: list[float] | tuple[float, float, float, float] | None,
    preset: str | None,
) -> tuple[tuple[float, float, float, float], str]:
    if points is not None:
        if len(points) != 4:
            raise ValueError("points must have exactly 4 numbers [x1, y1, x2, y2].")
        tuple_pts = (float(points[0]), float(points[1]), float(points[2]), float(points[3]))
        if not (0.0 <= tuple_pts[0] <= 1.0 and 0.0 <= tuple_pts[2] <= 1.0):
            raise ValueError("Cubic-bezier x1 and x2 must be within [0.0, 1.0].")
        return tuple_pts, "custom"
    chosen = preset or "ease-out"
    if chosen not in BEZIER_PRESETS:
        raise ValueError(f"Unknown bezier preset: {chosen!r}. Choose from {list(BEZIER_PRESETS)}.")
    return BEZIER_PRESETS[chosen], chosen


def sample_bezier(
    points: list[float] | tuple[float, float, float, float] | None = None,
    preset: str | None = None,
    samples: int = 16,
) -> dict[str, Any]:
    """Sample a cubic-bezier curve and compute perceptual curve metrics."""
    if samples < 2 or samples > 200:
        raise ValueError("samples must be between 2 and 200.")
    pts, label = _resolve_bezier_points(points, preset)
    dense_steps = 120
    dense_vals = [bezier_value_at(i / dense_steps, pts) for i in range(dense_steps + 1)]
    max_val = max(dense_vals)
    min_val = min(dense_vals)
    max_slope = max(abs(dense_vals[i + 1] - dense_vals[i]) * dense_steps for i in range(dense_steps))
    monotonic = all(dense_vals[i + 1] >= dense_vals[i] - 1e-6 for i in range(dense_steps))

    sampled_points = [
        {"t": round(i / samples, 4), "value": round(bezier_value_at(i / samples, pts), 5)}
        for i in range(samples + 1)
    ]
    return {
        "preset": label,
        "points": list(pts),
        "css": f"cubic-bezier({pts[0]}, {pts[1]}, {pts[2]}, {pts[3]})",
        "metrics": {
            "peak_value": round(max_val, 5),
            "min_value": round(min_val, 5),
            "overshoot_pct": round(max(0.0, (max_val - 1.0) * 100.0), 2),
            "undershoot_pct": round(max(0.0, -min_val * 100.0), 2),
            "max_velocity": round(max_slope, 3),
            "monotonic": monotonic,
        },
        "samples": sampled_points,
    }


def spring_from_duration_bounce(duration_ms: float, bounce: float = 0.0) -> dict[str, float]:
    """Convert perceptual (duration_ms, bounce) into physical (stiffness, damping, mass)."""
    if duration_ms <= 20.0 or duration_ms > 5000.0:
        raise ValueError("duration_ms must be in (20, 5000].")
    if not (-0.9 <= bounce <= 0.9):
        raise ValueError("bounce must be within [-0.9, 0.9].")
    duration_s = duration_ms / 1000.0
    mass = 1.0
    omega0 = (2.0 * math.pi) / duration_s
    stiffness = mass * omega0 * omega0
    zeta = max(0.08, 1.0 - bounce) if bounce >= 0.0 else 1.0 / (1.0 + bounce)
    damping = 2.0 * zeta * math.sqrt(stiffness * mass)
    return {
        "stiffness": round(stiffness, 3),
        "damping": round(damping, 3),
        "mass": mass,
        "initial_velocity": 0.0,
    }


def _spring_state(
    t: float,
    omega0: float,
    zeta: float,
    v0: float,
) -> tuple[float, float]:
    """Analytical position x(t) (0->1) and velocity v(t) for unit step target."""
    if t <= 0.0:
        return (0.0, v0)
    x0 = -1.0  # displacement relative to equilibrium 1.0

    if abs(zeta - 1.0) < 1e-6:
        # Critically damped
        c1 = x0
        c2 = v0 + omega0 * x0
        decay = math.exp(-omega0 * t)
        disp = (c1 + c2 * t) * decay
        vel = (c2 - omega0 * (c1 + c2 * t)) * decay
    elif zeta < 1.0:
        # Underdamped
        omega_d = omega0 * math.sqrt(1.0 - zeta * zeta)
        c1 = x0
        c2 = (v0 + zeta * omega0 * x0) / omega_d
        decay = math.exp(-zeta * omega0 * t)
        cos_t = math.cos(omega_d * t)
        sin_t = math.sin(omega_d * t)
        disp = decay * (c1 * cos_t + c2 * sin_t)
        vel = decay * (
            (c2 * omega_d - zeta * omega0 * c1) * cos_t
            - (c1 * omega_d + zeta * omega0 * c2) * sin_t
        )
    else:
        # Overdamped
        root = omega0 * math.sqrt(zeta * zeta - 1.0)
        r1 = -zeta * omega0 + root
        r2 = -zeta * omega0 - root
        c2 = (v0 - r1 * x0) / (r2 - r1)
        c1 = x0 - c2
        e1 = math.exp(r1 * t)
        e2 = math.exp(r2 * t)
        disp = c1 * e1 + c2 * e2
        vel = c1 * r1 * e1 + c2 * r2 * e2

    return (1.0 + disp, vel)


def solve_spring(
    preset: str | None = None,
    stiffness: float | None = None,
    damping: float | None = None,
    mass: float | None = None,
    initial_velocity: float = 0.0,
    duration_ms: float | None = None,
    bounce: float | None = None,
    samples: int = 20,
    rest_delta: float = 0.002,
    rest_speed: float = 0.02,
) -> dict[str, Any]:
    """Solve damped harmonic oscillator physics and return metrics plus samples."""
    if samples < 2 or samples > 200:
        raise ValueError("samples must be between 2 and 200.")

    label = "custom"
    if duration_ms is not None:
        cfg = spring_from_duration_bounce(duration_ms=float(duration_ms), bounce=float(bounce or 0.0))
        k, c, m, v0 = cfg["stiffness"], cfg["damping"], cfg["mass"], float(initial_velocity)
        label = "perceptual"
    elif stiffness is not None or damping is not None or mass is not None:
        base = SPRING_PRESETS["default"]
        k = float(stiffness if stiffness is not None else base["stiffness"])
        c = float(damping if damping is not None else base["damping"])
        m = float(mass if mass is not None else base["mass"])
        v0 = float(initial_velocity)
    else:
        chosen = preset or "default"
        if chosen not in SPRING_PRESETS:
            raise ValueError(f"Unknown spring preset: {chosen!r}. Choose from {list(SPRING_PRESETS)}.")
        cfg = SPRING_PRESETS[chosen]
        k, c, m, v0 = cfg["stiffness"], cfg["damping"], cfg["mass"], float(initial_velocity)
        label = chosen

    if k <= 0.0 or m <= 0.0 or c < 0.0:
        raise ValueError("Spring requires stiffness > 0, mass > 0, and damping >= 0.")

    omega0 = math.sqrt(k / m)
    zeta = c / (2.0 * math.sqrt(k * m))
    if abs(zeta - 1.0) < 1e-4:
        regime = "critically_damped"
    elif zeta < 1.0:
        regime = "underdamped"
    else:
        regime = "overdamped"

    # Scan with fine step up to max horizon to find exact settling time & peak.
    dt = 0.002
    max_time = 6.0
    steps = int(max_time / dt)
    peak_val = 0.0
    peak_time = 0.0
    zero_crossings = 0
    last_sign = -1
    settling_time = max_time
    settled_run = 0

    for i in range(1, steps + 1):
        t = i * dt
        pos, vel = _spring_state(t, omega0, zeta, v0)
        if pos > peak_val:
            peak_val = pos
            peak_time = t
        sign = 1 if (pos - 1.0) > 1e-4 else (-1 if (pos - 1.0) < -1e-4 else 0)
        if sign != 0 and sign != last_sign:
            zero_crossings += 1
            last_sign = sign
        if abs(1.0 - pos) <= rest_delta and abs(vel) <= rest_speed:
            settled_run += 1
            if settled_run >= 15:
                settling_time = max(dt, t - 14 * dt)
                break
        else:
            settled_run = 0

    # Ensure we still capture overshoot if settling ran long for light damping.
    if peak_val < 1.0:
        for i in range(1, min(steps, int(settling_time / dt) + 1)):
            pos, _ = _spring_state(i * dt, omega0, zeta, v0)
            if pos > peak_val:
                peak_val = pos
                peak_time = i * dt

    overshoot_pct = max(0.0, (peak_val - 1.0) * 100.0)
    sampled_points = []
    for i in range(samples + 1):
        frac = i / samples
        t = frac * settling_time
        pos, vel = _spring_state(t, omega0, zeta, v0)
        sampled_points.append(
            {
                "t": round(frac, 4),
                "time_ms": round(t * 1000.0, 2),
                "value": round(1.0 if i == samples else pos, 5),
                "velocity": round(vel, 4),
            }
        )

    return {
        "preset": label,
        "params": {
            "stiffness": k,
            "damping": c,
            "mass": m,
            "initial_velocity": v0,
        },
        "physics": {
            "regime": regime,
            "natural_frequency_rad_s": round(omega0, 4),
            "damping_ratio": round(zeta, 4),
            "settling_time_ms": round(settling_time * 1000.0, 1),
            "peak_value": round(peak_val, 5),
            "peak_time_ms": round(peak_time * 1000.0, 1),
            "overshoot_pct": round(overshoot_pct, 2),
            "crossings": zero_crossings,
        },
        "samples": sampled_points,
    }


def _format_linear_css(values: list[float]) -> str:
    tokens: list[str] = []
    count = len(values) - 1
    for idx, val in enumerate(values):
        rounded = round(val, 4)
        text = f"{rounded:g}"
        if idx == 0 or idx == count:
            tokens.append(text)
        else:
            tokens.append(f"{text} {round((idx / count) * 100.0, 1):g}%")
    return f"linear({', '.join(tokens)})"


def emit_css_motion(
    mode: str = "spring",
    preset: str | None = None,
    points: list[float] | None = None,
    stiffness: float | None = None,
    damping: float | None = None,
    mass: float | None = None,
    stops: int = 16,
    duration_ms: float = 280.0,
    keyframe_name: str = "motion-enter",
    template: str = "rise",
    include_reduced_motion: bool = True,
) -> dict[str, Any]:
    """Emit CSS linear(...) function, @keyframes block, and reduced-motion override."""
    if mode not in ("spring", "bezier"):
        raise ValueError(f"Unsupported mode: {mode!r}")
    if template not in KEYFRAME_TEMPLATES:
        raise ValueError(f"Unsupported template: {template!r}. Choose from {list(KEYFRAME_TEMPLATES)}.")
    if stops < 4 or stops > 64:
        raise ValueError("stops must be between 4 and 64.")

    safe_name = "".join(ch for ch in keyframe_name.strip().lower().replace(" ", "-") if ch.isalnum() or ch in "-_")
    safe_name = safe_name or "motion-enter"

    if mode == "spring":
        solved = solve_spring(
            preset=preset,
            stiffness=stiffness,
            damping=damping,
            mass=mass,
            samples=stops,
        )
        linear_css = _format_linear_css([pt["value"] for pt in solved["samples"]])
        easing_css = linear_css
        resolved_duration = round(solved["physics"]["settling_time_ms"])
        summary = solved["physics"]
    else:
        sampled = sample_bezier(points=points, preset=preset, samples=stops)
        linear_css = _format_linear_css([pt["value"] for pt in sampled["samples"]])
        easing_css = sampled["css"]
        resolved_duration = round(float(duration_ms))
        summary = sampled["metrics"]

    from_css, to_css = KEYFRAME_TEMPLATES[template]
    lines = [
        f"@keyframes {safe_name} {{",
        f"  from {{ {from_css} }}",
        f"  to {{ {to_css} }}",
        "}",
        "",
        f".{safe_name} {{",
        f"  animation: {safe_name} {resolved_duration}ms {easing_css} both;",
        "}",
    ]
    if include_reduced_motion:
        lines.extend(
            [
                "",
                "@media (prefers-reduced-motion: reduce) {",
                f"  .{safe_name} {{",
                "    animation-duration: 1ms;",
                "    animation-timing-function: linear;",
                "    transition-duration: 1ms;",
                "  }",
                "}",
            ]
        )

    return {
        "mode": mode,
        "keyframe_name": safe_name,
        "duration_ms": resolved_duration,
        "easing_css": easing_css,
        "linear_css": linear_css,
        "summary": summary,
        "css": "\n".join(lines),
    }


def export_motion_tokens(
    export_format: str = "css",
    prefix: str = "motion",
    stops: int = 14,
) -> dict[str, Any]:
    """Export a complete CSS or JSON motion token system with reduced-motion defaults."""
    if export_format not in ("css", "json"):
        raise ValueError(f"Unsupported format: {export_format!r}")
    if stops < 4 or stops > 64:
        raise ValueError("stops must be between 4 and 64.")
    clean_prefix = prefix.strip().strip("-") or "motion"

    bezier_tokens = {
        name: f"cubic-bezier({pts[0]}, {pts[1]}, {pts[2]}, {pts[3]})"
        for name, pts in BEZIER_PRESETS.items()
    }
    spring_tokens: dict[str, dict[str, Any]] = {}
    for name in ("gentle", "default", "snappy", "bouncy", "stiff"):
        solved = solve_spring(preset=name, samples=stops)
        spring_tokens[name] = {
            "duration_ms": round(solved["physics"]["settling_time_ms"]),
            "linear": _format_linear_css([pt["value"] for pt in solved["samples"]]),
            "damping_ratio": solved["physics"]["damping_ratio"],
            "overshoot_pct": solved["physics"]["overshoot_pct"],
        }

    if export_format == "json":
        payload = {
            "durations_ms": DEFAULT_DURATION_TOKENS,
            "easings": bezier_tokens,
            "springs": spring_tokens,
            "reduced_motion": {
                "duration_ms": 1,
                "easing": "linear",
            },
        }
        rendered = json.dumps(payload, indent=2)
    else:
        lines = [":root {"]
        for key, ms in DEFAULT_DURATION_TOKENS.items():
            lines.append(f"  --{clean_prefix}-duration-{key}: {ms}ms;")
        for key, expr in bezier_tokens.items():
            lines.append(f"  --{clean_prefix}-ease-{key}: {expr};")
        for key, info in spring_tokens.items():
            lines.append(f"  --{clean_prefix}-spring-{key}: {info['linear']};")
            lines.append(f"  --{clean_prefix}-spring-{key}-duration: {info['duration_ms']}ms;")
        lines.extend(
            [
                "}",
                "",
                "@media (prefers-reduced-motion: reduce) {",
                "  :root {",
            ]
        )
        for key in DEFAULT_DURATION_TOKENS:
            lines.append(f"    --{clean_prefix}-duration-{key}: 1ms;")
        for key in spring_tokens:
            lines.append(f"    --{clean_prefix}-spring-{key}: linear;")
            lines.append(f"    --{clean_prefix}-spring-{key}-duration: 1ms;")
        lines.extend(["  }", "}"])
        rendered = "\n".join(lines)

    return {
        "format": export_format,
        "duration_count": len(DEFAULT_DURATION_TOKENS),
        "bezier_count": len(bezier_tokens),
        "spring_count": len(spring_tokens),
        "output": rendered,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "sample_bezier":
            data = sample_bezier(
                points=args.get("points"),
                preset=args.get("preset"),
                samples=int(args.get("samples", 16)),
            )
        elif name == "solve_spring":
            data = solve_spring(
                preset=args.get("preset"),
                stiffness=args.get("stiffness"),
                damping=args.get("damping"),
                mass=args.get("mass"),
                initial_velocity=float(args.get("initial_velocity", 0.0)),
                duration_ms=args.get("duration_ms"),
                bounce=args.get("bounce"),
                samples=int(args.get("samples", 20)),
            )
        elif name == "emit_css_motion":
            data = emit_css_motion(
                mode=args.get("mode", "spring"),
                preset=args.get("preset"),
                points=args.get("points"),
                stiffness=args.get("stiffness"),
                damping=args.get("damping"),
                mass=args.get("mass"),
                stops=int(args.get("stops", 16)),
                duration_ms=float(args.get("duration_ms", 280.0)),
                keyframe_name=args.get("keyframe_name", "motion-enter"),
                template=args.get("template", "rise"),
                include_reduced_motion=bool(args.get("include_reduced_motion", True)),
            )
        elif name == "export_motion_tokens":
            data = export_motion_tokens(
                export_format=args.get("format", "css"),
                prefix=args.get("prefix", "motion"),
                stops=int(args.get("stops", 14)),
            )
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="UI Motion & Spring Easing Studio CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}), file=sys.stderr)
        return 2
    if not isinstance(arguments, dict):
        print(json.dumps({"ok": False, "error": "--args must be a JSON object."}), file=sys.stderr)
        return 2

    response = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(response, indent=2, ensure_ascii=False))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
