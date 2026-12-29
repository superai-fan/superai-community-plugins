"""Pure-stdlib zero-JS inline SVG spinner, dot, bar, pulse, and progress-ring generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-svg-loader-kit"

LOADER_PRESETS: dict[str, dict[str, Any]] = {
    "spinner": {
        "default_size": 32,
        "default_duration_ms": 900,
        "description": "Indeterminate rotating circular arc with subtle track.",
        "reduced_motion": "Stops rotation and keeps high-contrast static arc visible.",
    },
    "dots": {
        "default_size": 48,
        "default_duration_ms": 1100,
        "description": "Three bouncing horizontal indicator dots.",
        "reduced_motion": "Disables bounce and uses uniform steady opacity.",
    },
    "ring": {
        "default_size": 36,
        "default_duration_ms": 1400,
        "description": "Indeterminate stroke-dasharray breathing ring.",
        "reduced_motion": "Freezes stroke sweep at a balanced partial arc.",
    },
    "bars": {
        "default_size": 40,
        "default_duration_ms": 1000,
        "description": "Four vertical equalizer bars pulsing sequentially.",
        "reduced_motion": "Halts scaling and displays balanced mid-height bars.",
    },
    "pulse": {
        "default_size": 36,
        "default_duration_ms": 1300,
        "description": "Concentric expanding radar pulse circle.",
        "reduced_motion": "Replaces expanding animation with calm static double ring.",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_svg_loader",
        "description": "Generate a zero-JS inline SVG loader with accessible status label and reduced-motion CSS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": list(LOADER_PRESETS), "default": "spinner"},
                "size": {"type": "integer", "default": 36},
                "color": {"type": "string", "default": "#4f46e5"},
                "track_color": {"type": "string", "default": "#e2e8f0"},
                "duration_ms": {"type": "integer", "default": 1000},
                "label": {"type": "string", "default": "Loading"},
            },
        },
    },
    {
        "name": "generate_progress_ring",
        "description": "Generate a determinate 0-100% circular SVG progress ring with accessible progressbar attributes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "percent": {"type": "number", "default": 65.0},
                "size": {"type": "integer", "default": 64},
                "stroke_width": {"type": "number", "default": 6.0},
                "color": {"type": "string", "default": "#4f46e5"},
                "track_color": {"type": "string", "default": "#e2e8f0"},
                "show_label": {"type": "boolean", "default": True},
                "label": {"type": "string", "default": "Progress"},
            },
        },
    },
    {
        "name": "list_loader_presets",
        "description": "List supported zero-JS loader kinds, default timings, and reduced-motion fallbacks.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "generate_loader_gallery",
        "description": "Generate a standalone zero-CDN HTML preview gallery displaying all loader presets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "color": {"type": "string", "default": "#4f46e5"},
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
            },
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


def list_loader_presets() -> dict[str, Any]:
    """Return metadata for all built-in zero-JS loader styles."""
    return {
        "count": len(LOADER_PRESETS),
        "presets": [{"kind": k, **v} for k, v in LOADER_PRESETS.items()],
    }


def generate_svg_loader(
    kind: str = "spinner",
    size: int = 36,
    color: str = "#4f46e5",
    track_color: str = "#e2e8f0",
    duration_ms: int = 1000,
    label: str = "Loading",
) -> dict[str, Any]:
    """Generate a zero-JS inline SVG loader and accompanying reduced-motion CSS."""
    key = kind.strip().lower()
    if key not in LOADER_PRESETS:
        raise ValueError(f"Unsupported loader kind {kind!r}; choose from {sorted(LOADER_PRESETS)}.")
    if size < 16 or size > 256:
        raise ValueError("size must be between 16 and 256.")
    if duration_ms < 200 or duration_ms > 10000:
        raise ValueError("duration_ms must be between 200 and 10000.")
    fg = _validate_hex(color)
    track = _validate_hex(track_color)
    safe_label = html.escape(label.strip() or "Loading")
    dur = f"{round(duration_ms / 1000.0, 2)}s"

    if key == "spinner":
        svg = (
            f'<svg class="sai-loader sai-spinner" xmlns="http://www.w3.org/2000/svg" '
            f'viewBox="0 0 36 36" width="{size}" height="{size}" role="status" aria-label="{safe_label}">'
            f"<title>{safe_label}</title>"
            f'<circle cx="18" cy="18" r="14" fill="none" stroke="{track}" stroke-width="4"/>'
            f'<path d="M18 4a14 14 0 0 1 14 14" fill="none" stroke="{fg}" stroke-width="4" stroke-linecap="round"/>'
            f"</svg>"
        )
        css = (
            f".sai-spinner {{ animation: sai-spin {dur} linear infinite; }}\n"
            "@keyframes sai-spin { to { transform: rotate(360deg); } }\n"
            "@media (prefers-reduced-motion: reduce) { .sai-spinner { animation: none; opacity: 0.9; } }"
        )
    elif key == "dots":
        w = int(round(size * 1.4))
        h = max(16, int(round(size * 0.45)))
        svg = (
            f'<svg class="sai-loader sai-dots" xmlns="http://www.w3.org/2000/svg" '
            f'viewBox="0 0 56 20" width="{w}" height="{h}" role="status" aria-label="{safe_label}">'
            f"<title>{safe_label}</title>"
            f'<circle class="sai-dot sai-d1" cx="10" cy="10" r="5" fill="{fg}"/>'
            f'<circle class="sai-dot sai-d2" cx="28" cy="10" r="5" fill="{fg}"/>'
            f'<circle class="sai-dot sai-d3" cx="46" cy="10" r="5" fill="{fg}"/>'
            f"</svg>"
        )
        css = (
            f".sai-dot {{ animation: sai-bounce {dur} ease-in-out infinite; }}\n"
            ".sai-d2 { animation-delay: 0.16s; }\n"
            ".sai-d3 { animation-delay: 0.32s; }\n"
            "@keyframes sai-bounce { 0%, 80%, 100% { opacity: 0.35; transform: translateY(0); } 40% { opacity: 1; transform: translateY(-4px); } }\n"
            "@media (prefers-reduced-motion: reduce) { .sai-dot { animation: none; opacity: 0.85; } }"
        )
    elif key == "ring":
        svg = (
            f'<svg class="sai-loader sai-ring" xmlns="http://www.w3.org/2000/svg" '
            f'viewBox="0 0 40 40" width="{size}" height="{size}" role="status" aria-label="{safe_label}">'
            f"<title>{safe_label}</title>"
            f'<circle cx="20" cy="20" r="15" fill="none" stroke="{track}" stroke-width="3.5"/>'
            f'<circle class="sai-ring-arc" cx="20" cy="20" r="15" fill="none" stroke="{fg}" '
            f'stroke-width="3.5" stroke-linecap="round" stroke-dasharray="48 94"/>'
            f"</svg>"
        )
        css = (
            f".sai-ring-arc {{ transform-origin: 20px 20px; animation: sai-dash {dur} ease-in-out infinite; }}\n"
            "@keyframes sai-dash { 0% { stroke-dashoffset: 0; transform: rotate(0deg); } 50% { stroke-dashoffset: -45; transform: rotate(180deg); } 100% { stroke-dashoffset: -94; transform: rotate(360deg); } }\n"
            "@media (prefers-reduced-motion: reduce) { .sai-ring-arc { animation: none; stroke-dashoffset: -12; } }"
        )
    elif key == "bars":
        svg = (
            f'<svg class="sai-loader sai-bars" xmlns="http://www.w3.org/2000/svg" '
            f'viewBox="0 0 40 32" width="{size}" height="{int(round(size * 0.8))}" role="status" aria-label="{safe_label}">'
            f"<title>{safe_label}</title>"
            f'<rect class="sai-bar sai-b1" x="4" y="6" width="5" height="20" rx="2.5" fill="{fg}"/>'
            f'<rect class="sai-bar sai-b2" x="13" y="6" width="5" height="20" rx="2.5" fill="{fg}"/>'
            f'<rect class="sai-bar sai-b3" x="22" y="6" width="5" height="20" rx="2.5" fill="{fg}"/>'
            f'<rect class="sai-bar sai-b4" x="31" y="6" width="5" height="20" rx="2.5" fill="{fg}"/>'
            f"</svg>"
        )
        css = (
            f".sai-bar {{ transform-origin: center; animation: sai-bar {dur} ease-in-out infinite; }}\n"
            ".sai-b2 { animation-delay: 0.12s; } .sai-b3 { animation-delay: 0.24s; } .sai-b4 { animation-delay: 0.36s; }\n"
            "@keyframes sai-bar { 0%, 100% { transform: scaleY(0.45); opacity: 0.55; } 50% { transform: scaleY(1); opacity: 1; } }\n"
            "@media (prefers-reduced-motion: reduce) { .sai-bar { animation: none; opacity: 0.85; } }"
        )
    else:
        svg = (
            f'<svg class="sai-loader sai-pulse" xmlns="http://www.w3.org/2000/svg" '
            f'viewBox="0 0 40 40" width="{size}" height="{size}" role="status" aria-label="{safe_label}">'
            f"<title>{safe_label}</title>"
            f'<circle class="sai-pulse-wave" cx="20" cy="20" r="8" fill="none" stroke="{fg}" stroke-width="3"/>'
            f'<circle cx="20" cy="20" r="6" fill="{fg}"/>'
            f"</svg>"
        )
        css = (
            f".sai-pulse-wave {{ transform-origin: 20px 20px; animation: sai-pulse {dur} ease-out infinite; }}\n"
            "@keyframes sai-pulse { 0% { transform: scale(1); opacity: 0.9; } 100% { transform: scale(2.2); opacity: 0; } }\n"
            "@media (prefers-reduced-motion: reduce) { .sai-pulse-wave { animation: none; transform: scale(1.6); opacity: 0.45; } }"
        )

    return {
        "plugin_id": PLUGIN_ID,
        "kind": key,
        "size": size,
        "color": fg,
        "duration_ms": duration_ms,
        "honors_reduced_motion": True,
        "svg": svg,
        "css": css,
    }


def generate_progress_ring(
    percent: float = 65.0,
    size: int = 64,
    stroke_width: float = 6.0,
    color: str = "#4f46e5",
    track_color: str = "#e2e8f0",
    show_label: bool = True,
    label: str = "Progress",
) -> dict[str, Any]:
    """Generate a determinate circular SVG progress ring."""
    if not (0.0 <= percent <= 100.0):
        raise ValueError("percent must be between 0 and 100.")
    if size < 24 or size > 512:
        raise ValueError("size must be between 24 and 512.")
    if stroke_width < 1.0 or stroke_width >= size / 2.0:
        raise ValueError("stroke_width must be >= 1 and < size / 2.")
    fg = _validate_hex(color)
    track = _validate_hex(track_color)
    radius = (size - stroke_width) / 2.0
    circumference = 2.0 * math.pi * radius
    offset = circumference * (1.0 - percent / 100.0)
    center = size / 2.0
    safe_label = html.escape(label.strip() or "Progress")
    pct_int = int(round(percent))
    text_el = ""
    if show_label:
        font_sz = max(9.0, round(size * 0.23, 1))
        text_el = (
            f'<text x="50%" y="50%" fill="{fg}" font-family="system-ui,sans-serif" '
            f'font-size="{font_sz:g}" font-weight="600" text-anchor="middle" '
            f'dominant-baseline="central">{pct_int}%</text>'
        )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
        f'width="{size}" height="{size}" role="progressbar" aria-label="{safe_label}" '
        f'aria-valuemin="0" aria-valuemax="100" aria-valuenow="{pct_int}">'
        f"<title>{safe_label}: {pct_int}%</title>"
        f'<circle cx="{center:g}" cy="{center:g}" r="{radius:.2f}" fill="none" stroke="{track}" stroke-width="{stroke_width:g}"/>'
        f'<circle cx="{center:g}" cy="{center:g}" r="{radius:.2f}" fill="none" stroke="{fg}" stroke-width="{stroke_width:g}" '
        f'stroke-linecap="round" stroke-dasharray="{circumference:.2f}" stroke-dashoffset="{offset:.2f}" '
        f'transform="rotate(-90 {center:g} {center:g})"/>'
        f"{text_el}</svg>"
    )
    return {
        "percent": round(percent, 2),
        "circumference": round(circumference, 2),
        "dashoffset": round(offset, 2),
        "svg": svg,
    }


def generate_loader_gallery(color: str = "#4f46e5", theme: str = "light") -> dict[str, Any]:
    """Build a standalone zero-CDN HTML gallery showing all zero-JS loaders."""
    if theme not in {"light", "dark"}:
        raise ValueError("theme must be 'light' or 'dark'.")
    fg = _validate_hex(color)
    bg = "#0f172a" if theme == "dark" else "#f8fafc"
    card = "#1e293b" if theme == "dark" else "#ffffff"
    ink = "#e2e8f0" if theme == "dark" else "#0f172a"
    styles: list[str] = []
    items_html: list[str] = []
    for kind in LOADER_PRESETS:
        item = generate_svg_loader(kind=kind, color=fg)
        styles.append(item["css"])
        items_html.append(
            f'<div style="background:{card};border-radius:10px;padding:18px;display:flex;flex-direction:column;'
            f'align-items:center;gap:10px;min-width:120px">{item["svg"]}'
            f'<span style="font-size:12px;color:{ink}">{kind}</span></div>'
        )
    ring = generate_progress_ring(percent=72, color=fg)
    items_html.append(
        f'<div style="background:{card};border-radius:10px;padding:18px;display:flex;flex-direction:column;'
        f'align-items:center;gap:10px;min-width:120px">{ring["svg"]}'
        f'<span style="font-size:12px;color:{ink}">progress-ring</span></div>'
    )
    doc = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        "<title>SVG Loader Kit Gallery</title>"
        f"<style>body{{margin:0;padding:24px;font-family:system-ui,sans-serif;background:{bg};color:{ink}}}"
        + "\n".join(styles)
        + "</style></head>"
        '<body style="display:flex;flex-wrap:wrap;gap:16px">'
        + "".join(items_html)
        + "</body></html>"
    )
    return {"count": len(LOADER_PRESETS) + 1, "theme": theme, "html": doc}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for svg-loader-kit."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "generate_svg_loader":
        return generate_svg_loader(
            kind=args.get("kind", "spinner"),
            size=int(args.get("size", 36)),
            color=args.get("color", "#4f46e5"),
            track_color=args.get("track_color", "#e2e8f0"),
            duration_ms=int(args.get("duration_ms", 1000)),
            label=args.get("label", "Loading"),
        )
    if name == "generate_progress_ring":
        return generate_progress_ring(
            percent=float(args.get("percent", 65.0)),
            size=int(args.get("size", 64)),
            stroke_width=float(args.get("stroke_width", 6.0)),
            color=args.get("color", "#4f46e5"),
            track_color=args.get("track_color", "#e2e8f0"),
            show_label=bool(args.get("show_label", True)),
            label=args.get("label", "Progress"),
        )
    if name == "list_loader_presets":
        return list_loader_presets()
    if name == "generate_loader_gallery":
        return generate_loader_gallery(
            color=args.get("color", "#4f46e5"),
            theme=args.get("theme", "light"),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Zero-JS SVG loader kit CLI")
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
