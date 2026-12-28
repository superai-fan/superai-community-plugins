"""Shield-Style Status Badge SVG Generator.

Clean-room pure Python 3.12 stdlib generator for flat, flat-square, and plastic
SVG status badges with bilingual Latin/CJK width estimation and automatic WCAG
contrast ink selection.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
import unicodedata
from typing import Any

PLUGIN_ID = "superai-svg-badge-forge"

COLOR_ALIASES: dict[str, str] = {
    "success": "#16a34a",
    "brightgreen": "#22c55e",
    "green": "#15803d",
    "info": "#2563eb",
    "blue": "#0284c7",
    "warning": "#d97706",
    "yellow": "#facc15",
    "orange": "#ea580c",
    "danger": "#dc2626",
    "red": "#b91c1c",
    "purple": "#7e22ce",
    "neutral": "#475569",
    "dark": "#1e293b",
}

SUPPORTED_STYLES: tuple[str, ...] = ("flat", "flat-square", "plastic")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_badge_svg",
        "description": "Generate a standalone accessible SVG status badge with automatic contrast ink selection.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "label": {"type": "string", "description": "Left-side label text."},
                "message": {"type": "string", "description": "Right-side status/value text."},
                "color": {"type": "string", "description": "Hex color or semantic alias (success/info/warning/danger/etc.)."},
                "label_color": {"type": "string", "description": "Left background hex or alias (default #334155)."},
                "style": {"type": "string", "enum": list(SUPPORTED_STYLES)},
            },
            "required": ["label", "message"],
        },
    },
    {
        "name": "generate_badge_strip",
        "description": "Generate multiple SVG badges and an inline zero-CDN HTML strip wrapper.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "badges": {
                    "type": "array",
                    "items": {"type": "object"},
                    "minItems": 1,
                    "description": "List of badge dicts ({label, message, color, label_color, style}).",
                },
            },
            "required": ["badges"],
        },
    },
    {
        "name": "estimate_text_width",
        "description": "Estimate rendered pixel width for Latin, CJK, and mixed bilingual text at badge font size.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "font_size_px": {"type": "number", "description": "Font size in px (default 11)."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "list_color_aliases",
        "description": "Return built-in semantic badge color aliases and hex values.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _resolve_color(color: str) -> str:
    if not isinstance(color, str) or not color.strip():
        raise ValueError("Color must be a non-empty string.")
    key = color.strip().lower()
    if key in COLOR_ALIASES:
        return COLOR_ALIASES[key]
    raw = key[1:] if key.startswith("#") else key
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6:
        raise ValueError(f"Unknown color alias or invalid hex: {color!r}")
    try:
        int(raw, 16)
    except ValueError as exc:
        raise ValueError(f"Invalid hex digits in color: {color!r}") from exc
    return f"#{raw}"


def _parse_rgb(hex_color: str) -> tuple[int, int, int]:
    return (int(hex_color[1:3], 16), int(hex_color[3:5], 16), int(hex_color[5:7], 16))


def _luminance(hex_color: str) -> float:
    chans: list[float] = []
    for raw in _parse_rgb(hex_color):
        s = raw / 255.0
        chans.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * chans[0] + 0.7152 * chans[1] + 0.0722 * chans[2]


def _contrast(fg: str, bg: str) -> float:
    l1, l2 = _luminance(fg), _luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def _pick_ink(bg_hex: str) -> tuple[str, float]:
    white_r = _contrast("#ffffff", bg_hex)
    dark_r = _contrast("#111827", bg_hex)
    if white_r >= dark_r:
        return "#ffffff", round(white_r, 2)
    return "#111827", round(dark_r, 2)


def estimate_text_width(text: str, font_size_px: float = 11.0) -> dict[str, Any]:
    """Estimate rendered pixel width across narrow Latin, wide Latin, and CJK characters."""
    if not isinstance(text, str):
        raise ValueError("text must be a string.")
    if font_size_px <= 4.0 or font_size_px > 72.0:
        raise ValueError("font_size_px must be in (4, 72].")

    units = 0.0
    cjk_count = 0
    for ch in text:
        ea = unicodedata.east_asian_width(ch)
        if ea in ("W", "F"):
            units += 1.02
            cjk_count += 1
        elif ch in "ilIjft.,:;!|'\"":
            units += 0.30
        elif ch in "mwMW@%":
            units += 0.86
        elif ch == " ":
            units += 0.32
        elif ch.isupper():
            units += 0.68
        else:
            units += 0.56
    px = max(8.0, units * font_size_px)
    return {
        "text": text,
        "char_count": len(text),
        "cjk_count": cjk_count,
        "font_size_px": font_size_px,
        "estimated_width_px": round(px, 1),
    }


def generate_badge_svg(
    label: str,
    message: str,
    color: str = "info",
    label_color: str = "#334155",
    style: str = "flat",
) -> dict[str, Any]:
    """Render a standalone accessible SVG status badge."""
    if style not in SUPPORTED_STYLES:
        raise ValueError(f"Unsupported style: {style!r}. Choose from {list(SUPPORTED_STYLES)}.")
    clean_label = label.strip()
    clean_msg = message.strip()
    if not clean_label or not clean_msg:
        raise ValueError("label and message must be non-empty strings.")

    msg_bg = _resolve_color(color)
    lbl_bg = _resolve_color(label_color)
    lbl_ink, lbl_ratio = _pick_ink(lbl_bg)
    msg_ink, msg_ratio = _pick_ink(msg_bg)

    pad_x = 12.0
    lbl_w = round(estimate_text_width(clean_label, 11.0)["estimated_width_px"] + pad_x)
    msg_w = round(estimate_text_width(clean_msg, 11.0)["estimated_width_px"] + pad_x)
    total_w = int(lbl_w + msg_w)
    height = 20 if style != "plastic" else 18
    radius = 0 if style == "flat-square" else (3 if style == "flat" else 4)
    text_y = 14 if style != "plastic" else 13
    lbl_cx = lbl_w / 2.0
    msg_cx = lbl_w + msg_w / 2.0
    aria_title = html.escape(f"{clean_label}: {clean_msg}")

    gradient_def = ""
    overlay_rect = ""
    if style == "flat":
        gradient_def = (
            '<linearGradient id="s" x2="0" y2="100%">'
            '<stop offset="0" stop-color="#bbb" stop-opacity=".1"/>'
            '<stop offset="1" stop-opacity=".1"/>'
            "</linearGradient>"
        )
        overlay_rect = f'<rect width="{total_w}" height="{height}" fill="url(#s)"/>'
    elif style == "plastic":
        gradient_def = (
            '<linearGradient id="s" x2="0" y2="100%">'
            '<stop offset="0" stop-color="#fff" stop-opacity=".7"/>'
            '<stop offset=".1" stop-color="#aaa" stop-opacity=".1"/>'
            '<stop offset=".9" stop-opacity=".3"/>'
            '<stop offset="1" stop-opacity=".5"/>'
            "</linearGradient>"
        )
        overlay_rect = f'<rect width="{total_w}" height="{height}" fill="url(#s)"/>'

    clip_block = f'<clipPath id="r"><rect width="{total_w}" height="{height}" rx="{radius}" fill="#fff"/></clipPath>' if radius > 0 else ""
    group_open = '<g clip-path="url(#r)">' if radius > 0 else "<g>"

    svg = "".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w}" height="{height}" role="img" aria-label="{aria_title}">',
        f"<title>{aria_title}</title>",
        gradient_def,
        clip_block,
        group_open,
        f'<rect width="{lbl_w}" height="{height}" fill="{lbl_bg}"/>',
        f'<rect x="{lbl_w}" width="{msg_w}" height="{height}" fill="{msg_bg}"/>',
        overlay_rect,
        "</g>",
        '<g text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" font-size="11">',
        f'<text x="{lbl_cx:.1f}" y="{text_y}" fill="{lbl_ink}">{html.escape(clean_label)}</text>',
        f'<text x="{msg_cx:.1f}" y="{text_y}" fill="{msg_ink}">{html.escape(clean_msg)}</text>',
        "</g>",
        "</svg>",
    ])
    return {
        "style": style,
        "width_px": total_w,
        "height_px": height,
        "label_color": lbl_bg,
        "message_color": msg_bg,
        "label_contrast": lbl_ratio,
        "message_contrast": msg_ratio,
        "svg": svg,
    }


def generate_badge_strip(badges: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate a list of SVG badges and a combined inline strip HTML wrapper."""
    if not isinstance(badges, list) or not badges:
        raise ValueError("badges must be a non-empty list of badge definitions.")
    rendered_items: list[dict[str, Any]] = []
    for item in badges:
        res = generate_badge_svg(
            label=str(item["label"]),
            message=str(item["message"]),
            color=str(item.get("color", "info")),
            label_color=str(item.get("label_color", "#334155")),
            style=str(item.get("style", "flat")),
        )
        rendered_items.append(res)
    strip_html = '<div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;">' + "".join(
        b["svg"] for b in rendered_items
    ) + "</div>"
    return {
        "count": len(rendered_items),
        "total_width_px": sum(b["width_px"] for b in rendered_items),
        "badges": rendered_items,
        "strip_html": strip_html,
    }


def list_color_aliases() -> dict[str, Any]:
    """Return built-in semantic badge color aliases."""
    return {"aliases": COLOR_ALIASES, "styles": list(SUPPORTED_STYLES)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "generate_badge_svg":
            data = generate_badge_svg(
                label=args["label"],
                message=args["message"],
                color=args.get("color", "info"),
                label_color=args.get("label_color", "#334155"),
                style=args.get("style", "flat"),
            )
        elif name == "generate_badge_strip":
            data = generate_badge_strip(badges=args["badges"])
        elif name == "estimate_text_width":
            data = estimate_text_width(
                text=args["text"],
                font_size_px=float(args.get("font_size_px", 11.0)),
            )
        elif name == "list_color_aliases":
            data = list_color_aliases()
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Shield-Style Status Badge SVG Generator CLI")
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
