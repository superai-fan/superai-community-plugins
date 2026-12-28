"""Dark-Mode Media, Diagram & Invert CSS Helper.

Clean-room pure Python 3.12 stdlib helper generating adaptive dark-mode CSS
filters for photos, illustrations, line-art diagrams, charts, and logos, with
color-transformation simulation and filter-mistake auditing.
"""

from __future__ import annotations

import argparse
import colorsys
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-dark-img-filter"

MEDIA_PROFILES: dict[str, dict[str, Any]] = {
    "photo": {
        "selector": "img.dm-photo",
        "invert": 0.0,
        "hue_rotate_deg": 0.0,
        "brightness": 0.84,
        "contrast": 1.08,
        "saturate": 0.96,
        "note": "Softly dims bright highlights without inverting natural photography.",
    },
    "illustration": {
        "selector": "img.dm-illustration",
        "invert": 0.0,
        "hue_rotate_deg": 0.0,
        "brightness": 0.82,
        "contrast": 1.05,
        "saturate": 0.88,
        "note": "Reduces glare on bright vector illustrations while keeping brand hues intact.",
    },
    "line_art": {
        "selector": "img.dm-diagram, svg.dm-diagram",
        "invert": 0.92,
        "hue_rotate_deg": 180.0,
        "brightness": 0.96,
        "contrast": 1.05,
        "saturate": 0.92,
        "note": "Converts pure-white diagram backgrounds to soft charcoal with hue preservation.",
    },
    "chart": {
        "selector": "img.dm-chart",
        "invert": 0.88,
        "hue_rotate_deg": 180.0,
        "brightness": 0.95,
        "contrast": 1.08,
        "saturate": 1.05,
        "note": "Inverts white plot canvases while rotating hues back so series colors remain recognizable.",
    },
    "logo_dark": {
        "selector": "img.dm-logo-dark",
        "invert": 1.0,
        "hue_rotate_deg": 0.0,
        "brightness": 1.05,
        "contrast": 1.0,
        "saturate": 0.0,
        "note": "Turns monochrome dark brand marks crisp white against dark headers.",
    },
    "screenshot_light": {
        "selector": "img.dm-screenshot",
        "invert": 0.0,
        "hue_rotate_deg": 0.0,
        "brightness": 0.80,
        "contrast": 1.06,
        "saturate": 0.95,
        "note": "Dims bright white UI screenshots to match dark article reading comfort.",
    },
    "video": {
        "selector": "video.dm-video",
        "invert": 0.0,
        "hue_rotate_deg": 0.0,
        "brightness": 0.90,
        "contrast": 1.04,
        "saturate": 1.0,
        "note": "Subtle brightness softening for embedded players.",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "get_media_filter",
        "description": "Compute an adaptive dark-mode CSS filter rule for a media profile with intensity scaling.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "media_type": {"type": "string", "enum": list(MEDIA_PROFILES.keys())},
                "intensity": {"type": "number", "description": "Adjustment strength from 0.2 to 1.5 (default 1.0)."},
                "hover_restore": {"type": "boolean", "description": "Add smooth transition restoring original brightness on hover."},
            },
            "required": ["media_type"],
        },
    },
    {
        "name": "simulate_filter_swatch",
        "description": "Simulate how a hex color transforms under CSS invert, hue-rotate, brightness, contrast, and saturate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hex": {"type": "string"},
                "invert": {"type": "number"},
                "hue_rotate_deg": {"type": "number"},
                "brightness": {"type": "number"},
                "contrast": {"type": "number"},
                "saturate": {"type": "number"},
            },
            "required": ["hex"],
        },
    },
    {
        "name": "export_media_stylesheet",
        "description": "Export a complete dark-mode media CSS stylesheet covering all built-in media profiles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "include_media_query": {"type": "boolean"},
                "hover_restore": {"type": "boolean"},
            },
        },
    },
    {
        "name": "audit_media_filter_css",
        "description": "Detect common dark-mode CSS filter pitfalls such as inverted photos or charts missing hue-rotate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
            },
            "required": ["css"],
        },
    },
]


def _clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def _parse_hex(color: str) -> tuple[float, float, float]:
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
        return (int(raw[0:2], 16) / 255.0, int(raw[2:4], 16) / 255.0, int(raw[4:6], 16) / 255.0)
    except ValueError as exc:
        raise ValueError(f"Invalid hex digits in color: {color!r}") from exc


def _rgb_to_hex(rgb: tuple[float, float, float]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*(int(round(_clamp01(c) * 255.0)) for c in rgb))


def _format_filter_chain(
    invert: float,
    hue_rotate_deg: float,
    brightness: float,
    contrast: float,
    saturate: float,
) -> str:
    parts: list[str] = []
    if invert > 0.001:
        parts.append(f"invert({invert:.2f})")
    if abs(hue_rotate_deg) > 0.1:
        parts.append(f"hue-rotate({hue_rotate_deg:g}deg)")
    if abs(brightness - 1.0) > 0.001:
        parts.append(f"brightness({brightness:.2f})")
    if abs(contrast - 1.0) > 0.001:
        parts.append(f"contrast({contrast:.2f})")
    if abs(saturate - 1.0) > 0.001:
        parts.append(f"saturate({saturate:.2f})")
    return " ".join(parts) if parts else "none"


def get_media_filter(
    media_type: str,
    intensity: float = 1.0,
    hover_restore: bool = False,
) -> dict[str, Any]:
    """Generate adaptive dark-mode CSS filter params and snippet for a media type."""
    key = media_type.strip().lower()
    if key not in MEDIA_PROFILES:
        raise ValueError(f"Unknown media_type: {media_type!r}. Choose from {list(MEDIA_PROFILES)}.")
    if not (0.2 <= intensity <= 1.5):
        raise ValueError("intensity must be between 0.2 and 1.5.")

    base = MEDIA_PROFILES[key]
    inv = _clamp01(float(base["invert"]) * min(1.0, intensity))
    hue_deg = float(base["hue_rotate_deg"]) if inv > 0.1 else 0.0
    bri = max(0.45, min(1.35, 1.0 + (float(base["brightness"]) - 1.0) * intensity))
    con = max(0.70, min(1.40, 1.0 + (float(base["contrast"]) - 1.0) * intensity))
    sat = max(0.0, min(1.50, 1.0 + (float(base["saturate"]) - 1.0) * intensity))
    filter_expr = _format_filter_chain(inv, hue_deg, bri, con, sat)

    lines = [
        f'[data-theme="dark"] {base["selector"]} {{',
        f"  filter: {filter_expr};",
    ]
    if hover_restore and inv == 0.0:
        lines.extend([
            "  transition: filter 180ms ease;",
            "}",
            f'[data-theme="dark"] {base["selector"]}:hover {{',
            "  filter: none;",
            "}",
        ])
    else:
        lines.append("}")

    return {
        "media_type": key,
        "params": {
            "invert": round(inv, 3),
            "hue_rotate_deg": hue_deg,
            "brightness": round(bri, 3),
            "contrast": round(con, 3),
            "saturate": round(sat, 3),
        },
        "filter": filter_expr,
        "note": base["note"],
        "css": "\n".join(lines),
    }


def simulate_filter_swatch(
    hex_color: str,
    invert: float = 0.0,
    hue_rotate_deg: float = 0.0,
    brightness: float = 1.0,
    contrast: float = 1.0,
    saturate: float = 1.0,
) -> dict[str, Any]:
    """Simulate a CSS filter pipeline against a single hex swatch."""
    if not (0.0 <= invert <= 1.0):
        raise ValueError("invert must be between 0.0 and 1.0.")
    r, g, b = _parse_hex(hex_color)
    src_hex = _rgb_to_hex((r, g, b))

    # 1. Invert
    r = r * (1.0 - invert) + (1.0 - r) * invert
    g = g * (1.0 - invert) + (1.0 - g) * invert
    b = b * (1.0 - invert) + (1.0 - b) * invert

    # 2. Hue rotate & saturate in HLS approximation
    h, l_val, s = colorsys.rgb_to_hls(_clamp01(r), _clamp01(g), _clamp01(b))
    h = (h + hue_rotate_deg / 360.0) % 1.0
    s = _clamp01(s * saturate)
    r, g, b = colorsys.hls_to_rgb(h, l_val, s)

    # 3. Brightness & contrast
    r = _clamp01((_clamp01(r * brightness) - 0.5) * contrast + 0.5)
    g = _clamp01((_clamp01(g * brightness) - 0.5) * contrast + 0.5)
    b = _clamp01((_clamp01(b * brightness) - 0.5) * contrast + 0.5)

    out_hex = _rgb_to_hex((r, g, b))
    luma_before = 0.2126 * _parse_hex(src_hex)[0] + 0.7152 * _parse_hex(src_hex)[1] + 0.0722 * _parse_hex(src_hex)[2]
    luma_after = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return {
        "before": src_hex,
        "after": out_hex,
        "filter": _format_filter_chain(invert, hue_rotate_deg, brightness, contrast, saturate),
        "luma_before": round(luma_before, 3),
        "luma_after": round(luma_after, 3),
    }


def export_media_stylesheet(
    include_media_query: bool = True,
    hover_restore: bool = True,
) -> dict[str, Any]:
    """Export a scoped dark-mode media filter stylesheet for all profiles."""
    blocks: list[str] = []
    for key in MEDIA_PROFILES:
        res = get_media_filter(key, intensity=1.0, hover_restore=hover_restore)
        blocks.append(res["css"])
    combined = "\n\n".join(blocks)
    if include_media_query:
        inner_lines = [line.replace('[data-theme="dark"] ', ':root:not([data-theme="light"]) ') for line in combined.splitlines()]
        combined += "\n\n@media (prefers-color-scheme: dark) {\n" + "\n".join(f"  {ln}" if ln else "" for ln in inner_lines) + "\n}"
    return {
        "profile_count": len(MEDIA_PROFILES),
        "include_media_query": include_media_query,
        "css": combined,
    }


def audit_media_filter_css(css: str) -> dict[str, Any]:
    """Detect common dark-mode media filter anti-patterns."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("css must be a non-empty string.")
    findings: list[dict[str, str]] = []
    low = css.lower()

    if re.search(r"photo[^{]*\{[^}]*invert\(", low):
        findings.append({"code": "inverted_photo", "severity": "warning", "message": "Avoid invert() on natural photography; use brightness()/contrast() dimming instead."})
    if re.search(r"chart[^{]*\{[^}]*invert\(", low) and "hue-rotate" not in low:
        findings.append({"code": "chart_missing_hue_rotate", "severity": "warning", "message": "Chart rules using invert() should pair hue-rotate(180deg) to preserve data series hues."})
    for match in re.finditer(r"brightness\(\s*([\d.]+)\s*\)", low):
        val = float(match.group(1))
        if val < 0.5:
            findings.append({"code": "excessive_dimming", "severity": "warning", "message": f"brightness({val:g}) is very dark and crushes midtones."})
    if re.search(r"img\s*\{[^}]*invert\(", low):
        findings.append({"code": "blanket_img_invert", "severity": "warning", "message": "Blanket img { filter: invert(...) } breaks photos and brand colors; scope with classes."})

    score = max(0, 100 - 20 * len(findings))
    return {
        "score": score,
        "finding_count": len(findings),
        "findings": findings,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "get_media_filter":
            data = get_media_filter(
                media_type=args["media_type"],
                intensity=float(args.get("intensity", 1.0)),
                hover_restore=bool(args.get("hover_restore", False)),
            )
        elif name == "simulate_filter_swatch":
            data = simulate_filter_swatch(
                hex_color=args["hex"],
                invert=float(args.get("invert", 0.0)),
                hue_rotate_deg=float(args.get("hue_rotate_deg", 0.0)),
                brightness=float(args.get("brightness", 1.0)),
                contrast=float(args.get("contrast", 1.0)),
                saturate=float(args.get("saturate", 1.0)),
            )
        elif name == "export_media_stylesheet":
            data = export_media_stylesheet(
                include_media_query=bool(args.get("include_media_query", True)),
                hover_restore=bool(args.get("hover_restore", True)),
            )
        elif name == "audit_media_filter_css":
            data = audit_media_filter_css(css=args["css"])
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dark-Mode Media, Diagram & Invert CSS Helper CLI")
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
