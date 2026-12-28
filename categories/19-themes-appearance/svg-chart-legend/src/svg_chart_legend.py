"""Pure-stdlib accessible SVG & HTML chart legend generator with geometric shape markers."""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-svg-chart-legend"

SUPPORTED_MARKERS = ("circle", "square", "triangle", "diamond", "dash", "line")
SUPPORTED_LAYOUTS = ("horizontal", "vertical", "wrapped")

# Colorblind-friendly palette (Okabe-Ito inspired)
DEFAULT_COLORS = (
    "#0072b2",
    "#d55e00",
    "#009e73",
    "#cc79a7",
    "#e69f00",
    "#56b4e9",
    "#334155",
    "#8b5cf6",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_svg_legend",
        "description": "Render a standalone zero-CDN SVG legend in horizontal, vertical, or wrapped layout.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "layout": {"type": "string", "enum": list(SUPPORTED_LAYOUTS), "default": "horizontal"},
                "columns": {"type": "integer", "default": 3},
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
                "title": {"type": "string", "default": "Chart Legend"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "render_html_legend",
        "description": "Render an accessible semantic HTML ul/li legend with inline SVG shape swatches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "layout": {"type": "string", "enum": list(SUPPORTED_LAYOUTS), "default": "wrapped"},
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "assign_distinct_markers",
        "description": "Map series labels to distinct colorblind-safe color and geometric marker pairs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "labels": {"type": "array", "items": {"type": "string"}},
                "palette": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["labels"],
        },
    },
    {
        "name": "audit_legend_accessibility",
        "description": "Audit legend items for swatch contrast against background and redundant color+shape encodings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "bg_color": {"type": "string", "default": "#ffffff"},
                "min_swatch_contrast": {"type": "number", "default": 3.0},
            },
            "required": ["items"],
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


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    norm = _validate_hex(color)
    return (int(norm[1:3], 16), int(norm[3:5], 16), int(norm[5:7], 16))


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    out: list[float] = []
    for ch in rgb:
        s = ch / 255.0
        out.append(s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]


def _contrast_ratio(hex_a: str, hex_b: str) -> float:
    la = _relative_luminance(_hex_to_rgb(hex_a))
    lb = _relative_luminance(_hex_to_rgb(hex_b))
    hi, lo = max(la, lb), min(la, lb)
    return round((hi + 0.05) / (lo + 0.05), 2)


def _normalize_items(items: list[dict[str, Any]]) -> list[dict[str, str]]:
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list.")
    normalized: list[dict[str, str]] = []
    for idx, raw in enumerate(items):
        if not isinstance(raw, dict):
            raise ValueError("Each legend item must be an object.")
        label = str(raw.get("label", "")).strip()
        if not label:
            raise ValueError(f"Legend item at index {idx} is missing a label.")
        color = _validate_hex(raw.get("color", DEFAULT_COLORS[idx % len(DEFAULT_COLORS)]))
        marker = str(raw.get("marker", SUPPORTED_MARKERS[idx % len(SUPPORTED_MARKERS)])).strip().lower()
        if marker not in SUPPORTED_MARKERS:
            raise ValueError(f"Unsupported marker {marker!r}; choose from {SUPPORTED_MARKERS}.")
        value_text = str(raw.get("value", "")).strip()
        normalized.append({"label": label, "color": color, "marker": marker, "value": value_text})
    return normalized


def _marker_svg(marker: str, color: str, cx: float, cy: float, size: float = 10.0) -> str:
    half = size / 2.0
    if marker == "circle":
        return f'<circle cx="{cx:g}" cy="{cy:g}" r="{half:g}" fill="{color}"/>'
    if marker == "square":
        return f'<rect x="{cx - half:g}" y="{cy - half:g}" width="{size:g}" height="{size:g}" rx="1.5" fill="{color}"/>'
    if marker == "triangle":
        p1 = f"{cx:g},{cy - half:g}"
        p2 = f"{cx + half:g},{cy + half:g}"
        p3 = f"{cx - half:g},{cy + half:g}"
        return f'<polygon points="{p1} {p2} {p3}" fill="{color}"/>'
    if marker == "diamond":
        p1 = f"{cx:g},{cy - half:g}"
        p2 = f"{cx + half:g},{cy:g}"
        p3 = f"{cx:g},{cy + half:g}"
        p4 = f"{cx - half:g},{cy:g}"
        return f'<polygon points="{p1} {p2} {p3} {p4}" fill="{color}"/>'
    if marker == "dash":
        return (
            f'<line x1="{cx - half - 2:g}" y1="{cy:g}" x2="{cx + half + 2:g}" y2="{cy:g}" '
            f'stroke="{color}" stroke-width="2.5" stroke-dasharray="4 2" stroke-linecap="round"/>'
        )
    return (
        f'<line x1="{cx - half - 2:g}" y1="{cy:g}" x2="{cx + half + 2:g}" y2="{cy:g}" '
        f'stroke="{color}" stroke-width="2.5" stroke-linecap="round"/>'
    )


def _display_width_px(text: str) -> int:
    width = 0.0
    for ch in text:
        width += 12.5 if ord(ch) > 127 else 7.2
    return int(math.ceil(width))


def assign_distinct_markers(labels: list[str], palette: list[str] | None = None) -> dict[str, Any]:
    """Assign distinct colorblind-safe color and geometric marker pairs to series names."""
    if not isinstance(labels, list) or not labels:
        raise ValueError("labels must be a non-empty list.")
    colors = [_validate_hex(c) for c in palette] if palette else list(DEFAULT_COLORS)
    items: list[dict[str, str]] = []
    for idx, label in enumerate(labels):
        clean = str(label).strip()
        if not clean:
            raise ValueError("Series labels must be non-empty strings.")
        items.append({
            "label": clean,
            "color": colors[idx % len(colors)],
            "marker": SUPPORTED_MARKERS[idx % len(SUPPORTED_MARKERS)],
        })
    return {"count": len(items), "items": items}


def render_svg_legend(
    items: list[dict[str, Any]],
    layout: str = "horizontal",
    columns: int = 3,
    theme: str = "light",
    title: str = "Chart Legend",
) -> dict[str, Any]:
    """Render a standalone zero-CDN SVG legend with shape markers."""
    if layout not in SUPPORTED_LAYOUTS:
        raise ValueError(f"layout must be one of {SUPPORTED_LAYOUTS}, got {layout!r}")
    if theme not in {"light", "dark"}:
        raise ValueError("theme must be 'light' or 'dark'.")
    if columns < 1 or columns > 12:
        raise ValueError("columns must be between 1 and 12.")
    norm = _normalize_items(items)
    bg = "#0f172a" if theme == "dark" else "#ffffff"
    fg = "#e2e8f0" if theme == "dark" else "#1e293b"
    sub = "#94a3b8" if theme == "dark" else "#64748b"
    border = "#334155" if theme == "dark" else "#e2e8f0"

    pad_x = 14
    pad_y = 12
    row_h = 26
    slot_widths = [24 + _display_width_px(it["label"] + (f" {it['value']}" if it["value"] else "")) + 18 for it in norm]

    nodes: list[str] = []
    if layout == "horizontal":
        cur_x = pad_x
        total_w = max(80, sum(slot_widths) + pad_x * 2)
        total_h = pad_y * 2 + row_h
        cy = total_h / 2.0
        for it, sw in zip(norm, slot_widths):
            nodes.append(_marker_svg(it["marker"], it["color"], cur_x + 7, cy))
            text_x = cur_x + 20
            label_html = html.escape(it["label"])
            val_span = f' <tspan fill="{sub}">{html.escape(it["value"])}</tspan>' if it["value"] else ""
            nodes.append(
                f'<text x="{text_x}" y="{cy:g}" fill="{fg}" font-family="system-ui,sans-serif" '
                f'font-size="12.5" dominant-baseline="central">{label_html}{val_span}</text>'
            )
            cur_x += sw
    elif layout == "vertical":
        total_w = max(120, max(slot_widths) + pad_x * 2)
        total_h = pad_y * 2 + row_h * len(norm)
        for idx, it in enumerate(norm):
            cy = pad_y + idx * row_h + row_h / 2.0
            nodes.append(_marker_svg(it["marker"], it["color"], pad_x + 7, cy))
            label_html = html.escape(it["label"])
            val_span = f' <tspan fill="{sub}">{html.escape(it["value"])}</tspan>' if it["value"] else ""
            nodes.append(
                f'<text x="{pad_x + 20}" y="{cy:g}" fill="{fg}" font-family="system-ui,sans-serif" '
                f'font-size="12.5" dominant-baseline="central">{label_html}{val_span}</text>'
            )
    else:
        cols = min(columns, len(norm))
        col_w = max(slot_widths)
        rows = math.ceil(len(norm) / cols)
        total_w = pad_x * 2 + cols * col_w
        total_h = pad_y * 2 + rows * row_h
        for idx, it in enumerate(norm):
            r, c = divmod(idx, cols)
            x = pad_x + c * col_w
            cy = pad_y + r * row_h + row_h / 2.0
            nodes.append(_marker_svg(it["marker"], it["color"], x + 7, cy))
            label_html = html.escape(it["label"])
            val_span = f' <tspan fill="{sub}">{html.escape(it["value"])}</tspan>' if it["value"] else ""
            nodes.append(
                f'<text x="{x + 20}" y="{cy:g}" fill="{fg}" font-family="system-ui,sans-serif" '
                f'font-size="12.5" dominant-baseline="central">{label_html}{val_span}</text>'
            )

    safe_title = html.escape(title.strip() or "Chart Legend")
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total_w} {total_h}" '
        f'width="{total_w}" height="{total_h}" role="img" aria-label="{safe_title}">'
        f"<title>{safe_title}</title>"
        f'<rect x="0.5" y="0.5" width="{total_w - 1}" height="{total_h - 1}" rx="8" fill="{bg}" stroke="{border}"/>'
        + "".join(nodes)
        + "</svg>"
    )
    return {
        "plugin_id": PLUGIN_ID,
        "layout": layout,
        "theme": theme,
        "width": total_w,
        "height": total_h,
        "item_count": len(norm),
        "svg": svg,
    }


def render_html_legend(
    items: list[dict[str, Any]],
    layout: str = "wrapped",
    theme: str = "light",
) -> dict[str, Any]:
    """Render an accessible semantic HTML ul/li legend with inline SVG markers."""
    if layout not in SUPPORTED_LAYOUTS:
        raise ValueError(f"layout must be one of {SUPPORTED_LAYOUTS}, got {layout!r}")
    if theme not in {"light", "dark"}:
        raise ValueError("theme must be 'light' or 'dark'.")
    norm = _normalize_items(items)
    fg = "#e2e8f0" if theme == "dark" else "#1e293b"
    direction = "column" if layout == "vertical" else "row"
    wrap = "wrap" if layout == "wrapped" else "nowrap"
    li_parts: list[str] = []
    for it in norm:
        swatch = (
            f'<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">'
            f'{_marker_svg(it["marker"], it["color"], 7, 7, 9)}</svg>'
        )
        val_html = f' <span style="opacity:.72">{html.escape(it["value"])}</span>' if it["value"] else ""
        li_parts.append(
            f'<li style="display:flex;align-items:center;gap:6px;font-size:13px;color:{fg}">'
            f"{swatch}<span>{html.escape(it['label'])}{val_html}</span></li>"
        )
    snippet = (
        f'<ul role="list" style="list-style:none;margin:0;padding:0;display:flex;'
        f'flex-direction:{direction};flex-wrap:{wrap};gap:12px;font-family:system-ui,sans-serif">'
        + "".join(li_parts)
        + "</ul>"
    )
    return {"layout": layout, "theme": theme, "item_count": len(norm), "html": snippet}


def audit_legend_accessibility(
    items: list[dict[str, Any]],
    bg_color: str = "#ffffff",
    min_swatch_contrast: float = 3.0,
) -> dict[str, Any]:
    """Audit legend items for swatch visibility and duplicate color+marker encodings."""
    bg_hex = _validate_hex(bg_color)
    norm = _normalize_items(items)
    findings: list[dict[str, Any]] = []
    seen_pairs: dict[tuple[str, str], str] = {}
    seen_colors: dict[str, list[str]] = {}
    for it in norm:
        ratio = _contrast_ratio(it["color"], bg_hex)
        if ratio < min_swatch_contrast:
            findings.append({
                "severity": "warning",
                "code": "low_swatch_contrast",
                "label": it["label"],
                "color": it["color"],
                "contrast_ratio": ratio,
                "message": f"Swatch {it['color']} for '{it['label']}' has contrast {ratio}:1 (< {min_swatch_contrast}:1).",
            })
        pair = (it["color"], it["marker"])
        if pair in seen_pairs:
            findings.append({
                "severity": "error",
                "code": "duplicate_encoding",
                "labels": [seen_pairs[pair], it["label"]],
                "message": f"Duplicate color+marker ({it['color']}, {it['marker']}) used by '{seen_pairs[pair]}' and '{it['label']}'.",
            })
        else:
            seen_pairs[pair] = it["label"]
        seen_colors.setdefault(it["color"], []).append(it["label"])
    for color, labels in seen_colors.items():
        if len(labels) > 1:
            findings.append({
                "severity": "info",
                "code": "shared_color",
                "color": color,
                "labels": labels,
                "message": f"Color {color} shared across {labels}; ensure markers remain distinct.",
            })
    return {
        "passed": not any(f["severity"] == "error" for f in findings),
        "item_count": len(norm),
        "bg_color": bg_hex,
        "findings": findings,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for svg-chart-legend."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "render_svg_legend":
        return render_svg_legend(
            items=args["items"],
            layout=args.get("layout", "horizontal"),
            columns=int(args.get("columns", 3)),
            theme=args.get("theme", "light"),
            title=args.get("title", "Chart Legend"),
        )
    if name == "render_html_legend":
        return render_html_legend(
            items=args["items"],
            layout=args.get("layout", "wrapped"),
            theme=args.get("theme", "light"),
        )
    if name == "assign_distinct_markers":
        return assign_distinct_markers(labels=args["labels"], palette=args.get("palette"))
    if name == "audit_legend_accessibility":
        return audit_legend_accessibility(
            items=args["items"],
            bg_color=args.get("bg_color", "#ffffff"),
            min_swatch_contrast=float(args.get("min_swatch_contrast", 3.0)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Accessible SVG chart legend kit CLI")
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
