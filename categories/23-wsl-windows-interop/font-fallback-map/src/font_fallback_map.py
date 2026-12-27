#!/usr/bin/env python3
"""Cross-OS Terminal & Editor Font Fallback Map (pure Python 3.12 stdlib).

Offline generator and auditor for harmonized CJK, Latin monospace, symbol,
and emoji font fallback stacks across Windows, WSL, macOS, and Linux.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-font-fallback-map"

VALID_OS = ("windows", "wsl", "macos", "linux")
VALID_PRESETS = ("minimal", "cjk_clean", "nerd_cjk")

OS_FONTS: dict[str, dict[str, list[str]]] = {
    "windows": {
        "latin": ["Cascadia Code", "Consolas"],
        "symbols": ["Symbols Nerd Font Mono", "Cascadia Code PL"],
        "cjk": ["Sarasa Mono SC", "Microsoft YaHei UI"],
        "emoji": ["Segoe UI Emoji"],
    },
    "wsl": {
        "latin": ["JetBrains Mono", "DejaVu Sans Mono"],
        "symbols": ["Symbols Nerd Font Mono"],
        "cjk": ["Sarasa Mono SC", "Noto Sans Mono CJK SC"],
        "emoji": ["Noto Color Emoji"],
    },
    "macos": {
        "latin": ["SF Mono", "Menlo"],
        "symbols": ["Symbols Nerd Font Mono"],
        "cjk": ["Sarasa Mono SC", "PingFang SC"],
        "emoji": ["Apple Color Emoji"],
    },
    "linux": {
        "latin": ["JetBrains Mono", "Liberation Mono"],
        "symbols": ["Symbols Nerd Font Mono"],
        "cjk": ["Noto Sans Mono CJK SC", "WenQuanYi Zen Hei Mono"],
        "emoji": ["Noto Color Emoji"],
    },
}

PROPORTIONAL_WARN = frozenset({
    "arial",
    "helvetica",
    "times new roman",
    "georgia",
    "verdana",
    "inter",
    "roboto",
    "segoe ui",
})
CJK_HINTS = ("cjk", "sarasa", "yahei", "pingfang", "wenquanyi", "han sans", "heiti", "simhei", "noto sans mono cjk")
SYMBOL_HINTS = ("nerd", "powerline", "symbols", "pl")
EMOJI_HINTS = ("emoji",)
GENERIC_FAMILIES = frozenset({"monospace", "ui-monospace"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_fallback_stack",
        "description": (
            "Generate a harmonized monospace font fallback stack covering Latin, "
            "optional Nerd symbols, CJK, and emoji for a target OS."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "os_name": {
                    "type": "string",
                    "enum": ["windows", "wsl", "macos", "linux"],
                    "default": "wsl",
                },
                "preset": {
                    "type": "string",
                    "enum": ["minimal", "cjk_clean", "nerd_cjk"],
                    "default": "nerd_cjk",
                },
                "primary_latin": {"type": "string", "default": ""},
                "include_emoji": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "audit_font_stack",
        "description": (
            "Audit a custom font fallback list for duplicates, proportional fonts, "
            "missing CJK/symbol/generic fallbacks, and CSS quoting needs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "stack": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "require_cjk": {"type": "boolean", "default": True},
                "require_symbols": {"type": "boolean", "default": False},
            },
            "required": ["stack"],
        },
    },
    {
        "name": "export_editor_config",
        "description": (
            "Export a harmonized font stack as editor_json, terminal_json, css, "
            "or fontconfig_xml configuration text."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "os_name": {
                    "type": "string",
                    "enum": ["windows", "wsl", "macos", "linux"],
                    "default": "wsl",
                },
                "preset": {
                    "type": "string",
                    "enum": ["minimal", "cjk_clean", "nerd_cjk"],
                    "default": "nerd_cjk",
                },
                "target_format": {
                    "type": "string",
                    "enum": ["editor_json", "terminal_json", "css", "fontconfig_xml"],
                    "default": "editor_json",
                },
                "font_size": {"type": "integer", "default": 14},
                "primary_latin": {"type": "string", "default": ""},
            },
        },
    },
    {
        "name": "compare_os_coverage",
        "description": (
            "Compare glyph coverage (latin, symbols, cjk, emoji) and stack sizes "
            "across Windows, WSL, macOS, and Linux."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {
                    "type": "string",
                    "enum": ["minimal", "cjk_clean", "nerd_cjk"],
                    "default": "nerd_cjk",
                },
                "primary_latin": {"type": "string", "default": ""},
            },
        },
    },
]


def _quote_css_font(name: str) -> str:
    lower = name.lower()
    if lower in GENERIC_FAMILIES:
        return lower
    if " " in name or "-" in name and any(ch.isdigit() for ch in name):
        return f"'{name}'"
    return name


def _detect_coverage(stack: list[str]) -> dict[str, bool]:
    lowers = [s.lower() for s in stack]
    has_latin = any(s not in GENERIC_FAMILIES for s in lowers)
    has_cjk = any(any(h in s for h in CJK_HINTS) for s in lowers)
    has_symbols = any(any(h in s for h in SYMBOL_HINTS) for s in lowers)
    has_emoji = any(any(h in s for h in EMOJI_HINTS) for s in lowers)
    has_generic = any(s in GENERIC_FAMILIES for s in lowers)
    return {
        "latin": has_latin,
        "symbols": has_symbols,
        "cjk": has_cjk,
        "emoji": has_emoji,
        "generic_fallback": has_generic,
    }


def _dedup_preserve(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for raw in items:
        clean = raw.strip().strip("'").strip('"')
        if not clean:
            continue
        key = clean.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(clean)
    return out


def build_fallback_stack(
    os_name: str = "wsl",
    preset: str = "nerd_cjk",
    primary_latin: str = "",
    include_emoji: bool = True,
) -> dict[str, Any]:
    """Build a harmonized monospace font fallback stack for a target OS."""
    target = os_name.strip().lower()
    if target not in VALID_OS:
        raise ValueError(f"Unsupported os_name: {os_name}")
    if preset not in VALID_PRESETS:
        raise ValueError(f"Unsupported preset: {preset}")

    pool = OS_FONTS[target]
    raw_stack: list[str] = []
    if primary_latin.strip():
        raw_stack.append(primary_latin.strip())
    raw_stack.extend(pool["latin"])
    if preset == "nerd_cjk":
        raw_stack.extend(pool["symbols"])
    if preset in ("cjk_clean", "nerd_cjk"):
        raw_stack.extend(pool["cjk"])
    if include_emoji and preset != "minimal":
        raw_stack.extend(pool["emoji"])
    raw_stack.append("monospace")

    stack = _dedup_preserve(raw_stack)
    css_value = ", ".join(_quote_css_font(name) for name in stack)
    return {
        "os_name": target,
        "preset": preset,
        "stack": stack,
        "css_font_family": css_value,
        "coverage": _detect_coverage(stack),
    }


def audit_font_stack(
    stack: list[str],
    require_cjk: bool = True,
    require_symbols: bool = False,
) -> dict[str, Any]:
    """Audit a custom font list for ordering, coverage, and monospace hygiene."""
    if not isinstance(stack, list):
        raise ValueError("stack must be a list of font names")

    findings: list[dict[str, Any]] = []
    seen: dict[str, int] = {}
    cleaned: list[str] = []

    for idx, raw in enumerate(stack):
        name = str(raw).strip().strip("'").strip('"')
        if not name:
            findings.append({
                "code": "EMPTY_FONT_ENTRY",
                "severity": "warning",
                "font": raw,
                "message": f"Empty font name at index {idx}.",
            })
            continue
        key = name.lower()
        if key in seen:
            findings.append({
                "code": "DUPLICATE_FONT",
                "severity": "warning",
                "font": name,
                "message": f"Duplicate font {name!r} (first seen at index {seen[key]}).",
            })
            continue
        seen[key] = idx
        cleaned.append(name)

        if key in PROPORTIONAL_WARN:
            findings.append({
                "code": "PROPORTIONAL_FONT_IN_STACK",
                "severity": "error",
                "font": name,
                "message": f"Font {name!r} is proportional and breaks terminal column alignment.",
            })

    cov = _detect_coverage(cleaned)
    if require_cjk and not cov["cjk"]:
        findings.append({
            "code": "MISSING_CJK_FALLBACK",
            "severity": "warning",
            "font": "",
            "message": "Stack lacks a CJK fallback font (e.g. Sarasa Mono SC or Noto Sans Mono CJK SC).",
        })
    if require_symbols and not cov["symbols"]:
        findings.append({
            "code": "MISSING_SYMBOL_FALLBACK",
            "severity": "warning",
            "font": "",
            "message": "Stack lacks a Nerd/symbol fallback font.",
        })
    if not cov["generic_fallback"]:
        findings.append({
            "code": "MISSING_GENERIC_MONOSPACE",
            "severity": "info",
            "font": "",
            "message": "Append 'monospace' at the end of the stack as a universal fallback.",
        })

    weights = {"error": 20, "warning": 8, "info": 2}
    score = max(0, 100 - sum(weights.get(f["severity"], 0) for f in findings))
    return {
        "valid": not any(f["severity"] == "error" for f in findings),
        "font_count": len(cleaned),
        "coverage": cov,
        "findings": findings,
        "hygiene_score": score,
    }


def export_editor_config(
    os_name: str = "wsl",
    preset: str = "nerd_cjk",
    target_format: str = "editor_json",
    font_size: int = 14,
    primary_latin: str = "",
) -> dict[str, Any]:
    """Render harmonized font stacks into editor, terminal, CSS, or fontconfig formats."""
    if target_format not in ("editor_json", "terminal_json", "css", "fontconfig_xml"):
        raise ValueError(f"Unsupported target_format: {target_format}")
    if font_size < 6 or font_size > 72:
        raise ValueError("font_size must be between 6 and 72")

    built = build_fallback_stack(os_name=os_name, preset=preset, primary_latin=primary_latin)
    stack = built["stack"]
    css_family = built["css_font_family"]

    if target_format == "editor_json":
        rendered = json.dumps(
            {
                "editor.fontFamily": css_family,
                "editor.fontSize": font_size,
                "editor.fontLigatures": True,
                "terminal.integrated.fontFamily": css_family,
            },
            indent=2,
            ensure_ascii=False,
        )
    elif target_format == "terminal_json":
        rendered = json.dumps(
            {
                "font": {
                    "face": stack[0] if stack else "monospace",
                    "size": font_size,
                    "fallback": stack[1:],
                }
            },
            indent=2,
            ensure_ascii=False,
        )
    elif target_format == "css":
        rendered = (
            ":root {\n"
            f"  --font-mono-stack: {css_family};\n"
            f"  --font-mono-size: {font_size}px;\n"
            "}\n"
        )
    else:
        pref_lines = "\n".join(f"      <family>{html.escape(f)}</family>" for f in stack)
        rendered = (
            '<?xml version="1.0"?>\n'
            "<fontconfig>\n"
            "  <alias>\n"
            "    <family>monospace</family>\n"
            "    <prefer>\n"
            f"{pref_lines}\n"
            "    </prefer>\n"
            "  </alias>\n"
            "</fontconfig>\n"
        )

    return {
        "os_name": built["os_name"],
        "preset": preset,
        "target_format": target_format,
        "rendered": rendered,
    }


def compare_os_coverage(
    preset: str = "nerd_cjk",
    primary_latin: str = "",
) -> dict[str, Any]:
    """Compare glyph coverage across Windows, WSL, macOS, and Linux."""
    rows: dict[str, dict[str, Any]] = {}
    for os_name in VALID_OS:
        built = build_fallback_stack(os_name=os_name, preset=preset, primary_latin=primary_latin)
        rows[os_name] = {
            "primary_font": built["stack"][0],
            "stack_length": len(built["stack"]),
            "coverage": built["coverage"],
            "stack": built["stack"],
        }
    return {
        "preset": preset,
        "os_count": len(rows),
        "all_cover_cjk": all(r["coverage"]["cjk"] for r in rows.values()),
        "comparison": rows,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the font fallback mapper."""
    args = arguments or {}
    if name == "build_fallback_stack":
        return build_fallback_stack(
            os_name=args.get("os_name", "wsl"),
            preset=args.get("preset", "nerd_cjk"),
            primary_latin=args.get("primary_latin", ""),
            include_emoji=bool(args.get("include_emoji", True)),
        )
    if name == "audit_font_stack":
        return audit_font_stack(
            stack=args["stack"],
            require_cjk=bool(args.get("require_cjk", True)),
            require_symbols=bool(args.get("require_symbols", False)),
        )
    if name == "export_editor_config":
        return export_editor_config(
            os_name=args.get("os_name", "wsl"),
            preset=args.get("preset", "nerd_cjk"),
            target_format=args.get("target_format", "editor_json"),
            font_size=int(args.get("font_size", 14)),
            primary_latin=args.get("primary_latin", ""),
        )
    if name == "compare_os_coverage":
        return compare_os_coverage(
            preset=args.get("preset", "nerd_cjk"),
            primary_latin=args.get("primary_latin", ""),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-OS Terminal & Editor Font Fallback Map")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")

    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
