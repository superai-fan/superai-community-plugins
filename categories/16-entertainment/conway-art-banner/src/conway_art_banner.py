"""Pure-Python 5x5 bitmap ASCII banner renderer, CJK-width-aware Unicode box drawer, and HTML previewer."""

from __future__ import annotations

import argparse
import html
import json
import sys
import unicodedata
from typing import Any

PLUGIN_ID = "superai-conway-art-banner"

BOX_STYLES: dict[str, dict[str, str]] = {
    "single": {"tl": "┌", "tr": "┐", "bl": "└", "br": "┘", "h": "─", "v": "│", "ml": "├", "mr": "┤"},
    "double": {"tl": "╔", "tr": "╗", "bl": "╚", "br": "╝", "h": "═", "v": "║", "ml": "╠", "mr": "╣"},
    "rounded": {"tl": "╭", "tr": "╮", "bl": "╰", "br": "╯", "h": "─", "v": "│", "ml": "├", "mr": "┤"},
    "heavy": {"tl": "┏", "tr": "┓", "bl": "┗", "br": "┛", "h": "━", "v": "┃", "ml": "┣", "mr": "┫"},
    "ascii": {"tl": "+", "tr": "+", "bl": "+", "br": "+", "h": "-", "v": "|", "ml": "+", "mr": "+"},
}

FONT_5X5: dict[str, tuple[str, ...]] = {
    "A": (" ### ", "#   #", "#####", "#   #", "#   #"),
    "B": ("#### ", "#   #", "#### ", "#   #", "#### "),
    "C": (" ####", "#    ", "#    ", "#    ", " ####"),
    "D": ("#### ", "#   #", "#   #", "#   #", "#### "),
    "E": ("#####", "#    ", "#### ", "#    ", "#####"),
    "F": ("#####", "#    ", "#### ", "#    ", "#    "),
    "G": (" ####", "#    ", "# ###", "#   #", " ####"),
    "H": ("#   #", "#   #", "#####", "#   #", "#   #"),
    "I": ("#####", "  #  ", "  #  ", "  #  ", "#####"),
    "J": ("  ###", "   # ", "   # ", "#  # ", " ##  "),
    "K": ("#   #", "#  # ", "###  ", "#  # ", "#   #"),
    "L": ("#    ", "#    ", "#    ", "#    ", "#####"),
    "M": ("#   #", "## ##", "# # #", "#   #", "#   #"),
    "N": ("#   #", "##  #", "# # #", "#  ##", "#   #"),
    "O": (" ### ", "#   #", "#   #", "#   #", " ### "),
    "P": ("#### ", "#   #", "#### ", "#    ", "#    "),
    "Q": (" ### ", "#   #", "# # #", "#  # ", " ## #"),
    "R": ("#### ", "#   #", "#### ", "#  # ", "#   #"),
    "S": (" ####", "#    ", " ### ", "    #", "#### "),
    "T": ("#####", "  #  ", "  #  ", "  #  ", "  #  "),
    "U": ("#   #", "#   #", "#   #", "#   #", " ### "),
    "V": ("#   #", "#   #", "#   #", " # # ", "  #  "),
    "W": ("#   #", "#   #", "# # #", "## ##", "#   #"),
    "X": ("#   #", " # # ", "  #  ", " # # ", "#   #"),
    "Y": ("#   #", " # # ", "  #  ", "  #  ", "  #  "),
    "Z": ("#####", "   # ", "  #  ", " #   ", "#####"),
    "0": (" ### ", "#  ##", "# # #", "##  #", " ### "),
    "1": ("  #  ", " ##  ", "  #  ", "  #  ", "#####"),
    "2": (" ### ", "#   #", "  ## ", " #   ", "#####"),
    "3": ("#### ", "    #", " ### ", "    #", "#### "),
    "4": ("#   #", "#   #", "#####", "    #", "    #"),
    "5": ("#####", "#    ", "#### ", "    #", "#### "),
    "6": (" ####", "#    ", "#### ", "#   #", " ### "),
    "7": ("#####", "   # ", "  #  ", " #   ", " #   "),
    "8": (" ### ", "#   #", " ### ", "#   #", " ### "),
    "9": (" ### ", "#   #", " ####", "    #", "#### "),
    " ": ("   ", "   ", "   ", "   ", "   "),
    "-": ("     ", "     ", "#####", "     ", "     "),
    "!": ("  #  ", "  #  ", "  #  ", "     ", "  #  "),
    "?": (" ### ", "#   #", "  ## ", "     ", "  #  "),
    ".": ("     ", "     ", "     ", "     ", "  #  "),
    ":": ("     ", "  #  ", "     ", "  #  ", "     "),
    "+": ("     ", "  #  ", "#####", "  #  ", "     "),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_ascii_banner",
        "description": "Render text into a 5x5 bitmap ASCII banner with custom glyph, spacing, and optional border.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Banner text (letters, digits, punctuation)."},
                "glyph": {"type": "string", "description": "Fill character (default '#')."},
                "spacing": {"type": "integer", "description": "Blank columns between letters (default 1)."},
                "border": {"type": "string", "enum": ["none"] + list(BOX_STYLES.keys()), "description": "Optional frame style."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "draw_unicode_box",
        "description": "Frame multi-line text with CJK-display-width-aware Unicode box-drawing borders.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Text content (supports newlines and CJK chars)."},
                "style": {"type": "string", "enum": list(BOX_STYLES.keys()), "description": "Border style (default rounded)."},
                "align": {"type": "string", "enum": ["left", "center", "right"], "description": "Line alignment."},
                "padding": {"type": "integer", "description": "Horizontal inner padding spaces (default 2)."},
                "title": {"type": "string", "description": "Optional title inset on the top border."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "compose_banner_card",
        "description": "Compose a framed terminal card combining a bitmap banner header, subtitle, and footer lines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "banner_text": {"type": "string"},
                "subtitle": {"type": "string"},
                "lines": {"type": "array", "items": {"type": "string"}},
                "style": {"type": "string", "enum": list(BOX_STYLES.keys())},
                "glyph": {"type": "string"},
            },
            "required": ["banner_text"],
        },
    },
    {
        "name": "export_banner_html",
        "description": "Export ASCII/Unicode banner text into a standalone zero-CDN HTML preview page.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "art": {"type": "string", "description": "Pre-rendered banner or box text."},
                "title": {"type": "string", "description": "HTML page title."},
                "fg": {"type": "string", "description": "Foreground hex color (default #22d3ee)."},
                "bg": {"type": "string", "description": "Background hex color (default #0f172a)."},
            },
            "required": ["art"],
        },
    },
]


def _display_width(text: str) -> int:
    total = 0
    for ch in text:
        ea = unicodedata.east_asian_width(ch)
        total += 2 if ea in ("W", "F") else 1
    return total


def _align_line(line: str, target_w: int, align: str) -> str:
    pad = max(0, target_w - _display_width(line))
    if align == "right":
        return (" " * pad) + line
    if align == "center":
        left = pad // 2
        return (" " * left) + line + (" " * (pad - left))
    return line + (" " * pad)


def draw_unicode_box(
    text: str,
    style: str = "rounded",
    align: str = "left",
    padding: int = 2,
    title: str | None = None,
) -> dict[str, Any]:
    """Frame multi-line text inside a CJK-width-aware Unicode border."""
    s_key = style.strip().lower()
    if s_key not in BOX_STYLES:
        raise ValueError(f"Unsupported box style {style!r}. Choose from {sorted(BOX_STYLES)}.")
    al = align.strip().lower()
    if al not in ("left", "center", "right"):
        raise ValueError("align must be left, center, or right.")
    if padding < 0 or padding > 8:
        raise ValueError("padding must be between 0 and 8.")
    ch = BOX_STYLES[s_key]
    raw_lines = text.replace("\r\n", "\n").split("\n")
    content_w = max((_display_width(ln) for ln in raw_lines), default=0)
    title_clean = title.strip() if title else ""
    if title_clean:
        content_w = max(content_w, _display_width(title_clean) + 2)
    inner_w = content_w + padding * 2

    if title_clean:
        t_str = f" {title_clean} "
        rem = max(0, inner_w - _display_width(t_str))
        left_h = rem // 2
        right_h = rem - left_h
        top = ch["tl"] + (ch["h"] * left_h) + t_str + (ch["h"] * right_h) + ch["tr"]
    else:
        top = ch["tl"] + (ch["h"] * inner_w) + ch["tr"]

    body = [
        ch["v"] + (" " * padding) + _align_line(ln, content_w, al) + (" " * padding) + ch["v"]
        for ln in raw_lines
    ]
    bottom = ch["bl"] + (ch["h"] * inner_w) + ch["br"]
    rendered = "\n".join([top] + body + [bottom])
    return {
        "style": s_key,
        "align": al,
        "inner_width": inner_w,
        "total_width": inner_w + 2,
        "height": len(raw_lines) + 2,
        "output": rendered,
    }


def render_ascii_banner(
    text: str,
    glyph: str = "#",
    spacing: int = 1,
    border: str = "none",
) -> dict[str, Any]:
    """Render text into a 5x5 bitmap ASCII banner."""
    if not text.strip():
        raise ValueError("text cannot be empty.")
    if len(glyph) != 1:
        raise ValueError("glyph must be a single character.")
    if spacing < 0 or spacing > 4:
        raise ValueError("spacing must be between 0 and 4.")
    upper = text.upper()
    sep = " " * spacing
    row_buffers = ["" for _ in range(5)]
    unsupported: list[str] = []
    for idx, c in enumerate(upper):
        if c not in FONT_5X5:
            unsupported.append(c)
            pat = FONT_5X5["?"]
        else:
            pat = FONT_5X5[c]
        for r in range(5):
            rendered_row = pat[r].replace("#", glyph)
            row_buffers[r] += (sep if idx > 0 else "") + rendered_row
    art = "\n".join(row_buffers)
    if border != "none":
        art = draw_unicode_box(art, style=border, align="center", padding=2)["output"]
    lines = art.splitlines()
    return {
        "text": text,
        "glyph": glyph,
        "border": border,
        "width": max((_display_width(ln) for ln in lines), default=0),
        "height": len(lines),
        "unsupported_chars": sorted(set(unsupported)),
        "banner": art,
    }


def compose_banner_card(
    banner_text: str,
    subtitle: str = "",
    lines: list[str] | None = None,
    style: str = "double",
    glyph: str = "#",
) -> dict[str, Any]:
    """Combine a bitmap banner header, subtitle, and bullet rows inside one framed card."""
    s_key = style.strip().lower()
    if s_key not in BOX_STYLES:
        raise ValueError(f"Unsupported box style {style!r}.")
    banner = render_ascii_banner(banner_text, glyph=glyph, spacing=1, border="none")["banner"]
    top_lines = banner.splitlines()
    bottom_lines: list[str] = []
    if subtitle.strip():
        bottom_lines.append(subtitle.strip())
    for item in lines or []:
        bottom_lines.append(f"• {str(item).strip()}")
    all_lines = top_lines + bottom_lines
    content_w = max((_display_width(ln) for ln in all_lines), default=0)
    pad = 2
    inner_w = content_w + pad * 2
    ch = BOX_STYLES[s_key]
    out = [ch["tl"] + (ch["h"] * inner_w) + ch["tr"]]
    for ln in top_lines:
        out.append(ch["v"] + (" " * pad) + _align_line(ln, content_w, "center") + (" " * pad) + ch["v"])
    if bottom_lines:
        out.append(ch["ml"] + (ch["h"] * inner_w) + ch["mr"])
        for ln in bottom_lines:
            out.append(ch["v"] + (" " * pad) + _align_line(ln, content_w, "left") + (" " * pad) + ch["v"])
    out.append(ch["bl"] + (ch["h"] * inner_w) + ch["br"])
    return {
        "style": s_key,
        "width": inner_w + 2,
        "height": len(out),
        "card": "\n".join(out),
    }


def export_banner_html(
    art: str,
    title: str = "Terminal Banner",
    fg: str = "#22d3ee",
    bg: str = "#0f172a",
) -> dict[str, Any]:
    """Export ASCII/Unicode art into a standalone zero-CDN HTML preview."""
    if not art:
        raise ValueError("art cannot be empty.")
    esc_title = html.escape(title, quote=True)
    esc_art = html.escape(art)
    esc_fg = html.escape(fg, quote=True)
    esc_bg = html.escape(bg, quote=True)
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{esc_title}</title>
<style>
  body {{ margin: 0; min-height: 100vh; display: grid; place-items: center; background: {esc_bg}; color: {esc_fg}; font-family: ui-monospace, Menlo, Consolas, monospace; }}
  pre {{ margin: 24px; padding: 20px; border: 1px solid #334155; border-radius: 10px; line-height: 1.25; font-size: 14px; overflow-x: auto; }}
</style>
</head>
<body>
<pre>{esc_art}</pre>
</body>
</html>"""
    return {"title": title, "zero_cdn": True, "html": doc}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding banner studio function."""
    args = arguments or {}
    if name == "render_ascii_banner":
        return render_ascii_banner(
            text=str(args["text"]),
            glyph=str(args.get("glyph", "#")),
            spacing=int(args.get("spacing", 1)),
            border=str(args.get("border", "none")),
        )
    if name == "draw_unicode_box":
        return draw_unicode_box(
            text=str(args["text"]),
            style=str(args.get("style", "rounded")),
            align=str(args.get("align", "left")),
            padding=int(args.get("padding", 2)),
            title=args.get("title"),
        )
    if name == "compose_banner_card":
        return compose_banner_card(
            banner_text=str(args["banner_text"]),
            subtitle=str(args.get("subtitle", "")),
            lines=args.get("lines"),
            style=str(args.get("style", "double")),
            glyph=str(args.get("glyph", "#")),
        )
    if name == "export_banner_html":
        return export_banner_html(
            art=str(args["art"]),
            title=str(args.get("title", "Terminal Banner")),
            fg=str(args.get("fg", "#22d3ee")),
            bg=str(args.get("bg", "#0f172a")),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ASCII Banner, Box-Drawing & Figlet Studio CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    result = handle_tool_call(ns.tool, json.loads(ns.args))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
