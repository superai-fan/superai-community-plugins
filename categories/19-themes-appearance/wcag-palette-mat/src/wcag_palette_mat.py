"""Full-Matrix WCAG & APCA Contrast Grid.

Clean-room pure Python 3.12 stdlib calculator for N×N foreground/background
WCAG 2.1 contrast ratios and APCA-style signed Lc perceptual contrast, with
zero-CDN HTML swatch grids and Markdown summary exports.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-wcag-palette-mat"

DEFAULT_PALETTE: dict[str, str] = {
    "white": "#ffffff",
    "paper": "#f8fafc",
    "slate-200": "#e2e8f0",
    "slate-500": "#64748b",
    "slate-900": "#0f172a",
    "brand": "#2563eb",
    "emerald": "#059669",
    "amber": "#d97706",
    "rose": "#dc2626",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_pair_contrast",
        "description": "Compute WCAG 2.1 contrast ratio, grade, and APCA-style Lc lightness contrast for one fg/bg pair.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "foreground": {"type": "string"},
                "background": {"type": "string"},
            },
            "required": ["foreground", "background"],
        },
    },
    {
        "name": "build_contrast_matrix",
        "description": "Compute an N×N foreground/background WCAG and APCA-style contrast matrix for a named palette.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "palette": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                    "description": "Named hex palette dict (defaults to DEFAULT_PALETTE).",
                },
                "min_ratio": {"type": "number", "description": "WCAG threshold for passing_pairs list (default 4.5)."},
            },
        },
    },
    {
        "name": "render_swatch_html",
        "description": "Render a self-contained zero-CDN HTML swatch grid for a palette's N×N contrast matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "palette": {"type": "object", "additionalProperties": {"type": "string"}},
                "title": {"type": "string"},
            },
        },
    },
    {
        "name": "render_matrix_markdown",
        "description": "Export a palette's WCAG/APCA contrast matrix and passing AA/AAA pairs as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "palette": {"type": "object", "additionalProperties": {"type": "string"}},
                "min_ratio": {"type": "number"},
            },
        },
    },
]


def _parse_hex(color: str) -> tuple[int, int, int]:
    if not isinstance(color, str):
        raise ValueError("Color must be a hex string.")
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


def _norm_hex(color: str) -> str:
    r, g, b = _parse_hex(color)
    return f"#{r:02x}{g:02x}{b:02x}"


def _wcag_luminance(hex_color: str) -> float:
    chans: list[float] = []
    for raw in _parse_hex(hex_color):
        s = raw / 255.0
        chans.append(s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4)
    return 0.2126 * chans[0] + 0.7152 * chans[1] + 0.0722 * chans[2]


def wcag_ratio(foreground: str, background: str) -> float:
    """Compute exact WCAG 2.1 contrast ratio between two hex colors."""
    l1, l2 = _wcag_luminance(foreground), _wcag_luminance(background)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def _apca_luminance(hex_color: str) -> float:
    r, g, b = ((ch / 255.0) ** 2.4 for ch in _parse_hex(hex_color))
    return 0.2126729 * r + 0.7151522 * g + 0.0721750 * b


def apca_lc(foreground: str, background: str) -> float:
    """Compute signed APCA-style Lc lightness contrast (0.098g-compatible approximation)."""
    y_txt = _apca_luminance(foreground)
    y_bg = _apca_luminance(background)
    blk_thrs = 0.022
    blk_clmp = 1.414
    if y_txt <= blk_thrs:
        y_txt += (blk_thrs - y_txt) ** blk_clmp
    if y_bg <= blk_thrs:
        y_bg += (blk_thrs - y_bg) ** blk_clmp

    if abs(y_bg - y_txt) < 0.0005:
        return 0.0

    if y_bg > y_txt:
        # Dark text on light background (positive polarity)
        sapc = (y_bg ** 0.56 - y_txt ** 0.57) * 1.14
        if sapc < 0.1:
            return 0.0
        return (sapc - 0.027) * 100.0
    # Light text on dark background (negative polarity)
    sapc = (y_bg ** 0.65 - y_txt ** 0.62) * 1.14
    if sapc > -0.1:
        return 0.0
    return (sapc + 0.027) * 100.0


def _wcag_grade(ratio: float) -> str:
    if ratio >= 7.0:
        return "AAA"
    if ratio >= 4.5:
        return "AA"
    if ratio >= 3.0:
        return "AA_LARGE"
    return "FAIL"


def _apca_usage(lc_val: float) -> str:
    mag = abs(lc_val)
    if mag >= 90.0:
        return "body_preferred"
    if mag >= 75.0:
        return "body_good"
    if mag >= 60.0:
        return "content_large"
    if mag >= 45.0:
        return "headline_only"
    if mag >= 30.0:
        return "non_text_ui"
    return "insufficient"


def compute_pair_contrast(foreground: str, background: str) -> dict[str, Any]:
    """Evaluate WCAG 2.1 ratio and APCA-style Lc for one fg/bg pair."""
    fg = _norm_hex(foreground)
    bg = _norm_hex(background)
    ratio = wcag_ratio(fg, bg)
    lc = apca_lc(fg, bg)
    return {
        "foreground": fg,
        "background": bg,
        "wcag_ratio": round(ratio, 3),
        "wcag_grade": _wcag_grade(ratio),
        "apca_lc": round(lc, 1),
        "apca_polarity": "dark_on_light" if lc > 0 else ("light_on_dark" if lc < 0 else "equal"),
        "apca_usage": _apca_usage(lc),
    }


def build_contrast_matrix(
    palette: dict[str, str] | None = None,
    min_ratio: float = 4.5,
) -> dict[str, Any]:
    """Compute the full N×N contrast matrix for a named palette dict."""
    src = palette if palette else DEFAULT_PALETTE
    if not isinstance(src, dict) or len(src) < 2:
        raise ValueError("palette must be a dict with at least 2 named hex colors.")
    if min_ratio <= 1.0 or min_ratio > 21.0:
        raise ValueError("min_ratio must be in (1.0, 21.0].")

    names = list(src.keys())
    norm_palette = {k: _norm_hex(v) for k, v in src.items()}
    rows: list[list[dict[str, Any]]] = []
    passing_pairs: list[dict[str, Any]] = []
    aa_count = 0
    aaa_count = 0
    apca_body_count = 0
    apca_headline_count = 0

    for fg_name in names:
        row: list[dict[str, Any]] = []
        for bg_name in names:
            pair = compute_pair_contrast(norm_palette[fg_name], norm_palette[bg_name])
            cell = {
                "fg_name": fg_name,
                "bg_name": bg_name,
                **pair,
            }
            row.append(cell)
            if fg_name == bg_name:
                continue
            if pair["wcag_ratio"] >= 4.5:
                aa_count += 1
            if pair["wcag_ratio"] >= 7.0:
                aaa_count += 1
            if abs(pair["apca_lc"]) >= 60.0:
                apca_body_count += 1
            if abs(pair["apca_lc"]) >= 45.0:
                apca_headline_count += 1
            if pair["wcag_ratio"] >= min_ratio:
                passing_pairs.append(cell)
        rows.append(row)

    passing_pairs.sort(key=lambda item: (-item["wcag_ratio"], item["fg_name"], item["bg_name"]))
    return {
        "names": names,
        "palette": norm_palette,
        "min_ratio": min_ratio,
        "summary": {
            "color_count": len(names),
            "ordered_pairs": len(names) * (len(names) - 1),
            "wcag_aa_pairs": aa_count,
            "wcag_aaa_pairs": aaa_count,
            "apca_content_pairs": apca_body_count,
            "apca_headline_pairs": apca_headline_count,
        },
        "passing_pairs": passing_pairs,
        "matrix": rows,
    }


def render_swatch_html(
    palette: dict[str, str] | None = None,
    title: str = "WCAG & APCA Contrast Matrix",
) -> dict[str, Any]:
    """Render a self-contained zero-CDN HTML swatch matrix."""
    data = build_contrast_matrix(palette=palette)
    safe_title = html.escape(title.strip() or "WCAG & APCA Contrast Matrix")
    names = data["names"]
    pal = data["palette"]

    head_cells = "<th>FG / BG</th>" + "".join(
        f'<th>{html.escape(n)}<br><small>{pal[n]}</small></th>' for n in names
    )
    body_rows: list[str] = []
    for row in data["matrix"]:
        fg_name = row[0]["fg_name"]
        cells = [f'<th>{html.escape(fg_name)}<br><small>{pal[fg_name]}</small></th>']
        for cell in row:
            fg = cell["foreground"]
            bg = cell["background"]
            ratio = cell["wcag_ratio"]
            grade = cell["wcag_grade"]
            lc = cell["apca_lc"]
            badge_bg = "#166534" if grade == "AAA" else ("#1d4ed8" if grade == "AA" else ("#b45309" if grade == "AA_LARGE" else "#7f1d1d"))
            cells.append(
                f'<td style="background:{bg};color:{fg};">'
                f'<div class="sample">Aa</div>'
                f'<div class="meta">{ratio:.2f}:1 | Lc {lc:+.0f}</div>'
                f'<span class="badge" style="background:{badge_bg};color:#ffffff;">{grade}</span>'
                "</td>"
            )
        body_rows.append("<tr>" + "".join(cells) + "</tr>")

    doc = "\n".join([
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '  <meta charset="utf-8" />',
        f"  <title>{safe_title}</title>",
        "  <style>",
        "    body { font-family: system-ui, sans-serif; margin: 20px; background: #f8fafc; color: #0f172a; }",
        "    table { border-collapse: collapse; width: 100%; background: #ffffff; }",
        "    th, td { border: 1px solid #cbd5e1; padding: 8px; text-align: center; }",
        "    th { background: #f1f5f9; font-size: 12px; }",
        "    .sample { font-size: 20px; font-weight: 700; }",
        "    .meta { font-size: 11px; margin: 2px 0 4px; }",
        "    .badge { display: inline-block; padding: 1px 6px; border-radius: 999px; font-size: 10px; font-weight: 600; }",
        "  </style>",
        "</head>",
        "<body>",
        f"  <h1>{safe_title}</h1>",
        f"  <p>Colors: {data['summary']['color_count']} | AA: {data['summary']['wcag_aa_pairs']} | "
        f"AAA: {data['summary']['wcag_aaa_pairs']} | APCA Lc>=60: {data['summary']['apca_content_pairs']}</p>",
        "  <table>",
        f"    <thead><tr>{head_cells}</tr></thead>",
        f"    <tbody>{''.join(body_rows)}</tbody>",
        "  </table>",
        "</body>",
        "</html>",
    ])
    return {
        "color_count": len(names),
        "byte_length": len(doc.encode("utf-8")),
        "html": doc,
    }


def render_matrix_markdown(
    palette: dict[str, str] | None = None,
    min_ratio: float = 4.5,
) -> dict[str, Any]:
    """Export contrast matrix and top passing pairings as Markdown."""
    data = build_contrast_matrix(palette=palette, min_ratio=min_ratio)
    names = data["names"]
    header = "| FG \\\\ BG | " + " | ".join(names) + " |"
    sep = "| --- | " + " | ".join("---" for _ in names) + " |"
    lines = [
        "# Contrast Matrix Report",
        "",
        f"- **Colors**: {data['summary']['color_count']}",
        f"- **WCAG AA Pairs**: {data['summary']['wcag_aa_pairs']}",
        f"- **WCAG AAA Pairs**: {data['summary']['wcag_aaa_pairs']}",
        f"- **APCA |Lc|>=60 Pairs**: {data['summary']['apca_content_pairs']}",
        "",
        header,
        sep,
    ]
    for row in data["matrix"]:
        fg_name = row[0]["fg_name"]
        vals = [f"{cell['wcag_ratio']:.1f} ({cell['wcag_grade']})" for cell in row]
        lines.append(f"| `{fg_name}` | " + " | ".join(vals) + " |")
    return {
        "summary": data["summary"],
        "markdown": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "compute_pair_contrast":
            data = compute_pair_contrast(foreground=args["foreground"], background=args["background"])
        elif name == "build_contrast_matrix":
            data = build_contrast_matrix(
                palette=args.get("palette"),
                min_ratio=float(args.get("min_ratio", 4.5)),
            )
        elif name == "render_swatch_html":
            data = render_swatch_html(
                palette=args.get("palette"),
                title=args.get("title", "WCAG & APCA Contrast Matrix"),
            )
        elif name == "render_matrix_markdown":
            data = render_matrix_markdown(
                palette=args.get("palette"),
                min_ratio=float(args.get("min_ratio", 4.5)),
            )
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Full-Matrix WCAG & APCA Contrast Grid CLI")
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
