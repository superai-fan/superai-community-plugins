"""Mono Minimal Theme — high-contrast monochrome design-token theme pack."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-mono-minimal-theme"

HEX_RE = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")

PRESETS: dict[str, dict[str, dict[str, str]]] = {
    "pure": {
        "light": {
            "bg-canvas": "#FFFFFF",
            "bg-surface": "#F7F7F7",
            "bg-elevated": "#EEEEEE",
            "fg-primary": "#000000",
            "fg-secondary": "#333333",
            "fg-muted": "#595959",
            "border-subtle": "#D4D4D4",
            "border-strong": "#000000",
            "accent-bg": "#000000",
            "accent-fg": "#FFFFFF",
            "focus-ring": "#000000",
        },
        "dark": {
            "bg-canvas": "#000000",
            "bg-surface": "#111111",
            "bg-elevated": "#1C1C1C",
            "fg-primary": "#FFFFFF",
            "fg-secondary": "#D4D4D4",
            "fg-muted": "#A3A3A3",
            "border-subtle": "#333333",
            "border-strong": "#FFFFFF",
            "accent-bg": "#FFFFFF",
            "accent-fg": "#000000",
            "focus-ring": "#FFFFFF",
        },
    },
    "soft": {
        "light": {
            "bg-canvas": "#FAFAFA",
            "bg-surface": "#F2F2F0",
            "bg-elevated": "#E8E8E4",
            "fg-primary": "#141414",
            "fg-secondary": "#3D3D3A",
            "fg-muted": "#5E5E59",
            "border-subtle": "#CFCFC9",
            "border-strong": "#262624",
            "accent-bg": "#1A1A18",
            "accent-fg": "#FAFAFA",
            "focus-ring": "#1A1A18",
        },
        "dark": {
            "bg-canvas": "#121211",
            "bg-surface": "#1B1B19",
            "bg-elevated": "#252522",
            "fg-primary": "#F4F4F0",
            "fg-secondary": "#CFCFC8",
            "fg-muted": "#A1A19A",
            "border-subtle": "#3A3A35",
            "border-strong": "#E5E5DF",
            "accent-bg": "#F0F0EB",
            "accent-fg": "#121211",
            "focus-ring": "#F0F0EB",
        },
    },
    "swiss": {
        "light": {
            "bg-canvas": "#F5F5F5",
            "bg-surface": "#FFFFFF",
            "bg-elevated": "#EAEAEA",
            "fg-primary": "#0D0D0D",
            "fg-secondary": "#2E2E2E",
            "fg-muted": "#525252",
            "border-subtle": "#C7C7C7",
            "border-strong": "#0D0D0D",
            "accent-bg": "#1F1F1F",
            "accent-fg": "#FFFFFF",
            "focus-ring": "#0D0D0D",
        },
        "dark": {
            "bg-canvas": "#0B0B0B",
            "bg-surface": "#161616",
            "bg-elevated": "#222222",
            "fg-primary": "#F7F7F7",
            "fg-secondary": "#D1D1D1",
            "fg-muted": "#9E9E9E",
            "border-subtle": "#363636",
            "border-strong": "#F7F7F7",
            "accent-bg": "#EBEBEB",
            "accent-fg": "#0B0B0B",
            "focus-ring": "#F7F7F7",
        },
    },
}

DENSITY_SCALES: dict[str, dict[str, str]] = {
    "compact": {"space-unit": "0.2rem", "space-card": "0.75rem", "control-height": "2rem"},
    "default": {"space-unit": "0.25rem", "space-card": "1.25rem", "control-height": "2.5rem"},
    "airy": {"space-unit": "0.35rem", "space-card": "1.75rem", "control-height": "2.875rem"},
}

RADIUS_SCALES: dict[str, dict[str, str]] = {
    "sharp": {"radius-sm": "0px", "radius-md": "0px", "radius-lg": "2px"},
    "subtle": {"radius-sm": "4px", "radius-md": "6px", "radius-lg": "10px"},
    "pill": {"radius-sm": "8px", "radius-md": "16px", "radius-lg": "9999px"},
}

CONTRAST_PAIRS: tuple[tuple[str, str, str], ...] = (
    ("fg-primary", "bg-canvas", "Primary text on canvas"),
    ("fg-secondary", "bg-canvas", "Secondary text on canvas"),
    ("fg-muted", "bg-canvas", "Muted text on canvas"),
    ("fg-primary", "bg-surface", "Primary text on surface"),
    ("fg-muted", "bg-surface", "Muted text on surface"),
    ("accent-fg", "accent-bg", "Accent foreground on accent"),
    ("border-strong", "bg-canvas", "Strong border on canvas"),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_mono_theme",
        "description": "Generate high-contrast monochrome light/dark design tokens and CSS custom properties.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": ["pure", "soft", "swiss"], "default": "soft"},
                "density": {"type": "string", "enum": ["compact", "default", "airy"], "default": "default"},
                "radius": {"type": "string", "enum": ["sharp", "subtle", "pill"], "default": "subtle"},
                "prefix": {"type": "string", "default": "mono"},
            },
        },
    },
    {
        "name": "audit_mono_contrast",
        "description": "Compute WCAG 2.1 contrast ratios and AA/AAA grades for a monochrome preset.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": ["pure", "soft", "swiss"], "default": "soft"},
                "min_ratio": {"type": "number", "default": 4.5},
            },
        },
    },
    {
        "name": "render_mono_preview",
        "description": "Render a self-contained light/dark monochrome preview HTML document with inline CSS only.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": ["pure", "soft", "swiss"], "default": "soft"},
                "title": {"type": "string", "default": "Mono Minimal Preview"},
            },
        },
    },
]


def _normalize_hex(value: str) -> str:
    match = HEX_RE.match(value.strip())
    if not match:
        raise ValueError(f"Invalid hex color: {value!r}")
    raw = match.group(1).upper()
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    return f"#{raw}"


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    norm = _normalize_hex(value)
    return int(norm[1:3], 16), int(norm[3:5], 16), int(norm[5:7], 16)


def relative_luminance(hex_color: str) -> float:
    """Compute WCAG 2.1 relative luminance in [0.0, 1.0]."""
    channels: list[float] = []
    for c in _hex_to_rgb(hex_color):
        s = c / 255.0
        channels.append(s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(fg: str, bg: str) -> float:
    """Compute WCAG 2.1 contrast ratio in [1.0, 21.0]."""
    l1 = relative_luminance(fg)
    l2 = relative_luminance(bg)
    lighter, darker = (l1, l2) if l1 >= l2 else (l2, l1)
    return round((lighter + 0.05) / (darker + 0.05), 2)


def _grade(ratio: float) -> str:
    if ratio >= 7.0:
        return "AAA"
    if ratio >= 4.5:
        return "AA"
    if ratio >= 3.0:
        return "AA-Large"
    return "FAIL"


def _sanitize_prefix(prefix: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9-]", "", prefix.strip().lower()).strip("-")
    if not cleaned:
        raise ValueError("prefix must contain at least one alphanumeric character")
    return cleaned


def _format_css(
    light: dict[str, str],
    dark: dict[str, str],
    layout: dict[str, str],
    prefix: str,
) -> str:
    lines = [":root {"]
    for key, val in {**light, **layout}.items():
        lines.append(f"  --{prefix}-{key}: {val};")
    lines.append("}")
    lines.append("")
    lines.append('@media (prefers-color-scheme: dark) {')
    lines.append("  :root {")
    for key, val in dark.items():
        lines.append(f"    --{prefix}-{key}: {val};")
    lines.append("  }")
    lines.append("}")
    lines.append("")
    lines.append('[data-theme="dark"] {')
    for key, val in dark.items():
        lines.append(f"  --{prefix}-{key}: {val};")
    lines.append("}")
    return "\n".join(lines)


def generate_mono_theme(
    preset: str = "soft",
    density: str = "default",
    radius: str = "subtle",
    prefix: str = "mono",
) -> dict[str, Any]:
    if preset not in PRESETS:
        raise ValueError(f"Unknown preset {preset!r}; expected one of {sorted(PRESETS)}")
    if density not in DENSITY_SCALES:
        raise ValueError(f"Unknown density {density!r}; expected one of {sorted(DENSITY_SCALES)}")
    if radius not in RADIUS_SCALES:
        raise ValueError(f"Unknown radius {radius!r}; expected one of {sorted(RADIUS_SCALES)}")
    safe_prefix = _sanitize_prefix(prefix)
    colors = PRESETS[preset]
    layout = {**DENSITY_SCALES[density], **RADIUS_SCALES[radius]}
    css = _format_css(colors["light"], colors["dark"], layout, safe_prefix)
    return {
        "preset": preset,
        "density": density,
        "radius": radius,
        "prefix": safe_prefix,
        "tokens": {"light": colors["light"], "dark": colors["dark"], "layout": layout},
        "css": css,
    }


def audit_mono_contrast(preset: str = "soft", min_ratio: float = 4.5) -> dict[str, Any]:
    if preset not in PRESETS:
        raise ValueError(f"Unknown preset {preset!r}; expected one of {sorted(PRESETS)}")
    if not (1.0 <= min_ratio <= 21.0):
        raise ValueError("min_ratio must be between 1.0 and 21.0")
    report: dict[str, list[dict[str, Any]]] = {}
    failing = 0
    for mode in ("light", "dark"):
        palette = PRESETS[preset][mode]
        rows: list[dict[str, Any]] = []
        for fg_key, bg_key, label in CONTRAST_PAIRS:
            ratio = contrast_ratio(palette[fg_key], palette[bg_key])
            grade = _grade(ratio)
            passes = ratio >= min_ratio
            if not passes:
                failing += 1
            rows.append({
                "pair": f"{fg_key} / {bg_key}",
                "label": label,
                "fg": palette[fg_key],
                "bg": palette[bg_key],
                "ratio": ratio,
                "grade": grade,
                "passes": passes,
            })
        report[mode] = rows
    return {
        "preset": preset,
        "min_ratio": min_ratio,
        "all_pass": failing == 0,
        "failing_count": failing,
        "modes": report,
    }


def render_mono_preview(preset: str = "soft", title: str = "Mono Minimal Preview") -> dict[str, Any]:
    theme = generate_mono_theme(preset=preset)
    safe_title = html.escape(title.strip() or "Mono Minimal Preview", quote=True)
    light = theme["tokens"]["light"]
    dark = theme["tokens"]["dark"]
    cards: list[str] = []
    for mode, palette in (("Light Mode", light), ("Dark Mode", dark)):
        swatches = "".join(
            f'<div class="swatch"><span class="chip" style="background:{html.escape(val, quote=True)}"></span>'
            f'<code>{html.escape(key)}</code><small>{html.escape(val)}</small></div>'
            for key, val in palette.items()
        )
        cards.append(
            f'<section class="panel" style="background:{palette["bg-canvas"]};color:{palette["fg-primary"]};'
            f'border:1px solid {palette["border-strong"]}">'
            f'<h2>{html.escape(mode)} ({html.escape(preset)})</h2>'
            f'<p style="color:{palette["fg-secondary"]}">High-contrast monochrome typography sample.</p>'
            f'<span class="btn" style="background:{palette["accent-bg"]};color:{palette["accent-fg"]}">Primary Action</span>'
            f'<div class="grid">{swatches}</div></section>'
        )
    doc = (
        "<!DOCTYPE html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        f"<title>{safe_title}</title>"
        "<style>"
        "body{font-family:system-ui,-apple-system,sans-serif;margin:0;padding:24px;display:grid;gap:20px;"
        "grid-template-columns:repeat(auto-fit,minmax(320px,1fr));background:#e5e5e5;color:#111}"
        ".panel{padding:20px;border-radius:6px}.btn{display:inline-block;padding:8px 14px;border-radius:4px;"
        "font-weight:600;margin:8px 0 16px}.grid{display:grid;gap:8px}"
        ".swatch{display:flex;align-items:center;gap:10px;font-size:13px}"
        ".chip{width:24px;height:24px;border:1px solid rgba(128,128,128,0.6);border-radius:3px;flex:none}"
        "</style></head><body>"
        + "".join(cards)
        + "</body></html>"
    )
    return {"preset": preset, "title": title, "html": doc, "bytes": len(doc.encode("utf-8"))}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "generate_mono_theme":
            result = generate_mono_theme(
                preset=str(args.get("preset", "soft")),
                density=str(args.get("density", "default")),
                radius=str(args.get("radius", "subtle")),
                prefix=str(args.get("prefix", "mono")),
            )
            return {"ok": True, "result": result}
        if tool_name == "audit_mono_contrast":
            result = audit_mono_contrast(
                preset=str(args.get("preset", "soft")),
                min_ratio=float(args.get("min_ratio", 4.5)),
            )
            return {"ok": True, "result": result}
        if tool_name == "render_mono_preview":
            result = render_mono_preview(
                preset=str(args.get("preset", "soft")),
                title=str(args.get("title", "Mono Minimal Preview")),
            )
            return {"ok": True, "result": result}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mono Minimal Theme MCP CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)
    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    resp = handle_tool(parsed.tool, args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
