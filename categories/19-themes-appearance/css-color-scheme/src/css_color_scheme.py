"""Pure-stdlib CSS light-dark() and dual-theme color-scheme compiler."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-color-scheme"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compile_light_dark_css",
        "description": "Compile paired light and dark token maps into CSS light-dark() rules with optional legacy fallbacks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "light": {"type": "object", "description": "Light theme token-to-color mapping."},
                "dark": {"type": "object", "description": "Dark theme token-to-color mapping."},
                "prefix": {"type": "string", "default": "color"},
                "include_legacy_fallback": {"type": "boolean", "default": True},
            },
            "required": ["light", "dark"],
        },
    },
    {
        "name": "audit_dual_theme_parity",
        "description": "Audit paired light/dark token maps for missing keys and contrast checks on text/surface tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "light": {"type": "object"},
                "dark": {"type": "object"},
            },
            "required": ["light", "dark"],
        },
    },
    {
        "name": "convert_legacy_vars_to_light_dark",
        "description": "Parse :root and dark-theme CSS custom properties and emit consolidated light-dark() rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Legacy dual-theme CSS snippet."},
            },
            "required": ["css"],
        },
    },
    {
        "name": "build_theme_toggle_css",
        "description": "Emit color-scheme CSS rules supporting system, forced-light, and forced-dark theme toggles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "attr_name": {"type": "string", "default": "data-theme"},
            },
        },
    },
]


def _normalize_var_name(key: str, prefix: str) -> str:
    clean_key = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(key).strip().lstrip("-")).strip("-").lower()
    if not clean_key:
        raise ValueError(f"Invalid token key: {key!r}")
    if str(key).strip().startswith("--"):
        return f"--{clean_key}"
    clean_prefix = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(prefix).strip()).strip("-").lower()
    return f"--{clean_prefix}-{clean_key}" if clean_prefix else f"--{clean_key}"


def _parse_hex(color: str) -> tuple[int, int, int] | None:
    cleaned = str(color).strip().lower()
    if re.fullmatch(r"#[0-9a-f]{3}", cleaned):
        cleaned = f"#{cleaned[1]*2}{cleaned[2]*2}{cleaned[3]*2}"
    if re.fullmatch(r"#[0-9a-f]{6}", cleaned):
        return (int(cleaned[1:3], 16), int(cleaned[3:5], 16), int(cleaned[5:7], 16))
    return None


def _contrast_ratio(hex_a: str, hex_b: str) -> float | None:
    rgb_a = _parse_hex(hex_a)
    rgb_b = _parse_hex(hex_b)
    if rgb_a is None or rgb_b is None:
        return None

    def _lum(rgb: tuple[int, int, int]) -> float:
        lin = [(c / 255.0) / 12.92 if c / 255.0 <= 0.03928 else (((c / 255.0) + 0.055) / 1.055) ** 2.4 for c in rgb]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

    la, lb = _lum(rgb_a), _lum(rgb_b)
    return round((max(la, lb) + 0.05) / (min(la, lb) + 0.05), 2)


def _validate_map(mapping: Any, label: str) -> dict[str, str]:
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError(f"{label} must be a non-empty JSON object.")
    out: dict[str, str] = {}
    for k, v in mapping.items():
        val = str(v).strip()
        if not val:
            raise ValueError(f"Empty color value for {label}.{k}")
        out[str(k).strip()] = val
    return out


def audit_dual_theme_parity(light: dict[str, str], dark: dict[str, str]) -> dict[str, Any]:
    """Check key symmetry and text/surface contrast across light and dark maps."""
    l_map = _validate_map(light, "light")
    d_map = _validate_map(dark, "dark")
    l_keys = set(l_map)
    d_keys = set(d_map)
    missing_in_dark = sorted(l_keys - d_keys)
    missing_in_light = sorted(d_keys - l_keys)

    findings: list[dict[str, Any]] = []
    for k in missing_in_dark:
        findings.append({"severity": "error", "code": "missing_in_dark", "key": k, "message": f"Token '{k}' missing in dark map."})
    for k in missing_in_light:
        findings.append({"severity": "error", "code": "missing_in_light", "key": k, "message": f"Token '{k}' missing in light map."})

    # Contrast spot-check for common surface/bg + text/fg pairs
    bg_keys = ("surface", "bg", "background")
    fg_keys = ("text", "fg", "foreground", "ink")
    contrast_checks: dict[str, float] = {}
    for mode_name, mode_map in (("light", l_map), ("dark", d_map)):
        bg_key = next((k for k in bg_keys if k in mode_map), None)
        fg_key = next((k for k in fg_keys if k in mode_map), None)
        if bg_key and fg_key:
            ratio = _contrast_ratio(mode_map[fg_key], mode_map[bg_key])
            if ratio is not None:
                contrast_checks[mode_name] = ratio
                if ratio < 4.5:
                    findings.append({
                        "severity": "warning",
                        "code": "low_theme_contrast",
                        "mode": mode_name,
                        "ratio": ratio,
                        "message": f"{mode_name} {fg_key}/{bg_key} contrast is {ratio}:1 (< 4.5:1).",
                    })

    return {
        "in_sync": not missing_in_dark and not missing_in_light,
        "shared_count": len(l_keys & d_keys),
        "missing_in_dark": missing_in_dark,
        "missing_in_light": missing_in_light,
        "contrast_checks": contrast_checks,
        "findings": findings,
    }


def compile_light_dark_css(
    light: dict[str, str],
    dark: dict[str, str],
    prefix: str = "color",
    include_legacy_fallback: bool = True,
) -> dict[str, Any]:
    """Compile paired light/dark token maps into CSS light-dark() with optional fallbacks."""
    l_map = _validate_map(light, "light")
    d_map = _validate_map(dark, "dark")
    parity = audit_dual_theme_parity(l_map, d_map)
    all_keys = sorted(set(l_map) | set(d_map))

    legacy_light_lines = [":root {", "  color-scheme: light dark;"]
    legacy_dark_lines = ["  :root {"]
    data_dark_lines = ['[data-theme="dark"], .dark {', "  color-scheme: dark;"]
    modern_lines = ["@supports (color: light-dark(#fff, #000)) {", "  :root {", "    color-scheme: light dark;"]

    pairs: list[dict[str, str]] = []
    for key in all_keys:
        var_name = _normalize_var_name(key, prefix)
        lv = l_map.get(key, d_map.get(key, "#ffffff"))
        dv = d_map.get(key, l_map.get(key, "#0f172a"))
        legacy_light_lines.append(f"  {var_name}: {lv};")
        legacy_dark_lines.append(f"    {var_name}: {dv};")
        data_dark_lines.append(f"  {var_name}: {dv};")
        modern_lines.append(f"    {var_name}: light-dark({lv}, {dv});")
        pairs.append({"var": var_name, "light": lv, "dark": dv})

    legacy_light_lines.append("}")
    legacy_dark_lines.append("  }")
    data_dark_lines.append("}")
    modern_lines.extend(["  }", "}"])

    sections: list[str] = []
    if include_legacy_fallback:
        sections.append("\n".join(legacy_light_lines))
        sections.append("@media (prefers-color-scheme: dark) {\n" + "\n".join(legacy_dark_lines) + "\n}")
        sections.append("\n".join(data_dark_lines))
    sections.append("\n".join(modern_lines))

    return {
        "plugin_id": PLUGIN_ID,
        "token_count": len(pairs),
        "parity": parity,
        "pairs": pairs,
        "css": "\n\n".join(sections),
    }


def _extract_vars(block_body: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for match in re.finditer(r"(--[a-zA-Z0-9_-]+)\s*[:]\s*([^;{}]+)", block_body):
        found[match.group(1).strip()] = match.group(2).strip()
    return found


def convert_legacy_vars_to_light_dark(css: str) -> dict[str, Any]:
    """Extract :root and dark-mode CSS custom properties and emit light-dark() declarations."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("Parameter 'css' must be a non-empty string.")
    cleaned = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    light_vars: dict[str, str] = {}
    dark_vars: dict[str, str] = {}

    # Walk top-level blocks and @media (prefers-color-scheme: dark)
    n = len(cleaned)
    idx = 0
    while idx < n:
        open_pos = cleaned.find("{", idx)
        if open_pos == -1:
            break
        header = re.sub(r"\s+", " ", cleaned[idx:open_pos]).strip().lower()
        depth = 1
        pos = open_pos + 1
        while pos < n and depth > 0:
            if cleaned[pos] == "{":
                depth += 1
            elif cleaned[pos] == "}":
                depth -= 1
            pos += 1
        if depth != 0:
            raise ValueError("Unbalanced braces in CSS input.")
        body = cleaned[open_pos + 1 : pos - 1]
        if header.startswith("@media") and "prefers-color-scheme" in header and "dark" in header:
            dark_vars.update(_extract_vars(body))
        elif "dark" in header:
            dark_vars.update(_extract_vars(body))
        elif ":root" in header:
            light_vars.update(_extract_vars(body))
        idx = pos

    merged_keys = sorted(set(light_vars) | set(dark_vars))
    if not merged_keys:
        raise ValueError("No CSS custom properties found in input.")
    lines = [":root {", "  color-scheme: light dark;"]
    converted: list[dict[str, str]] = []
    for var_name in merged_keys:
        lv = light_vars.get(var_name)
        dv = dark_vars.get(var_name)
        if lv and dv:
            lines.append(f"  {var_name}: light-dark({lv}, {dv});")
            converted.append({"var": var_name, "light": lv, "dark": dv})
        elif lv:
            lines.append(f"  {var_name}: {lv};")
        elif dv:
            lines.append(f"  {var_name}: {dv};")
    lines.append("}")
    return {
        "total_vars": len(merged_keys),
        "paired_count": len(converted),
        "pairs": converted,
        "css": "\n".join(lines),
    }


def build_theme_toggle_css(attr_name: str = "data-theme") -> dict[str, Any]:
    """Generate clean three-state (system/light/dark) color-scheme rules."""
    safe_attr = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(attr_name).strip()).strip("-").lower() or "data-theme"
    css = (
        ":root {\n"
        "  color-scheme: light dark;\n"
        "}\n\n"
        f':root[{safe_attr}="light"] {{\n'
        "  color-scheme: light;\n"
        "}\n\n"
        f':root[{safe_attr}="dark"] {{\n'
        "  color-scheme: dark;\n"
        "}"
    )
    return {"attr_name": safe_attr, "css": css}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for css-color-scheme."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "compile_light_dark_css":
        return compile_light_dark_css(
            light=args["light"],
            dark=args["dark"],
            prefix=args.get("prefix", "color"),
            include_legacy_fallback=bool(args.get("include_legacy_fallback", True)),
        )
    if name == "audit_dual_theme_parity":
        return audit_dual_theme_parity(light=args["light"], dark=args["dark"])
    if name == "convert_legacy_vars_to_light_dark":
        return convert_legacy_vars_to_light_dark(css=args["css"])
    if name == "build_theme_toggle_css":
        return build_theme_toggle_css(attr_name=args.get("attr_name", "data-theme"))
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CSS light-dark() dual-theme compiler CLI")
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
