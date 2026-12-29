"""Pure-stdlib accessible SVG radial progress rings, semi-circle gauges, and activity meters."""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-svg-progress-ring"

DEFAULT_RING_COLORS = ("#0072b2", "#009e73", "#e69f00", "#cc79a7", "#d55e00")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_radial_ring",
        "description": "Render an accessible zero-CDN SVG radial progress ring with role='progressbar'.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": "number", "default": 68.0},
                "min_val": {"type": "number", "default": 0.0},
                "max_val": {"type": "number", "default": 100.0},
                "size": {"type": "integer", "default": 120},
                "stroke_width": {"type": "number", "default": 10.0},
                "color": {"type": "string", "default": "#4f46e5"},
                "track_color": {"type": "string", "default": "#e2e8f0"},
                "label": {"type": "string", "default": "Completion"},
                "unit": {"type": "string", "default": "%"},
                "rounded_cap": {"type": "boolean", "default": True},
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
            },
        },
    },
    {
        "name": "render_semi_gauge",
        "description": "Render a 180-degree semi-circle SVG gauge with role='meter' semantics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "value": {"type": "number", "default": 72.0},
                "min_val": {"type": "number", "default": 0.0},
                "max_val": {"type": "number", "default": 100.0},
                "width": {"type": "integer", "default": 180},
                "stroke_width": {"type": "number", "default": 14.0},
                "label": {"type": "string", "default": "Score"},
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
            },
        },
    },
    {
        "name": "render_activity_rings",
        "description": "Render 2 to 5 concentric SVG activity rings for multi-metric KPI dashboards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rings": {"type": "array", "items": {"type": "object"}},
                "size": {"type": "integer", "default": 180},
                "stroke_width": {"type": "number", "default": 12.0},
                "gap": {"type": "number", "default": 4.0},
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
            },
            "required": ["rings"],
        },
    },
    {
        "name": "compute_arc_geometry",
        "description": "Compute SVG circle circumference, dasharray, and dashoffset values for a fraction.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "radius": {"type": "number"},
                "fraction": {"type": "number"},
                "sweep_degrees": {"type": "number", "default": 360.0},
            },
            "required": ["radius", "fraction"],
        },
    },
]


def _validate_hex(color: str) -> str:
    cleaned = str(color).strip().lower()
    if re.fullmatch(r"#[0-9a-f]{3}", cleaned):
        return f"#{cleaned[1]*2}{cleaned[2]*2}{cleaned[3]*2}"
    if re.fullmatch(r"#[0-9a-f]{6}", cleaned):
        return cleaned
    raise ValueError(f"Invalid hex color: {color!r}")


def _clamp_fraction(value: float, min_val: float, max_val: float) -> float:
    if max_val <= min_val:
        raise ValueError("max_val must be greater than min_val.")
    return max(0.0, min(1.0, (value - min_val) / (max_val - min_val)))


def compute_arc_geometry(radius: float, fraction: float, sweep_degrees: float = 360.0) -> dict[str, Any]:
    """Compute arc circumference, visible dash length, and dashoffset."""
    if radius <= 0:
        raise ValueError("radius must be > 0.")
    if not (0.0 <= fraction <= 1.0):
        raise ValueError("fraction must be between 0.0 and 1.0.")
    if not (10.0 <= sweep_degrees <= 360.0):
        raise ValueError("sweep_degrees must be between 10 and 360.")
    full_circ = 2.0 * math.pi * radius
    arc_len = full_circ * (sweep_degrees / 360.0)
    visible = arc_len * fraction
    offset = arc_len - visible
    return {
        "radius": round(radius, 3),
        "fraction": round(fraction, 4),
        "sweep_degrees": sweep_degrees,
        "full_circumference": round(full_circ, 2),
        "arc_length": round(arc_len, 2),
        "visible_length": round(visible, 2),
        "dasharray": f"{arc_len:.2f} {full_circ:.2f}",
        "dashoffset": round(offset, 2),
    }


def render_radial_ring(
    value: float = 68.0,
    min_val: float = 0.0,
    max_val: float = 100.0,
    size: int = 120,
    stroke_width: float = 10.0,
    color: str = "#4f46e5",
    track_color: str = "#e2e8f0",
    label: str = "Completion",
    unit: str = "%",
    rounded_cap: bool = True,
    theme: str = "light",
) -> dict[str, Any]:
    """Render an accessible circular SVG progress ring."""
    if theme not in {"light", "dark"}:
        raise ValueError("theme must be 'light' or 'dark'.")
    if size < 40 or size > 512:
        raise ValueError("size must be between 40 and 512.")
    if stroke_width < 2.0 or stroke_width >= size / 2.0:
        raise ValueError("stroke_width must be >= 2 and < size / 2.")
    frac = _clamp_fraction(value, min_val, max_val)
    fg = _validate_hex(color)
    track = _validate_hex("#334155" if (theme == "dark" and track_color == "#e2e8f0") else track_color)
    text_fg = "#f1f5f9" if theme == "dark" else "#0f172a"
    sub_fg = "#94a3b8" if theme == "dark" else "#64748b"

    radius = (size - stroke_width) / 2.0
    geom = compute_arc_geometry(radius, frac, 360.0)
    center = size / 2.0
    cap = "round" if rounded_cap else "butt"
    safe_label = html.escape((label or "Progress").strip())
    display_val = f"{round(value, 1):g}{html.escape(unit)}"
    val_fs = max(12.0, round(size * 0.21, 1))
    lbl_fs = max(9.0, round(size * 0.095, 1))

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
        f'width="{size}" height="{size}" role="progressbar" aria-label="{safe_label}" '
        f'aria-valuemin="{min_val:g}" aria-valuemax="{max_val:g}" aria-valuenow="{value:g}">'
        f"<title>{safe_label}: {display_val}</title>"
        f'<circle cx="{center:g}" cy="{center:g}" r="{radius:.2f}" fill="none" stroke="{track}" stroke-width="{stroke_width:g}"/>'
        f'<circle cx="{center:g}" cy="{center:g}" r="{radius:.2f}" fill="none" stroke="{fg}" '
        f'stroke-width="{stroke_width:g}" stroke-linecap="{cap}" '
        f'stroke-dasharray="{geom["arc_length"]:.2f}" stroke-dashoffset="{geom["dashoffset"]:.2f}" '
        f'transform="rotate(-90 {center:g} {center:g})"/>'
        f'<text x="50%" y="{center - size * 0.04:.1f}" text-anchor="middle" dominant-baseline="central" '
        f'fill="{text_fg}" font-family="system-ui,sans-serif" font-size="{val_fs:g}" font-weight="700">{display_val}</text>'
        f'<text x="50%" y="{center + size * 0.14:.1f}" text-anchor="middle" dominant-baseline="central" '
        f'fill="{sub_fg}" font-family="system-ui,sans-serif" font-size="{lbl_fs:g}">{safe_label}</text>'
        f"</svg>"
    )
    return {
        "plugin_id": PLUGIN_ID,
        "fraction": round(frac, 4),
        "percent": round(frac * 100.0, 1),
        "geometry": geom,
        "svg": svg,
    }


def render_semi_gauge(
    value: float = 72.0,
    min_val: float = 0.0,
    max_val: float = 100.0,
    width: int = 180,
    stroke_width: float = 14.0,
    label: str = "Score",
    theme: str = "light",
) -> dict[str, Any]:
    """Render an accessible 180-degree semi-circle SVG gauge."""
    if theme not in {"light", "dark"}:
        raise ValueError("theme must be 'light' or 'dark'.")
    if width < 80 or width > 640:
        raise ValueError("width must be between 80 and 640.")
    frac = _clamp_fraction(value, min_val, max_val)
    radius = (width - stroke_width) / 2.0 - 4.0
    if radius <= 10:
        raise ValueError("stroke_width is too large for gauge width.")
    cx = width / 2.0
    cy = width / 2.0
    height = int(round(cy + 28))
    track = "#334155" if theme == "dark" else "#e2e8f0"
    text_fg = "#f1f5f9" if theme == "dark" else "#0f172a"
    sub_fg = "#94a3b8" if theme == "dark" else "#64748b"
    active_color = "#10b981" if frac >= 0.75 else ("#f59e0b" if frac >= 0.4 else "#ef4444")

    geom = compute_arc_geometry(radius, frac, 180.0)
    x_start = cx - radius
    x_end = cx + radius
    arc_d = f"M {x_start:.2f} {cy:.2f} A {radius:.2f} {radius:.2f} 0 0 1 {x_end:.2f} {cy:.2f}"
    safe_label = html.escape((label or "Score").strip())
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="meter" aria-label="{safe_label}" '
        f'aria-valuemin="{min_val:g}" aria-valuemax="{max_val:g}" aria-valuenow="{value:g}">'
        f"<title>{safe_label}: {value:g}</title>"
        f'<path d="{arc_d}" fill="none" stroke="{track}" stroke-width="{stroke_width:g}" stroke-linecap="round"/>'
        f'<path d="{arc_d}" fill="none" stroke="{active_color}" stroke-width="{stroke_width:g}" '
        f'stroke-linecap="round" stroke-dasharray="{geom["arc_length"]:.2f}" stroke-dashoffset="{geom["dashoffset"]:.2f}"/>'
        f'<text x="{cx:g}" y="{cy - 10:.1f}" text-anchor="middle" fill="{text_fg}" '
        f'font-family="system-ui,sans-serif" font-size="{max(16, int(width * 0.16))}" font-weight="700">{value:g}</text>'
        f'<text x="{cx:g}" y="{cy + 14:.1f}" text-anchor="middle" fill="{sub_fg}" '
        f'font-family="system-ui,sans-serif" font-size="12">{safe_label}</text>'
        f"</svg>"
    )
    return {
        "fraction": round(frac, 4),
        "zone_color": active_color,
        "width": width,
        "height": height,
        "svg": svg,
    }


def render_activity_rings(
    rings: list[dict[str, Any]],
    size: int = 180,
    stroke_width: float = 12.0,
    gap: float = 4.0,
    theme: str = "light",
) -> dict[str, Any]:
    """Render 2 to 5 concentric activity rings for KPI dashboards."""
    if not isinstance(rings, list) or not (2 <= len(rings) <= 5):
        raise ValueError("rings must be a list of 2 to 5 ring objects.")
    if theme not in {"light", "dark"}:
        raise ValueError("theme must be 'light' or 'dark'.")
    center = size / 2.0
    track = "#1e293b" if theme == "dark" else "#e2e8f0"
    elems: list[str] = []
    meta: list[dict[str, Any]] = []
    for idx, spec in enumerate(rings):
        if not isinstance(spec, dict):
            raise ValueError("Each ring entry must be an object.")
        label = str(spec.get("label", f"Ring {idx + 1}")).strip()
        pct = max(0.0, min(100.0, float(spec.get("percent", 50.0))))
        color = _validate_hex(spec.get("color", DEFAULT_RING_COLORS[idx % len(DEFAULT_RING_COLORS)]))
        radius = center - stroke_width / 2.0 - idx * (stroke_width + gap) - 2.0
        if radius <= 8.0:
            raise ValueError("Too many rings or stroke_width too large for given size.")
        geom = compute_arc_geometry(radius, pct / 100.0, 360.0)
        elems.append(
            f'<circle cx="{center:g}" cy="{center:g}" r="{radius:.2f}" fill="none" stroke="{track}" '
            f'stroke-width="{stroke_width:g}"/>'
            f'<circle cx="{center:g}" cy="{center:g}" r="{radius:.2f}" fill="none" stroke="{color}" '
            f'stroke-width="{stroke_width:g}" stroke-linecap="round" '
            f'stroke-dasharray="{geom["arc_length"]:.2f}" stroke-dashoffset="{geom["dashoffset"]:.2f}" '
            f'transform="rotate(-90 {center:g} {center:g})"><title>{html.escape(label)}: {pct:g}%</title></circle>'
        )
        meta.append({"label": label, "percent": pct, "color": color, "radius": round(radius, 2)})

    summary = ", ".join(f"{m['label']} {m['percent']:g}%" for m in meta)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
        f'width="{size}" height="{size}" role="img" aria-label="{html.escape(summary)}">'
        f"<title>{html.escape(summary)}</title>"
        + "".join(elems)
        + "</svg>"
    )
    return {
        "ring_count": len(meta),
        "rings": meta,
        "svg": svg,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for svg-progress-ring."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "render_radial_ring":
        return render_radial_ring(
            value=float(args.get("value", 68.0)),
            min_val=float(args.get("min_val", 0.0)),
            max_val=float(args.get("max_val", 100.0)),
            size=int(args.get("size", 120)),
            stroke_width=float(args.get("stroke_width", 10.0)),
            color=args.get("color", "#4f46e5"),
            track_color=args.get("track_color", "#e2e8f0"),
            label=args.get("label", "Completion"),
            unit=args.get("unit", "%"),
            rounded_cap=bool(args.get("rounded_cap", True)),
            theme=args.get("theme", "light"),
        )
    if name == "render_semi_gauge":
        return render_semi_gauge(
            value=float(args.get("value", 72.0)),
            min_val=float(args.get("min_val", 0.0)),
            max_val=float(args.get("max_val", 100.0)),
            width=int(args.get("width", 180)),
            stroke_width=float(args.get("stroke_width", 14.0)),
            label=args.get("label", "Score"),
            theme=args.get("theme", "light"),
        )
    if name == "render_activity_rings":
        return render_activity_rings(
            rings=args["rings"],
            size=int(args.get("size", 180)),
            stroke_width=float(args.get("stroke_width", 12.0)),
            gap=float(args.get("gap", 4.0)),
            theme=args.get("theme", "light"),
        )
    if name == "compute_arc_geometry":
        return compute_arc_geometry(
            radius=float(args["radius"]),
            fraction=float(args["fraction"]),
            sweep_degrees=float(args.get("sweep_degrees", 360.0)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Accessible SVG radial gauge & ring CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON and exit.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
