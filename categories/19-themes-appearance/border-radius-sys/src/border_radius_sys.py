"""Nested Border-Radius & Surface Geometry Kit.

Clean-room pure Python 3.12 stdlib calculator enforcing concentric corner math
(r_inner = max(0, r_outer - padding)), generating cohesive UI radius scales,
auditing nesting pairs, and rendering standalone SVG previews.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-border-radius-sys"

RADIUS_PRESETS: dict[str, dict[str, int]] = {
    "sharp": {"none": 0, "xs": 0, "sm": 2, "md": 2, "lg": 4, "xl": 4, "2xl": 6, "full": 9999},
    "crisp": {"none": 0, "xs": 2, "sm": 4, "md": 6, "lg": 8, "xl": 12, "2xl": 16, "full": 9999},
    "balanced": {"none": 0, "xs": 4, "sm": 6, "md": 8, "lg": 12, "xl": 16, "2xl": 24, "full": 9999},
    "soft": {"none": 0, "xs": 6, "sm": 8, "md": 12, "lg": 16, "xl": 22, "2xl": 28, "full": 9999},
    "playful": {"none": 0, "xs": 8, "sm": 12, "md": 16, "lg": 22, "xl": 28, "2xl": 36, "full": 9999},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_nested_radii",
        "description": "Compute concentric corner radii across nested container layers using r_inner = max(0, r_outer - padding).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "outer_radius_px": {"type": "number", "description": "Outermost container border radius in px."},
                "paddings_px": {
                    "type": "array",
                    "items": {"type": "number"},
                    "minItems": 1,
                    "description": "Padding (plus border width) from outer layer inward.",
                },
            },
            "required": ["outer_radius_px", "paddings_px"],
        },
    },
    {
        "name": "generate_radius_scale",
        "description": "Generate a semantic radius token scale and CSS :root block for a design personality preset.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": list(RADIUS_PRESETS.keys())},
                "prefix": {"type": "string", "description": "CSS variable prefix (default 'radius')."},
            },
        },
    },
    {
        "name": "audit_nesting_pair",
        "description": "Audit an (outer_radius_px, padding_px, inner_radius_px) triple for visual pinching or excessive gap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "outer_radius_px": {"type": "number"},
                "padding_px": {"type": "number"},
                "inner_radius_px": {"type": "number"},
                "tolerance_px": {"type": "number", "description": "Allowed deviation from ideal concentric radius (default 1.0)."},
            },
            "required": ["outer_radius_px", "padding_px", "inner_radius_px"],
        },
    },
    {
        "name": "render_concentric_svg",
        "description": "Render a standalone SVG diagram previewing concentric nested rounded rectangles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "outer_radius_px": {"type": "number"},
                "paddings_px": {"type": "array", "items": {"type": "number"}, "minItems": 1},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["outer_radius_px", "paddings_px"],
        },
    },
]


def compute_nested_radii(
    outer_radius_px: float,
    paddings_px: list[float],
) -> dict[str, Any]:
    """Compute concentric corner radii across sequential inner nesting layers."""
    if outer_radius_px < 0.0 or outer_radius_px > 200.0:
        raise ValueError("outer_radius_px must be between 0 and 200.")
    if not isinstance(paddings_px, list) or not paddings_px:
        raise ValueError("paddings_px must be a non-empty list of numbers.")

    layers: list[dict[str, Any]] = [
        {"layer": 0, "role": "outer", "padding_from_parent_px": 0.0, "radius_px": round(outer_radius_px, 2)}
    ]
    current = float(outer_radius_px)
    cumulative_inset = 0.0

    for idx, raw_pad in enumerate(paddings_px, start=1):
        pad = float(raw_pad)
        if pad < 0.0 or pad > 120.0:
            raise ValueError("Each padding value must be between 0 and 120.")
        current = max(0.0, current - pad)
        cumulative_inset += pad
        layers.append({
            "layer": idx,
            "role": "inner" if idx == len(paddings_px) else f"nested_{idx}",
            "padding_from_parent_px": round(pad, 2),
            "cumulative_inset_px": round(cumulative_inset, 2),
            "radius_px": round(current, 2),
            "clamped_to_zero": current == 0.0,
        })

    css_calc_expr = f"max(0px, {outer_radius_px:g}px - {cumulative_inset:g}px)"
    return {
        "outer_radius_px": round(outer_radius_px, 2),
        "innermost_radius_px": round(current, 2),
        "layer_count": len(layers),
        "css_formula": css_calc_expr,
        "layers": layers,
    }


def generate_radius_scale(preset: str = "balanced", prefix: str = "radius") -> dict[str, Any]:
    """Generate a semantic radius scale and CSS custom properties."""
    key = preset.strip().lower()
    if key not in RADIUS_PRESETS:
        raise ValueError(f"Unknown preset: {preset!r}. Choose from {list(RADIUS_PRESETS)}.")
    clean_prefix = prefix.strip().strip("-") or "radius"
    tokens_px = dict(RADIUS_PRESETS[key])
    lines = [":root {"]
    for name, px in tokens_px.items():
        val = "9999px" if px >= 9999 else f"{px}px"
        lines.append(f"  --{clean_prefix}-{name}: {val};")
    lines.extend([
        "}",
        "",
        ".card-nested {",
        f"  --card-r: var(--{clean_prefix}-xl);",
        "  --card-p: 12px;",
        "  border-radius: var(--card-r);",
        "  padding: var(--card-p);",
        "}",
        ".card-nested > .card-inner {",
        "  border-radius: max(0px, calc(var(--card-r) - var(--card-p)));",
        "}",
    ])
    return {
        "preset": key,
        "available_presets": list(RADIUS_PRESETS.keys()),
        "tokens_px": tokens_px,
        "css": "\n".join(lines),
    }


def audit_nesting_pair(
    outer_radius_px: float,
    padding_px: float,
    inner_radius_px: float,
    tolerance_px: float = 1.0,
) -> dict[str, Any]:
    """Check whether an inner radius visually matches concentric corner geometry."""
    if outer_radius_px < 0.0 or padding_px < 0.0 or inner_radius_px < 0.0:
        raise ValueError("Radius and padding values must be non-negative.")
    if tolerance_px < 0.0:
        raise ValueError("tolerance_px must be non-negative.")

    ideal = max(0.0, outer_radius_px - padding_px)
    delta = inner_radius_px - ideal
    abs_delta = abs(delta)
    if abs_delta <= tolerance_px:
        status = "concentric"
        note = "Inner and outer curves are optically concentric."
    elif delta > 0.0:
        status = "too_round"
        note = f"Inner radius ({inner_radius_px:g}px) exceeds ideal ({ideal:g}px), causing uneven corner gaps."
    else:
        status = "too_sharp"
        note = f"Inner radius ({inner_radius_px:g}px) is sharper than ideal ({ideal:g}px), pinching visual flow."

    return {
        "outer_radius_px": round(outer_radius_px, 2),
        "padding_px": round(padding_px, 2),
        "inner_radius_px": round(inner_radius_px, 2),
        "ideal_inner_radius_px": round(ideal, 2),
        "delta_px": round(delta, 2),
        "status": status,
        "passes": status == "concentric",
        "recommendation": note,
    }


def render_concentric_svg(
    outer_radius_px: float,
    paddings_px: list[float],
    width: int = 320,
    height: int = 200,
) -> dict[str, Any]:
    """Render a standalone SVG preview of concentric nested rounded containers."""
    if not (120 <= width <= 1600 and 100 <= height <= 1200):
        raise ValueError("width must be in [120, 1600] and height in [100, 1200].")
    calc = compute_nested_radii(outer_radius_px, paddings_px)
    fills = ("#1e293b", "#334155", "#475569", "#64748b", "#94a3b8")
    strokes = ("#38bdf8", "#34d399", "#fbbf24", "#f472b6", "#c084fc")
    rects: list[str] = []
    inset = 12.0

    for idx, layer in enumerate(calc["layers"]):
        inset += float(layer["padding_from_parent_px"])
        rw = max(8.0, width - 2.0 * inset)
        rh = max(8.0, height - 2.0 * inset)
        rad = min(float(layer["radius_px"]), rw / 2.0, rh / 2.0)
        fill = fills[idx % len(fills)]
        stroke = strokes[idx % len(strokes)]
        rects.append(
            f'<rect x="{inset:g}" y="{inset:g}" width="{rw:g}" height="{rh:g}" '
            f'rx="{rad:g}" ry="{rad:g}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>'
        )

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">'
        f'<rect width="{width}" height="{height}" fill="#0f172a"/>'
        f"{''.join(rects)}</svg>"
    )
    return {
        "layer_count": calc["layer_count"],
        "innermost_radius_px": calc["innermost_radius_px"],
        "svg": svg,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "compute_nested_radii":
            data = compute_nested_radii(
                outer_radius_px=float(args["outer_radius_px"]),
                paddings_px=args["paddings_px"],
            )
        elif name == "generate_radius_scale":
            data = generate_radius_scale(
                preset=args.get("preset", "balanced"),
                prefix=args.get("prefix", "radius"),
            )
        elif name == "audit_nesting_pair":
            data = audit_nesting_pair(
                outer_radius_px=float(args["outer_radius_px"]),
                padding_px=float(args["padding_px"]),
                inner_radius_px=float(args["inner_radius_px"]),
                tolerance_px=float(args.get("tolerance_px", 1.0)),
            )
        elif name == "render_concentric_svg":
            data = render_concentric_svg(
                outer_radius_px=float(args["outer_radius_px"]),
                paddings_px=args["paddings_px"],
                width=int(args.get("width", 320)),
                height=int(args.get("height", 200)),
            )
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Nested Border-Radius & Surface Geometry Kit CLI")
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
