"""Material/Apple Surface Elevation Token Lab.

Clean-room pure Python 3.12 stdlib generator for tonal surface elevation tokens
(levels 0..5), hairline borders, and fallback-safe backdrop-blur glass layers
across light, dark, and high-contrast modes.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-dark-elev-tokens"

MODE_CONFIGS: dict[str, dict[str, Any]] = {
    "light": {
        "base_hex": "#f8fafc",
        "text_hex": "#0f172a",
        "lift_target": "#ffffff",
        "lift_weights": [0.0, 0.35, 0.60, 0.80, 0.92, 1.0],
        "tint_mix": [0.0, 0.015, 0.03, 0.045, 0.06, 0.08],
        "border_rgba": "rgba(15, 23, 42, {a:.2f})",
        "border_alphas": [0.06, 0.08, 0.10, 0.12, 0.14, 0.18],
        "glass_alpha": 0.72,
    },
    "dark": {
        "base_hex": "#0b1120",
        "text_hex": "#f1f5f9",
        "lift_target": "#ffffff",
        "lift_weights": [0.0, 0.04, 0.075, 0.11, 0.14, 0.175],
        "tint_mix": [0.0, 0.02, 0.035, 0.05, 0.065, 0.085],
        "border_rgba": "rgba(241, 245, 249, {a:.2f})",
        "border_alphas": [0.06, 0.08, 0.11, 0.14, 0.17, 0.22],
        "glass_alpha": 0.64,
    },
    "high_contrast": {
        "base_hex": "#000000",
        "text_hex": "#ffffff",
        "lift_target": "#ffffff",
        "lift_weights": [0.0, 0.06, 0.10, 0.14, 0.18, 0.22],
        "tint_mix": [0.0, 0.0, 0.01, 0.01, 0.02, 0.02],
        "border_rgba": "rgba(255, 255, 255, {a:.2f})",
        "border_alphas": [0.45, 0.55, 0.65, 0.75, 0.85, 0.95],
        "glass_alpha": 0.94,
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_surface_tokens",
        "description": "Compute tonal elevation levels 0-5, hairline borders, and WCAG text-contrast checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": list(MODE_CONFIGS.keys())},
                "tint_hex": {"type": "string", "description": "Optional brand tint hex blended subtly into elevated surfaces."},
            },
        },
    },
    {
        "name": "generate_glass_layer",
        "description": "Generate glassmorphism backdrop-blur CSS with @supports not fallback for opaque rendering.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": list(MODE_CONFIGS.keys())},
                "blur_px": {"type": "integer", "description": "Backdrop blur radius in px (4-40, default 16)."},
                "saturate_pct": {"type": "integer", "description": "Backdrop saturation percent (100-220, default 160)."},
                "tint_hex": {"type": "string"},
                "class_name": {"type": "string", "description": "CSS class name (default 'glass-surface')."},
            },
        },
    },
    {
        "name": "export_elevation_css",
        "description": "Export light, dark, and high-contrast elevation CSS custom properties plus glass helper class.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prefix": {"type": "string", "description": "CSS variable prefix (default 'surface')."},
                "tint_hex": {"type": "string"},
                "blur_px": {"type": "integer"},
            },
        },
    },
    {
        "name": "compare_surface_modes",
        "description": "Compare computed elevation hex codes and minimum WCAG text contrast across all 3 modes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tint_hex": {"type": "string"},
            },
        },
    },
]


def _parse_hex(color: str) -> tuple[int, int, int]:
    if not isinstance(color, str):
        raise ValueError("Hex color must be a string.")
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


def _rgb_to_hex(rgb: tuple[float, float, float]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, int(round(c)))) for c in rgb))


def _mix_rgb(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    w = max(0.0, min(1.0, t))
    return (
        int(round(a[0] + (b[0] - a[0]) * w)),
        int(round(a[1] + (b[1] - a[1]) * w)),
        int(round(a[2] + (b[2] - a[2]) * w)),
    )


def _luminance(hex_color: str) -> float:
    chans: list[float] = []
    for raw in _parse_hex(hex_color):
        s = raw / 255.0
        chans.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * chans[0] + 0.7152 * chans[1] + 0.0722 * chans[2]


def _contrast(fg: str, bg: str) -> float:
    l1, l2 = _luminance(fg), _luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def generate_surface_tokens(
    mode: str = "dark",
    tint_hex: str | None = "#3b82f6",
) -> dict[str, Any]:
    """Build tonal elevation levels 0..5 with hairline borders and WCAG contrast checks."""
    key = mode.strip().lower()
    if key not in MODE_CONFIGS:
        raise ValueError(f"Unknown mode: {mode!r}. Choose from {list(MODE_CONFIGS)}.")
    cfg = MODE_CONFIGS[key]
    base_rgb = _parse_hex(cfg["base_hex"])
    lift_rgb = _parse_hex(cfg["lift_target"])
    tint_rgb = _parse_hex(tint_hex) if tint_hex else base_rgb
    text_hex = cfg["text_hex"]

    levels: list[dict[str, Any]] = []
    min_ratio = 99.0
    for idx in range(6):
        lifted = _mix_rgb(base_rgb, lift_rgb, float(cfg["lift_weights"][idx]))
        tinted = _mix_rgb(lifted, tint_rgb, float(cfg["tint_mix"][idx]))
        surf_hex = _rgb_to_hex(tinted)
        ratio = round(_contrast(text_hex, surf_hex), 3)
        min_ratio = min(min_ratio, ratio)
        border = cfg["border_rgba"].format(a=float(cfg["border_alphas"][idx]))
        levels.append({
            "level": idx,
            "hex": surf_hex,
            "hairline_border": border,
            "border_width": "1px" if key == "high_contrast" else ("0.5px" if idx >= 2 else "1px"),
            "text_contrast_ratio": ratio,
            "passes_aa": ratio >= 4.5,
        })

    return {
        "mode": key,
        "text_hex": text_hex,
        "tint_hex": _rgb_to_hex(tint_rgb),
        "min_text_contrast": round(min_ratio, 3),
        "all_pass_aa": min_ratio >= 4.5,
        "levels": levels,
    }


def generate_glass_layer(
    mode: str = "dark",
    blur_px: int = 16,
    saturate_pct: int = 160,
    tint_hex: str | None = "#3b82f6",
    class_name: str = "glass-surface",
) -> dict[str, Any]:
    """Generate fallback-safe backdrop-blur glassmorphism CSS."""
    if not (4 <= blur_px <= 40):
        raise ValueError("blur_px must be between 4 and 40.")
    if not (100 <= saturate_pct <= 220):
        raise ValueError("saturate_pct must be between 100 and 220.")
    tokens = generate_surface_tokens(mode=mode, tint_hex=tint_hex)
    cfg = MODE_CONFIGS[tokens["mode"]]
    elev2 = tokens["levels"][2]
    er, eg, eb = _parse_hex(elev2["hex"])
    alpha = float(cfg["glass_alpha"])
    safe_cls = class_name.strip().lstrip(".") or "glass-surface"
    rgba_bg = f"rgba({er}, {eg}, {eb}, {alpha:.2f})"
    blur_expr = f"blur({blur_px}px) saturate({saturate_pct}%)"

    css = "\n".join([
        f".{safe_cls} {{",
        f"  background-color: {rgba_bg};",
        f"  -webkit-backdrop-filter: {blur_expr};",
        f"  backdrop-filter: {blur_expr};",
        f"  border: 1px solid {elev2['hairline_border']};",
        "}",
        "",
        "@supports not (backdrop-filter: blur(1px)) {",
        f"  .{safe_cls} {{",
        f"    background-color: {elev2['hex']};",
        "  }",
        "}",
    ])
    return {
        "mode": tokens["mode"],
        "class_name": safe_cls,
        "fallback_hex": elev2["hex"],
        "backdrop_bg": rgba_bg,
        "backdrop_filter": blur_expr,
        "css": css,
    }


def export_elevation_css(
    prefix: str = "surface",
    tint_hex: str | None = "#3b82f6",
    blur_px: int = 16,
) -> dict[str, Any]:
    """Export light, dark, and high-contrast elevation CSS custom properties."""
    clean_prefix = prefix.strip().strip("-") or "surface"
    sections: list[str] = []
    for mode in ("light", "dark", "high_contrast"):
        tokens = generate_surface_tokens(mode=mode, tint_hex=tint_hex)
        glass = generate_glass_layer(mode=mode, blur_px=blur_px, tint_hex=tint_hex)
        sel = ":root" if mode == "light" else f'[data-theme="{mode}"]'
        lines = [f"{sel} {{"]
        for lvl in tokens["levels"]:
            lines.append(f"  --{clean_prefix}-e{lvl['level']}: {lvl['hex']};")
            lines.append(f"  --{clean_prefix}-border-e{lvl['level']}: {lvl['hairline_border']};")
        lines.append(f"  --{clean_prefix}-glass-bg: {glass['backdrop_bg']};")
        lines.append(f"  --{clean_prefix}-glass-fallback: {glass['fallback_hex']};")
        lines.append("}")
        sections.append("\n".join(lines))
    sections.append(generate_glass_layer(mode="light", blur_px=blur_px, tint_hex=tint_hex)["css"])
    return {
        "prefix": clean_prefix,
        "mode_count": 3,
        "css": "\n\n".join(sections),
    }


def compare_surface_modes(tint_hex: str | None = "#3b82f6") -> dict[str, Any]:
    """Compare elevation hex ramps and minimum WCAG contrast across all 3 modes."""
    summary: dict[str, dict[str, Any]] = {}
    for mode in MODE_CONFIGS:
        toks = generate_surface_tokens(mode=mode, tint_hex=tint_hex)
        summary[mode] = {
            "hex_ramp": [lvl["hex"] for lvl in toks["levels"]],
            "min_text_contrast": toks["min_text_contrast"],
            "all_pass_aa": toks["all_pass_aa"],
        }
    return {"tint_hex": tint_hex, "modes": summary}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "generate_surface_tokens":
            data = generate_surface_tokens(mode=args.get("mode", "dark"), tint_hex=args.get("tint_hex", "#3b82f6"))
        elif name == "generate_glass_layer":
            data = generate_glass_layer(
                mode=args.get("mode", "dark"),
                blur_px=int(args.get("blur_px", 16)),
                saturate_pct=int(args.get("saturate_pct", 160)),
                tint_hex=args.get("tint_hex", "#3b82f6"),
                class_name=args.get("class_name", "glass-surface"),
            )
        elif name == "export_elevation_css":
            data = export_elevation_css(
                prefix=args.get("prefix", "surface"),
                tint_hex=args.get("tint_hex", "#3b82f6"),
                blur_px=int(args.get("blur_px", 16)),
            )
        elif name == "compare_surface_modes":
            data = compare_surface_modes(tint_hex=args.get("tint_hex", "#3b82f6"))
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Material/Apple Surface Elevation Token Lab CLI")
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
