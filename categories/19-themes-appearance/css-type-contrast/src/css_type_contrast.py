"""Pure-stdlib typography weight, size, line-height, and WCAG text contrast auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-type-contrast"

_WEIGHT_NAMES = {
    "thin": 100,
    "extralight": 200,
    "light": 300,
    "normal": 400,
    "regular": 400,
    "medium": 500,
    "semibold": 600,
    "bold": 700,
    "extrabold": 800,
    "black": 900,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_type_roles",
        "description": "Audit a list of typography roles (name, font_size_px, font_weight, line_height, fg_hex, bg_hex).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "roles": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["roles"],
        },
    },
    {
        "name": "check_wcag_text_rule",
        "description": "Check a single font-size/weight/color tuple against WCAG AA/AAA normal and large text thresholds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "font_size_px": {"type": "number"},
                "font_weight": {"type": ["integer", "string"], "default": 400},
                "fg_hex": {"type": "string"},
                "bg_hex": {"type": "string"},
                "line_height": {"type": "number", "default": 1.5},
            },
            "required": ["font_size_px", "fg_hex", "bg_hex"],
        },
    },
    {
        "name": "audit_css_typography",
        "description": "Scan CSS text blocks for tiny font sizes, thin small-text weights, and tight line-heights.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "default_bg_hex": {"type": "string", "default": "#ffffff"},
                "base_rem_px": {"type": "number", "default": 16.0},
            },
            "required": ["css"],
        },
    },
    {
        "name": "suggest_type_pairings",
        "description": "Generate WCAG-compliant typography role presets for light or dark themes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
            },
        },
    },
]


def _validate_hex(color: str) -> str:
    cleaned = str(color).strip().lower()
    if re.fullmatch(r"#[0-9a-f]{3}", cleaned):
        return f"#{cleaned[1]*2}{cleaned[2]*2}{cleaned[3]*2}"
    if re.fullmatch(r"#[0-9a-f]{6}", cleaned):
        return cleaned
    raise ValueError(f"Invalid hex color: {color!r}")


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    norm = _validate_hex(color)
    return (int(norm[1:3], 16), int(norm[3:5], 16), int(norm[5:7], 16))


def _contrast_ratio(hex_a: str, hex_b: str) -> float:
    def _lum(rgb: tuple[int, int, int]) -> float:
        lin = [(c / 255.0) / 12.92 if c / 255.0 <= 0.03928 else (((c / 255.0) + 0.055) / 1.055) ** 2.4 for c in rgb]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

    la, lb = _lum(_hex_to_rgb(hex_a)), _lum(_hex_to_rgb(hex_b))
    return round((max(la, lb) + 0.05) / (min(la, lb) + 0.05), 2)


def _parse_weight(raw: Any) -> int:
    if isinstance(raw, int):
        if 100 <= raw <= 900:
            return raw
        raise ValueError(f"font_weight out of range (100..900): {raw}")
    if isinstance(raw, str):
        low = raw.strip().lower()
        if low in _WEIGHT_NAMES:
            return _WEIGHT_NAMES[low]
        if low.isdigit():
            val = int(low)
            if 100 <= val <= 900:
                return val
    raise ValueError(f"Unsupported font_weight: {raw!r}")


def _parse_size_px(raw: str, base_rem_px: float = 16.0) -> float | None:
    cleaned = raw.strip().lower()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(px|rem|em|pt)", cleaned)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2)
    if unit in {"rem", "em"}:
        return round(val * base_rem_px, 2)
    if unit == "pt":
        return round(val * (96.0 / 72.0), 2)
    return round(val, 2)


def check_wcag_text_rule(
    font_size_px: float,
    fg_hex: str,
    bg_hex: str,
    font_weight: int | str = 400,
    line_height: float = 1.5,
) -> dict[str, Any]:
    """Evaluate one typography rule against WCAG contrast and legibility heuristics."""
    if font_size_px <= 0:
        raise ValueError("font_size_px must be > 0.")
    if line_height <= 0:
        raise ValueError("line_height must be > 0.")
    weight = _parse_weight(font_weight)
    fg = _validate_hex(fg_hex)
    bg = _validate_hex(bg_hex)
    ratio = _contrast_ratio(fg, bg)

    # WCAG large text: >= 24px (18pt) normal OR >= 18.67px (14pt) bold (weight >= 700)
    is_large = font_size_px >= 24.0 or (font_size_px >= 18.66 and weight >= 700)
    aa_req = 3.0 if is_large else 4.5
    aaa_req = 4.5 if is_large else 7.0

    issues: list[dict[str, str]] = []
    if ratio < aa_req:
        issues.append({
            "severity": "error",
            "code": "wcag_aa_fail",
            "message": f"Contrast {ratio}:1 fails WCAG AA ({aa_req}:1 required for {'large' if is_large else 'normal'} text).",
        })
    if font_size_px < 12.0:
        issues.append({
            "severity": "warning",
            "code": "tiny_font_size",
            "message": f"Font size {font_size_px:g}px is below 12px minimum readability floor.",
        })
    if font_size_px < 16.0 and weight < 400:
        issues.append({
            "severity": "warning",
            "code": "thin_small_text",
            "message": f"Thin weight {weight} at {font_size_px:g}px degrades stroke clarity on low-DPI screens.",
        })
    if font_size_px <= 18.0 and line_height < 1.35:
        issues.append({
            "severity": "warning",
            "code": "tight_line_height",
            "message": f"Line-height {line_height:g} is tight for {font_size_px:g}px body text; aim for >= 1.45.",
        })

    return {
        "font_size_px": font_size_px,
        "font_weight": weight,
        "line_height": line_height,
        "fg_hex": fg,
        "bg_hex": bg,
        "contrast_ratio": ratio,
        "is_large_text": is_large,
        "passes_aa": ratio >= aa_req,
        "passes_aaa": ratio >= aaa_req,
        "issues": issues,
    }


def audit_type_roles(roles: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit a collection of named typography roles."""
    if not isinstance(roles, list) or not roles:
        raise ValueError("roles must be a non-empty list.")
    checked: list[dict[str, Any]] = []
    all_issues: list[dict[str, Any]] = []
    for idx, role in enumerate(roles):
        if not isinstance(role, dict):
            raise ValueError(f"Role at index {idx} must be an object.")
        name = str(role.get("name", f"role-{idx + 1}")).strip()
        res = check_wcag_text_rule(
            font_size_px=float(role["font_size_px"]),
            fg_hex=role["fg_hex"],
            bg_hex=role["bg_hex"],
            font_weight=role.get("font_weight", 400),
            line_height=float(role.get("line_height", 1.5)),
        )
        res["name"] = name
        if "body" in name.lower() and res["font_size_px"] < 14.0:
            res["issues"].append({
                "severity": "warning",
                "code": "small_body_text",
                "message": f"Body role '{name}' at {res['font_size_px']:g}px is below recommended 14px minimum.",
            })
        for iss in res["issues"]:
            all_issues.append({"role": name, **iss})
        checked.append(res)

    penalties = {"error": 22, "warning": 9}
    score = max(0, 100 - sum(penalties.get(i["severity"], 0) for i in all_issues))
    return {
        "plugin_id": PLUGIN_ID,
        "role_count": len(checked),
        "score": score,
        "passed": not any(i["severity"] == "error" for i in all_issues),
        "roles": checked,
        "issues": all_issues,
    }


def audit_css_typography(
    css: str,
    default_bg_hex: str = "#ffffff",
    base_rem_px: float = 16.0,
) -> dict[str, Any]:
    """Parse CSS blocks and check typography contrast, weight, and line-height."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("Parameter 'css' must be a non-empty string.")
    if base_rem_px <= 0:
        raise ValueError("base_rem_px must be > 0.")
    default_bg = _validate_hex(default_bg_hex)
    cleaned = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    roles: list[dict[str, Any]] = []
    for match in re.finditer(r"([^{}]+)\{([^{}]*)\}", cleaned):
        selector = re.sub(r"\s+", " ", match.group(1)).strip()
        decls: dict[str, str] = {}
        for part in match.group(2).split(";"):
            if ":" not in part:
                continue
            p, v = part.split(":", 1)
            decls[p.strip().lower()] = v.strip()
        if not any(k in decls for k in ("font-size", "font-weight", "color")):
            continue
        size_px = _parse_size_px(decls.get("font-size", "16px"), base_rem_px) or 16.0
        try:
            weight = _parse_weight(decls.get("font-weight", "400"))
        except ValueError:
            weight = 400
        lh_raw = decls.get("line-height", "1.5")
        try:
            lh = float(lh_raw)
        except ValueError:
            lh_px = _parse_size_px(lh_raw, base_rem_px)
            lh = round(lh_px / size_px, 2) if (lh_px and size_px > 0) else 1.5
        fg_raw = decls.get("color", "#0f172a")
        bg_raw = decls.get("background-color", decls.get("background", default_bg))
        try:
            fg = _validate_hex(fg_raw)
        except ValueError:
            continue
        try:
            bg = _validate_hex(bg_raw)
        except ValueError:
            bg = default_bg
        roles.append({
            "name": selector,
            "font_size_px": size_px,
            "font_weight": weight,
            "line_height": lh,
            "fg_hex": fg,
            "bg_hex": bg,
        })
    if not roles:
        return {"plugin_id": PLUGIN_ID, "role_count": 0, "score": 100, "passed": True, "roles": [], "issues": []}
    return audit_type_roles(roles)


def suggest_type_pairings(theme: str = "light") -> dict[str, Any]:
    """Emit WCAG-compliant typography role presets for light or dark themes."""
    if theme not in {"light", "dark"}:
        raise ValueError("theme must be 'light' or 'dark'.")
    if theme == "dark":
        bg, primary, muted = "#0f172a", "#f1f5f9", "#cbd5e1"
    else:
        bg, primary, muted = "#ffffff", "#0f172a", "#475569"
    roles = [
        {"name": "display", "font_size_px": 36, "font_weight": 700, "line_height": 1.15, "fg_hex": primary, "bg_hex": bg},
        {"name": "heading", "font_size_px": 24, "font_weight": 600, "line_height": 1.25, "fg_hex": primary, "bg_hex": bg},
        {"name": "body", "font_size_px": 16, "font_weight": 400, "line_height": 1.55, "fg_hex": primary, "bg_hex": bg},
        {"name": "caption", "font_size_px": 13, "font_weight": 400, "line_height": 1.45, "fg_hex": muted, "bg_hex": bg},
    ]
    return {"theme": theme, "roles": roles, "audit": audit_type_roles(roles)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for css-type-contrast."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_type_roles":
        return audit_type_roles(roles=args["roles"])
    if name == "check_wcag_text_rule":
        return check_wcag_text_rule(
            font_size_px=float(args["font_size_px"]),
            fg_hex=args["fg_hex"],
            bg_hex=args["bg_hex"],
            font_weight=args.get("font_weight", 400),
            line_height=float(args.get("line_height", 1.5)),
        )
    if name == "audit_css_typography":
        return audit_css_typography(
            css=args["css"],
            default_bg_hex=args.get("default_bg_hex", "#ffffff"),
            base_rem_px=float(args.get("base_rem_px", 16.0)),
        )
    if name == "suggest_type_pairings":
        return suggest_type_pairings(theme=args.get("theme", "light"))
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Typography weight & size contrast QA CLI")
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
