"""Button Hover/Active/Focus/Disabled Forge (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import colorsys
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-ui-color-states"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_button_states",
        "description": (
            "Derive hover, active, focus-ring, and disabled button colors from a base hex "
            "color with automatic WCAG contrast auditing for text (>=4.5:1) and non-text (>=3:1)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_hex": {"type": "string", "description": "Base button color hex (e.g. #2563eb)."},
                "surface_hex": {"type": "string", "description": "Surrounding page surface hex (default #ffffff)."},
                "fg_hex": {"type": "string", "description": "Optional explicit text hex color."},
                "theme": {
                    "type": "string",
                    "enum": ["light", "dark"],
                    "description": "Theme polarity affecting hover/active shift (default light).",
                },
            },
            "required": ["base_hex"],
        },
    },
    {
        "name": "check_state_contrast",
        "description": (
            "Compute WCAG 2.1 contrast ratio between two hex colors with AA text, AAA text, "
            "and non-text UI component pass indicators."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fg_hex": {"type": "string", "description": "Foreground hex color."},
                "bg_hex": {"type": "string", "description": "Background hex color."},
            },
            "required": ["fg_hex", "bg_hex"],
        },
    },
    {
        "name": "export_states_css",
        "description": (
            "Export derived button state tokens as CSS custom properties with :hover, "
            ":active, :focus-visible, and :disabled rules."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Button variant token name (default primary)."},
                "base_hex": {"type": "string", "description": "Base button hex color."},
                "surface_hex": {"type": "string", "description": "Surrounding surface hex (default #ffffff)."},
                "theme": {"type": "string", "enum": ["light", "dark"], "description": "Theme polarity."},
            },
            "required": ["base_hex"],
        },
    },
    {
        "name": "render_states_preview_html",
        "description": (
            "Render a self-contained zero-CDN HTML preview of default, hover, active, "
            "focus-visible, and disabled button states with contrast badges."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Button label/variant name."},
                "base_hex": {"type": "string", "description": "Base button hex color."},
                "surface_hex": {"type": "string", "description": "Surrounding surface hex (default #ffffff)."},
                "theme": {"type": "string", "enum": ["light", "dark"], "description": "Theme polarity."},
            },
            "required": ["base_hex"],
        },
    },
]


def _parse_hex(hex_str: str) -> tuple[int, int, int]:
    if not isinstance(hex_str, str):
        raise ValueError("Hex color must be a string.")
    clean = hex_str.strip().lstrip("#")
    if len(clean) == 3 and re.fullmatch(r"[0-9a-fA-F]{3}", clean):
        clean = "".join(c * 2 for c in clean)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", clean):
        raise ValueError(f"Invalid hex color: {hex_str!r}")
    return int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16)


def _to_hex(rgb: tuple[int, int, int]) -> str:
    r, g, b = (max(0, min(255, int(round(c)))) for c in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


def _rel_luminance(rgb: tuple[int, int, int]) -> float:
    def lin(channel: int) -> float:
        s = channel / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def _contrast_ratio(rgb1: tuple[int, int, int], rgb2: tuple[int, int, int]) -> float:
    l1 = _rel_luminance(rgb1)
    l2 = _rel_luminance(rgb2)
    hi, lo = max(l1, l2), min(l1, l2)
    return round((hi + 0.05) / (lo + 0.05), 2)


def _shift_hsl(rgb: tuple[int, int, int], d_light: float, d_sat: float = 0.0) -> tuple[int, int, int]:
    r, g, b = (c / 255.0 for c in rgb)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    nl = max(0.03, min(0.97, l + d_light))
    ns = max(0.0, min(1.0, s + d_sat))
    nr, ng, nb = colorsys.hls_to_rgb(h, nl, ns)
    return int(round(nr * 255)), int(round(ng * 255)), int(round(nb * 255))


def _blend(rgb1: tuple[int, int, int], rgb2: tuple[int, int, int], alpha: float) -> tuple[int, int, int]:
    inv = 1.0 - alpha
    return (
        int(round(rgb1[0] * alpha + rgb2[0] * inv)),
        int(round(rgb1[1] * alpha + rgb2[1] * inv)),
        int(round(rgb1[2] * alpha + rgb2[2] * inv)),
    )


def _pick_foreground(bg_rgb: tuple[int, int, int]) -> str:
    white = (255, 255, 255)
    dark = (17, 24, 39)
    return "#ffffff" if _contrast_ratio(white, bg_rgb) >= _contrast_ratio(dark, bg_rgb) else "#111827"


def _ensure_non_text_contrast(
    color_rgb: tuple[int, int, int],
    surface_rgb: tuple[int, int, int],
    min_ratio: float = 3.0,
) -> tuple[int, int, int]:
    if _contrast_ratio(color_rgb, surface_rgb) >= min_ratio:
        return color_rgb
    surface_is_light = _rel_luminance(surface_rgb) > 0.4
    step = -0.05 if surface_is_light else 0.05
    candidate = color_rgb
    for _ in range(16):
        candidate = _shift_hsl(candidate, step)
        if _contrast_ratio(candidate, surface_rgb) >= min_ratio:
            return candidate
    return (17, 24, 39) if surface_is_light else (243, 244, 246)


def check_state_contrast(fg_hex: str, bg_hex: str) -> dict[str, Any]:
    """Check WCAG 2.1 contrast ratio between foreground and background hex colors."""
    fg_rgb = _parse_hex(fg_hex)
    bg_rgb = _parse_hex(bg_hex)
    ratio = _contrast_ratio(fg_rgb, bg_rgb)
    return {
        "plugin_id": PLUGIN_ID,
        "fg_hex": _to_hex(fg_rgb),
        "bg_hex": _to_hex(bg_rgb),
        "contrast_ratio": ratio,
        "wcag_aa_text": ratio >= 4.5,
        "wcag_aaa_text": ratio >= 7.0,
        "wcag_non_text_ui": ratio >= 3.0,
    }


def generate_button_states(
    base_hex: str,
    surface_hex: str = "#ffffff",
    fg_hex: str | None = None,
    theme: str = "light",
) -> dict[str, Any]:
    """Derive hover, active, focus-ring, and disabled colors with WCAG audits."""
    if theme not in {"light", "dark"}:
        raise ValueError("theme must be 'light' or 'dark'.")
    base_rgb = _parse_hex(base_hex)
    surface_rgb = _parse_hex(surface_hex)
    fg_choice = _to_hex(_parse_hex(fg_hex)) if fg_hex else _pick_foreground(base_rgb)
    fg_rgb = _parse_hex(fg_choice)

    if theme == "light":
        hover_rgb = _shift_hsl(base_rgb, -0.07, 0.02)
        active_rgb = _shift_hsl(base_rgb, -0.14, 0.04)
    else:
        hover_rgb = _shift_hsl(base_rgb, 0.08, 0.02)
        active_rgb = _shift_hsl(base_rgb, 0.14, 0.03)

    focus_ring_rgb = _ensure_non_text_contrast(base_rgb, surface_rgb, min_ratio=3.0)
    disabled_bg_rgb = _blend(base_rgb, surface_rgb, 0.32)
    disabled_fg_rgb = _blend(fg_rgb, disabled_bg_rgb, 0.65)

    states: dict[str, dict[str, Any]] = {}
    for label, bg_rgb, txt_rgb in (
        ("default", base_rgb, fg_rgb),
        ("hover", hover_rgb, fg_rgb),
        ("active", active_rgb, fg_rgb),
        ("disabled", disabled_bg_rgb, disabled_fg_rgb),
    ):
        text_ratio = _contrast_ratio(txt_rgb, bg_rgb)
        surface_ratio = _contrast_ratio(bg_rgb, surface_rgb)
        states[label] = {
            "bg_hex": _to_hex(bg_rgb),
            "fg_hex": _to_hex(txt_rgb),
            "text_contrast": text_ratio,
            "surface_contrast": surface_ratio,
            "text_aa_pass": True if label == "disabled" else text_ratio >= 4.5,
            "ui_non_text_pass": True if label == "disabled" else surface_ratio >= 3.0,
        }

    focus_ratio = _contrast_ratio(focus_ring_rgb, surface_rgb)
    states["focus_ring"] = {
        "ring_hex": _to_hex(focus_ring_rgb),
        "bg_hex": _to_hex(base_rgb),
        "fg_hex": _to_hex(fg_rgb),
        "surface_contrast": focus_ratio,
        "ui_non_text_pass": focus_ratio >= 3.0,
    }

    interactive_pass = all(
        states[k]["text_aa_pass"] for k in ("default", "hover", "active")
    ) and states["focus_ring"]["ui_non_text_pass"]
    return {
        "plugin_id": PLUGIN_ID,
        "theme": theme,
        "base_hex": _to_hex(base_rgb),
        "surface_hex": _to_hex(surface_rgb),
        "interactive_wcag_pass": interactive_pass,
        "states": states,
    }


def export_states_css(
    base_hex: str,
    name: str = "primary",
    surface_hex: str = "#ffffff",
    theme: str = "light",
) -> dict[str, Any]:
    """Export derived button color states as CSS custom properties and selectors."""
    safe_name = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in str(name).strip().lower()) or "primary"
    data = generate_button_states(base_hex=base_hex, surface_hex=surface_hex, theme=theme)
    st = data["states"]
    css = "\n".join([
        ":root {",
        f"  --btn-{safe_name}-bg: {st['default']['bg_hex']};",
        f"  --btn-{safe_name}-fg: {st['default']['fg_hex']};",
        f"  --btn-{safe_name}-hover: {st['hover']['bg_hex']};",
        f"  --btn-{safe_name}-active: {st['active']['bg_hex']};",
        f"  --btn-{safe_name}-ring: {st['focus_ring']['ring_hex']};",
        f"  --btn-{safe_name}-disabled-bg: {st['disabled']['bg_hex']};",
        f"  --btn-{safe_name}-disabled-fg: {st['disabled']['fg_hex']};",
        "}",
        f".btn-{safe_name} {{ background: var(--btn-{safe_name}-bg); color: var(--btn-{safe_name}-fg); }}",
        f".btn-{safe_name}:hover:not(:disabled) {{ background: var(--btn-{safe_name}-hover); }}",
        f".btn-{safe_name}:active:not(:disabled) {{ background: var(--btn-{safe_name}-active); }}",
        f".btn-{safe_name}:focus-visible {{ outline: 2px solid var(--btn-{safe_name}-ring); outline-offset: 2px; }}",
        f".btn-{safe_name}:disabled {{ background: var(--btn-{safe_name}-disabled-bg); color: var(--btn-{safe_name}-disabled-fg); cursor: not-allowed; }}",
    ])
    return {
        "plugin_id": PLUGIN_ID,
        "variant": safe_name,
        "interactive_wcag_pass": data["interactive_wcag_pass"],
        "css": css,
        "states": st,
    }


def render_states_preview_html(
    base_hex: str,
    name: str = "Primary",
    surface_hex: str = "#ffffff",
    theme: str = "light",
) -> dict[str, Any]:
    """Render a zero-CDN HTML preview of all derived button states."""
    data = generate_button_states(base_hex=base_hex, surface_hex=surface_hex, theme=theme)
    st = data["states"]
    lbl = html.escape(str(name))
    cards: list[str] = []
    for state_name in ("default", "hover", "active", "focus_ring", "disabled"):
        info = st[state_name]
        ring_style = f"outline:2px solid {info['ring_hex']};outline-offset:2px;" if state_name == "focus_ring" else ""
        ratio_txt = (
            f"ring {info['surface_contrast']}:1"
            if state_name == "focus_ring"
            else f"text {info['text_contrast']}:1"
        )
        cards.append(
            f'<div style="display:flex;flex-direction:column;gap:6px;align-items:center;">'
            f'<span style="display:inline-block;padding:8px 16px;border-radius:8px;font-weight:600;'
            f'background:{info["bg_hex"]};color:{info["fg_hex"]};{ring_style}">{lbl}</span>'
            f'<small style="font-family:monospace;font-size:11px;">{state_name} ({ratio_txt})</small>'
            f'</div>'
        )
    snippet = (
        f'<div style="display:flex;flex-wrap:wrap;gap:16px;padding:16px;border-radius:10px;'
        f'background:{data["surface_hex"]};font-family:system-ui,sans-serif;">'
        + "".join(cards)
        + "</div>"
    )
    return {
        "plugin_id": PLUGIN_ID,
        "interactive_wcag_pass": data["interactive_wcag_pass"],
        "html": snippet,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "generate_button_states":
        return generate_button_states(
            base_hex=args.get("base_hex", ""),
            surface_hex=str(args.get("surface_hex", "#ffffff")),
            fg_hex=args.get("fg_hex"),
            theme=str(args.get("theme", "light")),
        )
    if name == "check_state_contrast":
        return check_state_contrast(fg_hex=args.get("fg_hex", ""), bg_hex=args.get("bg_hex", ""))
    if name == "export_states_css":
        return export_states_css(
            base_hex=args.get("base_hex", ""),
            name=str(args.get("name", "primary")),
            surface_hex=str(args.get("surface_hex", "#ffffff")),
            theme=str(args.get("theme", "light")),
        )
    if name == "render_states_preview_html":
        return render_states_preview_html(
            base_hex=args.get("base_hex", ""),
            name=str(args.get("name", "Primary")),
            surface_hex=str(args.get("surface_hex", "#ffffff")),
            theme=str(args.get("theme", "light")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="Button Hover/Active/Focus/Disabled Forge CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        print(json.dumps(handle_tool_call(parsed.tool, payload), ensure_ascii=False, indent=2))
        return 0

    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
