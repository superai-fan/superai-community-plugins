"""Pure-Python Lindenmayer L-system grammar expander and turtle-geometry zero-CDN SVG fractal studio."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-fractal-svg-craft"

MAX_STRING_LEN = 120000
MAX_SEGMENTS = 30000

FRACTAL_PRESETS: dict[str, dict[str, Any]] = {
    "koch_snowflake": {
        "axiom": "F--F--F",
        "rules": {"F": "F+F--F+F"},
        "angle_deg": 60.0,
        "start_angle_deg": 0.0,
        "default_iterations": 2,
        "stroke": "#2563eb",
        "background": "#f8fafc",
        "hausdorff_dim": 1.2619,
    },
    "dragon_curve": {
        "axiom": "FX",
        "rules": {"X": "X+YF+", "Y": "-FX-Y"},
        "angle_deg": 90.0,
        "start_angle_deg": 0.0,
        "default_iterations": 6,
        "stroke": "#dc2626",
        "background": "#0f172a",
        "hausdorff_dim": 2.0,
    },
    "sierpinski_triangle": {
        "axiom": "F-G-G",
        "rules": {"F": "F-G+F+G-F", "G": "GG"},
        "angle_deg": 120.0,
        "start_angle_deg": 0.0,
        "default_iterations": 3,
        "stroke": "#7c3aed",
        "background": "#ffffff",
        "hausdorff_dim": 1.585,
    },
    "hilbert_curve": {
        "axiom": "A",
        "rules": {"A": "-BF+AFA+FB-", "B": "+AF-BFB-FA+"},
        "angle_deg": 90.0,
        "start_angle_deg": 0.0,
        "default_iterations": 3,
        "stroke": "#0d9488",
        "background": "#f8fafc",
        "hausdorff_dim": 2.0,
    },
    "fractal_tree": {
        "axiom": "F",
        "rules": {"F": "FF+[+F-F-F]-[-F+F+F]"},
        "angle_deg": 22.5,
        "start_angle_deg": -90.0,
        "default_iterations": 2,
        "stroke": "#16a34a",
        "background": "#fefce8",
        "hausdorff_dim": None,
    },
    "plant_fern": {
        "axiom": "X",
        "rules": {"X": "F+[[X]-X]-F[-FX]+X", "F": "FF"},
        "angle_deg": 25.0,
        "start_angle_deg": -70.0,
        "default_iterations": 3,
        "stroke": "#15803d",
        "background": "#f0fdf4",
        "hausdorff_dim": None,
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_fractal_preset",
        "description": "Render a built-in L-system fractal preset to standalone zero-CDN SVG with geometry stats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": list(FRACTAL_PRESETS.keys())},
                "iterations": {"type": "integer", "description": "Optional iteration count override."},
                "size": {"type": "integer", "description": "SVG viewport width/height in px (default 400)."},
                "stroke": {"type": "string", "description": "Optional stroke hex color override."},
                "stroke_width": {"type": "number", "description": "SVG stroke width (default 1.5)."},
            },
            "required": ["preset"],
        },
    },
    {
        "name": "render_custom_lsystem",
        "description": "Expand a custom L-system grammar and render turtle geometry as standalone zero-CDN SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "axiom": {"type": "string", "description": "Starting axiom string."},
                "rules": {"type": "object", "description": "Production rules mapping char -> replacement string."},
                "angle_deg": {"type": "number", "description": "Turn angle in degrees."},
                "iterations": {"type": "integer", "description": "Expansion iterations (0..10)."},
                "start_angle_deg": {"type": "number", "description": "Initial heading in degrees (default -90)."},
                "size": {"type": "integer", "description": "SVG viewport size in px (default 400)."},
                "stroke": {"type": "string", "description": "Stroke color (default #2563eb)."},
                "background": {"type": "string", "description": "Background color (default #ffffff)."},
                "title": {"type": "string", "description": "Accessible SVG title."},
            },
            "required": ["axiom", "rules", "angle_deg", "iterations"],
        },
    },
    {
        "name": "expand_lsystem_string",
        "description": "Expand an L-system string safely and report length growth and symbol counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "axiom": {"type": "string"},
                "rules": {"type": "object"},
                "iterations": {"type": "integer"},
                "max_len": {"type": "integer", "description": "Safety expansion length cap."},
            },
            "required": ["axiom", "rules", "iterations"],
        },
    },
    {
        "name": "list_fractal_presets",
        "description": "List all built-in L-system presets and their mathematical metadata.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def expand_lsystem_string(
    axiom: str,
    rules: dict[str, str],
    iterations: int,
    max_len: int = MAX_STRING_LEN,
) -> dict[str, Any]:
    """Expand a Lindenmayer grammar iteratively with explicit length guardrails."""
    if not axiom:
        raise ValueError("axiom cannot be empty.")
    if iterations < 0 or iterations > 12:
        raise ValueError("iterations must be between 0 and 12.")
    if max_len < 10 or max_len > MAX_STRING_LEN:
        raise ValueError(f"max_len must be between 10 and {MAX_STRING_LEN}.")
    current = axiom
    history_lengths = [len(current)]
    for step in range(1, iterations + 1):
        chunks: list[str] = []
        running = 0
        for ch in current:
            rep = str(rules.get(ch, ch))
            running += len(rep)
            if running > max_len:
                raise ValueError(f"L-system expansion exceeded max_len ({max_len}) at iteration {step}.")
            chunks.append(rep)
        current = "".join(chunks)
        history_lengths.append(len(current))
    counts = Counter(current)
    return {
        "iterations": iterations,
        "final_length": len(current),
        "history_lengths": history_lengths,
        "symbol_counts": dict(sorted(counts.items())),
        "sequence": current,
    }


def _turtle_segments(
    sequence: str,
    angle_deg: float,
    start_angle_deg: float = 0.0,
) -> list[tuple[float, float, float, float]]:
    x, y = 0.0, 0.0
    heading = math.radians(start_angle_deg)
    delta = math.radians(angle_deg)
    stack: list[tuple[float, float, float]] = []
    segments: list[tuple[float, float, float, float]] = []

    for ch in sequence:
        if ch in ("F", "G"):
            nx = x + math.cos(heading)
            ny = y + math.sin(heading)
            segments.append((x, y, nx, ny))
            if len(segments) > MAX_SEGMENTS:
                raise ValueError(f"Segment count exceeded cap ({MAX_SEGMENTS}); reduce iterations.")
            x, y = nx, ny
        elif ch == "f":
            x += math.cos(heading)
            y += math.sin(heading)
        elif ch == "+":
            heading += delta
        elif ch == "-":
            heading -= delta
        elif ch == "|":
            heading += math.pi
        elif ch == "[":
            stack.append((x, y, heading))
        elif ch == "]":
            if stack:
                x, y, heading = stack.pop()
    return segments


def _segments_to_svg(
    segments: list[tuple[float, float, float, float]],
    size: int,
    stroke: str,
    background: str,
    stroke_width: float,
    title: str,
) -> dict[str, Any]:
    if not segments:
        raise ValueError("L-system produced zero drawable segments ('F'/'G').")
    xs = [s[0] for s in segments] + [s[2] for s in segments]
    ys = [s[1] for s in segments] + [s[3] for s in segments]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    span_x = max(max_x - min_x, 1e-6)
    span_y = max(max_y - min_y, 1e-6)
    pad = max(16.0, size * 0.06)
    scale = (size - 2.0 * pad) / max(span_x, span_y)
    ox = (size - span_x * scale) / 2.0
    oy = (size - span_y * scale) / 2.0

    path_cmds: list[str] = []
    last_end: tuple[float, float] | None = None
    for x1, y1, x2, y2 in segments:
        sx1 = round(ox + (x1 - min_x) * scale, 2)
        sy1 = round(oy + (y1 - min_y) * scale, 2)
        sx2 = round(ox + (x2 - min_x) * scale, 2)
        sy2 = round(oy + (y2 - min_y) * scale, 2)
        if last_end is None or abs(last_end[0] - sx1) > 0.01 or abs(last_end[1] - sy1) > 0.01:
            path_cmds.append(f"M{sx1},{sy1}")
        path_cmds.append(f"L{sx2},{sy2}")
        last_end = (sx2, sy2)

    esc_title = html.escape(title, quote=True)
    esc_stroke = html.escape(stroke, quote=True)
    esc_bg = html.escape(background, quote=True)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 {size} {size}" role="img" aria-label="{esc_title}">'
        f'<rect width="{size}" height="{size}" fill="{esc_bg}"/>'
        f'<path d="{" ".join(path_cmds)}" fill="none" stroke="{esc_stroke}" '
        f'stroke-width="{stroke_width}" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    )
    return {
        "svg": svg,
        "segment_count": len(segments),
        "bbox": {
            "min_x": round(min_x, 3),
            "max_x": round(max_x, 3),
            "min_y": round(min_y, 3),
            "max_y": round(max_y, 3),
        },
        "zero_cdn": True,
    }


def render_custom_lsystem(
    axiom: str,
    rules: dict[str, str],
    angle_deg: float,
    iterations: int,
    start_angle_deg: float = -90.0,
    size: int = 400,
    stroke: str = "#2563eb",
    background: str = "#ffffff",
    stroke_width: float = 1.5,
    title: str = "L-System Fractal",
) -> dict[str, Any]:
    """Expand a custom L-system grammar and render standalone zero-CDN SVG."""
    if size < 80 or size > 1200:
        raise ValueError("size must be between 80 and 1200.")
    expanded = expand_lsystem_string(axiom, rules, iterations)
    segments = _turtle_segments(expanded["sequence"], angle_deg=angle_deg, start_angle_deg=start_angle_deg)
    rendered = _segments_to_svg(segments, size=size, stroke=stroke, background=background, stroke_width=stroke_width, title=title)
    return {
        "title": title,
        "iterations": iterations,
        "angle_deg": angle_deg,
        "sequence_length": expanded["final_length"],
        **rendered,
    }


def render_fractal_preset(
    preset: str,
    iterations: int | None = None,
    size: int = 400,
    stroke: str | None = None,
    stroke_width: float = 1.5,
) -> dict[str, Any]:
    """Render a built-in L-system fractal preset to SVG."""
    key = preset.strip().lower().replace("-", "_")
    if key not in FRACTAL_PRESETS:
        raise ValueError(f"Unknown preset {preset!r}. Choose from {sorted(FRACTAL_PRESETS)}.")
    cfg = FRACTAL_PRESETS[key]
    iters = int(cfg["default_iterations"] if iterations is None else iterations)
    res = render_custom_lsystem(
        axiom=cfg["axiom"],
        rules=cfg["rules"],
        angle_deg=cfg["angle_deg"],
        iterations=iters,
        start_angle_deg=cfg["start_angle_deg"],
        size=size,
        stroke=stroke or cfg["stroke"],
        background=cfg["background"],
        stroke_width=stroke_width,
        title=f"Fractal: {key}",
    )
    res["preset"] = key
    res["hausdorff_dim"] = cfg["hausdorff_dim"]
    return res


def list_fractal_presets() -> dict[str, Any]:
    """List all built-in fractal presets and their parameters."""
    return {"preset_count": len(FRACTAL_PRESETS), "presets": dict(FRACTAL_PRESETS)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding fractal studio function."""
    args = arguments or {}
    if name == "render_fractal_preset":
        return render_fractal_preset(
            preset=str(args["preset"]),
            iterations=args.get("iterations"),
            size=int(args.get("size", 400)),
            stroke=args.get("stroke"),
            stroke_width=float(args.get("stroke_width", 1.5)),
        )
    if name == "render_custom_lsystem":
        return render_custom_lsystem(
            axiom=str(args["axiom"]),
            rules=dict(args["rules"]),
            angle_deg=float(args["angle_deg"]),
            iterations=int(args["iterations"]),
            start_angle_deg=float(args.get("start_angle_deg", -90.0)),
            size=int(args.get("size", 400)),
            stroke=str(args.get("stroke", "#2563eb")),
            background=str(args.get("background", "#ffffff")),
            stroke_width=float(args.get("stroke_width", 1.5)),
            title=str(args.get("title", "L-System Fractal")),
        )
    if name == "expand_lsystem_string":
        return expand_lsystem_string(
            axiom=str(args["axiom"]),
            rules=dict(args["rules"]),
            iterations=int(args["iterations"]),
            max_len=int(args.get("max_len", MAX_STRING_LEN)),
        )
    if name == "list_fractal_presets":
        return list_fractal_presets()
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="L-System & Mathematical Fractal SVG Studio CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    result = handle_tool_call(ns.tool, json.loads(ns.args))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
