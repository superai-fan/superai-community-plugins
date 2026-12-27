"""Layered Elevation & Smooth Shadow Generator.

Clean-room pure Python 3.12 stdlib generator for physically smooth multi-layer
CSS box-shadow and drop-shadow elevation scales (e1..e6) for light and dark UIs.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-shadow-lab"

# Elevation level parameters (layers, max_y_px, max_blur_px, total_alpha_light, total_alpha_dark).
ELEVATION_PRESETS: dict[str, dict[str, float | int]] = {
    "e1": {"layers": 2, "max_y": 2.0, "max_blur": 4.0, "alpha_light": 0.08, "alpha_dark": 0.34, "spread": 0.0},
    "e2": {"layers": 3, "max_y": 5.0, "max_blur": 10.0, "alpha_light": 0.11, "alpha_dark": 0.40, "spread": -0.5},
    "e3": {"layers": 4, "max_y": 10.0, "max_blur": 22.0, "alpha_light": 0.14, "alpha_dark": 0.46, "spread": -1.0},
    "e4": {"layers": 5, "max_y": 18.0, "max_blur": 36.0, "alpha_light": 0.16, "alpha_dark": 0.52, "spread": -2.0},
    "e5": {"layers": 6, "max_y": 28.0, "max_blur": 56.0, "alpha_light": 0.18, "alpha_dark": 0.58, "spread": -3.0},
    "e6": {"layers": 6, "max_y": 42.0, "max_blur": 80.0, "alpha_light": 0.22, "alpha_dark": 0.66, "spread": -4.0},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_layered_shadow",
        "description": "Build a custom physically smooth multi-layer CSS box-shadow and drop-shadow stack.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "layers": {"type": "integer", "description": "Number of stacked shadow layers (2-8, default 4)."},
                "max_distance": {"type": "number", "description": "Farthest layer offset distance in px (default 18)."},
                "max_blur": {"type": "number", "description": "Farthest layer blur radius in px (default 32)."},
                "total_alpha": {"type": "number", "description": "Peak combined shadow opacity target (0.04-0.85, default 0.16)."},
                "spread": {"type": "number", "description": "Optional farthest spread in px (default -1)."},
                "light_angle_deg": {"type": "number", "description": "Key light direction angle in degrees (90 = straight down)."},
                "tint_hex": {"type": "string", "description": "Shadow hue tint color (default #0f172a)."},
                "dark_rim": {"type": "boolean", "description": "Prepend a subtle inner top/border highlight for dark surfaces."},
            },
        },
    },
    {
        "name": "generate_elevation_scale",
        "description": "Generate a full e1-e6 layered box-shadow and drop-shadow elevation scale.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "tint_hex": {"type": "string"},
                "light_angle_deg": {"type": "number"},
                "intensity": {"type": "number", "description": "Alpha multiplier (0.4-1.8, default 1.0)."},
            },
        },
    },
    {
        "name": "export_shadow_tokens",
        "description": "Export elevation shadow scales as CSS custom properties (optionally with dark overrides) or DTCG JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "format": {"type": "string", "enum": ["css", "json"]},
                "prefix": {"type": "string", "description": "CSS variable prefix (default 'shadow')."},
                "tint_hex": {"type": "string"},
                "include_dark": {"type": "boolean"},
                "light_angle_deg": {"type": "number"},
            },
        },
    },
    {
        "name": "audit_shadow_css",
        "description": "Inspect a CSS box-shadow declaration for single-layer harshness, muddy alpha, or extreme blur radius.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "box_shadow": {"type": "string", "description": "CSS box-shadow value string."},
            },
            "required": ["box_shadow"],
        },
    },
]


def _parse_hex_rgb(color: str) -> tuple[int, int, int]:
    if not isinstance(color, str):
        raise ValueError("tint_hex must be a string.")
    raw = color.strip()
    if raw.startswith("#"):
        raw = raw[1:]
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6:
        raise ValueError(f"Invalid hex color: {color!r}")
    try:
        return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))
    except ValueError as exc:
        raise ValueError(f"Invalid hex digits in color: {color!r}") from exc


def build_layered_shadow(
    layers: int = 4,
    max_distance: float = 18.0,
    max_blur: float = 32.0,
    total_alpha: float = 0.16,
    spread: float = -1.0,
    light_angle_deg: float = 90.0,
    tint_hex: str = "#0f172a",
    dark_rim: bool = False,
) -> dict[str, Any]:
    """Construct exponentially distributed shadow layers matching natural light falloff."""
    if not (2 <= layers <= 8):
        raise ValueError("layers must be between 2 and 8.")
    if max_distance < 0.0 or max_distance > 120.0:
        raise ValueError("max_distance must be between 0 and 120 px.")
    if max_blur < 0.0 or max_blur > 240.0:
        raise ValueError("max_blur must be between 0 and 240 px.")
    if not (0.02 <= total_alpha <= 0.9):
        raise ValueError("total_alpha must be between 0.02 and 0.9.")

    r, g, b = _parse_hex_rgb(tint_hex)
    rad = math.radians(light_angle_deg)
    dir_x = math.cos(rad)
    dir_y = math.sin(rad)

    # Ease-in geometric distribution produces tighter contact + softer ambient tail.
    weights = [0.65 + (i / (layers - 1)) * 0.7 for i in range(layers)]
    weight_sum = sum(weights)

    box_entries: list[str] = []
    drop_entries: list[str] = []
    layer_specs: list[dict[str, float]] = []

    if dark_rim:
        box_entries.append("inset 0 1px 0 rgba(255, 255, 255, 0.07)")

    for idx in range(layers):
        frac = (idx + 1) / layers
        curved = frac ** 1.85
        dist = max_distance * curved
        ox = round(dist * dir_x, 1)
        oy = round(dist * dir_y, 1)
        blur = round(max_blur * curved, 1)
        sp = round(spread * (idx + 1) / layers, 1)
        alpha = round(max(0.01, total_alpha * (weights[idx] / weight_sum)), 3)

        box_entries.append(f"{ox:g}px {oy:g}px {blur:g}px {sp:g}px rgba({r}, {g}, {b}, {alpha:.3f})")
        if idx in (0, layers // 2, layers - 1):
            drop_entries.append(f"drop-shadow({ox:g}px {oy:g}px {round(blur * 0.65, 1):g}px rgba({r}, {g}, {b}, {alpha:.3f}))")
        layer_specs.append({"x": ox, "y": oy, "blur": blur, "spread": sp, "alpha": alpha})

    return {
        "layers": layers,
        "tint_hex": f"#{r:02x}{g:02x}{b:02x}",
        "light_angle_deg": light_angle_deg,
        "dark_rim": dark_rim,
        "box_shadow": ", ".join(box_entries),
        "filter_drop_shadow": " ".join(drop_entries),
        "layer_specs": layer_specs,
    }


def generate_elevation_scale(
    theme: str = "light",
    tint_hex: str | None = None,
    light_angle_deg: float = 90.0,
    intensity: float = 1.0,
) -> dict[str, Any]:
    """Generate the full e1..e6 elevation shadow scale for light or dark surfaces."""
    mode = theme.strip().lower()
    if mode not in ("light", "dark"):
        raise ValueError(f"Unknown theme: {theme!r}. Choose 'light' or 'dark'.")
    if not (0.4 <= intensity <= 1.8):
        raise ValueError("intensity must be between 0.4 and 1.8.")

    resolved_tint = tint_hex if tint_hex else ("#0f172a" if mode == "light" else "#020617")
    levels: dict[str, dict[str, Any]] = {}
    for level_name, cfg in ELEVATION_PRESETS.items():
        base_alpha = float(cfg["alpha_light"] if mode == "light" else cfg["alpha_dark"])
        alpha = min(0.88, base_alpha * intensity)
        levels[level_name] = build_layered_shadow(
            layers=int(cfg["layers"]),
            max_distance=float(cfg["max_y"]),
            max_blur=float(cfg["max_blur"]),
            total_alpha=alpha,
            spread=float(cfg["spread"]),
            light_angle_deg=light_angle_deg,
            tint_hex=resolved_tint,
            dark_rim=(mode == "dark"),
        )
    return {
        "theme": mode,
        "tint_hex": resolved_tint,
        "light_angle_deg": light_angle_deg,
        "intensity": intensity,
        "levels": levels,
    }


def export_shadow_tokens(
    export_format: str = "css",
    prefix: str = "shadow",
    tint_hex: str | None = None,
    include_dark: bool = True,
    light_angle_deg: float = 90.0,
) -> dict[str, Any]:
    """Export e1..e6 layered shadow tokens as CSS custom properties or DTCG JSON."""
    if export_format not in ("css", "json"):
        raise ValueError(f"Unsupported format: {export_format!r}. Choose 'css' or 'json'.")
    clean_prefix = prefix.strip().strip("-") or "shadow"
    light_scale = generate_elevation_scale(theme="light", tint_hex=tint_hex, light_angle_deg=light_angle_deg)
    dark_scale = generate_elevation_scale(theme="dark", tint_hex=tint_hex, light_angle_deg=light_angle_deg)

    if export_format == "json":
        payload: dict[str, Any] = {
            "light": {k: {"$type": "shadow", "$value": v["box_shadow"]} for k, v in light_scale["levels"].items()},
        }
        if include_dark:
            payload["dark"] = {k: {"$type": "shadow", "$value": v["box_shadow"]} for k, v in dark_scale["levels"].items()}
        rendered = json.dumps(payload, indent=2)
    else:
        lines = [":root {"]
        for k, v in light_scale["levels"].items():
            lines.append(f"  --{clean_prefix}-{k}: {v['box_shadow']};")
        lines.append("}")
        if include_dark:
            lines.extend(["", '[data-theme="dark"] {'])
            for k, v in dark_scale["levels"].items():
                lines.append(f"  --{clean_prefix}-{k}: {v['box_shadow']};")
            lines.append("}")
        rendered = "\n".join(lines)

    return {
        "format": export_format,
        "level_count": len(light_scale["levels"]),
        "include_dark": include_dark,
        "output": rendered,
    }


def _split_shadow_layers(box_shadow: str) -> list[str]:
    layers: list[str] = []
    depth = 0
    buf: list[str] = []
    for ch in box_shadow:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            item = "".join(buf).strip()
            if item:
                layers.append(item)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        layers.append(tail)
    return layers


def audit_shadow_css(box_shadow: str) -> dict[str, Any]:
    """Inspect a CSS box-shadow value for optical quality issues."""
    if not isinstance(box_shadow, str) or not box_shadow.strip():
        raise ValueError("box_shadow must be a non-empty string.")
    if box_shadow.strip().lower() == "none":
        return {"layer_count": 0, "score": 100, "findings": []}

    layers = _split_shadow_layers(box_shadow)
    findings: list[dict[str, str]] = []
    alphas = [float(a) for a in re.findall(r"rgba?\([^)]*,\s*([\d.]+)\s*\)", box_shadow)]
    blurs = [float(m.group(1)) for m in re.finditer(r"-?\d+(?:\.\d+)?(?:px)?\s+-?\d+(?:\.\d+)?(?:px)?\s+(\d+(?:\.\d+)?)px", box_shadow)]

    if len(layers) == 1:
        findings.append({"code": "single_layer", "severity": "warning", "message": "Single-layer shadow can look flat or harsh; stack 2-5 progressive layers."})
    if alphas and max(alphas) > 0.35:
        findings.append({"code": "muddy_alpha", "severity": "warning", "message": f"Peak alpha {max(alphas):.2f} is high for light surfaces; softer layered alphas look cleaner."})
    if blurs and max(blurs) > 120.0:
        findings.append({"code": "extreme_blur", "severity": "info", "message": f"Blur radius {max(blurs):g}px is very large and may hurt repaint performance."})
    if "rgb(0, 0, 0)" in box_shadow.lower() or "#000" in box_shadow.lower():
        findings.append({"code": "pure_black_shadow", "severity": "info", "message": "Pure opaque black feels muddy; tint shadows slightly toward cool slate or surface hue."})

    penalties = {"warning": 18, "info": 8}
    score = max(0, 100 - sum(penalties.get(item["severity"], 0) for item in findings))
    return {
        "layer_count": len(layers),
        "max_alpha": round(max(alphas), 3) if alphas else None,
        "max_blur_px": round(max(blurs), 1) if blurs else None,
        "score": score,
        "findings": findings,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "build_layered_shadow":
            data = build_layered_shadow(
                layers=int(args.get("layers", 4)),
                max_distance=float(args.get("max_distance", 18.0)),
                max_blur=float(args.get("max_blur", 32.0)),
                total_alpha=float(args.get("total_alpha", 0.16)),
                spread=float(args.get("spread", -1.0)),
                light_angle_deg=float(args.get("light_angle_deg", 90.0)),
                tint_hex=args.get("tint_hex", "#0f172a"),
                dark_rim=bool(args.get("dark_rim", False)),
            )
        elif name == "generate_elevation_scale":
            data = generate_elevation_scale(
                theme=args.get("theme", "light"),
                tint_hex=args.get("tint_hex"),
                light_angle_deg=float(args.get("light_angle_deg", 90.0)),
                intensity=float(args.get("intensity", 1.0)),
            )
        elif name == "export_shadow_tokens":
            data = export_shadow_tokens(
                export_format=args.get("format", "css"),
                prefix=args.get("prefix", "shadow"),
                tint_hex=args.get("tint_hex"),
                include_dark=bool(args.get("include_dark", True)),
                light_angle_deg=float(args.get("light_angle_deg", 90.0)),
            )
        elif name == "audit_shadow_css":
            data = audit_shadow_css(box_shadow=args["box_shadow"])
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Layered Elevation & Smooth Shadow Generator CLI")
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
