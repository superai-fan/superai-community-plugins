"""Pure-stdlib accessible Latin & CJK monogram SVG avatar generator."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-svg-avatar-monog"

SUPPORTED_SHAPES = ("circle", "squircle", "rounded", "square")

DEFAULT_PALETTES: dict[str, list[str]] = {
    "vibrant": [
        "#1d4ed8", "#7c3aed", "#0f766e", "#b45309",
        "#be123c", "#0369a1", "#4338ca", "#15803d",
    ],
    "pastel": [
        "#dbeafe", "#ede9fe", "#ccfbf1", "#fef3c7",
        "#ffe4e6", "#e0f2fe", "#e0e7ff", "#dcfce7",
    ],
    "neutral": [
        "#1e293b", "#334155", "#475569", "#27272a",
        "#3f3f46", "#1f2937", "#374151", "#292524",
    ],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_monogram_avatar",
        "description": "Generate a deterministic color-hashed accessible SVG monogram avatar (Latin or CJK).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Display name or handle."},
                "size": {"type": "integer", "default": 96},
                "shape": {"type": "string", "enum": list(SUPPORTED_SHAPES), "default": "circle"},
                "palette_name": {"type": "string", "default": "vibrant"},
                "palette": {"type": "array", "items": {"type": "string"}},
                "max_chars": {"type": "integer", "default": 2},
                "border_color": {"type": "string", "default": "none"},
                "border_width": {"type": "number", "default": 0.0},
            },
            "required": ["name"],
        },
    },
    {
        "name": "extract_initials",
        "description": "Extract clean Latin or CJK initials from a user display name.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "max_chars": {"type": "integer", "default": 2},
            },
            "required": ["name"],
        },
    },
    {
        "name": "pick_avatar_colors",
        "description": "Deterministically hash a name to a palette color with WCAG AA foreground contrast.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "palette_name": {"type": "string", "default": "vibrant"},
                "palette": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["name"],
        },
    },
    {
        "name": "generate_avatar_batch",
        "description": "Generate multiple SVG avatars and a zero-CDN HTML preview strip.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "names": {"type": "array", "items": {"type": "string"}},
                "size": {"type": "integer", "default": 72},
                "shape": {"type": "string", "enum": list(SUPPORTED_SHAPES), "default": "squircle"},
                "palette_name": {"type": "string", "default": "vibrant"},
            },
            "required": ["names"],
        },
    },
]


def _validate_hex(color: str, allow_none: bool = False) -> str:
    cleaned = color.strip().lower()
    if allow_none and cleaned in {"none", "transparent"}:
        return "none"
    if re.fullmatch(r"#[0-9a-f]{3}", cleaned):
        return f"#{cleaned[1]*2}{cleaned[2]*2}{cleaned[3]*2}"
    if re.fullmatch(r"#[0-9a-f]{6}", cleaned):
        return cleaned
    raise ValueError(f"Invalid hex color: {color!r}")


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    norm = _validate_hex(color)
    return (int(norm[1:3], 16), int(norm[3:5], 16), int(norm[5:7], 16))


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    linear: list[float] = []
    for channel in rgb:
        s = channel / 255.0
        linear.append(s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast_ratio(hex_a: str, hex_b: str) -> float:
    la = _relative_luminance(_hex_to_rgb(hex_a))
    lb = _relative_luminance(_hex_to_rgb(hex_b))
    hi, lo = max(la, lb), min(la, lb)
    return round((hi + 0.05) / (lo + 0.05), 2)


def _is_cjk(ch: str) -> bool:
    code = ord(ch)
    return (
        0x4E00 <= code <= 0x9FFF
        or 0x3400 <= code <= 0x4DBF
        or 0x3040 <= code <= 0x30FF
        or 0xAC00 <= code <= 0xD7AF
    )


def extract_initials(name: str, max_chars: int = 2) -> dict[str, Any]:
    """Extract clean bilingual initials for Latin or CJK display names."""
    if not isinstance(name, str):
        raise ValueError("name must be a string.")
    if max_chars < 1 or max_chars > 3:
        raise ValueError("max_chars must be between 1 and 3.")
    cleaned = re.sub(r"\s+", " ", name.strip())
    if not cleaned:
        return {"name": name, "initials": "?", "script": "fallback"}

    cjk_chars = [ch for ch in cleaned if _is_cjk(ch)]
    if cjk_chars:
        if len(cjk_chars) == 1 or max_chars == 1:
            initials = cjk_chars[-1]
        elif len(cjk_chars) >= 3 and max_chars == 2:
            # Conventional Chinese avatar style uses the given name (last 2 chars)
            initials = "".join(cjk_chars[-2:])
        else:
            initials = "".join(cjk_chars[:max_chars])
        return {"name": cleaned, "initials": initials, "script": "cjk"}

    base = cleaned.split("@", 1)[0]
    parts = [p for p in re.split(r"[\s._-]+", base) if p]
    if not parts:
        return {"name": cleaned, "initials": "?", "script": "fallback"}
    if len(parts) == 1:
        initials = parts[0][:max_chars].upper()
    else:
        letters = [p[0] for p in parts[:max_chars]]
        initials = "".join(letters).upper()
    return {"name": cleaned, "initials": initials, "script": "latin"}


def pick_avatar_colors(
    name: str,
    palette_name: str = "vibrant",
    palette: list[str] | None = None,
) -> dict[str, Any]:
    """Deterministically hash a name into a palette color and pick AA-compliant text ink."""
    if not isinstance(name, str):
        raise ValueError("name must be a string.")
    if palette is not None:
        if not palette:
            raise ValueError("palette must not be empty.")
        colors = [_validate_hex(c) for c in palette]
    else:
        key = palette_name.strip().lower()
        if key not in DEFAULT_PALETTES:
            raise ValueError(f"Unknown palette_name {palette_name!r}; choose from {sorted(DEFAULT_PALETTES)}.")
        colors = DEFAULT_PALETTES[key]

    digest = hashlib.sha256(name.strip().lower().encode("utf-8")).digest()
    index = int.from_bytes(digest[:4], "big") % len(colors)
    bg_hex = colors[index]
    light_ink = "#ffffff"
    dark_ink = "#0f172a"
    ratio_light = _contrast_ratio(light_ink, bg_hex)
    ratio_dark = _contrast_ratio(dark_ink, bg_hex)
    if ratio_light >= ratio_dark:
        fg_hex, ratio = light_ink, ratio_light
    else:
        fg_hex, ratio = dark_ink, ratio_dark
    return {
        "background": bg_hex,
        "foreground": fg_hex,
        "contrast_ratio": ratio,
        "passes_aa": ratio >= 4.5,
        "palette_index": index,
    }


def _shape_element(shape: str, size: int, bg_hex: str, border_hex: str, border_width: float) -> str:
    stroke_attr = ""
    inset = 0.0
    if border_hex != "none" and border_width > 0:
        stroke_attr = f' stroke="{border_hex}" stroke-width="{round(border_width, 2)}"'
        inset = border_width / 2.0
    draw_size = max(1.0, size - 2.0 * inset)
    if shape == "circle":
        r = size / 2.0
        radius = max(1.0, r - inset)
        return f'<circle cx="{r:g}" cy="{r:g}" r="{radius:g}" fill="{bg_hex}"{stroke_attr}/>'
    if shape == "squircle":
        rx = round(size * 0.28, 2)
        return f'<rect x="{inset:g}" y="{inset:g}" width="{draw_size:g}" height="{draw_size:g}" rx="{rx:g}" fill="{bg_hex}"{stroke_attr}/>'
    if shape == "rounded":
        rx = round(size * 0.16, 2)
        return f'<rect x="{inset:g}" y="{inset:g}" width="{draw_size:g}" height="{draw_size:g}" rx="{rx:g}" fill="{bg_hex}"{stroke_attr}/>'
    if shape == "square":
        return f'<rect x="{inset:g}" y="{inset:g}" width="{draw_size:g}" height="{draw_size:g}" fill="{bg_hex}"{stroke_attr}/>'
    raise ValueError(f"Unsupported shape: {shape!r}")


def generate_monogram_avatar(
    name: str,
    size: int = 96,
    shape: str = "circle",
    palette_name: str = "vibrant",
    palette: list[str] | None = None,
    max_chars: int = 2,
    border_color: str = "none",
    border_width: float = 0.0,
) -> dict[str, Any]:
    """Build a standalone accessible SVG monogram avatar."""
    if shape not in SUPPORTED_SHAPES:
        raise ValueError(f"shape must be one of {SUPPORTED_SHAPES}, got {shape!r}")
    if size < 16 or size > 1024:
        raise ValueError("size must be between 16 and 1024.")
    border_hex = _validate_hex(border_color, allow_none=True)
    info = extract_initials(name, max_chars=max_chars)
    colors = pick_avatar_colors(name, palette_name=palette_name, palette=palette)
    initials = info["initials"]
    font_ratio = 0.36 if info["script"] == "cjk" and len(initials) >= 2 else (0.44 if len(initials) == 1 else 0.40)
    font_size = round(size * font_ratio, 1)
    safe_title = html.escape(name.strip() or "Avatar")
    safe_text = html.escape(initials)
    bg_el = _shape_element(shape, size, colors["background"], border_hex, border_width)
    font_stack = (
        "system-ui, -apple-system, 'PingFang SC', 'Microsoft YaHei', sans-serif"
    )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
        f'width="{size}" height="{size}" role="img" aria-label="{safe_title}">'
        f"<title>{safe_title}</title>"
        f"{bg_el}"
        f'<text x="50%" y="50%" fill="{colors["foreground"]}" '
        f'font-family="{font_stack}" font-size="{font_size:g}" font-weight="600" '
        f'text-anchor="middle" dominant-baseline="central">{safe_text}</text>'
        f"</svg>"
    )
    return {
        "plugin_id": PLUGIN_ID,
        "name": name,
        "initials": initials,
        "script": info["script"],
        "shape": shape,
        "size": size,
        "colors": colors,
        "svg": svg,
    }


def generate_avatar_batch(
    names: list[str],
    size: int = 72,
    shape: str = "squircle",
    palette_name: str = "vibrant",
) -> dict[str, Any]:
    """Generate a batch of SVG avatars plus a zero-CDN HTML preview strip."""
    if not isinstance(names, list) or not names:
        raise ValueError("names must be a non-empty list.")
    avatars = [
        generate_monogram_avatar(name=n, size=size, shape=shape, palette_name=palette_name)
        for n in names
    ]
    cards = []
    for av in avatars:
        label = html.escape(av["name"])
        cards.append(
            f'<figure style="margin:0;text-align:center;font-family:system-ui,sans-serif">'
            f'{av["svg"]}<figcaption style="font-size:12px;margin-top:4px">{label}</figcaption></figure>'
        )
    preview_html = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        "<title>Avatar Preview</title></head>"
        '<body style="display:flex;flex-wrap:wrap;gap:16px;padding:16px;background:#f8fafc">'
        + "".join(cards)
        + "</body></html>"
    )
    return {
        "count": len(avatars),
        "avatars": avatars,
        "preview_html": preview_html,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for svg-avatar-monog."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "generate_monogram_avatar":
        return generate_monogram_avatar(
            name=args["name"],
            size=int(args.get("size", 96)),
            shape=args.get("shape", "circle"),
            palette_name=args.get("palette_name", "vibrant"),
            palette=args.get("palette"),
            max_chars=int(args.get("max_chars", 2)),
            border_color=args.get("border_color", "none"),
            border_width=float(args.get("border_width", 0.0)),
        )
    if name == "extract_initials":
        return extract_initials(name=args["name"], max_chars=int(args.get("max_chars", 2)))
    if name == "pick_avatar_colors":
        return pick_avatar_colors(
            name=args["name"],
            palette_name=args.get("palette_name", "vibrant"),
            palette=args.get("palette"),
        )
    if name == "generate_avatar_batch":
        return generate_avatar_batch(
            names=args["names"],
            size=int(args.get("size", 72)),
            shape=args.get("shape", "squircle"),
            palette_name=args.get("palette_name", "vibrant"),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Accessible monogram SVG avatar generator CLI")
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
