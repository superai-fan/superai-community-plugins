"""Multi-Format Brand Styleguide & Token Pack.

Clean-room pure Python 3.12 stdlib compiler transforming a unified brand spec
(palette, typography, radii, elevation, spacing) into CSS custom properties,
SCSS variables, DTCG JSON tokens, and zero-CDN HTML styleguide sheets.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-brand-kit-export"

DEFAULT_BRAND_SPEC: dict[str, Any] = {
    "name": "SuperAI Horizon",
    "tagline": "Perceptual clarity across light and dark interfaces",
    "colors": {
        "primary": "#2563eb",
        "accent": "#0ea5e9",
        "success": "#059669",
        "warning": "#d97706",
        "danger": "#dc2626",
        "background": "#f8fafc",
        "surface": "#ffffff",
        "text": "#0f172a",
        "muted": "#475569",
        "border": "#cbd5e1",
    },
    "typography": {
        "font-heading": '"Inter", "PingFang SC", "Microsoft YaHei", system-ui, sans-serif',
        "font-body": '"Inter", "PingFang SC", "Microsoft YaHei", system-ui, sans-serif',
        "font-mono": '"JetBrains Mono", "Cascadia Mono", Menlo, Consolas, monospace',
        "size-sm": "0.875rem",
        "size-base": "1rem",
        "size-lg": "1.25rem",
        "size-xl": "1.75rem",
        "line-height-body": "1.6",
    },
    "radii": {
        "sm": "4px",
        "md": "8px",
        "lg": "12px",
        "pill": "9999px",
    },
    "elevation": {
        "e1": "0 1px 2px rgba(15, 23, 42, 0.06), 0 2px 6px rgba(15, 23, 42, 0.04)",
        "e2": "0 4px 10px rgba(15, 23, 42, 0.08), 0 10px 24px rgba(15, 23, 42, 0.06)",
    },
    "spacing": {
        "xs": "4px",
        "sm": "8px",
        "md": "16px",
        "lg": "24px",
        "xl": "32px",
    },
}

REQUIRED_SECTIONS: tuple[str, ...] = ("colors", "typography", "radii", "elevation", "spacing")
SUPPORTED_FORMATS: tuple[str, ...] = ("css", "scss", "json", "html")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_brand_spec",
        "description": "Validate a brand spec dict for required sections, hex syntax, and text-on-surface WCAG contrast.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object", "description": "Brand spec dict (defaults to DEFAULT_BRAND_SPEC)."},
            },
        },
    },
    {
        "name": "export_brand_bundle",
        "description": "Compile a brand spec into CSS variables, SCSS variables, DTCG JSON tokens, and/or zero-CDN HTML styleguide.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "prefix": {"type": "string", "description": "Token variable prefix (default 'brand')."},
                "formats": {
                    "type": "array",
                    "items": {"type": "string", "enum": list(SUPPORTED_FORMATS)},
                },
            },
        },
    },
    {
        "name": "render_styleguide_html",
        "description": "Render a standalone zero-CDN HTML styleguide page showing swatches, typography, radii, and elevation cards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "prefix": {"type": "string"},
            },
        },
    },
    {
        "name": "get_default_brand_spec",
        "description": "Return a complete sample brand specification template.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _slug(raw: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "-", raw.strip().lower()).strip("-") or "token"


def _parse_hex(color: str) -> tuple[int, int, int] | None:
    if not isinstance(color, str):
        return None
    raw = color.strip()
    if raw.startswith("#"):
        raw = raw[1:]
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6:
        return None
    try:
        return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))
    except ValueError:
        return None


def _luminance(rgb: tuple[int, int, int]) -> float:
    chans: list[float] = []
    for raw in rgb:
        s = raw / 255.0
        chans.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * chans[0] + 0.7152 * chans[1] + 0.0722 * chans[2]


def _contrast_ratio(fg_hex: str, bg_hex: str) -> float | None:
    fr, br = _parse_hex(fg_hex), _parse_hex(bg_hex)
    if fr is None or br is None:
        return None
    l1, l2 = _luminance(fr), _luminance(br)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def validate_brand_spec(spec: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate completeness, hex syntax, and basic WCAG contrast of a brand spec."""
    data = spec if spec is not None else DEFAULT_BRAND_SPEC
    if not isinstance(data, dict):
        raise ValueError("spec must be a JSON object.")

    errors: list[str] = []
    warnings: list[str] = []
    token_count = 0

    for sec in REQUIRED_SECTIONS:
        block = data.get(sec)
        if not isinstance(block, dict) or not block:
            errors.append(f"Missing or empty section: '{sec}'.")
        else:
            token_count += len(block)

    colors = data.get("colors", {}) if isinstance(data.get("colors"), dict) else {}
    for key, val in colors.items():
        if _parse_hex(str(val)) is None:
            errors.append(f"Invalid hex color '{val}' for colors.{key}.")

    contrast_checks: dict[str, float] = {}
    text_hex = colors.get("text")
    for bg_key in ("background", "surface"):
        bg_hex = colors.get(bg_key)
        if text_hex and bg_hex:
            ratio = _contrast_ratio(str(text_hex), str(bg_hex))
            if ratio is not None:
                contrast_checks[f"text_on_{bg_key}"] = round(ratio, 2)
                if ratio < 4.5:
                    warnings.append(f"Low contrast ({ratio:.2f}:1) for colors.text on colors.{bg_key}; aim for >=4.5:1.")

    return {
        "valid": len(errors) == 0,
        "name": str(data.get("name", "Untitled Brand")),
        "token_count": token_count,
        "contrast_checks": contrast_checks,
        "errors": errors,
        "warnings": warnings,
    }


def _emit_css(spec: dict[str, Any], prefix: str) -> str:
    lines = [f"/* {spec.get('name', 'Brand')} Design Tokens */", ":root {"]
    for sec in REQUIRED_SECTIONS:
        for k, v in spec.get(sec, {}).items():
            lines.append(f"  --{prefix}-{sec}-{_slug(k)}: {v};")
    lines.append("}")
    return "\n".join(lines)


def _emit_scss(spec: dict[str, Any], prefix: str) -> str:
    lines = [f"// {spec.get('name', 'Brand')} Design Tokens"]
    for sec in REQUIRED_SECTIONS:
        for k, v in spec.get(sec, {}).items():
            lines.append(f"${prefix}-{sec}-{_slug(k)}: {v};")
    return "\n".join(lines)


def _emit_dtcg_json(spec: dict[str, Any]) -> str:
    sec_types = {
        "colors": "color",
        "typography": "fontFamily",
        "radii": "borderRadius",
        "elevation": "shadow",
        "spacing": "dimension",
    }
    tree: dict[str, Any] = {
        "$metadata": {"name": spec.get("name", "Brand"), "tagline": spec.get("tagline", "")}
    }
    for sec in REQUIRED_SECTIONS:
        block: dict[str, Any] = {}
        for k, v in spec.get(sec, {}).items():
            tok_type = sec_types[sec]
            if sec == "typography":
                if "size" in k:
                    tok_type = "fontSize"
                elif "line-height" in k:
                    tok_type = "lineHeight"
            block[k] = {"$type": tok_type, "$value": v}
        tree[sec] = block
    return json.dumps(tree, indent=2, ensure_ascii=False)


def render_styleguide_html(
    spec: dict[str, Any] | None = None,
    prefix: str = "brand",
) -> dict[str, Any]:
    """Render a standalone zero-CDN HTML brand styleguide page."""
    data = spec if spec is not None else DEFAULT_BRAND_SPEC
    validation = validate_brand_spec(data)
    if not validation["valid"]:
        raise ValueError(f"Invalid brand spec: {'; '.join(validation['errors'])}")
    clean_prefix = _slug(prefix)
    brand_name = html.escape(str(data.get("name", "Brand Styleguide")))
    tagline = html.escape(str(data.get("tagline", "")))
    css_vars = _emit_css(data, clean_prefix)

    swatches = "".join(
        f'<div class="swatch"><div class="chip" style="background:{html.escape(str(v))};"></div>'
        f"<strong>{html.escape(k)}</strong><code>{html.escape(str(v))}</code></div>"
        for k, v in data["colors"].items()
    )
    radius_cards = "".join(
        f'<div class="radius-box" style="border-radius:{html.escape(str(v))};">'
        f"<span>{html.escape(k)}</span><code>{html.escape(str(v))}</code></div>"
        for k, v in data["radii"].items()
    )
    elev_cards = "".join(
        f'<div class="elev-box" style="box-shadow:{html.escape(str(v))};">'
        f"<strong>{html.escape(k)}</strong><small>Surface elevation</small></div>"
        for k, v in data["elevation"].items()
    )
    doc = "\n".join([
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '  <meta charset="utf-8" />',
        f"  <title>{brand_name} — Styleguide</title>",
        "  <style>",
        css_vars,
        f"    body {{ font-family: var(--{clean_prefix}-typography-font-body, system-ui, sans-serif); margin: 32px; background: var(--{clean_prefix}-colors-background, #f8fafc); color: var(--{clean_prefix}-colors-text, #0f172a); }}",
        "    h2 { margin-top: 28px; font-size: 16px; border-bottom: 1px solid #cbd5e1; padding-bottom: 6px; }",
        "    .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 12px; }",
        "    .swatch { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 8px; display: grid; gap: 4px; }",
        "    .chip { height: 56px; border-radius: 6px; border: 1px solid rgba(15,23,42,0.08); }",
        "    .radius-box { background: #ffffff; border: 2px solid #2563eb; padding: 14px; display: grid; place-items: center; gap: 4px; }",
        "    .elev-box { background: #ffffff; border-radius: 10px; padding: 18px; display: grid; gap: 4px; }",
        "    code { font-size: 11px; color: #475569; }",
        "  </style>",
        "</head>",
        "<body>",
        f"  <h1>{brand_name}</h1>",
        f"  <p>{tagline}</p>",
        "  <h2>Colors</h2>",
        f'  <div class="grid">{swatches}</div>',
        "  <h2>Border Radii</h2>",
        f'  <div class="grid">{radius_cards}</div>',
        "  <h2>Elevation</h2>",
        f'  <div class="grid">{elev_cards}</div>',
        "</body>",
        "</html>",
    ])
    return {
        "name": validation["name"],
        "byte_length": len(doc.encode("utf-8")),
        "html": doc,
    }


def export_brand_bundle(
    spec: dict[str, Any] | None = None,
    prefix: str = "brand",
    formats: list[str] | None = None,
) -> dict[str, Any]:
    """Compile a brand spec into one or more requested token/styleguide formats."""
    data = spec if spec is not None else DEFAULT_BRAND_SPEC
    validation = validate_brand_spec(data)
    if not validation["valid"]:
        raise ValueError(f"Invalid brand spec: {'; '.join(validation['errors'])}")
    chosen = formats if formats else list(SUPPORTED_FORMATS)
    for fmt in chosen:
        if fmt not in SUPPORTED_FORMATS:
            raise ValueError(f"Unsupported format: {fmt!r}. Choose from {list(SUPPORTED_FORMATS)}.")

    clean_prefix = _slug(prefix)
    outputs: dict[str, str] = {}
    for fmt in chosen:
        if fmt == "css":
            outputs["css"] = _emit_css(data, clean_prefix)
        elif fmt == "scss":
            outputs["scss"] = _emit_scss(data, clean_prefix)
        elif fmt == "json":
            outputs["json"] = _emit_dtcg_json(data)
        elif fmt == "html":
            outputs["html"] = render_styleguide_html(data, prefix=clean_prefix)["html"]

    return {
        "name": validation["name"],
        "prefix": clean_prefix,
        "token_count": validation["token_count"],
        "warnings": validation["warnings"],
        "formats": chosen,
        "outputs": outputs,
    }


def get_default_brand_spec() -> dict[str, Any]:
    """Return the built-in sample brand specification template."""
    return {"spec": DEFAULT_BRAND_SPEC}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "validate_brand_spec":
            data = validate_brand_spec(spec=args.get("spec"))
        elif name == "export_brand_bundle":
            data = export_brand_bundle(
                spec=args.get("spec"),
                prefix=args.get("prefix", "brand"),
                formats=args.get("formats"),
            )
        elif name == "render_styleguide_html":
            data = render_styleguide_html(spec=args.get("spec"), prefix=args.get("prefix", "brand"))
        elif name == "get_default_brand_spec":
            data = get_default_brand_spec()
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Format Brand Styleguide & Token Pack CLI")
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
