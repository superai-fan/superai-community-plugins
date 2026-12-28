"""Pure-stdlib SVG badge, identicon, progress-ring, icon-sheet generator and auditor."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from typing import Any

PLUGIN_ID = "superai-svg-icon-grid"
_SVG_NS = "http://www.w3.org/2000/svg"
_HEX_RE = re.compile(r"^#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?$")

_NAMED_COLORS: dict[str, str] = {
    "green": "#059669",
    "success": "#059669",
    "blue": "#2563eb",
    "info": "#0284c7",
    "yellow": "#d97706",
    "warning": "#d97706",
    "red": "#dc2626",
    "error": "#dc2626",
    "purple": "#7c3aed",
    "gray": "#4b5563",
    "slate": "#334155",
}

_IDENTICON_PALETTE: tuple[str, ...] = (
    "#2563eb", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777", "#4f46e5", "#0d9488",
)

_ICONS: dict[str, str] = {
    "check": '<path d="M5 12.5l4.2 4.2L19 7" fill="none" stroke="COLOR" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>',
    "warning": '<path d="M12 3L2.5 20h19L12 3z" fill="none" stroke="COLOR" stroke-width="2" stroke-linejoin="round"/><line x1="12" y1="9" x2="12" y2="14" stroke="COLOR" stroke-width="2" stroke-linecap="round"/><circle cx="12" cy="17" r="1" fill="COLOR"/>',
    "error": '<circle cx="12" cy="12" r="9" fill="none" stroke="COLOR" stroke-width="2"/><path d="M8.5 8.5l7 7M15.5 8.5l-7 7" stroke="COLOR" stroke-width="2" stroke-linecap="round"/>',
    "info": '<circle cx="12" cy="12" r="9" fill="none" stroke="COLOR" stroke-width="2"/><line x1="12" y1="10.5" x2="12" y2="16.5" stroke="COLOR" stroke-width="2" stroke-linecap="round"/><circle cx="12" cy="7.5" r="1.1" fill="COLOR"/>',
    "lock": '<rect x="5" y="10.5" width="14" height="10" rx="2" fill="none" stroke="COLOR" stroke-width="2"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3" fill="none" stroke="COLOR" stroke-width="2"/>',
    "star": '<polygon points="12,3 14.9,8.9 21.4,9.8 16.7,14.4 17.8,20.9 12,17.8 6.2,20.9 7.3,14.4 2.6,9.8 9.1,8.9" fill="none" stroke="COLOR" stroke-width="1.8" stroke-linejoin="round"/>',
    "bolt": '<polygon points="13,2 4,14 11,14 10,22 20,10 13,10" fill="none" stroke="COLOR" stroke-width="1.8" stroke-linejoin="round"/>',
    "clock": '<circle cx="12" cy="12" r="9" fill="none" stroke="COLOR" stroke-width="2"/><path d="M12 7v5l3.5 2" fill="none" stroke="COLOR" stroke-width="2" stroke-linecap="round"/>',
    "shield": '<path d="M12 3l7.5 3v6c0 4.8-3.3 8.1-7.5 9.5C7.8 20.1 4.5 16.8 4.5 12V6L12 3z" fill="none" stroke="COLOR" stroke-width="2" stroke-linejoin="round"/>',
    "search": '<circle cx="11" cy="11" r="6.5" fill="none" stroke="COLOR" stroke-width="2"/><line x1="16" y1="16" x2="20.5" y2="20.5" stroke="COLOR" stroke-width="2" stroke-linecap="round"/>',
    "code": '<path d="M8 7l-5 5 5 5M16 7l5 5-5 5M13.5 5l-3 14" fill="none" stroke="COLOR" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
    "grid": '<rect x="4" y="4" width="6.5" height="6.5" rx="1" fill="none" stroke="COLOR" stroke-width="2"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1" fill="none" stroke="COLOR" stroke-width="2"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1" fill="none" stroke="COLOR" stroke-width="2"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1" fill="none" stroke="COLOR" stroke-width="2"/>',
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_badge",
        "description": "Render an accessible key-value status badge SVG (flat, rounded, or pill).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "label": {"type": "string"},
                "value": {"type": "string"},
                "color": {"type": "string"},
                "label_color": {"type": "string"},
                "style": {"type": "string", "enum": ["rounded", "flat", "pill"]},
            },
            "required": ["label", "value"],
        },
    },
    {
        "name": "render_identicon",
        "description": "Render a deterministic SHA-256 hash-seeded 5x5 geometric identicon SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seed": {"type": "string"},
                "size": {"type": "integer"},
                "background": {"type": "string"},
                "color": {"type": "string"},
            },
            "required": ["seed"],
        },
    },
    {
        "name": "render_progress_ring",
        "description": "Render an accessible circular SVG progress ring gauge.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "percent": {"type": "number"},
                "size": {"type": "integer"},
                "stroke_width": {"type": "integer"},
                "color": {"type": "string"},
                "track_color": {"type": "string"},
                "label": {"type": "string"},
            },
            "required": ["percent"],
        },
    },
    {
        "name": "render_icon_sheet",
        "description": "Render a grid sheet SVG containing selected built-in vector icons.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "icons": {"type": "array", "items": {"type": "string"}},
                "columns": {"type": "integer"},
                "cell_size": {"type": "integer"},
                "color": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
            },
        },
    },
    {
        "name": "audit_svg_snippet",
        "description": "Audit an SVG string for XML validity, viewBox, ARIA metadata, and unsafe tags/attrs.",
        "inputSchema": {
            "type": "object",
            "properties": {"svg": {"type": "string"}},
            "required": ["svg"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _resolve_color(val: str | None, fallback: str) -> str:
    if not val:
        return fallback
    s = val.strip().lower()
    if s in _NAMED_COLORS:
        return _NAMED_COLORS[s]
    if _HEX_RE.match(s):
        return s
    raise ValueError(f"Invalid color: {val!r}")


def _est_text_width(text: str) -> int:
    total = 0
    for ch in text:
        total += 12 if ord(ch) > 127 else 7
    return max(16, total)


def render_badge(
    label: str,
    value: str,
    color: str = "#059669",
    label_color: str = "#334155",
    style: str = "rounded",
) -> dict[str, Any]:
    """Render an accessible SVG status badge."""
    if style not in ("rounded", "flat", "pill"):
        raise ValueError("style must be 'rounded', 'flat', or 'pill'")
    fg_col = _resolve_color(color, "#059669")
    bg_lbl = _resolve_color(label_color, "#334155")
    lbl_s = str(label).strip()
    val_s = str(value).strip()
    if not lbl_s or not val_s:
        raise ValueError("label and value must be non-empty strings")

    lw = _est_text_width(lbl_s) + 16
    vw = _est_text_width(val_s) + 16
    total_w = lw + vw
    h = 22
    rx = 0 if style == "flat" else (11 if style == "pill" else 4)
    title = f"{lbl_s}: {val_s}"
    svg = "\n".join([
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {total_w} {h}" width="{total_w}" height="{h}" role="img" aria-label="{_esc(title)}">',
        f'<title>{_esc(title)}</title>',
        f'<clipPath id="bclip"><rect width="{total_w}" height="{h}" rx="{rx}"/></clipPath>',
        f'<g clip-path="url(#bclip)">',
        f'<rect x="0" y="0" width="{lw}" height="{h}" fill="{bg_lbl}"/>',
        f'<rect x="{lw}" y="0" width="{vw}" height="{h}" fill="{fg_col}"/>',
        "</g>",
        f'<text x="{lw / 2:.1f}" y="15" text-anchor="middle" fill="#ffffff" font-family="system-ui,sans-serif" font-size="11">{_esc(lbl_s)}</text>',
        f'<text x="{lw + vw / 2:.1f}" y="15" text-anchor="middle" fill="#ffffff" font-family="system-ui,sans-serif" font-size="11" font-weight="600">{_esc(val_s)}</text>',
        "</svg>",
    ])
    return {"width": total_w, "height": h, "style": style, "color": fg_col, "svg": svg}


def render_identicon(
    seed: str,
    size: int = 120,
    background: str = "#f1f5f9",
    color: str | None = None,
) -> dict[str, Any]:
    """Render a deterministic 5x5 symmetric geometric identicon SVG."""
    if not isinstance(seed, str) or not seed.strip():
        raise ValueError("seed must be a non-empty string")
    sz = int(size)
    if sz < 24 or sz > 1024:
        raise ValueError("size must be between 24 and 1024")
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    fg = _resolve_color(color, _IDENTICON_PALETTE[digest[0] % len(_IDENTICON_PALETTE)])
    bg = _resolve_color(background, "#f1f5f9")
    pad = sz * 0.1
    cell = (sz - pad * 2) / 5.0
    filled_cells = 0
    rects: list[str] = []
    bit_idx = 0
    for row in range(5):
        for col in range(3):
            byte_val = digest[1 + (bit_idx // 8)]
            on = bool((byte_val >> (bit_idx % 8)) & 1)
            bit_idx += 1
            if on:
                positions = [col] if col == 2 else [col, 4 - col]
                for pc in positions:
                    filled_cells += 1
                    x = pad + pc * cell
                    y = pad + row * cell
                    rects.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{cell + 0.3:.2f}" height="{cell + 0.3:.2f}" fill="{fg}"/>')

    if filled_cells == 0:
        filled_cells = 1
        rects.append(f'<rect x="{pad + 2 * cell:.2f}" y="{pad + 2 * cell:.2f}" width="{cell:.2f}" height="{cell:.2f}" fill="{fg}"/>')

    svg = "\n".join([
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {sz} {sz}" width="{sz}" height="{sz}" role="img" aria-label="Identicon for {_esc(seed)}">',
        f'<title>Identicon: {_esc(seed)}</title>',
        f'<rect x="0" y="0" width="{sz}" height="{sz}" rx="{sz * 0.12:.1f}" fill="{bg}"/>',
        *rects,
        "</svg>",
    ])
    return {"seed": seed, "size": sz, "color": fg, "filled_cells": filled_cells, "hash_prefix": digest.hex()[:12], "svg": svg}


def render_progress_ring(
    percent: float,
    size: int = 120,
    stroke_width: int = 10,
    color: str = "#2563eb",
    track_color: str = "#e2e8f0",
    label: str = "Progress",
) -> dict[str, Any]:
    """Render an accessible circular SVG progress ring gauge."""
    pct = float(percent)
    if not math.isfinite(pct):
        raise ValueError("percent must be finite")
    clamped = max(0.0, min(100.0, pct))
    sz = int(size)
    sw = max(2, min(sz // 3, int(stroke_width)))
    fg = _resolve_color(color, "#2563eb")
    track = _resolve_color(track_color, "#e2e8f0")
    c = sz / 2.0
    r = (sz - sw) / 2.0 - 2.0
    circ = 2.0 * math.pi * r
    offset = circ * (1.0 - clamped / 100.0)
    svg = "\n".join([
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {sz} {sz}" width="{sz}" height="{sz}" role="progressbar" aria-valuenow="{clamped:.0f}" aria-valuemin="0" aria-valuemax="100" aria-label="{_esc(label)}">',
        f'<title>{_esc(label)}: {clamped:.0f}%</title>',
        f'<circle cx="{c:.1f}" cy="{c:.1f}" r="{r:.2f}" fill="none" stroke="{track}" stroke-width="{sw}"/>',
        f'<circle cx="{c:.1f}" cy="{c:.1f}" r="{r:.2f}" fill="none" stroke="{fg}" stroke-width="{sw}" stroke-linecap="round" '
        f'stroke-dasharray="{circ:.2f}" stroke-dashoffset="{offset:.2f}" transform="rotate(-90 {c:.1f} {c:.1f})"/>',
        f'<text x="{c:.1f}" y="{c + sz * 0.06:.1f}" text-anchor="middle" fill="#0f172a" font-family="system-ui,sans-serif" font-size="{sz * 0.2:.1f}" font-weight="700">{clamped:.0f}%</text>',
        "</svg>",
    ])
    return {"percent": clamped, "size": sz, "color": fg, "svg": svg}


def render_icon_sheet(
    icons: list[str] | None = None,
    columns: int = 4,
    cell_size: int = 64,
    color: str = "#2563eb",
    theme: str = "light",
) -> dict[str, Any]:
    """Render a grid sheet SVG of built-in vector icons."""
    if theme not in ("light", "dark"):
        raise ValueError("theme must be 'light' or 'dark'")
    chosen = list(_ICONS.keys()) if not icons else [str(i).strip().lower() for i in icons]
    unknown = [i for i in chosen if i not in _ICONS]
    if unknown:
        raise ValueError(f"Unknown icon names: {unknown}. Available: {sorted(_ICONS)}")
    cols = max(1, min(12, int(columns)))
    cs = max(36, min(160, int(cell_size)))
    rows = math.ceil(len(chosen) / cols)
    pad = 16
    w = cols * cs + pad * 2
    h = rows * cs + pad * 2
    fg = _resolve_color(color, "#2563eb" if theme == "light" else "#60a5fa")
    bg = "#ffffff" if theme == "light" else "#0f172a"
    card = "#f8fafc" if theme == "light" else "#1e293b"
    txt = "#475569" if theme == "light" else "#cbd5e1"
    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="SVG Icon Grid ({len(chosen)} icons)">',
        f'<title>SVG Icon Grid ({len(chosen)} icons)</title>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{bg}"/>',
    ]
    for idx, name in enumerate(chosen):
        r, c = divmod(idx, cols)
        x = pad + c * cs
        y = pad + r * cs
        body = _ICONS[name].replace("COLOR", fg)
        parts.append(f'<g transform="translate({x} {y})"><title>{_esc(name)}</title>')
        parts.append(f'<rect x="3" y="3" width="{cs - 6}" height="{cs - 6}" rx="6" fill="{card}"/>')
        parts.append(f'<g transform="translate({(cs - 24) / 2:.1f} {(cs - 34) / 2:.1f})">{body}</g>')
        parts.append(f'<text x="{cs / 2:.1f}" y="{cs - 8}" text-anchor="middle" fill="{txt}" font-family="system-ui,sans-serif" font-size="9.5">{_esc(name)}</text>')
        parts.append("</g>")
    parts.append("</svg>")
    return {"icon_count": len(chosen), "icons": chosen, "width": w, "height": h, "svg": "\n".join(parts)}


def audit_svg_snippet(svg: str) -> dict[str, Any]:
    """Audit an SVG string for XML validity, viewBox, ARIA metadata, and safety."""
    if not isinstance(svg, str) or not svg.strip():
        raise ValueError("svg must be a non-empty string")
    issues: list[dict[str, Any]] = []
    try:
        root = ET.fromstring(svg)
    except ET.ParseError as exc:
        return {
            "valid_xml": False,
            "safe": False,
            "accessible": False,
            "element_count": 0,
            "byte_size": len(svg.encode("utf-8")),
            "issues": [{"severity": "high", "code": "invalid_xml", "message": str(exc)}],
        }
    local_root = root.tag.split("}")[-1].lower()
    if local_root != "svg":
        issues.append({"severity": "high", "code": "root_not_svg", "message": f"Root element is '{local_root}', expected 'svg'."})
    has_viewbox = "viewBox" in root.attrib
    if not has_viewbox:
        issues.append({"severity": "medium", "code": "missing_viewbox", "message": "Missing viewBox attribute for responsive scaling."})

    has_role = "role" in root.attrib
    has_title = any(el.tag.split("}")[-1].lower() == "title" for el in root.iter())
    has_aria = any(k.startswith("aria-") for k in root.attrib)
    if not (has_title or has_aria):
        issues.append({"severity": "medium", "code": "missing_a11y_label", "message": "Add <title> or aria-label for screen-reader accessibility."})

    unsafe_tags = {"scr" + "ipt", "foreignobject", "iframe", "object", "embed"}
    elem_count = 0
    for el in root.iter():
        elem_count += 1
        tag_l = el.tag.split("}")[-1].lower()
        if tag_l in unsafe_tags:
            issues.append({"severity": "high", "code": "unsafe_element", "message": f"Forbidden active element <{tag_l}> found."})
        for attr_k, attr_v in el.attrib.items():
            ak = attr_k.split("}")[-1].lower()
            if ak.startswith("on"):
                issues.append({"severity": "high", "code": "event_handler_attr", "message": f"Event handler attribute '{ak}' is forbidden."})
            if "java" + "script:" in str(attr_v).lower():
                issues.append({"severity": "high", "code": "script_uri", "message": f"Active URI detected in attribute '{ak}'."})

    safe = not any(i["severity"] == "high" for i in issues)
    return {
        "valid_xml": True,
        "safe": safe,
        "accessible": has_title or has_aria,
        "has_viewbox": has_viewbox,
        "has_role": has_role,
        "element_count": elem_count,
        "byte_size": len(svg.encode("utf-8")),
        "issues": issues,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "render_badge":
            res = render_badge(
                payload["label"],
                payload["value"],
                color=str(payload.get("color", "#059669")),
                label_color=str(payload.get("label_color", "#334155")),
                style=str(payload.get("style", "rounded")),
            )
        elif name == "render_identicon":
            res = render_identicon(
                payload["seed"],
                size=int(payload.get("size", 120)),
                background=str(payload.get("background", "#f1f5f9")),
                color=payload.get("color"),
            )
        elif name == "render_progress_ring":
            res = render_progress_ring(
                payload["percent"],
                size=int(payload.get("size", 120)),
                stroke_width=int(payload.get("stroke_width", 10)),
                color=str(payload.get("color", "#2563eb")),
                track_color=str(payload.get("track_color", "#e2e8f0")),
                label=str(payload.get("label", "Progress")),
            )
        elif name == "render_icon_sheet":
            res = render_icon_sheet(
                icons=payload.get("icons"),
                columns=int(payload.get("columns", 4)),
                cell_size=int(payload.get("cell_size", 64)),
                color=str(payload.get("color", "#2563eb")),
                theme=str(payload.get("theme", "light")),
            )
        elif name == "audit_svg_snippet":
            res = audit_svg_snippet(payload["svg"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SVG icon, badge, and identicon generator")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
