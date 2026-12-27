"""Multi-Platform Theme Exporter CSS/Swift/XML.

Clean-room pure Python 3.12 stdlib compiler transforming semantic JSON color,
typography, and spacing tokens into CSS custom properties, SwiftUI Color
extensions, Android colors.xml resources, and Jetpack Compose objects.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-token-export"

SUPPORTED_TARGETS: tuple[str, ...] = ("css", "swiftui", "android_xml", "compose")

DEFAULT_THEME_TOKENS: dict[str, dict[str, Any]] = {
    "colors": {
        "brandPrimary": "#2563eb",
        "brandAccent": "#0ea5e9",
        "surfaceCanvas": "#f8fafc",
        "surfaceCard": "#ffffff",
        "textPrimary": "#0f172a",
        "textMuted": "#475569",
        "statusSuccess": "#059669",
        "statusDanger": "#dc2626",
    },
    "spacing": {
        "xs": 4,
        "sm": 8,
        "md": 16,
        "lg": 24,
        "xl": 32,
    },
    "typography": {
        "bodySize": 16,
        "titleSize": 24,
        "captionSize": 12,
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "export_theme_targets",
        "description": "Compile semantic JSON theme tokens into CSS, SwiftUI, Android colors.xml, and/or Jetpack Compose code.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object", "description": "Theme token dict with colors, spacing, typography."},
                "targets": {"type": "array", "items": {"type": "string", "enum": list(SUPPORTED_TARGETS)}},
                "namespace": {"type": "string", "description": "Prefix/object name (default 'AppTheme')."},
            },
        },
    },
    {
        "name": "convert_color_literal",
        "description": "Convert a hex color into CSS, SwiftUI sRGB, Android XML #AARRGGBB, and Compose 0xAARRGGBB formats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hex": {"type": "string"},
                "alpha": {"type": "number", "description": "Opacity in [0.0, 1.0] (default 1.0)."},
            },
            "required": ["hex"],
        },
    },
    {
        "name": "validate_theme_tokens",
        "description": "Validate semantic theme token structure, hex color syntax, and numeric dimension values.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object"},
            },
        },
    },
    {
        "name": "get_sample_theme",
        "description": "Return a built-in semantic theme specification template.",
        "inputSchema": {"type": "object", "properties": {}},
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


def _split_words(name: str) -> list[str]:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name.strip())
    return [tok.lower() for tok in re.split(r"[^a-zA-Z0-9]+", spaced) if tok]


def _to_kebab(name: str) -> str:
    return "-".join(_split_words(name)) or "token"


def _to_snake(name: str) -> str:
    return "_".join(_split_words(name)) or "token"


def _to_camel(name: str) -> str:
    words = _split_words(name)
    if not words:
        return "token"
    return words[0] + "".join(w.capitalize() for w in words[1:])


def _to_pascal(name: str) -> str:
    words = _split_words(name)
    return "".join(w.capitalize() for w in words) or "AppTheme"


def convert_color_literal(hex_color: str, alpha: float = 1.0) -> dict[str, Any]:
    """Convert a hex color into CSS, SwiftUI, Android XML, and Compose literals."""
    if not (0.0 <= alpha <= 1.0):
        raise ValueError("alpha must be between 0.0 and 1.0.")
    r, g, b = _parse_hex(hex_color)
    a_byte = int(round(alpha * 255.0))
    hex6 = f"#{r:02x}{g:02x}{b:02x}"
    argb = f"{a_byte:02X}{r:02X}{g:02X}{b:02X}"
    return {
        "hex": hex6,
        "alpha": round(alpha, 3),
        "css": hex6 if alpha >= 0.999 else f"rgba({r}, {g}, {b}, {alpha:.2f})",
        "swiftui": f"Color(.sRGB, red: {r/255.0:.4f}, green: {g/255.0:.4f}, blue: {b/255.0:.4f}, opacity: {alpha:.2f})",
        "android_xml": f"#{argb}",
        "compose": f"Color(0x{argb})",
    }


def validate_theme_tokens(tokens: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate colors, spacing, and typography token groups."""
    data = tokens if tokens is not None else DEFAULT_THEME_TOKENS
    if not isinstance(data, dict):
        raise ValueError("tokens must be a JSON object.")
    errors: list[str] = []
    counts: dict[str, int] = {}

    for group in ("colors", "spacing", "typography"):
        block = data.get(group, {})
        if not isinstance(block, dict):
            errors.append(f"Section '{group}' must be a mapping.")
            continue
        counts[group] = len(block)
        for k, v in block.items():
            if group == "colors":
                try:
                    _parse_hex(str(v))
                except ValueError as exc:
                    errors.append(f"colors.{k}: {exc}")
            else:
                if isinstance(v, bool) or not isinstance(v, (int, float)) or float(v) < 0:
                    errors.append(f"{group}.{k}: expected non-negative number, got {v!r}")

    return {
        "valid": len(errors) == 0,
        "total_tokens": sum(counts.values()),
        "counts": counts,
        "errors": errors,
    }


def _emit_css(data: dict[str, Any], ns_kebab: str) -> str:
    lines = [":root {"]
    for k, v in data.get("colors", {}).items():
        r, g, b = _parse_hex(str(v))
        lines.append(f"  --{ns_kebab}-color-{_to_kebab(k)}: #{r:02x}{g:02x}{b:02x};")
    for k, v in data.get("spacing", {}).items():
        lines.append(f"  --{ns_kebab}-space-{_to_kebab(k)}: {v:g}px;")
    for k, v in data.get("typography", {}).items():
        lines.append(f"  --{ns_kebab}-type-{_to_kebab(k)}: {v:g}px;")
    lines.append("}")
    return "\n".join(lines)


def _emit_swiftui(data: dict[str, Any], ns_pascal: str) -> str:
    lines = ["import SwiftUI", "", f"public enum {ns_pascal}Color {{"]
    for k, v in data.get("colors", {}).items():
        lit = convert_color_literal(str(v))["swiftui"]
        lines.append(f"    public static let {_to_camel(k)} = {lit}")
    lines.extend(["}", "", f"public enum {ns_pascal}Spacing {{"])
    for k, v in data.get("spacing", {}).items():
        lines.append(f"    public static let {_to_camel(k)}: CGFloat = {float(v):g}")
    lines.extend(["}", "", f"public enum {ns_pascal}Type {{"])
    for k, v in data.get("typography", {}).items():
        lines.append(f"    public static let {_to_camel(k)}: CGFloat = {float(v):g}")
    lines.append("}")
    return "\n".join(lines)


def _emit_android_xml(data: dict[str, Any], ns_snake: str) -> str:
    lines = ['<?xml version="1.0" encoding="utf-8"?>', "<resources>"]
    for k, v in data.get("colors", {}).items():
        argb = convert_color_literal(str(v))["android_xml"]
        lines.append(f'    <color name="{html.escape(ns_snake)}_{_to_snake(k)}">{argb}</color>')
    for k, v in data.get("spacing", {}).items():
        lines.append(f'    <dimen name="{html.escape(ns_snake)}_space_{_to_snake(k)}">{float(v):g}dp</dimen>')
    for k, v in data.get("typography", {}).items():
        lines.append(f'    <dimen name="{html.escape(ns_snake)}_type_{_to_snake(k)}">{float(v):g}sp</dimen>')
    lines.append("</resources>")
    return "\n".join(lines)


def _emit_compose(data: dict[str, Any], ns_pascal: str) -> str:
    lines = [
        "import androidx.compose.ui.graphics.Color",
        "import androidx.compose.ui.unit.dp",
        "import androidx.compose.ui.unit.sp",
        "",
        f"object {ns_pascal} {{",
        "    object Colors {",
    ]
    for k, v in data.get("colors", {}).items():
        lit = convert_color_literal(str(v))["compose"]
        lines.append(f"        val {_to_pascal(k)} = {lit}")
    lines.extend(["    }", "    object Spacing {"])
    for k, v in data.get("spacing", {}).items():
        lines.append(f"        val {_to_pascal(k)} = {float(v):g}.dp")
    lines.extend(["    }", "    object Typography {"])
    for k, v in data.get("typography", {}).items():
        lines.append(f"        val {_to_pascal(k)} = {float(v):g}.sp")
    lines.extend(["    }", "}"])
    return "\n".join(lines)


def export_theme_targets(
    tokens: dict[str, Any] | None = None,
    targets: list[str] | None = None,
    namespace: str = "AppTheme",
) -> dict[str, Any]:
    """Compile semantic theme tokens into the requested platform code outputs."""
    data = tokens if tokens is not None else DEFAULT_THEME_TOKENS
    validation = validate_theme_tokens(data)
    if not validation["valid"]:
        raise ValueError(f"Invalid theme tokens: {'; '.join(validation['errors'])}")
    chosen = targets if targets else list(SUPPORTED_TARGETS)
    for tgt in chosen:
        if tgt not in SUPPORTED_TARGETS:
            raise ValueError(f"Unsupported target: {tgt!r}. Choose from {list(SUPPORTED_TARGETS)}.")

    ns_kebab = _to_kebab(namespace)
    ns_snake = _to_snake(namespace)
    ns_pascal = _to_pascal(namespace)

    outputs: dict[str, str] = {}
    for tgt in chosen:
        if tgt == "css":
            outputs["css"] = _emit_css(data, ns_kebab)
        elif tgt == "swiftui":
            outputs["swiftui"] = _emit_swiftui(data, ns_pascal)
        elif tgt == "android_xml":
            outputs["android_xml"] = _emit_android_xml(data, ns_snake)
        elif tgt == "compose":
            outputs["compose"] = _emit_compose(data, ns_pascal)

    return {
        "namespace": ns_pascal,
        "total_tokens": validation["total_tokens"],
        "targets": chosen,
        "outputs": outputs,
    }


def get_sample_theme() -> dict[str, Any]:
    """Return the built-in semantic theme specification template."""
    return {"tokens": DEFAULT_THEME_TOKENS}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "export_theme_targets":
            data = export_theme_targets(
                tokens=args.get("tokens"),
                targets=args.get("targets"),
                namespace=args.get("namespace", "AppTheme"),
            )
        elif name == "convert_color_literal":
            data = convert_color_literal(hex_color=args["hex"], alpha=float(args.get("alpha", 1.0)))
        elif name == "validate_theme_tokens":
            data = validate_theme_tokens(tokens=args.get("tokens"))
        elif name == "get_sample_theme":
            data = get_sample_theme()
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Platform Theme Exporter CLI")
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
