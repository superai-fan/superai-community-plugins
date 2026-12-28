"""Pure-stdlib hex/rgb/hsl/oklch color converter, WCAG auditor, and zero-JS HTML swatch spec sheet."""

from __future__ import annotations

import argparse
import colorsys
import html
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-palette-wcag-html"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "convert_color_formats",
        "description": "Convert a hex color to exact hex, rgb(), hsl(), and oklch() formats with luminance.",
        "inputSchema": {
            "type": "object",
            "properties": {"hex_color": {"type": "string"}},
            "required": ["hex_color"],
        },
    },
    {
        "name": "build_swatch_spec",
        "description": "Build structured swatch metadata with contrast ratios and AA/AAA badges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "groups": {"type": "object", "description": "Map of group name -> {token: hex}."},
            },
            "required": ["groups"],
        },
    },
    {
        "name": "audit_spec_contrast",
        "description": "Audit grouped color tokens for readable text contrast and recommend safe ink colors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "groups": {"type": "object"},
                "min_ratio": {"type": "number", "default": 4.5},
            },
            "required": ["groups"],
        },
    },
    {
        "name": "render_palette_spec_html",
        "description": "Render a zero-JS, zero-CDN, print-ready HTML5 color swatch spec sheet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "groups": {"type": "object"},
                "title": {"type": "string", "default": "Color Swatch Specification"},
            },
            "required": ["groups"],
        },
    },
]


def _parse_hex(color: str) -> tuple[int, int, int]:
    cleaned = color.strip().lstrip("#")
    if len(cleaned) == 3 and re.fullmatch(r"[0-9a-fA-F]{3}", cleaned):
        cleaned = "".join(c * 2 for c in cleaned)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", cleaned):
        raise ValueError(f"Invalid hex color: '{color}'")
    return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)


def _to_linear(val: int) -> float:
    s = val / 255.0
    return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4


def _rgb_to_oklch(r: int, g: int, b: int) -> tuple[float, float, float]:
    lr, lg, lb = _to_linear(r), _to_linear(g), _to_linear(b)
    l_ = 0.4122214708 * lr + 0.5363325363 * lg + 0.0514459929 * lb
    m_ = 0.2119034982 * lr + 0.6806995451 * lg + 0.1073969566 * lb
    s_ = 0.0883024619 * lr + 0.2817188376 * lg + 0.6299787005 * lb
    lc = math.copysign(abs(l_) ** (1.0 / 3.0), l_)
    mc = math.copysign(abs(m_) ** (1.0 / 3.0), m_)
    sc = math.copysign(abs(s_) ** (1.0 / 3.0), s_)
    L = 0.2104542553 * lc + 0.7936177850 * mc - 0.0040720468 * sc
    a = 1.9779984951 * lc - 2.4285922050 * mc + 0.4505937099 * sc
    bv = 0.0259040371 * lc + 0.7827717662 * mc - 0.8086757660 * sc
    C = math.sqrt(a * a + bv * bv)
    H = math.degrees(math.atan2(bv, a)) % 360.0
    if C < 1e-4:
        H = 0.0
    return round(L, 4), round(C, 4), round(H, 1)


def _luminance(rgb: tuple[int, int, int]) -> float:
    return 0.2126 * _to_linear(rgb[0]) + 0.7152 * _to_linear(rgb[1]) + 0.0722 * _to_linear(rgb[2])


def _contrast_ratio(lum_a: float, lum_b: float) -> float:
    return round((max(lum_a, lum_b) + 0.05) / (min(lum_a, lum_b) + 0.05), 2)


def convert_color_formats(hex_color: str) -> dict[str, Any]:
    """Convert hex color to exact hex, rgb(), hsl(), and oklch() strings."""
    r, g, b = _parse_hex(hex_color)
    norm_hex = f"#{r:02x}{g:02x}{b:02x}"
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    ok_l, ok_c, ok_h = _rgb_to_oklch(r, g, b)
    lum = _luminance((r, g, b))
    return {
        "hex": norm_hex,
        "rgb": f"rgb({r}, {g}, {b})",
        "hsl": f"hsl({round(h * 360)}deg {round(s * 100)}% {round(l * 100)}%)",
        "oklch": f"oklch({ok_l * 100:.1f}% {ok_c:.3f} {ok_h:.1f})",
        "luminance": round(lum, 4),
    }


def _wcag_badge(ratio: float) -> str:
    if ratio >= 7.0:
        return "AAA"
    if ratio >= 4.5:
        return "AA"
    if ratio >= 3.0:
        return "AA-Large"
    return "Fail"


def build_swatch_spec(groups: dict[str, dict[str, str]]) -> dict[str, Any]:
    """Build full color swatch specifications grouped by palette section."""
    if not isinstance(groups, dict) or not groups:
        raise ValueError("groups must be a non-empty object")
    lum_white = _luminance((255, 255, 255))
    lum_dark = _luminance((15, 23, 42))
    out_groups: dict[str, list[dict[str, Any]]] = {}
    total_tokens = 0

    for gname, tokens in groups.items():
        if not isinstance(tokens, dict):
            raise ValueError(f"Group '{gname}' must map token names to hex values")
        swatches: list[dict[str, Any]] = []
        for tname, hx in tokens.items():
            conv = convert_color_formats(str(hx))
            vs_white = _contrast_ratio(conv["luminance"], lum_white)
            vs_dark = _contrast_ratio(conv["luminance"], lum_dark)
            best_ink = "#ffffff" if vs_white >= vs_dark else "#0f172a"
            best_ratio = max(vs_white, vs_dark)
            total_tokens += 1
            swatches.append(
                {
                    "token": str(tname),
                    "formats": conv,
                    "contrast_vs_white": vs_white,
                    "contrast_vs_dark": vs_dark,
                    "best_ink": best_ink,
                    "best_ratio": best_ratio,
                    "grade_on_best_ink": _wcag_badge(best_ratio),
                    "grade_on_white": _wcag_badge(vs_white),
                }
            )
        out_groups[str(gname)] = swatches

    return {
        "group_count": len(out_groups),
        "token_count": total_tokens,
        "groups": out_groups,
    }


def audit_spec_contrast(groups: dict[str, dict[str, str]], min_ratio: float = 4.5) -> dict[str, Any]:
    """Audit palette tokens for accessible contrast ratios."""
    spec = build_swatch_spec(groups)
    failing: list[dict[str, Any]] = []
    for gname, swatches in spec["groups"].items():
        for sw in swatches:
            if sw["best_ratio"] < min_ratio:
                failing.append(
                    {
                        "group": gname,
                        "token": sw["token"],
                        "hex": sw["formats"]["hex"],
                        "best_ratio": sw["best_ratio"],
                        "best_ink": sw["best_ink"],
                    }
                )
    return {
        "token_count": spec["token_count"],
        "min_ratio": min_ratio,
        "all_pass": len(failing) == 0,
        "failing_count": len(failing),
        "failing": failing,
    }


def render_palette_spec_html(
    groups: dict[str, dict[str, str]],
    title: str = "Color Swatch Specification",
) -> dict[str, Any]:
    """Render a zero-JS, zero-CDN, print-ready HTML5 color swatch spec sheet."""
    spec = build_swatch_spec(groups)
    sections: list[str] = []
    for gname, swatches in spec["groups"].items():
        cards: list[str] = []
        for sw in swatches:
            fmt = sw["formats"]
            hx = html.escape(fmt["hex"])
            ink = sw["best_ink"]
            tok = html.escape(sw["token"])
            grade = html.escape(sw["grade_on_best_ink"])
            cards.append(
                '<article class="swatch">'
                f'<div class="chip" style="background:{hx};color:{ink}">'
                f'<span class="grade">{grade} · {sw["best_ratio"]}:1</span>'
                f'<span class="sample">Aa</span></div>'
                f'<div class="meta"><strong>{tok}</strong>'
                f'<code>{hx}</code>'
                f'<code>{html.escape(fmt["rgb"])}</code>'
                f'<code>{html.escape(fmt["hsl"])}</code>'
                f'<code>{html.escape(fmt["oklch"])}</code></div>'
                "</article>"
            )
        sections.append(
            f'<section><h2>{html.escape(gname)}</h2><div class="grid">{"".join(cards)}</div></section>'
        )

    safe_title = html.escape(title)
    page = (
        "<!DOCTYPE html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{safe_title}</title>"
        "<style>"
        "body{font-family:system-ui,-apple-system,sans-serif;background:#f8fafc;color:#0f172a;margin:0;padding:24px}"
        "main{max-width:1100px;margin:0 auto}section{margin-bottom:28px}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:14px}"
        ".swatch{background:#fff;border:1px solid #cbd5e1;border-radius:10px;overflow:hidden;break-inside:avoid}"
        ".chip{height:84px;padding:10px;display:flex;flex-direction:column;justify-content:space-between;font-weight:700}"
        ".grade{font-size:11px;font-family:monospace}.sample{font-size:24px}"
        ".meta{padding:10px;display:flex;flex-direction:column;gap:3px;font-size:12px}"
        ".meta code{font-family:monospace;font-size:11px;color:#334155}"
        "@media print{body{background:#fff;padding:0}.swatch{box-shadow:none}}"
        "</style></head><body><main>"
        f"<h1>{safe_title}</h1>{''.join(sections)}</main></body></html>"
    )
    return {
        "title": title,
        "group_count": spec["group_count"],
        "token_count": spec["token_count"],
        "zero_js": True,
        "html": page,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-palette-wcag-html."""
    args = arguments or {}
    if name == "convert_color_formats":
        if "hex_color" not in args:
            raise ValueError("Missing required argument: hex_color")
        return convert_color_formats(str(args["hex_color"]))
    if name == "build_swatch_spec":
        if "groups" not in args:
            raise ValueError("Missing required argument: groups")
        return build_swatch_spec(args["groups"])
    if name == "audit_spec_contrast":
        if "groups" not in args:
            raise ValueError("Missing required argument: groups")
        return audit_spec_contrast(args["groups"], min_ratio=float(args.get("min_ratio", 4.5)))
    if name == "render_palette_spec_html":
        if "groups" not in args:
            raise ValueError("Missing required argument: groups")
        return render_palette_spec_html(args["groups"], title=str(args.get("title", "Color Swatch Specification")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Interactive Zero-JS Color Swatch Spec Sheet")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
