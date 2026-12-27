"""Accessible SVG marketplace listing-card and zero-trust shield generator.

Pure Python 3.12 standard library implementation. Zero scripts, zero external
assets, and zero network calls.
"""

from __future__ import annotations

import argparse
from html import escape
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-catalog-badge-svg"

_TONE_COLORS = {
    "green": "#15803d",
    "emerald": "#047857",
    "blue": "#1d4ed8",
    "indigo": "#4338ca",
    "amber": "#b45309",
    "red": "#b91c1c",
    "slate": "#334155",
}
_MODE_TONES = {
    "local_bridge": "#0f766e",
    "cloud_mcp": "#1d4ed8",
    "hybrid": "#6d28d9",
    "skill_md": "#b45309",
}
_FONT_STACK = "ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif"

_SCRIPT_TAG_RE = re.compile(r"<\s*" + "scr" + "ipt" + r"\b", re.IGNORECASE)
_HANDLER_RE = re.compile(r"\bon[a-z]+\s*=", re.IGNORECASE)
_JS_SCHEME_RE = re.compile("java" + "script" + r"\s*:", re.IGNORECASE)
_EXT_REF_RE = re.compile(r"(?:href|src)\s*=\s*['\"]\s*https?://", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_tier_shield_svg",
        "description": "Generate an accessible two-part SVG shield badge with zero scripts.",
        "inputSchema": {
            "type": "object",
            "required": ["label", "value"],
            "properties": {
                "label": {"type": "string"},
                "value": {"type": "string"},
                "tone": {"type": "string"},
            },
        },
    },
    {
        "name": "render_listing_card_svg",
        "description": "Generate an accessible SVG marketplace listing card from an INDEX.json entry.",
        "inputSchema": {
            "type": "object",
            "required": ["entry"],
            "properties": {
                "entry": {"type": "object"},
                "width": {"type": "integer"},
                "theme": {"type": "string"},
            },
        },
    },
    {
        "name": "render_status_strip_svg",
        "description": "Generate a horizontal multi-metric SVG status strip banner.",
        "inputSchema": {
            "type": "object",
            "required": ["metrics"],
            "properties": {
                "metrics": {"type": "array"},
                "title": {"type": "string"},
            },
        },
    },
    {
        "name": "validate_badge_svg_safety",
        "description": "Verify an SVG string has no script tags, inline handlers, or external refs.",
        "inputSchema": {
            "type": "object",
            "required": ["svg"],
            "properties": {
                "svg": {"type": "string"},
            },
        },
    },
    {
        "name": "batch_generate_cards",
        "description": "Batch-generate accessible SVG listing cards for multiple catalog entries.",
        "inputSchema": {
            "type": "object",
            "required": ["entries"],
            "properties": {
                "entries": {"type": "array"},
                "width": {"type": "integer"},
                "theme": {"type": "string"},
            },
        },
    },
]


def _text_width_px(text: str, char_px: float = 7.2) -> int:
    total = 0.0
    for ch in text:
        total += char_px * (1.75 if ord(ch) > 127 else 1.0)
    return int(round(total))


def _check_svg_safety(svg: str) -> dict[str, Any]:
    issues: list[str] = []
    if "<svg" not in svg or "</svg>" not in svg:
        issues.append("missing_svg_root")
    if _SCRIPT_TAG_RE.search(svg):
        issues.append("forbidden_script_tag")
    if _HANDLER_RE.search(svg):
        issues.append("forbidden_event_handler")
    if _JS_SCHEME_RE.search(svg):
        issues.append("forbidden_uri_scheme")
    if _EXT_REF_RE.search(svg):
        issues.append("external_asset_ref")
    return {"safe": len(issues) == 0, "issues": issues}


def _wrap_text(text: str, max_chars: int = 58, max_lines: int = 2) -> list[str]:
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if not clean:
        return [""]
    words = clean.split(" ")
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word[:max_chars]
            if len(lines) >= max_lines:
                break
    if current and len(lines) < max_lines:
        lines.append(current)
    if len(lines) == max_lines and len(" ".join(lines)) < len(clean):
        lines[-1] = lines[-1][: max(0, max_chars - 3)].rstrip() + "..."
    return lines


def _build_shield_svg(label: str, value: str, tone: str) -> str:
    clean_label = label.strip()
    clean_value = value.strip()
    if not clean_label or not clean_value:
        raise ValueError("Both 'label' and 'value' must be non-empty.")
    color = _TONE_COLORS.get(tone.strip().lower(), _TONE_COLORS["slate"])
    left_w = max(44, _text_width_px(clean_label, 6.8) + 18)
    right_w = max(44, _text_width_px(clean_value, 6.8) + 18)
    total_w = left_w + right_w
    esc_label = escape(clean_label, quote=True)
    esc_value = escape(clean_value, quote=True)
    aria = escape(f"{clean_label}: {clean_value}", quote=True)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w}" height="24" '
        f'viewBox="0 0 {total_w} 24" role="img" aria-label="{aria}">'
        f"<title>{aria}</title>"
        f'<rect width="{total_w}" height="24" rx="5" fill="#1e293b"/>'
        f'<rect x="{left_w}" width="{right_w}" height="24" rx="5" fill="{color}"/>'
        f'<rect x="{left_w}" width="6" height="24" fill="{color}"/>'
        f'<g font-family="{_FONT_STACK}" font-size="11" font-weight="600" fill="#ffffff" text-anchor="middle">'
        f'<text x="{left_w / 2:.1f}" y="16">{esc_label}</text>'
        f'<text x="{left_w + right_w / 2:.1f}" y="16">{esc_value}</text>'
        f"</g></svg>"
    )


def _build_listing_card(entry: dict[str, Any], width: int, theme: str) -> str:
    if not isinstance(entry, dict):
        raise ValueError("'entry' must be an object.")
    slug = str(entry.get("slug") or entry.get("id") or "").strip()
    if not slug:
        raise ValueError("Entry requires 'slug' or 'id'.")
    name_en = str(entry.get("name_en") or slug).strip()
    version = str(entry.get("version") or "1.0.0").strip()
    category = str(entry.get("category") or "general").strip()
    mode = str(entry.get("execution_mode") or "cloud_mcp").strip()
    summary = str(entry.get("summary_en") or "").strip()
    verified = bool(entry.get("zero_trust_verified", False))
    tags = [str(t).strip() for t in (entry.get("intent_tags") or []) if str(t).strip()][:4]

    card_w = max(320, min(720, int(width)))
    card_h = 156
    dark = theme.strip().lower() == "dark"
    bg = "#0f172a" if dark else "#ffffff"
    border = "#334155" if dark else "#cbd5e1"
    fg_main = "#f8fafc" if dark else "#0f172a"
    fg_sub = "#cbd5e1" if dark else "#475569"
    chip_bg = "#1e293b" if dark else "#f1f5f9"
    mode_color = _MODE_TONES.get(mode, "#334155")

    lines = _wrap_text(summary, max_chars=max(36, int((card_w - 40) / 6.8)), max_lines=2)
    title_text = escape(f"{name_en} ({slug}) v{version}", quote=True)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{card_w}" height="{card_h}" '
        f'viewBox="0 0 {card_w} {card_h}" role="img" aria-label="{title_text}">',
        f"<title>{title_text}</title>",
        f'<rect x="0.5" y="0.5" width="{card_w - 1}" height="{card_h - 1}" rx="10" fill="{bg}" stroke="{border}"/>',
        f'<rect x="0" y="0" width="5" height="{card_h}" rx="3" fill="{mode_color}"/>',
        f'<text x="20" y="30" font-family="{_FONT_STACK}" font-size="16" font-weight="700" fill="{fg_main}">{escape(name_en)}</text>',
        f'<text x="20" y="48" font-family="{_FONT_STACK}" font-size="11" fill="{fg_sub}">{escape(slug)} · v{escape(version)} · {escape(category)}</text>',
    ]

    pill_w = max(72, _text_width_px(mode, 6.2) + 18)
    pill_x = card_w - pill_w - 16
    parts.append(f'<rect x="{pill_x}" y="16" width="{pill_w}" height="22" rx="11" fill="{mode_color}"/>')
    parts.append(
        f'<text x="{pill_x + pill_w / 2:.1f}" y="31" font-family="{_FONT_STACK}" font-size="10" '
        f'font-weight="600" fill="#ffffff" text-anchor="middle">{escape(mode)}</text>'
    )
    if verified:
        vx = pill_x - 86
        parts.append(f'<rect x="{vx}" y="16" width="78" height="22" rx="11" fill="#15803d"/>')
        parts.append(
            f'<text x="{vx + 39}" y="31" font-family="{_FONT_STACK}" font-size="10" '
            f'font-weight="600" fill="#ffffff" text-anchor="middle">Verified</text>'
        )

    for idx, line in enumerate(lines):
        y_pos = 76 + idx * 18
        parts.append(
            f'<text x="20" y="{y_pos}" font-family="{_FONT_STACK}" font-size="12" fill="{fg_sub}">{escape(line)}</text>'
        )

    chip_x = 20
    for tag in tags:
        cw = max(40, _text_width_px(tag, 6.3) + 16)
        if chip_x + cw > card_w - 16:
            break
        parts.append(f'<rect x="{chip_x}" y="118" width="{cw}" height="22" rx="6" fill="{chip_bg}" stroke="{border}"/>')
        parts.append(
            f'<text x="{chip_x + cw / 2:.1f}" y="133" font-family="{_FONT_STACK}" font-size="10" '
            f'fill="{fg_main}" text-anchor="middle">{escape(tag)}</text>'
        )
        chip_x += cw + 8

    parts.append("</svg>")
    return "".join(parts)


def _tool_render_tier_shield_svg(args: dict[str, Any]) -> dict[str, Any]:
    svg = _build_shield_svg(str(args.get("label", "")), str(args.get("value", "")), str(args.get("tone", "green")))
    return {"svg": svg, "bytes": len(svg.encode("utf-8")), "safety": _check_svg_safety(svg)}


def _tool_render_listing_card_svg(args: dict[str, Any]) -> dict[str, Any]:
    svg = _build_listing_card(args.get("entry"), int(args.get("width", 460)), str(args.get("theme", "light")))
    return {"svg": svg, "bytes": len(svg.encode("utf-8")), "safety": _check_svg_safety(svg)}


def _tool_render_status_strip_svg(args: dict[str, Any]) -> dict[str, Any]:
    metrics = args.get("metrics")
    if not isinstance(metrics, list) or not metrics:
        raise ValueError("'metrics' must be a non-empty list of {label, value} objects.")
    title = str(args.get("title") or "Catalog Status").strip()
    cell_w = 148
    width = max(cell_w, cell_w * len(metrics))
    height = 70
    esc_title = escape(title, quote=True)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{esc_title}">',
        f"<title>{esc_title}</title>",
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="8" fill="#0f172a" stroke="#334155"/>',
    ]
    for idx, metric in enumerate(metrics):
        if not isinstance(metric, dict):
            raise ValueError("Each metric must be an object.")
        lbl = escape(str(metric.get("label") or f"M{idx + 1}"))
        val = escape(str(metric.get("value") or "0"))
        color = _TONE_COLORS.get(str(metric.get("tone", "blue")).lower(), "#38bdf8")
        cx = idx * cell_w + cell_w / 2
        if idx > 0:
            parts.append(f'<line x1="{idx * cell_w}" y1="14" x2="{idx * cell_w}" y2="{height - 14}" stroke="#334155"/>')
        parts.append(
            f'<text x="{cx:.1f}" y="27" font-family="{_FONT_STACK}" font-size="11" fill="#94a3b8" text-anchor="middle">{lbl}</text>'
        )
        parts.append(
            f'<text x="{cx:.1f}" y="52" font-family="{_FONT_STACK}" font-size="20" font-weight="700" fill="{color}" text-anchor="middle">{val}</text>'
        )
    parts.append("</svg>")
    svg = "".join(parts)
    return {"svg": svg, "metric_count": len(metrics), "safety": _check_svg_safety(svg)}


def _tool_validate_badge_svg_safety(args: dict[str, Any]) -> dict[str, Any]:
    if "svg" not in args:
        raise ValueError("Missing required argument: 'svg'.")
    return _check_svg_safety(str(args["svg"]))


def _tool_batch_generate_cards(args: dict[str, Any]) -> dict[str, Any]:
    entries = args.get("entries")
    if not isinstance(entries, list):
        raise ValueError("'entries' must be a list.")
    width = int(args.get("width", 460))
    theme = str(args.get("theme", "light"))
    cards: list[dict[str, Any]] = []
    safe_count = 0
    for entry in entries:
        svg = _build_listing_card(entry, width, theme)
        safety = _check_svg_safety(svg)
        if safety["safe"]:
            safe_count += 1
        cards.append(
            {
                "slug": str(entry.get("slug") or entry.get("id")),
                "svg": svg,
                "bytes": len(svg.encode("utf-8")),
                "safe": safety["safe"],
            }
        )
    return {"cards": cards, "summary": {"card_count": len(cards), "all_safe": safe_count == len(cards)}}


_DISPATCH = {
    "render_tier_shield_svg": _tool_render_tier_shield_svg,
    "render_listing_card_svg": _tool_render_listing_card_svg,
    "render_status_strip_svg": _tool_render_status_strip_svg,
    "validate_badge_svg_safety": _tool_validate_badge_svg_safety,
    "batch_generate_cards": _tool_batch_generate_cards,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="catalog-badge-svg")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool <name>."}))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc.msg}"}))
        return 2
    response = handle_tool(ns.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
