"""Pure-stdlib CSS unit consistency auditor (px, rem, em, vh/dvh, line-height)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-unit-auditor"

_SPACING_PROPS = frozenset({
    "padding", "padding-top", "padding-right", "padding-bottom", "padding-left",
    "padding-inline", "padding-block",
    "margin", "margin-top", "margin-right", "margin-bottom", "margin-left",
    "margin-inline", "margin-block",
    "gap", "row-gap", "column-gap",
})

_VIEWPORT_HEIGHT_PROPS = frozenset({"height", "min-height", "max-height"})
_UNIT_PATTERN = r"(-?\d+(?:\.\d+)?)(px|rem|em|dvh|svh|lvh|vh|dvw|svw|lvw|vw|ch|pt|%)"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_css_units",
        "description": "Audit CSS for raw px fonts, 100vh mobile traps, fixed line-heights, em nesting, and mixed spacing units.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
                "allow_em_font_size": {"type": "boolean", "default": False},
            },
            "required": ["css"],
        },
    },
    {
        "name": "summarize_unit_usage",
        "description": "Summarize CSS unit frequency overall and grouped by property category.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "convert_px_to_rem",
        "description": "Convert px values on targeted CSS properties into rem units using a configurable base pixel size.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "base_px": {"type": "number", "default": 16.0},
                "properties": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["css"],
        },
    },
    {
        "name": "patch_vh_to_dvh",
        "description": "Append progressive 100dvh fallback lines after standalone 100vh viewport height declarations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
            },
            "required": ["css"],
        },
    },
]


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)


def _iter_declarations(css: str) -> list[tuple[str, str]]:
    cleaned = _strip_comments(css)
    decls: list[tuple[str, str]] = []
    for match in re.finditer(r"([a-zA-Z-]+)\s*[:]\s*([^;{}]+)", cleaned):
        prop = match.group(1).strip().lower()
        val = match.group(2).strip()
        if prop and val:
            decls.append((prop, val))
    return decls


def summarize_unit_usage(css: str) -> dict[str, Any]:
    """Count occurrences of every CSS unit across a stylesheet."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("Parameter 'css' must be a non-empty string.")
    total_units: dict[str, int] = {}
    spacing_units: dict[str, int] = {}
    font_units: dict[str, int] = {}
    for prop, val in _iter_declarations(css):
        for _, unit in re.findall(_UNIT_PATTERN, val.lower()):
            total_units[unit] = total_units.get(unit, 0) + 1
            if prop in _SPACING_PROPS:
                spacing_units[unit] = spacing_units.get(unit, 0) + 1
            elif prop == "font-size":
                font_units[unit] = font_units.get(unit, 0) + 1
    return {
        "total_tokens": sum(total_units.values()),
        "units": dict(sorted(total_units.items())),
        "spacing_units": dict(sorted(spacing_units.items())),
        "font_size_units": dict(sorted(font_units.items())),
    }


def audit_css_units(css: str, allow_em_font_size: bool = False) -> dict[str, Any]:
    """Run static CSS unit consistency checks and emit score + findings."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("Parameter 'css' must be a non-empty string.")
    decls = _iter_declarations(css)
    findings: list[dict[str, Any]] = []
    spacing_units_seen: set[str] = set()

    # Track whether a property already declares dvh in the same stylesheet
    dvh_present = any(
        prop in _VIEWPORT_HEIGHT_PROPS and "dvh" in val.lower()
        for prop, val in decls
    )

    for prop, val in decls:
        val_low = val.lower()
        matches = re.findall(_UNIT_PATTERN, val_low)

        if prop == "font-size":
            for num_s, unit in matches:
                if unit == "px":
                    findings.append({
                        "severity": "warning",
                        "code": "px_font_size",
                        "property": prop,
                        "value": val,
                        "message": f"font-size '{val}' uses fixed px; prefer rem for user zoom scaling.",
                    })
                elif unit == "em" and not allow_em_font_size:
                    findings.append({
                        "severity": "info",
                        "code": "em_font_size",
                        "property": prop,
                        "value": val,
                        "message": f"font-size '{val}' uses em which compounds in nested elements; prefer rem.",
                    })
                elif unit == "pt":
                    findings.append({
                        "severity": "info",
                        "code": "pt_screen_font",
                        "property": prop,
                        "value": val,
                        "message": f"font-size '{val}' uses print unit pt; keep pt inside @media print only.",
                    })

        if prop == "line-height":
            for _, unit in matches:
                if unit in {"px", "rem", "em", "pt"}:
                    findings.append({
                        "severity": "warning",
                        "code": "fixed_line_height",
                        "property": prop,
                        "value": val,
                        "message": f"line-height '{val}' has unit '{unit}'; prefer unitless ratios like 1.5.",
                    })

        if prop in _VIEWPORT_HEIGHT_PROPS and re.search(r"\b100vh\b", val_low) and not dvh_present:
            findings.append({
                "severity": "warning",
                "code": "vh_mobile_trap",
                "property": prop,
                "value": val,
                "message": f"{prop}: {val} clips behind mobile browser UI; add a progressive 100dvh declaration.",
            })

        if prop in _SPACING_PROPS:
            for _, unit in matches:
                if unit in {"px", "rem", "em"}:
                    spacing_units_seen.add(unit)

        for num_s, unit in matches:
            if unit == "px" and "." in num_s:
                frac = float(num_s) % 1.0
                if 0.01 < frac < 0.99 and abs(frac - 0.5) > 0.01:
                    findings.append({
                        "severity": "info",
                        "code": "subpixel_px",
                        "property": prop,
                        "value": val,
                        "message": f"Fractional pixel value '{num_s}px' in {prop} may blur across DPR displays.",
                    })

    if len(spacing_units_seen) > 1:
        findings.append({
            "severity": "warning",
            "code": "mixed_spacing_units",
            "property": "spacing",
            "value": ", ".join(sorted(spacing_units_seen)),
            "message": f"Spacing properties mix units: {sorted(spacing_units_seen)}. Standardize on rem or px.",
        })

    penalties = {"error": 20, "warning": 10, "info": 3}
    score = max(0, 100 - sum(penalties.get(f["severity"], 0) for f in findings))
    summary = {
        "errors": sum(1 for f in findings if f["severity"] == "error"),
        "warnings": sum(1 for f in findings if f["severity"] == "warning"),
        "info": sum(1 for f in findings if f["severity"] == "info"),
    }
    return {
        "plugin_id": PLUGIN_ID,
        "score": score,
        "passed": summary["errors"] == 0,
        "declaration_count": len(decls),
        "spacing_units": sorted(spacing_units_seen),
        "summary": summary,
        "findings": findings,
    }


def convert_px_to_rem(
    css: str,
    base_px: float = 16.0,
    properties: list[str] | None = None,
) -> dict[str, Any]:
    """Convert px measurements on targeted CSS properties into rem units."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("Parameter 'css' must be a non-empty string.")
    if base_px <= 0:
        raise ValueError("base_px must be > 0.")
    target_props = (
        {p.strip().lower() for p in properties if p.strip()}
        if properties is not None
        else ({"font-size"} | set(_SPACING_PROPS))
    )
    converted = 0

    def _replace_decl(match: re.Match[str]) -> str:
        nonlocal converted
        prop_raw = match.group(1)
        sep = match.group(2)
        val_raw = match.group(3)
        if prop_raw.strip().lower() not in target_props:
            return match.group(0)

        def _px_sub(px_m: re.Match[str]) -> str:
            nonlocal converted
            px_val = float(px_m.group(1))
            if abs(px_val) < 1e-6:
                return "0"
            rem = round(px_val / base_px, 4)
            converted += 1
            return f"{rem:g}rem"

        new_val = re.sub(r"(-?\d+(?:\.\d+)?)px\b", _px_sub, val_raw)
        return f"{prop_raw}{sep}{new_val}"

    patched = re.sub(r"([a-zA-Z-]+)(\s*[:]\s*)([^;{}]+)", _replace_decl, css)
    return {
        "base_px": base_px,
        "converted_count": converted,
        "patched_css": patched,
    }


def patch_vh_to_dvh(css: str) -> dict[str, Any]:
    """Insert progressive 100dvh declarations immediately after standalone 100vh lines."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("Parameter 'css' must be a non-empty string.")
    out_lines: list[str] = []
    patched_count = 0
    lines = css.splitlines()
    for idx, line in enumerate(lines):
        out_lines.append(line)
        match = re.fullmatch(r"(\s*)((?:min-|max-)?height\s*[:]\s*)([^;{}]*\b100vh\b[^;{}]*)(;?)", line, flags=re.IGNORECASE)
        if match:
            next_line = lines[idx + 1] if idx + 1 < len(lines) else ""
            if "100dvh" not in next_line.lower():
                indent, prop_part, val_part, semi = match.groups()
                dvh_val = re.sub(r"\b100vh\b", "100dvh", val_part, flags=re.IGNORECASE)
                out_lines.append(f"{indent}{prop_part}{dvh_val}{semi or ';'}")
                patched_count += 1
    return {
        "patched_count": patched_count,
        "patched_css": "\n".join(out_lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for css-unit-auditor."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_css_units":
        return audit_css_units(
            css=args["css"],
            allow_em_font_size=bool(args.get("allow_em_font_size", False)),
        )
    if name == "summarize_unit_usage":
        return summarize_unit_usage(css=args["css"])
    if name == "convert_px_to_rem":
        return convert_px_to_rem(
            css=args["css"],
            base_px=float(args.get("base_px", 16.0)),
            properties=args.get("properties"),
        )
    if name == "patch_vh_to_dvh":
        return patch_vh_to_dvh(css=args["css"])
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CSS unit consistency auditor CLI")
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
