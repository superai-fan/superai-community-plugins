"""Print & PDF Stylesheet Compiler.

Clean-room pure Python 3.12 stdlib generator and auditor for CSS Paged Media
(@page) and @media print stylesheets covering A4, Letter, and Slide formats.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-print-css-studio"

# Width x height in millimeters.
PAPER_PRESETS_MM: dict[str, dict[str, Any]] = {
    "A4": {"css_size": "A4 portrait", "width_mm": 210.0, "height_mm": 297.0, "label": "A4 Portrait"},
    "A4_LANDSCAPE": {"css_size": "A4 landscape", "width_mm": 297.0, "height_mm": 210.0, "label": "A4 Landscape"},
    "A5": {"css_size": "A5 portrait", "width_mm": 148.0, "height_mm": 210.0, "label": "A5 Portrait"},
    "LETTER": {"css_size": "letter portrait", "width_mm": 215.9, "height_mm": 279.4, "label": "US Letter Portrait"},
    "LETTER_LANDSCAPE": {"css_size": "letter landscape", "width_mm": 279.4, "height_mm": 215.9, "label": "US Letter Landscape"},
    "SLIDE_16_9": {"css_size": "297mm 167mm", "width_mm": 297.0, "height_mm": 167.0, "label": "Widescreen 16:9 Slide"},
    "SLIDE_4_3": {"css_size": "254mm 190.5mm", "width_mm": 254.0, "height_mm": 190.5, "label": "Standard 4:3 Slide"},
}

# Margins in mm (top, right, bottom, left).
MARGIN_PRESETS: dict[str, tuple[float, float, float, float]] = {
    "compact": (10.0, 10.0, 12.0, 10.0),
    "normal": (16.0, 14.0, 18.0, 14.0),
    "wide": (22.0, 22.0, 24.0, 22.0),
    "report": (20.0, 16.0, 22.0, 20.0),
    "bleedless": (0.0, 0.0, 0.0, 0.0),
}

UNIT_TO_MM: dict[str, float] = {
    "mm": 1.0,
    "cm": 10.0,
    "in": 25.4,
    "pt": 25.4 / 72.0,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_print_css",
        "description": "Compile a clean @page and @media print stylesheet with running headers/footers, pagination rules, and ink-saver reset.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paper": {"type": "string", "enum": list(PAPER_PRESETS_MM.keys())},
                "margin": {"type": "string", "description": "Preset name (compact/normal/wide/report/bleedless) or CSS shorthand like '15mm 12mm'."},
                "header_left": {"type": "string"},
                "header_right": {"type": "string"},
                "footer_left": {"type": "string"},
                "show_page_numbers": {"type": "boolean"},
                "page_number_format": {"type": "string", "description": "Template using {page} and {pages} placeholders."},
                "ink_saver": {"type": "boolean", "description": "Reset dark backgrounds and drop shadows for ink savings."},
                "print_link_urls": {"type": "boolean", "description": "Append external link URLs in parentheses after anchor text."},
                "orphans": {"type": "integer", "description": "Minimum orphan lines at bottom of page (default 3)."},
                "widows": {"type": "integer", "description": "Minimum widow lines at top of page (default 3)."},
                "base_font_pt": {"type": "number", "description": "Base print font size in pt (default 10.5)."},
                "hide_selectors": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Selectors hidden during print (e.g. nav, .sidebar, .no-print).",
                },
            },
        },
    },
    {
        "name": "audit_print_css",
        "description": "Audit existing CSS text for print/PDF layout hazards such as fixed positioning, clipping overflow, and missing break rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text to inspect."},
            },
            "required": ["css"],
        },
    },
    {
        "name": "compute_printable_area",
        "description": "Calculate printable content box dimensions in mm, inches, and 96-DPI CSS pixels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "paper": {"type": "string", "enum": list(PAPER_PRESETS_MM.keys())},
                "margin": {"type": "string"},
            },
        },
    },
    {
        "name": "list_print_presets",
        "description": "List supported paper size presets, margin profiles, and typography defaults.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _escape_css_string(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ").replace("\r", " ")


def _parse_dimension_mm(token: str) -> float:
    match = re.fullmatch(r"(\d+(?:\.\d+)?)(mm|cm|in|pt)?", token.strip().lower())
    if not match:
        raise ValueError(f"Invalid CSS length token: {token!r}. Use mm, cm, in, or pt.")
    num = float(match.group(1))
    unit = match.group(2) or "mm"
    if unit == "mm" and match.group(2) is None and num != 0.0:
        raise ValueError(f"Missing length unit in {token!r}. Specify mm, cm, in, or pt.")
    return num * UNIT_TO_MM[unit]


def _resolve_margins_mm(margin: str) -> tuple[float, float, float, float]:
    key = margin.strip().lower()
    if key in MARGIN_PRESETS:
        return MARGIN_PRESETS[key]
    tokens = [t for t in margin.strip().split() if t]
    if len(tokens) not in (1, 2, 3, 4):
        raise ValueError(f"Margin shorthand must have 1 to 4 tokens or match a preset: {margin!r}")
    vals = [_parse_dimension_mm(t) for t in tokens]
    if len(vals) == 1:
        return (vals[0], vals[0], vals[0], vals[0])
    if len(vals) == 2:
        return (vals[0], vals[1], vals[0], vals[1])
    if len(vals) == 3:
        return (vals[0], vals[1], vals[2], vals[1])
    return (vals[0], vals[1], vals[2], vals[3])


def _format_margin_css(margins: tuple[float, float, float, float]) -> str:
    return " ".join(f"{val:g}mm" for val in margins)


def _page_counter_content(fmt: str) -> str:
    safe = _escape_css_string(fmt)
    pieces = re.split(r"(\{page\}|\{pages\})", safe)
    exprs: list[str] = []
    for piece in pieces:
        if piece == "{page}":
            exprs.append("counter(page)")
        elif piece == "{pages}":
            exprs.append("counter(pages)")
        elif piece:
            exprs.append(f'"{piece}"')
    return " ".join(exprs) if exprs else 'counter(page) " / " counter(pages)'


def compute_printable_area(paper: str = "A4", margin: str = "normal") -> dict[str, Any]:
    """Compute printable inner box dimensions for a given paper and margin setting."""
    paper_key = paper.strip().upper()
    if paper_key not in PAPER_PRESETS_MM:
        raise ValueError(f"Unknown paper preset: {paper!r}. Choose from {list(PAPER_PRESETS_MM)}.")
    spec = PAPER_PRESETS_MM[paper_key]
    top, right, bottom, left = _resolve_margins_mm(margin)
    inner_w = spec["width_mm"] - left - right
    inner_h = spec["height_mm"] - top - bottom
    if inner_w <= 0.0 or inner_h <= 0.0:
        raise ValueError("Margins leave zero or negative printable area.")
    px_per_mm = 96.0 / 25.4
    return {
        "paper": paper_key,
        "page_mm": {"width": spec["width_mm"], "height": spec["height_mm"]},
        "margins_mm": {"top": top, "right": right, "bottom": bottom, "left": left},
        "printable_mm": {"width": round(inner_w, 2), "height": round(inner_h, 2)},
        "printable_in": {"width": round(inner_w / 25.4, 3), "height": round(inner_h / 25.4, 3)},
        "printable_px_96dpi": {"width": round(inner_w * px_per_mm), "height": round(inner_h * px_per_mm)},
        "area_ratio_pct": round(((inner_w * inner_h) / (spec["width_mm"] * spec["height_mm"])) * 100.0, 1),
    }


def generate_print_css(
    paper: str = "A4",
    margin: str = "normal",
    header_left: str = "",
    header_right: str = "",
    footer_left: str = "",
    show_page_numbers: bool = True,
    page_number_format: str = "Page {page} / {pages}",
    ink_saver: bool = True,
    print_link_urls: bool = False,
    orphans: int = 3,
    widows: int = 3,
    base_font_pt: float = 10.5,
    hide_selectors: list[str] | None = None,
) -> dict[str, Any]:
    """Compile a standards-compliant @page and @media print CSS stylesheet."""
    if orphans < 1 or orphans > 10 or widows < 1 or widows > 10:
        raise ValueError("orphans and widows must be integers between 1 and 10.")
    if not (6.0 <= base_font_pt <= 24.0):
        raise ValueError("base_font_pt must be between 6.0 and 24.0.")

    area = compute_printable_area(paper=paper, margin=margin)
    spec = PAPER_PRESETS_MM[area["paper"]]
    margins = _resolve_margins_mm(margin)
    hide_list = hide_selectors if hide_selectors is not None else [".no-print", "nav", ".sidebar", "button.copy-btn"]

    page_lines = [
        "@page {",
        f"  size: {spec['css_size']};",
        f"  margin: {_format_margin_css(margins)};",
    ]
    if header_left.strip():
        page_lines.extend([
            "  @top-left {",
            f'    content: "{_escape_css_string(header_left.strip())}";',
            "    font-size: 8pt;",
            "    color: #4b5563;",
            "  }",
        ])
    if header_right.strip():
        page_lines.extend([
            "  @top-right {",
            f'    content: "{_escape_css_string(header_right.strip())}";',
            "    font-size: 8pt;",
            "    color: #4b5563;",
            "  }",
        ])
    if footer_left.strip():
        page_lines.extend([
            "  @bottom-left {",
            f'    content: "{_escape_css_string(footer_left.strip())}";',
            "    font-size: 8pt;",
            "    color: #4b5563;",
            "  }",
        ])
    if show_page_numbers:
        page_lines.extend([
            "  @bottom-right {",
            f"    content: {_page_counter_content(page_number_format)};",
            "    font-size: 8pt;",
            "    color: #4b5563;",
            "  }",
        ])
    page_lines.append("}")

    media_lines = [
        "",
        "@media print {",
        "  *, *::before, *::after {",
        "    box-shadow: none !important;",
        "    text-shadow: none !important;",
        "  }",
        "",
        "  html, body {",
        f"    font-size: {base_font_pt:g}pt;",
        "    line-height: 1.45;",
    ]
    if ink_saver:
        media_lines.extend([
            "    background: #ffffff !important;",
            "    color: #111111 !important;",
            "    -webkit-print-color-adjust: economy;",
            "    print-color-adjust: economy;",
        ])
    else:
        media_lines.extend([
            "    -webkit-print-color-adjust: exact;",
            "    print-color-adjust: exact;",
        ])
    media_lines.append("  }")

    if ink_saver:
        media_lines.extend([
            "",
            "  [data-theme=\"dark\"], .dark, pre, code, blockquote, th, td {",
            "    background: #ffffff !important;",
            "    color: #111111 !important;",
            "    border-color: #d1d5db !important;",
            "  }",
        ])

    if hide_list:
        safe_sels = ", ".join(s.strip() for s in hide_list if s.strip())
        if safe_sels:
            media_lines.extend([
                "",
                f"  {safe_sels} {{",
                "    display: none !important;",
                "  }",
            ])

    media_lines.extend([
        "",
        "  p, li, blockquote {",
        f"    orphans: {orphans};",
        f"    widows: {widows};",
        "  }",
        "",
        "  h1, h2, h3, h4 {",
        "    break-after: avoid;",
        "    page-break-after: avoid;",
        "  }",
        "",
        "  figure, pre, blockquote, tr, .keep-together {",
        "    break-inside: avoid;",
        "    page-break-inside: avoid;",
        "  }",
        "",
        "  table {",
        "    width: 100%;",
        "    border-collapse: collapse;",
        "  }",
        "",
        "  thead {",
        "    display: table-header-group;",
        "  }",
        "",
        "  tfoot {",
        "    display: table-footer-group;",
        "  }",
        "",
        "  img, svg {",
        "    max-width: 100% !important;",
        "    height: auto;",
        "  }",
        "",
        "  .page-break-before {",
        "    break-before: page;",
        "    page-break-before: always;",
        "  }",
    ])

    if print_link_urls:
        media_lines.extend([
            "",
            '  a[href^="https://"]::after, a[href^="http://"]::after {',
            '    content: " (" attr(href) ")";',
            "    font-size: 8pt;",
            "    color: #374151;",
            "    word-break: break-all;",
            "  }",
        ])

    media_lines.append("}")
    css_output = "\n".join(page_lines + media_lines)
    return {
        "paper": area["paper"],
        "printable_area": area,
        "ink_saver": ink_saver,
        "show_page_numbers": show_page_numbers,
        "line_count": len(css_output.splitlines()),
        "css": css_output,
    }


def audit_print_css(css: str) -> dict[str, Any]:
    """Inspect CSS text for common print/PDF rendering bugs and missing safeguards."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("css input must be a non-empty string.")
    low = css.lower()
    findings: list[dict[str, str]] = []

    if "@page" not in low:
        findings.append({"code": "missing_at_page", "severity": "warning", "message": "Missing @page rule for explicit paper size and margins."})
    if "@media print" not in low:
        findings.append({"code": "missing_media_print", "severity": "info", "message": "Stylesheet has no @media print block."})
    if "position: fixed" in low or "position:fixed" in low:
        findings.append({"code": "fixed_positioning", "severity": "warning", "message": "position: fixed can repeat over every printed page unintentionally."})
    if "overflow: hidden" in low or "overflow:hidden" in low:
        findings.append({"code": "overflow_hidden", "severity": "warning", "message": "overflow: hidden may clip multi-page content during PDF export."})
    if "break-inside" not in low and "page-break-inside" not in low:
        findings.append({"code": "missing_break_inside", "severity": "warning", "message": "No break-inside: avoid rule found for tables, figures, or code blocks."})
    if "break-after" not in low and "page-break-after" not in low:
        findings.append({"code": "missing_heading_keep", "severity": "info", "message": "Consider break-after: avoid on headings to prevent dangling titles."})
    if "orphans" not in low or "widows" not in low:
        findings.append({"code": "missing_orphan_widow", "severity": "info", "message": "Missing orphans/widows thresholds for paragraph pagination."})
    if "table-header-group" not in low:
        findings.append({"code": "missing_thead_repeat", "severity": "info", "message": "Add thead { display: table-header-group; } so long tables repeat headers."})
    if "box-shadow" in low and "none" not in low:
        findings.append({"code": "unreset_shadow", "severity": "info", "message": "Drop shadows consume ink and can rasterize pages; reset box-shadow: none in print."})
    if "100vh" in low:
        findings.append({"code": "viewport_height_unit", "severity": "warning", "message": "100vh behaves inconsistently in paged media; prefer explicit mm or auto heights."})

    penalties = {"warning": 14, "info": 5}
    score = max(0, 100 - sum(penalties.get(item["severity"], 0) for item in findings))
    return {
        "score": score,
        "print_ready": score >= 80,
        "finding_count": len(findings),
        "findings": findings,
    }


def list_print_presets() -> dict[str, Any]:
    """Return available paper presets, margin profiles, and typography defaults."""
    return {
        "papers": PAPER_PRESETS_MM,
        "margins_mm": {k: list(v) for k, v in MARGIN_PRESETS.items()},
        "defaults": {"paper": "A4", "margin": "normal", "base_font_pt": 10.5, "orphans": 3, "widows": 3},
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "generate_print_css":
            data = generate_print_css(
                paper=args.get("paper", "A4"),
                margin=args.get("margin", "normal"),
                header_left=args.get("header_left", ""),
                header_right=args.get("header_right", ""),
                footer_left=args.get("footer_left", ""),
                show_page_numbers=bool(args.get("show_page_numbers", True)),
                page_number_format=args.get("page_number_format", "Page {page} / {pages}"),
                ink_saver=bool(args.get("ink_saver", True)),
                print_link_urls=bool(args.get("print_link_urls", False)),
                orphans=int(args.get("orphans", 3)),
                widows=int(args.get("widows", 3)),
                base_font_pt=float(args.get("base_font_pt", 10.5)),
                hide_selectors=args.get("hide_selectors"),
            )
        elif name == "audit_print_css":
            data = audit_print_css(css=args["css"])
        elif name == "compute_printable_area":
            data = compute_printable_area(paper=args.get("paper", "A4"), margin=args.get("margin", "normal"))
        elif name == "list_print_presets":
            data = list_print_presets()
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print & PDF Stylesheet Compiler CLI")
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
