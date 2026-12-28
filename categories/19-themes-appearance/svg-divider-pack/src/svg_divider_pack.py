"""Pure-stdlib geometric SVG section divider pack generator & zero-CDN CSS exporter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-svg-divider-pack"

DIVIDER_STYLES: dict[str, str] = {
    "zigzag": "Crisp repeating triangular saw-tooth transition.",
    "scallop": "Smooth repeating semi-circular scalloped arcs.",
    "bracket": "Symmetrical pointed center dip echoing a wide typographic bracket.",
    "chevron": "Bold centered V-chevron section arrow.",
    "slant_split": "Asymmetric dual-plane diagonal wedge split.",
    "steps": "Stepped pixel/architectural terrace progression.",
}

_STYLE_ORDER = tuple(DIVIDER_STYLES.keys())

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_divider",
        "description": "Generate a deterministic geometric SVG section divider.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "style": {"type": "string", "enum": list(_STYLE_ORDER), "default": "zigzag"},
                "width": {"type": "integer", "default": 1440},
                "height": {"type": "integer", "default": 100},
                "repeat": {"type": "integer", "default": 12},
                "fill_color": {"type": "string", "default": "#4f46e5"},
                "bg_color": {"type": "string", "default": "none"},
                "flip_x": {"type": "boolean", "default": False},
                "flip_y": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "generate_divider_pack",
        "description": "Generate all six geometric SVG dividers together using a shared palette.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {"type": "integer", "default": 1440},
                "height": {"type": "integer", "default": 96},
                "fill_color": {"type": "string", "default": "#4f46e5"},
                "bg_color": {"type": "string", "default": "none"},
            },
        },
    },
    {
        "name": "export_divider_pack_css",
        "description": "Export a zero-CDN CSS data-URI background-image and mask-image snippet for a divider.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "style": {"type": "string", "enum": list(_STYLE_ORDER), "default": "zigzag"},
                "class_name": {"type": "string", "default": "sai-divider"},
                "width": {"type": "integer", "default": 1440},
                "height": {"type": "integer", "default": 96},
                "fill_color": {"type": "string", "default": "#4f46e5"},
                "flip_y": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "list_divider_styles",
        "description": "List all available geometric SVG divider styles.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _validate_hex(color: str, allow_none: bool = False) -> str:
    cleaned = str(color).strip().lower()
    if allow_none and cleaned in {"none", "transparent"}:
        return "none"
    if re.fullmatch(r"#[0-9a-f]{3}", cleaned):
        return f"#{cleaned[1]*2}{cleaned[2]*2}{cleaned[3]*2}"
    if re.fullmatch(r"#[0-9a-f]{6}", cleaned):
        return cleaned
    raise ValueError(f"Invalid hex color: {color!r}")


def _fmt(v: float) -> str:
    r = round(v, 2)
    return "0" if abs(r) < 0.005 else f"{r:.2f}".rstrip("0").rstrip(".")


def _encode_svg_data_uri(svg: str) -> str:
    compact = re.sub(r"\s+", " ", svg).strip()
    for src, dst in (
        ("%", "%25"),
        ("#", "%23"),
        ("<", "%3C"),
        (">", "%3E"),
        ('"', "'"),
        (" ", "%20"),
    ):
        compact = compact.replace(src, dst)
    return f"data:image/svg+xml;charset=utf-8,{compact}"


def _build_path(style: str, width: int, height: int, repeat: int) -> str:
    if style == "zigzag":
        step = width / repeat
        pts = ["M0," + _fmt(height * 0.25)]
        for i in range(repeat):
            mid_x = (i + 0.5) * step
            end_x = (i + 1.0) * step
            pts.append(f"L{_fmt(mid_x)},{_fmt(height * 0.8)} L{_fmt(end_x)},{_fmt(height * 0.25)}")
        pts.append(f"L{width},{height} L0,{height} Z")
        return " ".join(pts)
    if style == "scallop":
        step = width / repeat
        r = step / 2.0
        base_y = height * 0.55
        cmds = [f"M0,{_fmt(base_y)}"]
        for i in range(repeat):
            end_x = (i + 1.0) * step
            cmds.append(f"A{_fmt(r)},{_fmt(min(r, height * 0.45))} 0 0 1 {_fmt(end_x)},{_fmt(base_y)}")
        cmds.append(f"L{width},{height} L0,{height} Z")
        return " ".join(cmds)
    if style == "bracket":
        mid = width / 2.0
        return (
            f"M0,{_fmt(height * 0.2)} L{_fmt(mid * 0.88)},{_fmt(height * 0.2)} "
            f"L{_fmt(mid)},{_fmt(height * 0.88)} L{_fmt(mid * 1.12)},{_fmt(height * 0.2)} "
            f"L{width},{_fmt(height * 0.2)} L{width},{height} L0,{height} Z"
        )
    if style == "chevron":
        mid = width / 2.0
        return f"M0,{_fmt(height * 0.1)} L{_fmt(mid)},{_fmt(height * 0.9)} L{width},{_fmt(height * 0.1)} L{width},{height} L0,{height} Z"
    if style == "slant_split":
        return (
            f"M0,{_fmt(height * 0.85)} L{_fmt(width * 0.35)},{_fmt(height * 0.2)} "
            f"L{width},{_fmt(height * 0.72)} L{width},{height} L0,{height} Z"
        )
    if style == "steps":
        count = max(3, min(12, repeat))
        step_w = width / count
        cmds = [f"M0,{height}"]
        for i in range(count):
            frac = i / max(1, count - 1)
            y = height * (0.85 - 0.65 * frac)
            cmds.append(f"L{_fmt(i * step_w)},{_fmt(y)} L{_fmt((i + 1) * step_w)},{_fmt(y)}")
        cmds.append(f"L{width},{height} Z")
        return " ".join(cmds)
    raise ValueError(f"Unsupported style: {style!r}")


def list_divider_styles() -> dict[str, Any]:
    """List supported geometric divider styles."""
    return {
        "count": len(DIVIDER_STYLES),
        "styles": [{"style": k, "description": v} for k, v in DIVIDER_STYLES.items()],
    }


def generate_divider(
    style: str = "zigzag",
    width: int = 1440,
    height: int = 100,
    repeat: int = 12,
    fill_color: str = "#4f46e5",
    bg_color: str = "none",
    flip_x: bool = False,
    flip_y: bool = False,
) -> dict[str, Any]:
    """Generate one deterministic geometric SVG section divider."""
    if style not in DIVIDER_STYLES:
        raise ValueError(f"style must be one of {_STYLE_ORDER}, got {style!r}")
    if width < 64 or height < 24:
        raise ValueError("width must be >= 64 and height must be >= 24.")
    if repeat < 2 or repeat > 64:
        raise ValueError("repeat must be between 2 and 64.")
    fill = _validate_hex(fill_color)
    bg = _validate_hex(bg_color, allow_none=True)
    path_d = _build_path(style, width, height, repeat)

    bg_el = "" if bg == "none" else f'<rect width="{width}" height="{height}" fill="{bg}"/>'
    transform = ""
    if flip_x or flip_y:
        sx = -1 if flip_x else 1
        sy = -1 if flip_y else 1
        tx = width if flip_x else 0
        ty = height if flip_y else 0
        transform = f' transform="translate({tx},{ty}) scale({sx},{sy})"'

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" preserveAspectRatio="none" role="img" aria-hidden="true">'
        f"{bg_el}<g{transform}><path d=\"{path_d}\" fill=\"{fill}\"/></g></svg>"
    )
    return {
        "plugin_id": PLUGIN_ID,
        "style": style,
        "width": width,
        "height": height,
        "fill_color": fill,
        "path_d": path_d,
        "svg": svg,
    }


def generate_divider_pack(
    width: int = 1440,
    height: int = 96,
    fill_color: str = "#4f46e5",
    bg_color: str = "none",
) -> dict[str, Any]:
    """Bundle all six geometric divider styles in a single call."""
    dividers = {
        style: generate_divider(style=style, width=width, height=height, fill_color=fill_color, bg_color=bg_color)["svg"]
        for style in _STYLE_ORDER
    }
    return {
        "count": len(dividers),
        "fill_color": _validate_hex(fill_color),
        "dividers": dividers,
    }


def export_divider_pack_css(
    style: str = "zigzag",
    class_name: str = "sai-divider",
    width: int = 1440,
    height: int = 96,
    fill_color: str = "#4f46e5",
    flip_y: bool = False,
) -> dict[str, Any]:
    """Build zero-CDN CSS background-image and mask-image snippet for a geometric divider."""
    safe_cls = re.sub(r"[^a-zA-Z0-9_-]", "-", class_name.strip()).strip("-") or "sai-divider"
    item = generate_divider(style=style, width=width, height=height, fill_color=fill_color, flip_y=flip_y)
    uri = _encode_svg_data_uri(item["svg"])
    css = (
        f".{safe_cls} {{\n"
        f"  width: 100%;\n"
        f"  height: {height}px;\n"
        f"  background-repeat: no-repeat;\n"
        f"  background-size: 100% 100%;\n"
        f'  background-image: url("{uri}");\n'
        f"}}\n\n"
        f".{safe_cls}--mask {{\n"
        f"  width: 100%;\n"
        f"  height: {height}px;\n"
        f"  background-color: currentColor;\n"
        f'  mask: url("{uri}") no-repeat center / 100% 100%;\n'
        f'  -webkit-mask: url("{uri}") no-repeat center / 100% 100%;\n'
        f"}}"
    )
    return {"class_name": safe_cls, "style": style, "data_uri": uri, "css": css}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for svg-divider-pack."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "generate_divider":
        return generate_divider(
            style=args.get("style", "zigzag"),
            width=int(args.get("width", 1440)),
            height=int(args.get("height", 100)),
            repeat=int(args.get("repeat", 12)),
            fill_color=args.get("fill_color", "#4f46e5"),
            bg_color=args.get("bg_color", "none"),
            flip_x=bool(args.get("flip_x", False)),
            flip_y=bool(args.get("flip_y", False)),
        )
    if name == "generate_divider_pack":
        return generate_divider_pack(
            width=int(args.get("width", 1440)),
            height=int(args.get("height", 96)),
            fill_color=args.get("fill_color", "#4f46e5"),
            bg_color=args.get("bg_color", "none"),
        )
    if name == "export_divider_pack_css":
        return export_divider_pack_css(
            style=args.get("style", "zigzag"),
            class_name=args.get("class_name", "sai-divider"),
            width=int(args.get("width", 1440)),
            height=int(args.get("height", 96)),
            fill_color=args.get("fill_color", "#4f46e5"),
            flip_y=bool(args.get("flip_y", False)),
        )
    if name == "list_divider_styles":
        return list_divider_styles()
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Geometric SVG section divider pack CLI")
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
