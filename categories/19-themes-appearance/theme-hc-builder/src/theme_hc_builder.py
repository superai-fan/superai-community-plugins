"""Forced-Colors & High-Contrast Theme Forge.

Clean-room pure Python 3.12 stdlib generator compiling brand palettes into
WCAG AAA (>=7:1) high-contrast light/dark themes plus CSS forced-colors: active
system-color fallback rules and focus-visible rings.
"""

from __future__ import annotations

import argparse
import colorsys
import json
import sys
from typing import Any

PLUGIN_ID = "superai-theme-hc-builder"

DEFAULT_BRAND_TOKENS: dict[str, str] = {
    "primary": "#2563eb",
    "success": "#059669",
    "warning": "#d97706",
    "danger": "#dc2626",
    "info": "#0284c7",
}

SYSTEM_COLOR_MAP: dict[str, str] = {
    "background": "Canvas",
    "surface": "Canvas",
    "text": "CanvasText",
    "muted": "GrayText",
    "border": "CanvasText",
    "link": "LinkText",
    "primary": "Highlight",
    "primary_text": "HighlightText",
    "button_bg": "ButtonFace",
    "button_text": "ButtonText",
    "highlight": "Mark",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_hc_theme",
        "description": "Compile brand semantic colors into a WCAG AAA (>=7:1) high-contrast light or dark theme.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "brand_colors": {"type": "object", "additionalProperties": {"type": "string"}},
                "mode": {"type": "string", "enum": ["light", "dark"]},
                "target_ratio": {"type": "number", "description": "Minimum WCAG contrast ratio (default 7.0 AAA)."},
            },
        },
    },
    {
        "name": "emit_forced_colors_css",
        "description": "Generate @media (forced-colors: active) CSS mapping semantic tokens to CSS System Colors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prefix": {"type": "string", "description": "CSS variable prefix (default 'hc')."},
                "preserve_swatch_selector": {"type": "string", "description": "Optional selector for color swatches needing forced-color-adjust: none."},
            },
        },
    },
    {
        "name": "export_hc_stylesheet",
        "description": "Combine prefers-contrast: more light/dark AAA themes with forced-colors: active fallback rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "brand_colors": {"type": "object", "additionalProperties": {"type": "string"}},
                "prefix": {"type": "string"},
            },
        },
    },
    {
        "name": "audit_forced_colors_css",
        "description": "Inspect CSS text for forced-colors accessibility hazards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
            },
            "required": ["css"],
        },
    },
]


def _parse_hex(color: str) -> tuple[int, int, int]:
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
        return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))
    except ValueError as exc:
        raise ValueError(f"Invalid hex digits in color: {color!r}") from exc


def _rgb_to_hex(rgb: tuple[float, float, float]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, int(round(c)))) for c in rgb))


def _luminance(hex_color: str) -> float:
    chans: list[float] = []
    for raw in _parse_hex(hex_color):
        s = raw / 255.0
        chans.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * chans[0] + 0.7152 * chans[1] + 0.0722 * chans[2]


def _contrast(fg: str, bg: str) -> float:
    l1, l2 = _luminance(fg), _luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def _tune_for_aaa(seed_hex: str, bg_hex: str, target_ratio: float, go_light: bool) -> tuple[str, float]:
    r, g, b = (c / 255.0 for c in _parse_hex(seed_hex))
    h, l_val, s = colorsys.rgb_to_hls(r, g, b)
    s_adj = max(s, 0.72) if s > 0.12 else s
    extreme = 0.96 if go_light else 0.08
    low, high = 0.0, 1.0
    best_hex = _rgb_to_hex(tuple(c * 255.0 for c in colorsys.hls_to_rgb(h, extreme, s_adj)))
    for _ in range(24):
        mid = (low + high) * 0.5
        cand_l = l_val + (extreme - l_val) * mid
        cr, cg, cb = colorsys.hls_to_rgb(h, cand_l, s_adj)
        cand_hex = _rgb_to_hex((cr * 255.0, cg * 255.0, cb * 255.0))
        if _contrast(cand_hex, bg_hex) >= target_ratio:
            best_hex = cand_hex
            high = mid
        else:
            low = mid
    return best_hex, round(_contrast(best_hex, bg_hex), 3)


def build_hc_theme(
    brand_colors: dict[str, str] | None = None,
    mode: str = "dark",
    target_ratio: float = 7.0,
) -> dict[str, Any]:
    """Compile brand tokens into a WCAG AAA (>=7:1) high-contrast light or dark theme."""
    if mode not in ("light", "dark"):
        raise ValueError("mode must be 'light' or 'dark'.")
    if not (4.5 <= target_ratio <= 15.0):
        raise ValueError("target_ratio must be in [4.5, 15.0].")
    src = brand_colors if brand_colors else DEFAULT_BRAND_TOKENS
    if mode == "dark":
        bg = "#000000"
        surface = "#0a0a0a"
        text = "#ffffff"
        muted = "#e5e7eb"
        border = "#ffffff"
        focus = "#ffe600"
        go_light = True
    else:
        bg = "#ffffff"
        surface = "#ffffff"
        text = "#000000"
        muted = "#1f2937"
        border = "#000000"
        focus = "#0000cc"
        go_light = False

    tokens: dict[str, str] = {
        "background": bg,
        "surface": surface,
        "text": text,
        "muted": muted,
        "border": border,
        "focus": focus,
    }
    ratios: dict[str, float] = {
        "text": round(_contrast(text, bg), 3),
        "muted": round(_contrast(muted, bg), 3),
        "focus": round(_contrast(focus, bg), 3),
    }

    for name, hx in src.items():
        tuned, rat = _tune_for_aaa(hx, bg, target_ratio=target_ratio, go_light=go_light)
        tokens[name] = tuned
        ratios[name] = rat

    min_ratio = min(ratios.values())
    return {
        "mode": mode,
        "target_ratio": target_ratio,
        "min_contrast_ratio": round(min_ratio, 3),
        "all_pass": min_ratio >= target_ratio,
        "tokens": tokens,
        "ratios": ratios,
    }


def emit_forced_colors_css(
    prefix: str = "hc",
    preserve_swatch_selector: str = ".color-swatch",
) -> dict[str, Any]:
    """Emit @media (forced-colors: active) CSS mapped to CSS System Colors."""
    clean_prefix = prefix.strip().strip("-") or "hc"
    lines = ["@media (forced-colors: active) {", "  :root {"]
    for role, sys_color in SYSTEM_COLOR_MAP.items():
        lines.append(f"    --{clean_prefix}-{role.replace('_', '-')}: {sys_color};")
    lines.extend([
        "  }",
        "  button, .card, input, select, textarea {",
        "    border: 1px solid CanvasText;",
        "  }",
        "  :focus-visible {",
        "    outline: 2px solid Highlight;",
        "    outline-offset: 2px;",
        "  }",
    ])
    if preserve_swatch_selector.strip():
        lines.extend([
            f"  {preserve_swatch_selector.strip()} {{",
            "    forced-color-adjust: none;",
            "  }",
        ])
    lines.append("}")
    return {
        "prefix": clean_prefix,
        "system_colors": SYSTEM_COLOR_MAP,
        "css": "\n".join(lines),
    }


def export_hc_stylesheet(
    brand_colors: dict[str, str] | None = None,
    prefix: str = "hc",
) -> dict[str, Any]:
    """Export combined prefers-contrast: more and forced-colors: active CSS."""
    light = build_hc_theme(brand_colors=brand_colors, mode="light", target_ratio=7.0)
    dark = build_hc_theme(brand_colors=brand_colors, mode="dark", target_ratio=7.0)
    fc = emit_forced_colors_css(prefix=prefix)
    clean_prefix = prefix.strip().strip("-") or "hc"

    light_vars = "\n".join(f"    --{clean_prefix}-{k.replace('_', '-')}: {v};" for k, v in light["tokens"].items())
    dark_vars = "\n".join(f"    --{clean_prefix}-{k.replace('_', '-')}: {v};" for k, v in dark["tokens"].items())

    css = "\n".join([
        "@media (prefers-contrast: more) {",
        "  :root {",
        light_vars,
        "  }",
        '  [data-theme="dark"] {',
        dark_vars,
        "  }",
        "  :focus-visible {",
        f"    outline: 3px solid var(--{clean_prefix}-focus);",
        "    outline-offset: 2px;",
        "  }",
        "}",
        "",
        fc["css"],
    ])
    return {
        "light_min_contrast": light["min_contrast_ratio"],
        "dark_min_contrast": dark["min_contrast_ratio"],
        "css": css,
    }


def audit_forced_colors_css(css: str) -> dict[str, Any]:
    """Check CSS for forced-colors accessibility gaps."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("css must be a non-empty string.")
    low = css.lower()
    findings: list[dict[str, str]] = []
    if "forced-colors" not in low:
        findings.append({"code": "missing_forced_colors_query", "severity": "info", "message": "Consider adding @media (forced-colors: active) fallback styling."})
    if "forced-color-adjust: none" in low or "forced-color-adjust:none" in low:
        count = low.count("forced-color-adjust")
        if count > 2:
            findings.append({"code": "excessive_forced_color_adjust", "severity": "warning", "message": f"Found {count} forced-color-adjust overrides; limit strictly to swatches/charts."})
    if "box-shadow" in low and "border" not in low:
        findings.append({"code": "shadow_without_border", "severity": "warning", "message": "Shadows vanish in forced-colors mode; pair elevated cards with explicit 1px borders."})
    if "focus-visible" not in low:
        findings.append({"code": "missing_focus_visible", "severity": "info", "message": "Add :focus-visible outline rules for clear keyboard indicators."})

    score = max(0, 100 - sum(15 if f["severity"] == "warning" else 5 for f in findings))
    return {"score": score, "finding_count": len(findings), "findings": findings}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "build_hc_theme":
            data = build_hc_theme(
                brand_colors=args.get("brand_colors"),
                mode=args.get("mode", "dark"),
                target_ratio=float(args.get("target_ratio", 7.0)),
            )
        elif name == "emit_forced_colors_css":
            data = emit_forced_colors_css(
                prefix=args.get("prefix", "hc"),
                preserve_swatch_selector=args.get("preserve_swatch_selector", ".color-swatch"),
            )
        elif name == "export_hc_stylesheet":
            data = export_hc_stylesheet(
                brand_colors=args.get("brand_colors"),
                prefix=args.get("prefix", "hc"),
            )
        elif name == "audit_forced_colors_css":
            data = audit_forced_colors_css(css=args["css"])
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Forced-Colors & High-Contrast Theme Forge CLI")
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
