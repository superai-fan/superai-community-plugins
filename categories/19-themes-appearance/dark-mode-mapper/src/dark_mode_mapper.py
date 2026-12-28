"""Light-to-Dark Palette Elevation Mapper.

Clean-room pure Python 3.12 stdlib mapper transforming light UI palettes into
elevated dark surface ladders (bg-0..bg-4) while preserving semantic hues and
enforcing WCAG AA/AAA text and border contrast ratios.
"""

from __future__ import annotations

import argparse
import colorsys
import json
import sys
from typing import Any

PLUGIN_ID = "superai-dark-mode-mapper"

ELEVATION_STYLES: dict[str, dict[str, Any]] = {
    "slate": {"hue": 220.0, "sat": 0.16, "l_steps": [0.075, 0.105, 0.140, 0.180, 0.225]},
    "neutral": {"hue": 0.0, "sat": 0.00, "l_steps": [0.070, 0.100, 0.135, 0.175, 0.220]},
    "zinc": {"hue": 240.0, "sat": 0.06, "l_steps": [0.065, 0.095, 0.130, 0.170, 0.215]},
    "oled": {"hue": 220.0, "sat": 0.08, "l_steps": [0.000, 0.055, 0.095, 0.140, 0.185]},
    "midnight": {"hue": 228.0, "sat": 0.28, "l_steps": [0.065, 0.095, 0.130, 0.170, 0.215]},
}

DEFAULT_LIGHT_PALETTE: dict[str, str] = {
    "bg-0": "#ffffff",
    "bg-1": "#f8fafc",
    "bg-2": "#f1f5f9",
    "bg-3": "#e2e8f0",
    "bg-4": "#cbd5e1",
    "text-primary": "#0f172a",
    "text-muted": "#475569",
    "border": "#94a3b8",
    "primary": "#2563eb",
    "success": "#15803d",
    "warning": "#b45309",
    "danger": "#b91c1c",
    "info": "#0369a1",
}

TOKEN_ROLES: dict[str, str] = {
    "text-primary": "text",
    "text-muted": "muted",
    "border": "border",
    "border-subtle": "border",
    "primary": "accent",
    "secondary": "accent",
    "accent": "accent",
    "success": "accent",
    "warning": "accent",
    "danger": "accent",
    "error": "accent",
    "info": "accent",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_elevation_ramp",
        "description": "Generate a 5-level dark surface elevation ladder (bg-0 to bg-4) with optional brand hue tint.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "style": {"type": "string", "enum": list(ELEVATION_STYLES.keys())},
                "brand_tint": {"type": "string", "description": "Optional hex color used to softly tint neutral surfaces."},
                "tint_strength": {"type": "number", "description": "Tint strength between 0.0 and 0.4 (default 0.08)."},
            },
        },
    },
    {
        "name": "map_light_to_dark",
        "description": "Map a light semantic palette into a dark elevated theme with WCAG contrast enforcement.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "palette": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                    "description": "Light theme semantic token map (defaults to DEFAULT_LIGHT_PALETTE).",
                },
                "style": {"type": "string", "enum": list(ELEVATION_STYLES.keys())},
                "brand_tint": {"type": "string"},
                "target_text_ratio": {"type": "number", "description": "Target WCAG ratio for text tokens (default 7.0)."},
                "target_muted_ratio": {"type": "number", "description": "Target WCAG ratio for muted text (default 4.5)."},
                "target_accent_ratio": {"type": "number", "description": "Target WCAG ratio for accents (default 4.5)."},
                "target_border_ratio": {"type": "number", "description": "Target WCAG ratio for borders (default 3.0)."},
            },
        },
    },
    {
        "name": "audit_elevation_contrast",
        "description": "Audit contrast of dark foreground/semantic tokens against every surface level bg-0 through bg-4.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dark_palette": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                },
                "min_text_ratio": {"type": "number", "description": "Minimum text contrast ratio (default 4.5)."},
            },
            "required": ["dark_palette"],
        },
    },
    {
        "name": "export_dual_theme_css",
        "description": "Export paired light (:root) and dark ([data-theme='dark']) CSS custom properties.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "palette": {"type": "object", "additionalProperties": {"type": "string"}},
                "style": {"type": "string", "enum": list(ELEVATION_STYLES.keys())},
                "prefix": {"type": "string", "description": "CSS variable prefix (default 'theme')."},
                "include_media_query": {"type": "boolean"},
            },
        },
    },
]


def _parse_hex(color: str) -> tuple[int, int, int]:
    if not isinstance(color, str):
        raise ValueError("Color must be a hex string.")
    cleaned = color.strip()
    if cleaned.startswith("#"):
        cleaned = cleaned[1:]
    if len(cleaned) == 3:
        cleaned = "".join(ch * 2 for ch in cleaned)
    if len(cleaned) != 6:
        raise ValueError(f"Invalid hex color: {color!r}")
    try:
        return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))
    except ValueError as exc:
        raise ValueError(f"Invalid hex digits in color: {color!r}") from exc


def _rgb_to_hex(rgb: tuple[float, float, float]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, int(round(c)))) for c in rgb))


def _hex_to_hsl(color: str) -> tuple[float, float, float]:
    r, g, b = (c / 255.0 for c in _parse_hex(color))
    h, l_val, s = colorsys.rgb_to_hls(r, g, b)
    return (h * 360.0, s, l_val)


def _hsl_to_hex(h: float, s: float, l_val: float) -> str:
    r, g, b = colorsys.hls_to_rgb((h % 360.0) / 360.0, max(0.0, min(1.0, l_val)), max(0.0, min(1.0, s)))
    return _rgb_to_hex((r * 255.0, g * 255.0, b * 255.0))


def _relative_luminance(color: str) -> float:
    chans: list[float] = []
    for raw in _parse_hex(color):
        s = raw / 255.0
        chans.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * chans[0] + 0.7152 * chans[1] + 0.0722 * chans[2]


def _contrast_ratio(fg: str, bg: str) -> float:
    l1 = _relative_luminance(fg)
    l2 = _relative_luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def _grade(ratio: float) -> str:
    if ratio >= 7.0:
        return "AAA"
    if ratio >= 4.5:
        return "AA"
    if ratio >= 3.0:
        return "AA_LARGE"
    return "FAIL"


def _lift_for_contrast(h: float, s: float, start_l: float, reference_bg: str, target_ratio: float) -> tuple[str, float]:
    """Increase lightness smoothly preserving hue until target WCAG ratio is met."""
    l_val = max(0.0, min(1.0, start_l))
    candidate = _hsl_to_hex(h, s, l_val)
    if _contrast_ratio(candidate, reference_bg) >= target_ratio:
        return candidate, round(_contrast_ratio(candidate, reference_bg), 3)

    low, high = l_val, 0.98
    best_hex = _hsl_to_hex(h, s, high)
    for _ in range(22):
        mid = (low + high) * 0.5
        test_hex = _hsl_to_hex(h, s, mid)
        if _contrast_ratio(test_hex, reference_bg) >= target_ratio:
            best_hex = test_hex
            high = mid
        else:
            low = mid
    return best_hex, round(_contrast_ratio(best_hex, reference_bg), 3)


def generate_elevation_ramp(
    style: str = "slate",
    brand_tint: str | None = None,
    tint_strength: float = 0.08,
) -> dict[str, Any]:
    """Build a 5-step dark surface elevation ladder bg-0 through bg-4."""
    style_key = style.strip().lower()
    if style_key not in ELEVATION_STYLES:
        raise ValueError(f"Unknown style: {style!r}. Choose from {list(ELEVATION_STYLES)}.")
    if not (0.0 <= tint_strength <= 0.4):
        raise ValueError("tint_strength must be between 0.0 and 0.4.")
    cfg = ELEVATION_STYLES[style_key]
    hue = float(cfg["hue"])
    sat = float(cfg["sat"])
    if brand_tint:
        bh, bs, _ = _hex_to_hsl(brand_tint)
        if bs > 0.05:
            hue = bh
            sat = min(0.35, sat * (1.0 - tint_strength) + bs * tint_strength * 1.6)

    surfaces: dict[str, dict[str, Any]] = {}
    for idx, l_val in enumerate(cfg["l_steps"]):
        token = f"bg-{idx}"
        hx = _hsl_to_hex(hue, sat, l_val)
        surfaces[token] = {
            "level": idx,
            "hex": hx,
            "luminance": round(_relative_luminance(hx), 5),
        }
    return {
        "style": style_key,
        "base_hue": round(hue, 2),
        "base_saturation": round(sat, 4),
        "surfaces": surfaces,
    }


def _infer_role(token_name: str, hex_value: str) -> str:
    low = token_name.strip().lower()
    if low in TOKEN_ROLES:
        return TOKEN_ROLES[low]
    if low.startswith("bg-") or low.startswith("surface"):
        return "surface"
    if "border" in low or "divider" in low or "outline" in low:
        return "border"
    if "muted" in low or "subtle" in low or "secondary-text" in low:
        return "muted"
    if "text" in low or "fg" in low or "ink" in low:
        return "text"
    _, s, l_val = _hex_to_hsl(hex_value)
    if l_val >= 0.85 and s < 0.2:
        return "surface"
    if s >= 0.25:
        return "accent"
    return "muted"


def map_light_to_dark(
    palette: dict[str, str] | None = None,
    style: str = "slate",
    brand_tint: str | None = None,
    target_text_ratio: float = 7.0,
    target_muted_ratio: float = 4.5,
    target_accent_ratio: float = 4.5,
    target_border_ratio: float = 3.0,
) -> dict[str, Any]:
    """Transform a light UI palette into a dark elevated theme enforcing WCAG ratios."""
    src = palette if palette else DEFAULT_LIGHT_PALETTE
    ramp = generate_elevation_ramp(style=style, brand_tint=brand_tint)
    surfaces = ramp["surfaces"]
    # Verify accents/text against elevated card surface bg-2 so cards stay legible.
    card_bg = surfaces["bg-2"]["hex"]
    canvas_bg = surfaces["bg-0"]["hex"]

    mapped: dict[str, str] = {k: v["hex"] for k, v in surfaces.items()}
    details: dict[str, dict[str, Any]] = {}

    for token, light_hex in src.items():
        if token.startswith("bg-") and token in mapped:
            details[token] = {
                "role": "surface",
                "light": _hsl_to_hex(*_hex_to_hsl(light_hex)),
                "dark": mapped[token],
                "contrast_vs_bg0": round(_contrast_ratio(mapped[token], canvas_bg), 3),
            }
            continue
        h, s, _ = _hex_to_hsl(light_hex)
        role = _infer_role(token, light_hex)
        if role == "surface":
            # Map unknown surface token cleanly to middle dark elevation.
            dark_hex = surfaces["bg-1"]["hex"]
            ratio = round(_contrast_ratio(dark_hex, canvas_bg), 3)
        elif role == "text":
            soft_s = min(s, 0.14)
            dark_hex, ratio = _lift_for_contrast(h, soft_s, 0.88, card_bg, target_text_ratio)
        elif role == "muted":
            soft_s = min(s, 0.16)
            dark_hex, ratio = _lift_for_contrast(h, soft_s, 0.62, card_bg, target_muted_ratio)
        elif role == "border":
            soft_s = min(s, 0.16)
            dark_hex, ratio = _lift_for_contrast(h, soft_s, 0.36, card_bg, target_border_ratio)
        else:
            # Soften saturation slightly to reduce halation on dark surfaces.
            soft_s = max(0.32, s * 0.86) if s > 0.35 else s
            dark_hex, ratio = _lift_for_contrast(h, soft_s, 0.62, card_bg, target_accent_ratio)

        mapped[token] = dark_hex
        details[token] = {
            "role": role,
            "light": _hsl_to_hex(*_hex_to_hsl(light_hex)),
            "dark": dark_hex,
            "contrast_vs_bg2": ratio,
            "grade": _grade(ratio),
        }

    return {
        "style": ramp["style"],
        "reference_surface": "bg-2",
        "dark_palette": mapped,
        "mappings": details,
    }


def audit_elevation_contrast(
    dark_palette: dict[str, str],
    min_text_ratio: float = 4.5,
) -> dict[str, Any]:
    """Check foreground/semantic token contrast across every available bg-0..bg-4 surface."""
    if not dark_palette:
        raise ValueError("dark_palette must not be empty.")
    bg_keys = sorted(k for k in dark_palette if k.startswith("bg-"))
    if not bg_keys:
        raise ValueError("dark_palette must include at least one bg-* surface token.")
    fg_keys = [k for k in dark_palette if not k.startswith("bg-")]

    matrix: list[dict[str, Any]] = []
    failing = 0
    for bg_key in bg_keys:
        bg_hex = dark_palette[bg_key]
        for fg_key in fg_keys:
            fg_hex = dark_palette[fg_key]
            ratio = _contrast_ratio(fg_hex, bg_hex)
            role = _infer_role(fg_key, fg_hex)
            threshold = 3.0 if role == "border" else min_text_ratio
            ok = ratio >= threshold
            if not ok:
                failing += 1
            matrix.append({
                "surface": bg_key,
                "token": fg_key,
                "role": role,
                "ratio": round(ratio, 3),
                "threshold": threshold,
                "grade": _grade(ratio),
                "passes": ok,
            })

    total = len(matrix)
    return {
        "surfaces_checked": bg_keys,
        "total_checks": total,
        "failed_count": failing,
        "pass_rate_pct": round(((total - failing) / total) * 100.0, 1) if total else 100.0,
        "matrix": matrix,
    }


def export_dual_theme_css(
    palette: dict[str, str] | None = None,
    style: str = "slate",
    prefix: str = "theme",
    include_media_query: bool = True,
) -> dict[str, Any]:
    """Export paired light (:root) and dark ([data-theme='dark']) CSS variables."""
    light = palette if palette else DEFAULT_LIGHT_PALETTE
    mapped = map_light_to_dark(palette=light, style=style)
    dark = mapped["dark_palette"]
    clean_prefix = prefix.strip().strip("-") or "theme"

    lines = [":root {"]
    for k, v in light.items():
        lines.append(f"  --{clean_prefix}-{k}: {v.lower()};")
    lines.extend(["}", "", '[data-theme="dark"] {'])
    for k, v in dark.items():
        lines.append(f"  --{clean_prefix}-{k}: {v.lower()};")
    lines.append("}")

    if include_media_query:
        lines.extend(["", "@media (prefers-color-scheme: dark) {", "  :root:not([data-theme=\"light\"]) {"])
        for k, v in dark.items():
            lines.append(f"    --{clean_prefix}-{k}: {v.lower()};")
        lines.extend(["  }", "}"])

    return {
        "style": style,
        "token_count": len(dark),
        "include_media_query": include_media_query,
        "css": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "generate_elevation_ramp":
            data = generate_elevation_ramp(
                style=args.get("style", "slate"),
                brand_tint=args.get("brand_tint"),
                tint_strength=float(args.get("tint_strength", 0.08)),
            )
        elif name == "map_light_to_dark":
            data = map_light_to_dark(
                palette=args.get("palette"),
                style=args.get("style", "slate"),
                brand_tint=args.get("brand_tint"),
                target_text_ratio=float(args.get("target_text_ratio", 7.0)),
                target_muted_ratio=float(args.get("target_muted_ratio", 4.5)),
                target_accent_ratio=float(args.get("target_accent_ratio", 4.5)),
                target_border_ratio=float(args.get("target_border_ratio", 3.0)),
            )
        elif name == "audit_elevation_contrast":
            data = audit_elevation_contrast(
                dark_palette=args["dark_palette"],
                min_text_ratio=float(args.get("min_text_ratio", 4.5)),
            )
        elif name == "export_dual_theme_css":
            data = export_dual_theme_css(
                palette=args.get("palette"),
                style=args.get("style", "slate"),
                prefix=args.get("prefix", "theme"),
                include_media_query=bool(args.get("include_media_query", True)),
            )
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Light-to-Dark Palette Elevation Mapper CLI")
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
