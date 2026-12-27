"""Pure-stdlib CSS dark-mode hardcoded-white, color-scheme, and contrast auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-dark-audit"

_DARK_SELECTOR_HINTS = (
    "[data-theme=\"dark\"]",
    "[data-theme='dark']",
    "[data-mode=\"dark\"]",
    "[data-mode='dark']",
    ".dark",
    ".theme-dark",
    ".dark-mode",
    ".is-dark",
)

_NAMED_COLORS: dict[str, tuple[int, int, int]] = {
    "white": (255, 255, 255),
    "black": (0, 0, 0),
    "snow": (255, 250, 250),
    "ivory": (255, 255, 240),
    "whitesmoke": (245, 245, 245),
    "ghostwhite": (248, 248, 255),
    "floralwhite": (255, 250, 240),
    "aliceblue": (240, 248, 255),
    "gainsboro": (220, 220, 220),
    "lightgray": (211, 211, 211),
    "lightgrey": (211, 211, 211),
    "silver": (192, 192, 192),
    "darkgray": (169, 169, 169),
    "darkgrey": (169, 169, 169),
    "gray": (128, 128, 128),
    "grey": (128, 128, 128),
    "dimgray": (105, 105, 105),
    "dimgrey": (105, 105, 105),
    "slate": (100, 116, 139),
    "slategray": (112, 128, 144),
    "charcoal": (54, 69, 79),
    "red": (255, 0, 0),
    "blue": (0, 0, 255),
    "green": (0, 128, 0),
    "navy": (0, 0, 128),
}

_BG_PROPS = frozenset({"background", "background-color"})
_FG_PROPS = frozenset({"color"})
_BORDER_PROPS = frozenset({
    "border",
    "border-color",
    "border-top",
    "border-right",
    "border-bottom",
    "border-left",
    "border-top-color",
    "border-right-color",
    "border-bottom-color",
    "border-left-color",
    "outline",
    "outline-color",
})

_SAFE_DARK_TOKENS = {
    "surface": "#111827",
    "surface_elevated": "#1f2937",
    "text": "#e5e7eb",
    "border": "#4b5563",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_dark_css",
        "description": "Scan CSS dark-mode blocks for pure-white/black traps, missing color-scheme, and low-contrast pairs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text to audit."},
                "default_dark_bg": {"type": "string", "default": "#0f172a"},
                "min_text_contrast": {"type": "number", "default": 4.5},
                "min_border_contrast": {"type": "number", "default": 3.0},
            },
            "required": ["css"],
        },
    },
    {
        "name": "extract_dark_blocks",
        "description": "Parse and return all dark-mode CSS blocks with selectors, media scope, and declarations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
            },
            "required": ["css"],
        },
    },
    {
        "name": "check_contrast_pair",
        "description": "Compute exact WCAG 2.1 contrast ratio between foreground/border and background colors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "foreground": {"type": "string", "description": "Foreground or border color."},
                "background": {"type": "string", "description": "Background color."},
                "is_border": {"type": "boolean", "default": False},
            },
            "required": ["foreground", "background"],
        },
    },
    {
        "name": "suggest_dark_fixes",
        "description": "Generate patched dark-mode CSS replacing pure-white/pure-black traps and adding color-scheme.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
                "surface_hex": {"type": "string", "default": "#111827"},
                "elevated_hex": {"type": "string", "default": "#1f2937"},
                "text_hex": {"type": "string", "default": "#e5e7eb"},
                "border_hex": {"type": "string", "default": "#4b5563"},
            },
            "required": ["css"],
        },
    },
]


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)


def _clamp_byte(val: float) -> int:
    return max(0, min(255, int(round(val))))


def parse_color(raw: str) -> tuple[int, int, int] | None:
    """Parse hex, rgb()/rgba(), hsl(), or common CSS named colors into sRGB 0..255."""
    if not isinstance(raw, str):
        return None
    token = raw.strip().lower()
    if not token or token in {"transparent", "inherit", "initial", "unset", "currentcolor", "none"}:
        return None
    if token.startswith("var("):
        return None
    if token in _NAMED_COLORS:
        return _NAMED_COLORS[token]
    hex_match = re.fullmatch(r"#([0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})", token)
    if hex_match:
        h = hex_match.group(1)
        if len(h) in (3, 4):
            return (int(h[0] * 2, 16), int(h[1] * 2, 16), int(h[2] * 2, 16))
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    rgb_match = re.fullmatch(
        r"rgba?\(\s*([0-9.]+%?)\s*[,\s]\s*([0-9.]+%?)\s*[,\s]\s*([0-9.]+%?)(?:\s*[,/]\s*[0-9.]+%?)?\s*\)",
        token,
    )
    if rgb_match:
        channels: list[int] = []
        for part in rgb_match.groups():
            if part.endswith("%"):
                channels.append(_clamp_byte(float(part[:-1]) * 2.55))
            else:
                channels.append(_clamp_byte(float(part)))
        return (channels[0], channels[1], channels[2])
    hsl_match = re.fullmatch(
        r"hsla?\(\s*([0-9.]+)(?:deg)?\s*[,\s]\s*([0-9.]+)%\s*[,\s]\s*([0-9.]+)%(?:\s*[,/]\s*[0-9.]+%?)?\s*\)",
        token,
    )
    if hsl_match:
        hue = (float(hsl_match.group(1)) % 360.0) / 60.0
        sat = max(0.0, min(1.0, float(hsl_match.group(2)) / 100.0))
        lig = max(0.0, min(1.0, float(hsl_match.group(3)) / 100.0))
        chroma = (1.0 - abs(2.0 * lig - 1.0)) * sat
        x_val = chroma * (1.0 - abs((hue % 2.0) - 1.0))
        m_val = lig - chroma / 2.0
        if hue < 1.0:
            r1, g1, b1 = chroma, x_val, 0.0
        elif hue < 2.0:
            r1, g1, b1 = x_val, chroma, 0.0
        elif hue < 3.0:
            r1, g1, b1 = 0.0, chroma, x_val
        elif hue < 4.0:
            r1, g1, b1 = 0.0, x_val, chroma
        elif hue < 5.0:
            r1, g1, b1 = x_val, 0.0, chroma
        else:
            r1, g1, b1 = chroma, 0.0, x_val
        return (_clamp_byte((r1 + m_val) * 255), _clamp_byte((g1 + m_val) * 255), _clamp_byte((b1 + m_val) * 255))
    return None


def _extract_first_color(value: str) -> tuple[str, tuple[int, int, int]] | None:
    cleaned = re.sub(r"\s*!important\s*", "", value, flags=re.IGNORECASE).strip()
    direct = parse_color(cleaned)
    if direct is not None:
        return cleaned, direct
    pattern = r"(#[0-9a-fA-F]{3,8}|rgba?\([^)]*\)|hsla?\([^)]*\)|\b[a-zA-Z]+\b)"
    for match in re.finditer(pattern, cleaned):
        candidate = match.group(1)
        rgb = parse_color(candidate)
        if rgb is not None:
            return candidate, rgb
    return None


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    linear: list[float] = []
    for channel in rgb:
        s_val = channel / 255.0
        if s_val <= 0.03928:
            linear.append(s_val / 12.92)
        else:
            linear.append(((s_val + 0.055) / 1.055) ** 2.4)
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast_ratio(rgb_a: tuple[int, int, int], rgb_b: tuple[int, int, int]) -> float:
    lum_a = _relative_luminance(rgb_a)
    lum_b = _relative_luminance(rgb_b)
    lighter = max(lum_a, lum_b)
    darker = min(lum_a, lum_b)
    return round((lighter + 0.05) / (darker + 0.05), 2)


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def _is_dark_selector(selector: str) -> bool:
    norm = selector.lower().replace(" ", "")
    for hint in _DARK_SELECTOR_HINTS:
        if hint.replace(" ", "") in norm:
            return True
    if "color-scheme" in norm and "dark" in norm:
        return True
    return False


def _parse_declarations(body: str) -> list[dict[str, str]]:
    decls: list[dict[str, str]] = []
    for part in body.split(";"):
        item = part.strip()
        if not item or ":" not in item:
            continue
        prop, val = item.split(":", 1)
        prop_clean = prop.strip().lower()
        val_clean = val.strip()
        if prop_clean and val_clean:
            decls.append({"property": prop_clean, "value": val_clean})
    return decls


def _parse_rules(css: str, media_scope: str = "") -> list[dict[str, Any]]:
    rules: list[dict[str, Any]] = []
    n = len(css)
    idx = 0
    while idx < n:
        brace_open = css.find("{", idx)
        if brace_open == -1:
            break
        header = css[idx:brace_open].strip()
        depth = 1
        pos = brace_open + 1
        while pos < n and depth > 0:
            if css[pos] == "{":
                depth += 1
            elif css[pos] == "}":
                depth -= 1
            pos += 1
        if depth != 0:
            raise ValueError("Unbalanced braces in CSS input.")
        body = css[brace_open + 1 : pos - 1]
        if header.lower().startswith("@media"):
            inner_scope = re.sub(r"\s+", " ", header).strip()
            rules.extend(_parse_rules(body, media_scope=inner_scope))
        elif header.lower().startswith("@supports") or header.lower().startswith("@layer"):
            combined = f"{media_scope} {header}".strip()
            rules.extend(_parse_rules(body, media_scope=combined))
        elif header:
            selector = re.sub(r"\s+", " ", header).strip()
            rules.append({
                "selector": selector,
                "media": media_scope,
                "declarations": _parse_declarations(body),
            })
        idx = pos
    return rules


def extract_dark_blocks(css: str) -> dict[str, Any]:
    """Extract all CSS rules that apply within a dark-mode context."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("Parameter 'css' must be a non-empty string.")
    cleaned = _strip_comments(css)
    all_rules = _parse_rules(cleaned)
    dark_blocks: list[dict[str, Any]] = []
    has_color_scheme = False
    for rule in all_rules:
        media_is_dark = "prefers-color-scheme" in rule["media"].lower() and "dark" in rule["media"].lower()
        sel_is_dark = _is_dark_selector(rule["selector"])
        if media_is_dark or sel_is_dark:
            dark_blocks.append(rule)
        for decl in rule["declarations"]:
            if decl["property"] == "color-scheme" and "dark" in decl["value"].lower():
                has_color_scheme = True
    return {
        "total_rules": len(all_rules),
        "dark_block_count": len(dark_blocks),
        "has_color_scheme_dark": has_color_scheme,
        "blocks": dark_blocks,
    }


def check_contrast_pair(foreground: str, background: str, is_border: bool = False) -> dict[str, Any]:
    """Compute exact WCAG 2.1 contrast ratio and threshold pass/fail metadata."""
    fg_rgb = parse_color(foreground)
    bg_rgb = parse_color(background)
    if fg_rgb is None:
        raise ValueError(f"Unsupported foreground color: {foreground!r}")
    if bg_rgb is None:
        raise ValueError(f"Unsupported background color: {background!r}")
    ratio = _contrast_ratio(fg_rgb, bg_rgb)
    threshold = 3.0 if is_border else 4.5
    return {
        "foreground": _rgb_to_hex(fg_rgb),
        "background": _rgb_to_hex(bg_rgb),
        "ratio": ratio,
        "is_border": bool(is_border),
        "required_ratio": threshold,
        "passes_target": ratio >= threshold,
        "passes_aa_normal": ratio >= 4.5,
        "passes_aa_large": ratio >= 3.0,
        "passes_aaa_normal": ratio >= 7.0,
    }


def audit_dark_css(
    css: str,
    default_dark_bg: str = "#0f172a",
    min_text_contrast: float = 4.5,
    min_border_contrast: float = 3.0,
) -> dict[str, Any]:
    """Audit CSS dark-mode blocks for pure-white/black traps, missing color-scheme, and contrast defects."""
    if min_text_contrast < 1.0 or min_border_contrast < 1.0:
        raise ValueError("Contrast thresholds must be >= 1.0.")
    default_bg_rgb = parse_color(default_dark_bg)
    if default_bg_rgb is None:
        raise ValueError(f"Invalid default_dark_bg color: {default_dark_bg!r}")

    extracted = extract_dark_blocks(css)
    findings: list[dict[str, Any]] = []
    if extracted["dark_block_count"] == 0:
        findings.append({
            "severity": "warning",
            "code": "no_dark_blocks",
            "selector": "",
            "property": "",
            "value": "",
            "message": "No dark-mode selector or prefers-color-scheme: dark block found.",
        })
    if not extracted["has_color_scheme_dark"]:
        findings.append({
            "severity": "warning",
            "code": "missing_color_scheme",
            "selector": ":root",
            "property": "color-scheme",
            "value": "",
            "message": "Missing color-scheme declaration including 'dark' for native scrollbars and inputs.",
        })

    for block in extracted["blocks"]:
        selector = block["selector"]
        local_bg_rgb = default_bg_rgb
        for decl in block["declarations"]:
            if decl["property"] in _BG_PROPS:
                found = _extract_first_color(decl["value"])
                if found is not None:
                    local_bg_rgb = found[1]
        for decl in block["declarations"]:
            prop = decl["property"]
            val = decl["value"]
            parsed = _extract_first_color(val)
            if parsed is None:
                continue
            token, rgb = parsed
            lum = _relative_luminance(rgb)
            if prop in _BG_PROPS and lum >= 0.90:
                code = "pure_white_bg" if rgb == (255, 255, 255) else "near_white_bg"
                findings.append({
                    "severity": "error" if code == "pure_white_bg" else "warning",
                    "code": code,
                    "selector": selector,
                    "property": prop,
                    "value": token,
                    "message": f"Bright surface {token} inside dark-mode rule causes harsh glare.",
                })
            elif prop in _BG_PROPS and rgb == (0, 0, 0):
                findings.append({
                    "severity": "info",
                    "code": "pure_black_bg",
                    "selector": selector,
                    "property": prop,
                    "value": token,
                    "message": "Pure #000 background can cause OLED smearing; prefer #0b1120 or #111827.",
                })
            elif prop in _FG_PROPS:
                if rgb == (0, 0, 0):
                    findings.append({
                        "severity": "error",
                        "code": "pure_black_text",
                        "selector": selector,
                        "property": prop,
                        "value": token,
                        "message": "Pure black text inside dark-mode block creates invisible or muddy ink.",
                    })
                ratio = _contrast_ratio(rgb, local_bg_rgb)
                if ratio < min_text_contrast:
                    findings.append({
                        "severity": "error",
                        "code": "low_text_contrast",
                        "selector": selector,
                        "property": prop,
                        "value": token,
                        "ratio": ratio,
                        "background": _rgb_to_hex(local_bg_rgb),
                        "message": f"Text {token} vs {_rgb_to_hex(local_bg_rgb)} contrast is {ratio}:1 (< {min_text_contrast}:1).",
                    })
            elif prop in _BORDER_PROPS:
                if rgb == (0, 0, 0):
                    findings.append({
                        "severity": "warning",
                        "code": "pure_black_border",
                        "selector": selector,
                        "property": prop,
                        "value": token,
                        "message": "Pure black border disappears on dark surfaces.",
                    })
                ratio = _contrast_ratio(rgb, local_bg_rgb)
                if ratio < min_border_contrast:
                    findings.append({
                        "severity": "warning",
                        "code": "low_border_contrast",
                        "selector": selector,
                        "property": prop,
                        "value": token,
                        "ratio": ratio,
                        "background": _rgb_to_hex(local_bg_rgb),
                        "message": f"Border {token} vs {_rgb_to_hex(local_bg_rgb)} contrast is {ratio}:1 (< {min_border_contrast}:1).",
                    })

    penalties = {"error": 18, "warning": 8, "info": 2}
    total_penalty = sum(penalties.get(item["severity"], 0) for item in findings)
    score = max(0, 100 - total_penalty)
    summary = {
        "errors": sum(1 for item in findings if item["severity"] == "error"),
        "warnings": sum(1 for item in findings if item["severity"] == "warning"),
        "info": sum(1 for item in findings if item["severity"] == "info"),
    }
    return {
        "plugin_id": PLUGIN_ID,
        "score": score,
        "passed": summary["errors"] == 0,
        "has_color_scheme_dark": extracted["has_color_scheme_dark"],
        "dark_block_count": extracted["dark_block_count"],
        "summary": summary,
        "findings": findings,
    }


def suggest_dark_fixes(
    css: str,
    surface_hex: str = _SAFE_DARK_TOKENS["surface"],
    elevated_hex: str = _SAFE_DARK_TOKENS["surface_elevated"],
    text_hex: str = _SAFE_DARK_TOKENS["text"],
    border_hex: str = _SAFE_DARK_TOKENS["border"],
) -> dict[str, Any]:
    """Generate a deterministic patched CSS snippet fixing dark-mode traps."""
    for label, hex_val in (
        ("surface_hex", surface_hex),
        ("elevated_hex", elevated_hex),
        ("text_hex", text_hex),
        ("border_hex", border_hex),
    ):
        if parse_color(hex_val) is None:
            raise ValueError(f"Invalid {label}: {hex_val!r}")
    extracted = extract_dark_blocks(css)
    patched_blocks: list[str] = []
    replacements: list[dict[str, str]] = []
    if not extracted["has_color_scheme_dark"]:
        patched_blocks.append('[data-theme="dark"], .dark {\n  color-scheme: dark;\n}')
        replacements.append({"selector": ":root", "property": "color-scheme", "from": "(missing)", "to": "dark"})

    for block in extracted["blocks"]:
        selector = block["selector"]
        lines: list[str] = []
        changed = False
        for decl in block["declarations"]:
            prop = decl["property"]
            val = decl["value"]
            parsed = _extract_first_color(val)
            new_val = val
            if parsed is not None:
                token, rgb = parsed
                lum = _relative_luminance(rgb)
                if prop in _BG_PROPS and lum >= 0.90:
                    new_val = surface_hex if rgb == (255, 255, 255) else elevated_hex
                    changed = True
                    replacements.append({"selector": selector, "property": prop, "from": token, "to": new_val})
                elif prop in _BG_PROPS and rgb == (0, 0, 0):
                    new_val = surface_hex
                    changed = True
                    replacements.append({"selector": selector, "property": prop, "from": token, "to": new_val})
                elif prop in _FG_PROPS and (rgb == (0, 0, 0) or lum < 0.08):
                    new_val = text_hex
                    changed = True
                    replacements.append({"selector": selector, "property": prop, "from": token, "to": new_val})
                elif prop in _BORDER_PROPS and (rgb == (0, 0, 0) or lum < 0.05):
                    new_val = val.replace(token, border_hex, 1)
                    changed = True
                    replacements.append({"selector": selector, "property": prop, "from": token, "to": border_hex})
            lines.append(f"  {prop}: {new_val};")
        if changed:
            rule_text = f"{selector} {{\n" + "\n".join(lines) + "\n}"
            if block["media"]:
                rule_text = f"{block['media']} {{\n  " + rule_text.replace("\n", "\n  ") + "\n}"
            patched_blocks.append(rule_text)

    return {
        "replacement_count": len(replacements),
        "replacements": replacements,
        "patched_css": "\n\n".join(patched_blocks),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for css-dark-audit."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_dark_css":
        return audit_dark_css(
            css=args["css"],
            default_dark_bg=args.get("default_dark_bg", "#0f172a"),
            min_text_contrast=float(args.get("min_text_contrast", 4.5)),
            min_border_contrast=float(args.get("min_border_contrast", 3.0)),
        )
    if name == "extract_dark_blocks":
        return extract_dark_blocks(css=args["css"])
    if name == "check_contrast_pair":
        return check_contrast_pair(
            foreground=args["foreground"],
            background=args["background"],
            is_border=bool(args.get("is_border", False)),
        )
    if name == "suggest_dark_fixes":
        return suggest_dark_fixes(
            css=args["css"],
            surface_hex=args.get("surface_hex", _SAFE_DARK_TOKENS["surface"]),
            elevated_hex=args.get("elevated_hex", _SAFE_DARK_TOKENS["surface_elevated"]),
            text_hex=args.get("text_hex", _SAFE_DARK_TOKENS["text"]),
            border_hex=args.get("border_hex", _SAFE_DARK_TOKENS["border"]),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CSS dark-mode hardcoded-white & contrast auditor CLI")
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
