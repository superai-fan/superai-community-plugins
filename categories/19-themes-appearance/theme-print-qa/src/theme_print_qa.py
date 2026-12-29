"""Pure-stdlib CSS print-mode ink-saving and page-break static auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-theme-print-qa"

_NAMED_COLORS: dict[str, tuple[int, int, int]] = {
    "white": (255, 255, 255),
    "black": (0, 0, 0),
    "gray": (128, 128, 128),
    "grey": (128, 128, 128),
    "lightgray": (211, 211, 211),
    "lightgrey": (211, 211, 211),
    "silver": (192, 192, 192),
    "darkgray": (169, 169, 169),
    "dimgray": (105, 105, 105),
    "navy": (0, 0, 128),
    "blue": (0, 0, 255),
    "red": (255, 0, 0),
    "green": (0, 128, 0),
    "yellow": (255, 255, 0),
    "purple": (128, 0, 128),
    "teal": (0, 128, 128),
    "maroon": (128, 0, 0),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_print_css",
        "description": "Audit CSS print stylesheets for ink-wasting dark backgrounds, missing page-break guards, tiny fonts, and link reveals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
                "min_font_pt": {"type": "number", "default": 9.0},
                "assume_print": {"type": "boolean", "default": False},
            },
            "required": ["css"],
        },
    },
    {
        "name": "extract_print_rules",
        "description": "Extract @media print and @page blocks with selectors and declarations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
            },
            "required": ["css"],
        },
    },
    {
        "name": "check_ink_efficiency",
        "description": "Compute relative ink-coverage estimate from print background declarations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
                "assume_print": {"type": "boolean", "default": True},
            },
            "required": ["css"],
        },
    },
    {
        "name": "generate_print_patch",
        "description": "Emit a clean ink-saving @media print CSS patch with @page margins, break guards, and link URL reveals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "page_size": {"type": "string", "default": "A4"},
                "margin": {"type": "string", "default": "14mm"},
                "font_size_pt": {"type": "number", "default": 10.5},
                "show_link_urls": {"type": "boolean", "default": True},
            },
        },
    },
]


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)


def _clamp_byte(v: float) -> int:
    return max(0, min(255, int(round(v))))


def _parse_color(raw: str) -> tuple[int, int, int] | None:
    token = re.sub(r"\s*!important\s*", "", raw, flags=re.IGNORECASE).strip().lower()
    if not token or token in {"transparent", "none", "inherit", "initial", "unset"}:
        return None
    if token in _NAMED_COLORS:
        return _NAMED_COLORS[token]
    hm = re.fullmatch(r"#([0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})", token)
    if hm:
        h = hm.group(1)
        if len(h) in (3, 4):
            return (int(h[0] * 2, 16), int(h[1] * 2, 16), int(h[2] * 2, 16))
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    rm = re.fullmatch(
        r"rgba?\(\s*([0-9.]+)\s*[,\s]\s*([0-9.]+)\s*[,\s]\s*([0-9.]+)(?:\s*[,/]\s*[0-9.]+)?\s*\)",
        token,
    )
    if rm:
        return (_clamp_byte(float(rm.group(1))), _clamp_byte(float(rm.group(2))), _clamp_byte(float(rm.group(3))))
    return None


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    out: list[float] = []
    for ch in rgb:
        s = ch / 255.0
        out.append(s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]


def _parse_font_size_pt(value: str) -> float | None:
    cleaned = re.sub(r"\s*!important\s*", "", value, flags=re.IGNORECASE).strip().lower()
    match = re.fullmatch(r"(\d+(?:\.\d+)?)(pt|px|rem|em)", cleaned)
    if not match:
        return None
    num = float(match.group(1))
    unit = match.group(2)
    if unit == "pt":
        return round(num, 2)
    if unit == "px":
        return round(num * 0.75, 2)
    # 1rem/1em ~= 16px = 12pt
    return round(num * 12.0, 2)


def _parse_declarations(body: str) -> list[dict[str, str]]:
    decls: list[dict[str, str]] = []
    for part in body.split(";"):
        item = part.strip()
        if not item or ":" not in item:
            continue
        prop, val = item.split(":", 1)
        p_clean, v_clean = prop.strip().lower(), val.strip()
        if p_clean and v_clean:
            decls.append({"property": p_clean, "value": v_clean})
    return decls


def _parse_blocks(css: str, in_print: bool = False) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    print_rules: list[dict[str, Any]] = []
    page_rules: list[dict[str, Any]] = []
    n = len(css)
    idx = 0
    while idx < n:
        open_pos = css.find("{", idx)
        if open_pos == -1:
            break
        header = re.sub(r"\s+", " ", css[idx:open_pos]).strip()
        depth = 1
        pos = open_pos + 1
        while pos < n and depth > 0:
            if css[pos] == "{":
                depth += 1
            elif css[pos] == "}":
                depth -= 1
            pos += 1
        if depth != 0:
            raise ValueError("Unbalanced braces in CSS stylesheet.")
        body = css[open_pos + 1 : pos - 1]
        lower_hdr = header.lower()
        if lower_hdr.startswith("@media"):
            is_print_media = "print" in lower_hdr
            sub_print, sub_page = _parse_blocks(body, in_print=in_print or is_print_media)
            print_rules.extend(sub_print)
            page_rules.extend(sub_page)
        elif lower_hdr.startswith("@page"):
            page_rules.append({"selector": header, "declarations": _parse_declarations(body)})
        elif in_print and header:
            print_rules.append({"selector": header, "declarations": _parse_declarations(body)})
        idx = pos
    return print_rules, page_rules


def extract_print_rules(css: str) -> dict[str, Any]:
    """Extract all @media print rules and @page declarations from CSS text."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("Parameter 'css' must be a non-empty string.")
    cleaned = _strip_comments(css)
    print_rules, page_rules = _parse_blocks(cleaned, in_print=False)
    return {
        "has_print_media": len(print_rules) > 0,
        "has_page_rule": len(page_rules) > 0,
        "print_rule_count": len(print_rules),
        "page_rule_count": len(page_rules),
        "print_rules": print_rules,
        "page_rules": page_rules,
    }


def check_ink_efficiency(css: str, assume_print: bool = True) -> dict[str, Any]:
    """Evaluate ink density of background declarations in print rules."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("Parameter 'css' must be a non-empty string.")
    cleaned = _strip_comments(css)
    print_rules, _ = _parse_blocks(cleaned, in_print=assume_print)
    samples: list[dict[str, Any]] = []
    heavy_count = 0
    for rule in print_rules:
        for decl in rule["declarations"]:
            if decl["property"] not in {"background", "background-color"}:
                continue
            rgb = _parse_color(decl["value"])
            if rgb is None:
                continue
            lum = _relative_luminance(rgb)
            ink = round(1.0 - lum, 3)
            if ink >= 0.35:
                heavy_count += 1
            samples.append({
                "selector": rule["selector"],
                "property": decl["property"],
                "value": decl["value"],
                "ink_density": ink,
            })
    avg_ink = round(sum(s["ink_density"] for s in samples) / len(samples), 3) if samples else 0.0
    rating = "excellent" if avg_ink < 0.1 else ("moderate" if avg_ink < 0.35 else "heavy")
    return {
        "background_count": len(samples),
        "heavy_background_count": heavy_count,
        "avg_ink_density": avg_ink,
        "rating": rating,
        "samples": samples,
    }


def audit_print_css(
    css: str,
    min_font_pt: float = 9.0,
    assume_print: bool = False,
) -> dict[str, Any]:
    """Audit print CSS for ink waste, page-break guards, font size, @page, and link URL reveals."""
    if min_font_pt <= 0:
        raise ValueError("min_font_pt must be > 0.")
    if not isinstance(css, str) or not css.strip():
        raise ValueError("Parameter 'css' must be a non-empty string.")
    cleaned = _strip_comments(css)
    print_rules, page_rules = _parse_blocks(cleaned, in_print=assume_print)
    findings: list[dict[str, Any]] = []

    if not print_rules and not assume_print:
        findings.append({
            "severity": "warning",
            "code": "missing_print_media",
            "selector": "@media print",
            "message": "No @media print rules found in stylesheet.",
        })
    if not page_rules:
        findings.append({
            "severity": "info",
            "code": "missing_page_rule",
            "selector": "@page",
            "message": "Missing @page rule to standardize paper margins.",
        })

    has_break_inside = False
    has_break_after = False
    has_link_reveal = False
    for rule in print_rules:
        sel = rule["selector"].lower()
        for decl in rule["declarations"]:
            prop = decl["property"]
            val = decl["value"].lower()
            if prop in {"break-inside", "page-break-inside"} and "avoid" in val:
                has_break_inside = True
            if prop in {"break-after", "page-break-after"} and "avoid" in val:
                has_break_after = True
            if prop == "content" and "attr(href)" in val and "a" in sel:
                has_link_reveal = True

            if prop in {"background", "background-color"}:
                rgb = _parse_color(decl["value"])
                if rgb is not None:
                    lum = _relative_luminance(rgb)
                    if lum < 0.72:
                        findings.append({
                            "severity": "error" if lum < 0.35 else "warning",
                            "code": "dark_print_background" if lum < 0.35 else "tinted_print_background",
                            "selector": rule["selector"],
                            "property": prop,
                            "value": decl["value"],
                            "message": f"Background {decl['value']} wastes ink on printed pages (luminance={lum:.2f}).",
                        })
            elif prop in {"box-shadow", "text-shadow"} and "none" not in val:
                findings.append({
                    "severity": "warning",
                    "code": "print_shadow_waste",
                    "selector": rule["selector"],
                    "property": prop,
                    "value": decl["value"],
                    "message": f"Remove {prop} in print mode to keep edges crisp and save ink.",
                })
            elif prop == "font-size":
                pt = _parse_font_size_pt(decl["value"])
                if pt is not None and pt < min_font_pt:
                    findings.append({
                        "severity": "warning",
                        "code": "tiny_print_font",
                        "selector": rule["selector"],
                        "property": prop,
                        "value": decl["value"],
                        "font_pt": pt,
                        "message": f"Print font size {decl['value']} (~{pt}pt) is below minimum {min_font_pt}pt.",
                    })

    if print_rules:
        if not has_break_inside:
            findings.append({
                "severity": "warning",
                "code": "missing_break_inside",
                "selector": "pre, table, figure, .card",
                "message": "Add break-inside: avoid for tables, code blocks, figures, and cards.",
            })
        if not has_break_after:
            findings.append({
                "severity": "info",
                "code": "missing_heading_break_after",
                "selector": "h1, h2, h3, h4",
                "message": "Add break-after: avoid on headings to prevent orphaned titles.",
            })
        if not has_link_reveal:
            findings.append({
                "severity": "info",
                "code": "missing_link_url_reveal",
                "selector": "a[href]::after",
                "message": "Add a[href]::after { content: ' (' attr(href) ')'; } for paper link reference.",
            })

    penalties = {"error": 20, "warning": 8, "info": 4}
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
        "print_rule_count": len(print_rules),
        "has_page_rule": len(page_rules) > 0,
        "summary": summary,
        "findings": findings,
    }


def generate_print_patch(
    page_size: str = "A4",
    margin: str = "14mm",
    font_size_pt: float = 10.5,
    show_link_urls: bool = True,
) -> dict[str, Any]:
    """Generate a ready-to-use ink-saving @media print CSS patch."""
    if font_size_pt < 8.0 or font_size_pt > 18.0:
        raise ValueError("font_size_pt must be between 8.0 and 18.0.")
    safe_size = re.sub(r"[^a-zA-Z0-9 -]", "", page_size).strip() or "A4"
    safe_margin = re.sub(r"[^a-zA-Z0-9.% -]", "", margin).strip() or "14mm"
    link_block = ""
    if show_link_urls:
        link_block = (
            '\n  a[href]::after {\n'
            '    content: " (" attr(href) ")";\n'
            '    font-size: 8.5pt;\n'
            '    color: #475569;\n'
            '  }\n'
            '  a[href^="#"]::after {\n'
            '    content: "";\n'
            '  }\n'
        )
    css = (
        f"@page {{\n"
        f"  size: {safe_size};\n"
        f"  margin: {safe_margin};\n"
        f"}}\n\n"
        f"@media print {{\n"
        f"  html, body {{\n"
        f"    background: #ffffff !important;\n"
        f"    color: #111827 !important;\n"
        f"    font-size: {font_size_pt:g}pt;\n"
        f"    line-height: 1.45;\n"
        f"  }}\n"
        f"  * {{\n"
        f"    box-shadow: none !important;\n"
        f"    text-shadow: none !important;\n"
        f"  }}\n"
        f"  h1, h2, h3, h4 {{\n"
        f"    break-after: avoid;\n"
        f"    page-break-after: avoid;\n"
        f"  }}\n"
        f"  pre, blockquote, table, figure, img, .card {{\n"
        f"    break-inside: avoid;\n"
        f"    page-break-inside: avoid;\n"
        f"  }}\n"
        f"  .no-print, nav, aside {{\n"
        f"    display: none !important;\n"
        f"  }}{link_block}}}\n"
    )
    return {
        "page_size": safe_size,
        "margin": safe_margin,
        "font_size_pt": font_size_pt,
        "show_link_urls": show_link_urls,
        "css": css,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for theme-print-qa."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_print_css":
        return audit_print_css(
            css=args["css"],
            min_font_pt=float(args.get("min_font_pt", 9.0)),
            assume_print=bool(args.get("assume_print", False)),
        )
    if name == "extract_print_rules":
        return extract_print_rules(css=args["css"])
    if name == "check_ink_efficiency":
        return check_ink_efficiency(
            css=args["css"],
            assume_print=bool(args.get("assume_print", True)),
        )
    if name == "generate_print_patch":
        return generate_print_patch(
            page_size=args.get("page_size", "A4"),
            margin=args.get("margin", "14mm"),
            font_size_pt=float(args.get("font_size_pt", 10.5)),
            show_link_urls=bool(args.get("show_link_urls", True)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CSS print-mode ink-saving & page-break auditor CLI")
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
