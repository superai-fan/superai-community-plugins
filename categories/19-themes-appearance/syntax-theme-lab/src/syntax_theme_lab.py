"""Code Syntax Highlighting Palette Studio.

Clean-room pure Python 3.12 stdlib generator and auditor for code-editor syntax
highlighting themes covering WCAG 2.1 contrast, colorblind separability, comment
contrast tuning, and CSS/JSON export.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-syntax-theme-lab"

SYNTAX_PRESETS: dict[str, dict[str, Any]] = {
    "midnight_slate": {
        "name": "Midnight Slate",
        "variant": "dark",
        "tokens": {
            "background": "#121722",
            "foreground": "#e2e8f0",
            "comment": "#8494ab",
            "line_number": "#6e7e96",
            "selection": "#26334a",
            "keyword": "#c084fc",
            "string": "#6ee7b7",
            "function": "#60a5fa",
            "type": "#fbbf24",
            "number": "#fb923c",
            "operator": "#67e8f9",
            "diff_add": "#4ade80",
            "diff_remove": "#f87171",
            "diff_change": "#fbbf24",
        },
    },
    "ocean_paper": {
        "name": "Ocean Paper",
        "variant": "light",
        "tokens": {
            "background": "#f8fafc",
            "foreground": "#0f172a",
            "comment": "#5b6b82",
            "line_number": "#64748b",
            "selection": "#dbeafe",
            "keyword": "#7e22ce",
            "string": "#047857",
            "function": "#1d4ed8",
            "type": "#b45309",
            "number": "#c2410c",
            "operator": "#0e7490",
            "diff_add": "#15803d",
            "diff_remove": "#b91c1c",
            "diff_change": "#a16207",
        },
    },
    "amber_terminal": {
        "name": "Amber Terminal",
        "variant": "dark",
        "tokens": {
            "background": "#181410",
            "foreground": "#f4ead5",
            "comment": "#a89882",
            "line_number": "#8d7d68",
            "selection": "#3a2e22",
            "keyword": "#fbbf24",
            "string": "#7dd3fc",
            "function": "#f59e0b",
            "type": "#fde68a",
            "number": "#fb7185",
            "operator": "#cbd5e1",
            "diff_add": "#5eead4",
            "diff_remove": "#fb7185",
            "diff_change": "#fbbf24",
        },
    },
    "nordic_frost": {
        "name": "Nordic Frost",
        "variant": "dark",
        "tokens": {
            "background": "#1e2430",
            "foreground": "#e5e9f0",
            "comment": "#8895ab",
            "line_number": "#738096",
            "selection": "#333f54",
            "keyword": "#81a1c1",
            "string": "#a3be8c",
            "function": "#88c0d0",
            "type": "#ebcb8b",
            "number": "#d08770",
            "operator": "#b48ead",
            "diff_add": "#8bd49c",
            "diff_remove": "#f07178",
            "diff_change": "#ebcb8b",
        },
    },
}

SUBTLE_ROLES: frozenset[str] = frozenset({"comment", "line_number", "selection"})
SKIP_CONTRAST_ROLES: frozenset[str] = frozenset({"background", "selection"})
CORE_SEPARATION_ROLES: tuple[str, ...] = ("keyword", "string", "function", "type")

DEUTER_MATRIX: tuple[tuple[float, float, float], ...] = (
    (0.367322, 0.860646, -0.227968),
    (0.280085, 0.672501, 0.047413),
    (-0.011820, 0.042940, 0.968881),
)
PROTAN_MATRIX: tuple[tuple[float, float, float], ...] = (
    (0.152286, 1.052583, -0.204868),
    (0.114503, 0.786281, 0.099216),
    (-0.003882, -0.048116, 1.051998),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "get_syntax_preset",
        "description": "Load a curated dark or light syntax theme preset with WCAG and CVD audit summary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": list(SYNTAX_PRESETS.keys())},
            },
        },
    },
    {
        "name": "audit_syntax_theme",
        "description": "Audit a syntax theme token map for WCAG contrast against background and colorblind separability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                    "description": "Map of token role (background, foreground, keyword, string, comment, etc.) to hex.",
                },
                "preset": {"type": "string", "enum": list(SYNTAX_PRESETS.keys())},
                "min_token_ratio": {"type": "number", "description": "Minimum WCAG ratio for code tokens (default 4.5)."},
                "min_comment_ratio": {"type": "number", "description": "Minimum WCAG ratio for comments/line numbers (default 3.0)."},
            },
        },
    },
    {
        "name": "export_syntax_theme",
        "description": "Export a syntax highlighting theme as CSS variables/classes or editor JSON theme.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": list(SYNTAX_PRESETS.keys())},
                "tokens": {"type": "object", "additionalProperties": {"type": "string"}},
                "name": {"type": "string"},
                "format": {"type": "string", "enum": ["css", "json"]},
                "prefix": {"type": "string", "description": "CSS variable prefix (default 'syn')."},
            },
        },
    },
    {
        "name": "tune_comment_contrast",
        "description": "Adjust comment/line_number hex color toward light or dark to hit a target WCAG ratio against background.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "comment_hex": {"type": "string"},
                "background_hex": {"type": "string"},
                "target_ratio": {"type": "number", "description": "Desired WCAG contrast ratio (default 4.5)."},
            },
            "required": ["comment_hex", "background_hex"],
        },
    },
]


def _clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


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


def _srgb_to_linear(c: float) -> float:
    x = _clamp01(c)
    return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4


def _linear_to_srgb(c: float) -> float:
    x = _clamp01(c)
    return 12.92 * x if x <= 0.0031308 else 1.055 * (x ** (1.0 / 2.4)) - 0.055


def _luminance(hex_color: str) -> float:
    r, g, b = (_srgb_to_linear(ch / 255.0) for ch in _parse_hex(hex_color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast_ratio(fg: str, bg: str) -> float:
    l1, l2 = _luminance(fg), _luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def _apply_matrix(hex_color: str, mat: tuple[tuple[float, float, float], ...]) -> tuple[float, float, float]:
    r, g, b = (_srgb_to_linear(ch / 255.0) for ch in _parse_hex(hex_color))
    sr = mat[0][0] * r + mat[0][1] * g + mat[0][2] * b
    sg = mat[1][0] * r + mat[1][1] * g + mat[1][2] * b
    sb = mat[2][0] * r + mat[2][1] * g + mat[2][2] * b
    return (_linear_to_srgb(sr), _linear_to_srgb(sg), _linear_to_srgb(sb))


def _rgb_to_lab(rgb: tuple[float, float, float]) -> tuple[float, float, float]:
    r, g, b = (_srgb_to_linear(ch) for ch in rgb)
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883
    delta = 6.0 / 29.0
    d3 = delta ** 3
    fac = 1.0 / (3.0 * delta * delta)
    fx = x ** (1.0 / 3.0) if x > d3 else fac * x + 4.0 / 29.0
    fy = y ** (1.0 / 3.0) if y > d3 else fac * y + 4.0 / 29.0
    fz = z ** (1.0 / 3.0) if z > d3 else fac * z + 4.0 / 29.0
    return (116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz))


def _delta_e(hex_a: str, hex_b: str, mat: tuple[tuple[float, float, float], ...] | None = None) -> float:
    if mat is None:
        rgb_a = tuple(ch / 255.0 for ch in _parse_hex(hex_a))
        rgb_b = tuple(ch / 255.0 for ch in _parse_hex(hex_b))
    else:
        rgb_a = _apply_matrix(hex_a, mat)
        rgb_b = _apply_matrix(hex_b, mat)
    la, aa, ba = _rgb_to_lab(rgb_a)
    lb, ab, bb = _rgb_to_lab(rgb_b)
    return math.sqrt((la - lb) ** 2 + (aa - ab) ** 2 + (ba - bb) ** 2)


def audit_syntax_theme(
    tokens: dict[str, str] | None = None,
    preset: str = "midnight_slate",
    min_token_ratio: float = 4.5,
    min_comment_ratio: float = 3.0,
) -> dict[str, Any]:
    """Audit syntax token contrast and colorblind separability."""
    if tokens is None:
        if preset not in SYNTAX_PRESETS:
            raise ValueError(f"Unknown preset: {preset!r}. Choose from {list(SYNTAX_PRESETS)}.")
        token_map = dict(SYNTAX_PRESETS[preset]["tokens"])
    else:
        token_map = dict(tokens)
    if "background" not in token_map:
        raise ValueError("tokens must include a 'background' hex color.")

    bg = _rgb_to_hex(_parse_hex(token_map["background"]))
    contrast_checks: list[dict[str, Any]] = []
    contrast_failures: list[str] = []

    for role, hx in token_map.items():
        if role in SKIP_CONTRAST_ROLES:
            continue
        norm_hx = _rgb_to_hex(_parse_hex(hx))
        ratio = _contrast_ratio(norm_hx, bg)
        threshold = min_comment_ratio if role in SUBTLE_ROLES else min_token_ratio
        ok = ratio >= threshold
        if not ok:
            contrast_failures.append(role)
        contrast_checks.append({
            "role": role,
            "hex": norm_hx,
            "ratio": round(ratio, 3),
            "threshold": threshold,
            "passes": ok,
        })

    separability_warnings: list[dict[str, Any]] = []
    if "diff_add" in token_map and "diff_remove" in token_map:
        for mode_name, mat in (("deuteranopia", DEUTER_MATRIX), ("protanopia", PROTAN_MATRIX)):
            de = _delta_e(token_map["diff_add"], token_map["diff_remove"], mat)
            if de < 14.0:
                separability_warnings.append({
                    "pair": "diff_add/diff_remove",
                    "cvd_type": mode_name,
                    "delta_e": round(de, 2),
                })

    core_present = [r for r in CORE_SEPARATION_ROLES if r in token_map]
    for i in range(len(core_present)):
        for j in range(i + 1, len(core_present)):
            ra, rb = core_present[i], core_present[j]
            for mode_name, mat in (("deuteranopia", DEUTER_MATRIX), ("protanopia", PROTAN_MATRIX)):
                de = _delta_e(token_map[ra], token_map[rb], mat)
                if de < 10.0:
                    separability_warnings.append({
                        "pair": f"{ra}/{rb}",
                        "cvd_type": mode_name,
                        "delta_e": round(de, 2),
                    })

    variant = "light" if _luminance(bg) >= 0.45 else "dark"
    return {
        "variant": variant,
        "background": bg,
        "contrast_pass": len(contrast_failures) == 0,
        "contrast_failures": contrast_failures,
        "contrast_checks": contrast_checks,
        "cvd_warning_count": len(separability_warnings),
        "cvd_warnings": separability_warnings,
    }


def tune_comment_contrast(
    comment_hex: str,
    background_hex: str,
    target_ratio: float = 4.5,
) -> dict[str, Any]:
    """Mix comment/subtle token toward white or black until target WCAG ratio is met."""
    if not (1.5 <= target_ratio <= 15.0):
        raise ValueError("target_ratio must be in [1.5, 15.0].")
    cr, cg, cb = _parse_hex(comment_hex)
    bg_norm = _rgb_to_hex(_parse_hex(background_hex))
    src_norm = _rgb_to_hex((cr, cg, cb))
    before_ratio = _contrast_ratio(src_norm, bg_norm)
    if before_ratio >= target_ratio:
        return {
            "before": src_norm,
            "after": src_norm,
            "before_ratio": round(before_ratio, 3),
            "after_ratio": round(before_ratio, 3),
            "adjusted": False,
        }

    goal = (255.0, 255.0, 255.0) if _luminance(bg_norm) < 0.5 else (0.0, 0.0, 0.0)
    low, high = 0.0, 1.0
    best = _rgb_to_hex(goal)
    for _ in range(20):
        mid = (low + high) * 0.5
        cand = _rgb_to_hex((
            cr + (goal[0] - cr) * mid,
            cg + (goal[1] - cg) * mid,
            cb + (goal[2] - cb) * mid,
        ))
        if _contrast_ratio(cand, bg_norm) >= target_ratio:
            best = cand
            high = mid
        else:
            low = mid
    return {
        "before": src_norm,
        "after": best,
        "before_ratio": round(before_ratio, 3),
        "after_ratio": round(_contrast_ratio(best, bg_norm), 3),
        "adjusted": True,
    }


def get_syntax_preset(preset: str = "midnight_slate") -> dict[str, Any]:
    """Return a curated syntax theme preset and its contrast/CVD audit."""
    key = preset.strip().lower()
    if key not in SYNTAX_PRESETS:
        raise ValueError(f"Unknown preset: {preset!r}. Choose from {list(SYNTAX_PRESETS)}.")
    meta = SYNTAX_PRESETS[key]
    return {
        "preset": key,
        "name": meta["name"],
        "variant": meta["variant"],
        "available_presets": list(SYNTAX_PRESETS.keys()),
        "tokens": meta["tokens"],
        "audit": audit_syntax_theme(tokens=meta["tokens"]),
    }


def export_syntax_theme(
    preset: str = "midnight_slate",
    tokens: dict[str, str] | None = None,
    name: str | None = None,
    export_format: str = "css",
    prefix: str = "syn",
) -> dict[str, Any]:
    """Export syntax theme as CSS variables/classes or editor-compatible JSON."""
    if export_format not in ("css", "json"):
        raise ValueError(f"Unsupported format: {export_format!r}. Choose 'css' or 'json'.")
    if tokens is None:
        base = get_syntax_preset(preset)
        toks = dict(base["tokens"])
        theme_name = name or base["name"]
    else:
        toks = dict(tokens)
        theme_name = name or "Custom Syntax Theme"
    audit = audit_syntax_theme(tokens=toks)
    clean_prefix = prefix.strip().strip("-") or "syn"

    if export_format == "json":
        payload = {
            "name": theme_name,
            "type": audit["variant"],
            "colors": {
                "editor.background": toks.get("background", "#121722"),
                "editor.foreground": toks.get("foreground", "#e2e8f0"),
                "editor.selectionBackground": toks.get("selection", "#26334a"),
                "editorLineNumber.foreground": toks.get("line_number", "#6e7e96"),
            },
            "tokenColors": [
                {"scope": "comment", "settings": {"foreground": toks.get("comment", "#8494ab"), "fontStyle": "italic"}},
                {"scope": "keyword", "settings": {"foreground": toks.get("keyword", "#c084fc")}},
                {"scope": "string", "settings": {"foreground": toks.get("string", "#6ee7b7")}},
                {"scope": "entity.name.function", "settings": {"foreground": toks.get("function", "#60a5fa")}},
                {"scope": "entity.name.type", "settings": {"foreground": toks.get("type", "#fbbf24")}},
                {"scope": "constant.numeric", "settings": {"foreground": toks.get("number", "#fb923c")}},
                {"scope": "keyword.operator", "settings": {"foreground": toks.get("operator", "#67e8f9")}},
            ],
        }
        rendered = json.dumps(payload, indent=2)
    else:
        lines = [":root {"]
        for role, hx in toks.items():
            lines.append(f"  --{clean_prefix}-{role.replace('_', '-')}: {hx.lower()};")
        lines.extend([
            "}",
            "",
            ".code-block {",
            f"  background: var(--{clean_prefix}-background);",
            f"  color: var(--{clean_prefix}-foreground);",
            "}",
        ])
        for role in ("comment", "keyword", "string", "function", "type", "number", "operator", "diff_add", "diff_remove"):
            if role in toks:
                cls = role.replace("_", "-")
                extra = " font-style: italic;" if role == "comment" else ""
                lines.append(f".tok-{cls} {{ color: var(--{clean_prefix}-{cls});{extra} }}")
        rendered = "\n".join(lines)

    return {
        "name": theme_name,
        "format": export_format,
        "variant": audit["variant"],
        "contrast_pass": audit["contrast_pass"],
        "output": rendered,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "get_syntax_preset":
            data = get_syntax_preset(preset=args.get("preset", "midnight_slate"))
        elif name == "audit_syntax_theme":
            data = audit_syntax_theme(
                tokens=args.get("tokens"),
                preset=args.get("preset", "midnight_slate"),
                min_token_ratio=float(args.get("min_token_ratio", 4.5)),
                min_comment_ratio=float(args.get("min_comment_ratio", 3.0)),
            )
        elif name == "export_syntax_theme":
            data = export_syntax_theme(
                preset=args.get("preset", "midnight_slate"),
                tokens=args.get("tokens"),
                name=args.get("name"),
                export_format=args.get("format", "css"),
                prefix=args.get("prefix", "syn"),
            )
        elif name == "tune_comment_contrast":
            data = tune_comment_contrast(
                comment_hex=args["comment_hex"],
                background_hex=args["background_hex"],
                target_ratio=float(args.get("target_ratio", 4.5)),
            )
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Code Syntax Highlighting Palette Studio CLI")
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
