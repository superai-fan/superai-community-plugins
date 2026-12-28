"""Pure-stdlib CSS @page and @media print stylesheet auditor and generator."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-html-print-css-kit"

_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_UNIT_TO_MM: dict[str, float] = {
    "mm": 1.0,
    "cm": 10.0,
    "in": 25.4,
    "pt": 25.4 / 72.0,
    "px": 25.4 / 96.0,
}
_PAPER_MM: dict[str, tuple[float, float]] = {
    "a4": (210.0, 297.0),
    "a3": (297.0, 420.0),
    "a5": (148.0, 210.0),
    "letter": (215.9, 279.4),
    "legal": (215.9, 355.6),
}
_DARK_HEX_RE = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_print_rules",
        "description": "Extract @page boxes and @media print rule blocks from raw CSS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "audit_print_css",
        "description": "Audit CSS print/PDF rules for @page size, margins, break-inside, orphans/widows, link expansion, and ink risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "calc_printable_area",
        "description": "Calculate printable content dimensions in millimeters and inches for a paper size and margins.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "page_size": {"type": "string", "enum": ["A4", "A3", "A5", "Letter", "Legal"]},
                "orientation": {"type": "string", "enum": ["portrait", "landscape"]},
                "margin_mm": {"type": "number"},
                "margins_mm": {"type": "object"},
            },
            "required": ["page_size"],
        },
    },
    {
        "name": "generate_print_stylesheet",
        "description": "Generate a clean, accessible @page and @media print CSS stylesheet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "page_size": {"type": "string"},
                "orientation": {"type": "string"},
                "margin_mm": {"type": "number"},
                "expand_links": {"type": "boolean"},
                "hide_selectors": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "check_print_readiness",
        "description": "Score a CSS stylesheet for print/PDF export readiness (0-100 and grade).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
            },
            "required": ["css"],
        },
    },
]


def _read_balanced(text: str, start: int) -> tuple[str, int]:
    depth = 0
    quote: str | None = None
    i = start
    n = len(text)
    while i < n:
        ch = text[i]
        if quote:
            if ch == quote:
                quote = None
        elif ch in ('"', "'"):
            quote = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1 : i], i + 1
        i += 1
    raise ValueError("Unclosed '{' in CSS stylesheet")


def _parse_decls(body: str) -> dict[str, str]:
    decls: dict[str, str] = {}
    for stmt in body.split(";"):
        if ":" not in stmt:
            continue
        k, v = stmt.split(":", 1)
        pk = k.strip().lower()
        if pk:
            decls[pk] = v.strip()
    return decls


def _parse_rules(body: str) -> list[dict[str, Any]]:
    rules: list[dict[str, Any]] = []
    i = 0
    n = len(body)
    while i < n:
        bo = body.find("{", i)
        if bo == -1:
            break
        sel = body[i:bo].strip()
        inner, i = _read_balanced(body, bo)
        if sel.startswith("@page"):
            rules.append({"selector": sel, "is_page": True, "properties": _parse_decls(inner)})
        elif sel:
            for single in [s.strip() for s in sel.split(",") if s.strip()]:
                rules.append({"selector": single, "is_page": False, "properties": _parse_decls(inner)})
    return rules


def _parse_mm(raw: str) -> float | None:
    m = re.match(r"^\s*(\d+(?:\.\d+)?)(mm|cm|in|pt|px)\s*$", raw, re.IGNORECASE)
    if not m:
        return None
    return round(float(m.group(1)) * _UNIT_TO_MM[m.group(2).lower()], 2)


def _is_dark_color(val: str) -> bool:
    s = val.strip().lower()
    if s in ("black", "#000", "#000000"):
        return True
    m = _DARK_HEX_RE.match(s)
    if not m:
        return False
    hx = m.group(1)
    if len(hx) == 3:
        hx = "".join(c * 2 for c in hx)
    r, g, b = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) < 70.0


def extract_print_rules(css: str) -> dict[str, Any]:
    """Extract @page boxes and @media print rules from raw CSS."""
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    cleaned = _COMMENT_RE.sub("", css)
    page_blocks: list[dict[str, Any]] = []
    print_rules: list[dict[str, Any]] = []
    cursor = 0
    low = cleaned.lower()

    while True:
        pos = low.find("@media", cursor)
        if pos == -1:
            break
        bo = cleaned.find("{", pos)
        if bo == -1:
            break
        query = cleaned[pos + 6 : bo].strip().lower()
        body, cursor = _read_balanced(cleaned, bo)
        if "print" in query:
            for r in _parse_rules(body):
                if r["is_page"]:
                    page_blocks.append({"selector": r["selector"], "properties": r["properties"], "scoped_in_media": True})
                else:
                    print_rules.append({"selector": r["selector"], "properties": r["properties"]})

    # Also capture top-level @page blocks outside @media
    p_cursor = 0
    while True:
        pos = low.find("@page", p_cursor)
        if pos == -1:
            break
        bo = cleaned.find("{", pos)
        if bo == -1:
            break
        sel = cleaned[pos:bo].strip()
        body, p_cursor = _read_balanced(cleaned, bo)
        props = _parse_decls(body)
        if not any(pb["selector"] == sel and pb["properties"] == props for pb in page_blocks):
            page_blocks.append({"selector": sel, "properties": props, "scoped_in_media": False})

    return {
        "page_block_count": len(page_blocks),
        "print_rule_count": len(print_rules),
        "page_blocks": page_blocks,
        "print_rules": print_rules,
    }


def audit_print_css(css: str) -> dict[str, Any]:
    """Audit print/PDF stylesheet quality and flag pagination or ink issues."""
    extracted = extract_print_rules(css)
    pages = extracted["page_blocks"]
    rules = extracted["print_rules"]
    findings: list[dict[str, str]] = []

    if not pages:
        findings.append({"severity": "warning", "code": "missing_at_page", "message": "No @page block found; add explicit page size and margins"})
    else:
        has_size = any("size" in p["properties"] for p in pages)
        has_margin = any("margin" in p["properties"] for p in pages)
        if not has_size:
            findings.append({"severity": "info", "code": "missing_page_size", "message": "Consider declaring @page { size: A4; } or Letter"})
        if not has_margin:
            findings.append({"severity": "warning", "code": "missing_page_margin", "message": "Declare explicit @page margin (10mm-20mm recommended)"})
        for p in pages:
            mval = p["properties"].get("margin", "").split()
            if mval:
                mm = _parse_mm(mval[0])
                if mm is not None and mm < 5.0:
                    findings.append({"severity": "warning", "code": "tiny_page_margin", "message": f"Margin {mval[0]} ({mm}mm) may clip on physical printers"})

    if not rules:
        findings.append({"severity": "warning", "code": "missing_media_print", "message": "No @media print rules found"})

    has_break_avoid = False
    has_heading_after = False
    has_orphans = False
    has_widows = False
    has_link_expand = False
    has_color_adjust = False

    for r in rules:
        sel = r["selector"].lower()
        props = r["properties"]
        bi = props.get("break-inside", props.get("page-break-inside", "")).lower()
        ba = props.get("break-after", props.get("page-break-after", "")).lower()
        if "avoid" in bi:
            has_break_avoid = True
        if "avoid" in ba and any(h in sel for h in ("h1", "h2", "h3", "h4")):
            has_heading_after = True
        if "orphans" in props:
            has_orphans = True
        if "widows" in props:
            has_widows = True
        if "::after" in sel or ":after" in sel:
            if "attr(href)" in props.get("content", "").lower():
                has_link_expand = True
        if "print-color-adjust" in props or "-webkit-print-color-adjust" in props:
            has_color_adjust = True
        bg = props.get("background", props.get("background-color", ""))
        if bg and _is_dark_color(bg):
            findings.append({"severity": "warning", "code": "dark_print_background", "message": f"Selector '{r['selector']}' sets dark background '{bg}' in print mode"})

    if rules and not has_break_avoid:
        findings.append({"severity": "warning", "code": "missing_break_inside_avoid", "message": "Add break-inside: avoid to figures, tables, and cards"})
    if rules and not has_heading_after:
        findings.append({"severity": "info", "code": "missing_heading_break_after", "message": "Add break-after: avoid on headings to prevent stranded titles"})
    if rules and (not has_orphans or not has_widows):
        findings.append({"severity": "info", "code": "missing_orphans_widows", "message": "Set orphans: 3; widows: 3; for cleaner paragraph pagination"})
    if rules and not has_link_expand:
        findings.append({"severity": "info", "code": "missing_link_expansion", "message": "Consider expanding link URLs with a::after { content: ' (' attr(href) ')'; }"})
    if rules and not has_color_adjust:
        findings.append({"severity": "info", "code": "missing_color_adjust", "message": "Declare print-color-adjust explicitly if charts/badges need exact colors"})

    weights = {"error": 20, "warning": 10, "info": 3}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
        "summary": {
            "has_break_inside_avoid": has_break_avoid,
            "has_heading_break_after": has_heading_after,
            "has_orphans_widows": has_orphans and has_widows,
            "has_link_expansion": has_link_expand,
            "has_color_adjust": has_color_adjust,
        },
    }


def calc_printable_area(
    page_size: str = "A4",
    orientation: str = "portrait",
    margin_mm: float = 15.0,
    margins_mm: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Compute printable content area in millimeters and inches."""
    key = page_size.strip().lower()
    if key not in _PAPER_MM:
        raise ValueError(f"Unsupported page_size '{page_size}'. Supported: A4, A3, A5, Letter, Legal")
    if orientation not in ("portrait", "landscape"):
        raise ValueError("orientation must be 'portrait' or 'landscape'")
    w, h = _PAPER_MM[key]
    if orientation == "landscape":
        w, h = h, w
    if isinstance(margins_mm, dict):
        top = float(margins_mm.get("top", margin_mm))
        right = float(margins_mm.get("right", margin_mm))
        bottom = float(margins_mm.get("bottom", margin_mm))
        left = float(margins_mm.get("left", margin_mm))
    else:
        top = right = bottom = left = float(margin_mm)
    pw = round(max(0.0, w - left - right), 2)
    ph = round(max(0.0, h - top - bottom), 2)
    return {
        "page_size": page_size,
        "orientation": orientation,
        "page_mm": {"width": w, "height": h},
        "margins_mm": {"top": top, "right": right, "bottom": bottom, "left": left},
        "printable_mm": {"width": pw, "height": ph},
        "printable_in": {"width": round(pw / 25.4, 2), "height": round(ph / 25.4, 2)},
    }


def generate_print_stylesheet(
    page_size: str = "A4",
    orientation: str = "portrait",
    margin_mm: float = 15.0,
    expand_links: bool = True,
    hide_selectors: list[str] | None = None,
) -> dict[str, Any]:
    """Generate a clean @page and @media print CSS template."""
    area = calc_printable_area(page_size=page_size, orientation=orientation, margin_mm=margin_mm)
    hide = ", ".join(hide_selectors or ["nav", ".no-print", "header .actions", "footer .links"])
    lines = [
        "@page {",
        f"  size: {page_size} {orientation};",
        f"  margin: {margin_mm:g}mm;",
        "}",
        "",
        "@media print {",
        "  body { background: #ffffff; color: #111111; font-size: 11pt; print-color-adjust: exact; }",
        f"  {hide} {{ display: none !important; }}",
        "  h1, h2, h3, h4 { break-after: avoid; page-break-after: avoid; }",
        "  figure, table, pre, blockquote, .card { break-inside: avoid; page-break-inside: avoid; }",
        "  p { orphans: 3; widows: 3; }",
    ]
    if expand_links:
        lines.append('  a[href^="https://"]::after { content: " (" attr(href) ")"; font-size: 9pt; }')
    lines.append("}")
    css = "\n".join(lines) + "\n"
    return {
        "css": css,
        "printable_area": area,
        "audit": audit_print_css(css),
    }


def check_print_readiness(css: str) -> dict[str, Any]:
    """Return compact readiness score and grade for PDF export."""
    extracted = extract_print_rules(css)
    audit = audit_print_css(css)
    has_print = extracted["print_rule_count"] > 0
    return {
        "ready": has_print and audit["score"] >= 80,
        "score": audit["score"],
        "grade": audit["grade"],
        "finding_count": audit["finding_count"],
        "summary": audit["summary"],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "extract_print_rules":
            res = extract_print_rules(args["css"])
        elif tool_name == "audit_print_css":
            res = audit_print_css(args["css"])
        elif tool_name == "calc_printable_area":
            res = calc_printable_area(
                page_size=str(args["page_size"]),
                orientation=str(args.get("orientation", "portrait")),
                margin_mm=float(args.get("margin_mm", 15.0)),
                margins_mm=args.get("margins_mm"),
            )
        elif tool_name == "generate_print_stylesheet":
            res = generate_print_stylesheet(
                page_size=str(args.get("page_size", "A4")),
                orientation=str(args.get("orientation", "portrait")),
                margin_mm=float(args.get("margin_mm", 15.0)),
                expand_links=bool(args.get("expand_links", True)),
                hide_selectors=args.get("hide_selectors"),
            )
        elif tool_name == "check_print_readiness":
            res = check_print_readiness(args["css"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline print and PDF CSS auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
