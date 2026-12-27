"""Pure-Python CJK-aware Unicode table, box flowchart, tree diagram, and zero-CDN HTML renderer."""

from __future__ import annotations

import argparse
import html
import json
import sys
import unicodedata
from typing import Any

PLUGIN_ID = "superai-ascii-table-art"

BORDERS: dict[str, dict[str, str]] = {
    "single": {
        "tl": "┌", "tm": "┬", "tr": "┐",
        "ml": "├", "mm": "┼", "mr": "┤",
        "bl": "└", "bm": "┴", "br": "┘",
        "h": "─", "v": "│",
    },
    "double": {
        "tl": "╔", "tm": "╦", "tr": "╗",
        "ml": "╠", "mm": "╬", "mr": "╣",
        "bl": "╚", "bm": "╩", "br": "╝",
        "h": "═", "v": "║",
    },
    "rounded": {
        "tl": "╭", "tm": "┬", "tr": "╮",
        "ml": "├", "mm": "┼", "mr": "┤",
        "bl": "╰", "bm": "┴", "br": "╯",
        "h": "─", "v": "│",
    },
    "ascii": {
        "tl": "+", "tm": "+", "tr": "+",
        "ml": "+", "mm": "+", "mr": "+",
        "bl": "+", "bm": "+", "br": "+",
        "h": "-", "v": "|",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_unicode_table",
        "description": "Render a CJK-width-aligned multi-column bordered table in single, double, rounded, or ascii style.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "headers": {"type": "array", "items": {"type": "string"}},
                "rows": {"type": "array", "items": {"type": "array"}},
                "aligns": {"type": "array", "items": {"type": "string"}, "description": "Optional per-column left/center/right."},
                "style": {"type": "string", "enum": list(BORDERS.keys()), "description": "Border style (default single)."},
            },
            "required": ["headers", "rows"],
        },
    },
    {
        "name": "render_flowchart",
        "description": "Render a vertical or horizontal Unicode box flowchart with arrows and optional edge labels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Ordered step dicts: {label, edge_label?}.",
                },
                "orientation": {"type": "string", "enum": ["vertical", "horizontal"]},
                "style": {"type": "string", "enum": list(BORDERS.keys())},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "render_tree_diagram",
        "description": "Render a nested tree hierarchy using Unicode or ASCII branch connectors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "object", "description": "Node dict: {label, children?: [...]}."},
                "ascii_only": {"type": "boolean", "description": "Use ASCII branch glyphs instead of Unicode."},
            },
            "required": ["root"],
        },
    },
    {
        "name": "export_art_html",
        "description": "Export rendered table/flowchart/tree art inside a standalone zero-CDN HTML preview.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "art": {"type": "string"},
                "title": {"type": "string"},
                "dark": {"type": "boolean", "description": "Use dark terminal theme (default true)."},
            },
            "required": ["art"],
        },
    },
]


def _dw(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def _pad(text: str, width: int, align: str = "left") -> str:
    gap = max(0, width - _dw(text))
    if align == "right":
        return (" " * gap) + text
    if align == "center":
        left = gap // 2
        return (" " * left) + text + (" " * (gap - left))
    return text + (" " * gap)


def render_unicode_table(
    headers: list[str],
    rows: list[list[Any]],
    aligns: list[str] | None = None,
    style: str = "single",
) -> dict[str, Any]:
    """Render a multi-column Unicode table with CJK East Asian display-width alignment."""
    if not headers:
        raise ValueError("headers cannot be empty.")
    s_key = style.strip().lower()
    if s_key not in BORDERS:
        raise ValueError(f"Unsupported style {style!r}. Choose from {sorted(BORDERS)}.")
    b = BORDERS[s_key]
    col_count = len(headers)
    str_headers = [str(h) for h in headers]
    str_rows = [[str(r[i]) if i < len(r) else "" for i in range(col_count)] for r in rows]
    col_aligns = [
        (aligns[i].strip().lower() if aligns and i < len(aligns) else "left")
        for i in range(col_count)
    ]
    for a in col_aligns:
        if a not in ("left", "center", "right"):
            raise ValueError(f"Invalid alignment {a!r}; expected left, center, or right.")

    widths = [_dw(h) for h in str_headers]
    for r in str_rows:
        for i, cell in enumerate(r):
            widths[i] = max(widths[i], _dw(cell))

    def rule(left: str, mid: str, right: str) -> str:
        return left + mid.join(b["h"] * (w + 2) for w in widths) + right

    lines = [
        rule(b["tl"], b["tm"], b["tr"]),
        b["v"] + b["v"].join(f" {_pad(str_headers[i], widths[i], col_aligns[i])} " for i in range(col_count)) + b["v"],
        rule(b["ml"], b["mm"], b["mr"]),
    ]
    for r in str_rows:
        lines.append(b["v"] + b["v"].join(f" {_pad(r[i], widths[i], col_aligns[i])} " for i in range(col_count)) + b["v"])
    lines.append(rule(b["bl"], b["bm"], b["br"]))
    rendered = "\n".join(lines)
    return {
        "style": s_key,
        "columns": col_count,
        "row_count": len(str_rows),
        "width": _dw(lines[0]),
        "table": rendered,
    }


def render_flowchart(
    steps: list[dict[str, Any]],
    orientation: str = "vertical",
    style: str = "rounded",
) -> dict[str, Any]:
    """Render a vertical or horizontal box-drawn flowchart with arrows."""
    if not steps:
        raise ValueError("steps list cannot be empty.")
    s_key = style.strip().lower()
    if s_key not in BORDERS:
        raise ValueError(f"Unsupported style {style!r}.")
    orient = orientation.strip().lower()
    if orient not in ("vertical", "horizontal"):
        raise ValueError("orientation must be 'vertical' or 'horizontal'.")
    b = BORDERS[s_key]
    labels = [str(st.get("label", f"Step {i + 1}")).strip() for i, st in enumerate(steps)]
    edge_labels = [str(st.get("edge_label", "")).strip() for st in steps]

    if orient == "vertical":
        box_inner = max((_dw(lbl) for lbl in labels), default=4) + 2
        total_w = box_inner + 2
        center_col = total_w // 2
        lines: list[str] = []
        for idx, lbl in enumerate(labels):
            lines.append(b["tl"] + (b["h"] * box_inner) + b["tr"])
            lines.append(b["v"] + _pad(lbl, box_inner, "center") + b["v"])
            lines.append(b["bl"] + (b["h"] * box_inner) + b["br"])
            if idx < len(labels) - 1:
                el = edge_labels[idx]
                stem = (" " * center_col) + b["v"] + (f" {el}" if el else "")
                tip = (" " * center_col) + ("v" if s_key == "ascii" else "▼")
                lines.append(stem)
                lines.append(tip)
        art = "\n".join(lines)
    else:
        tops: list[str] = []
        mids: list[str] = []
        bots: list[str] = []
        arrow = " --> " if s_key == "ascii" else " ──▶ "
        for idx, lbl in enumerate(labels):
            iw = _dw(lbl) + 2
            tops.append(b["tl"] + (b["h"] * iw) + b["tr"])
            mids.append(b["v"] + _pad(lbl, iw, "center") + b["v"])
            bots.append(b["bl"] + (b["h"] * iw) + b["br"])
            if idx < len(labels) - 1:
                el = edge_labels[idx]
                if el:
                    conn_w = _dw(el) + 2
                    tops.append(" " * conn_w)
                    mids.append(f"-{el}>" if s_key == "ascii" else f"─{el}▶")
                    bots.append(" " * conn_w)
                else:
                    tops.append(" " * len(arrow))
                    mids.append(arrow)
                    bots.append(" " * len(arrow))
        art = "\n".join(["".join(tops), "".join(mids), "".join(bots)])

    return {
        "orientation": orient,
        "style": s_key,
        "step_count": len(labels),
        "flowchart": art,
    }


def render_tree_diagram(root: dict[str, Any], ascii_only: bool = False) -> dict[str, Any]:
    """Render a nested tree dict using Unicode or ASCII branch glyphs."""
    label = str(root.get("label", "")).strip()
    if not label:
        raise ValueError("Tree root must contain a non-empty 'label'.")
    tee = "+-- " if ascii_only else "├── "
    elbow = "`-- " if ascii_only else "└── "
    pipe = "|   " if ascii_only else "│   "
    space = "    "
    lines: list[str] = [label]
    node_count = 1

    def walk(children: list[dict[str, Any]], prefix: str) -> None:
        nonlocal node_count
        for idx, child in enumerate(children):
            node_count += 1
            is_last = idx == len(children) - 1
            connector = elbow if is_last else tee
            c_label = str(child.get("label", "(unnamed)"))
            lines.append(f"{prefix}{connector}{c_label}")
            sub = list(child.get("children", []) or [])
            if sub:
                walk(sub, prefix + (space if is_last else pipe))

    walk(list(root.get("children", []) or []), "")
    return {
        "node_count": node_count,
        "ascii_only": ascii_only,
        "tree": "\n".join(lines),
    }


def export_art_html(art: str, title: str = "Unicode Art", dark: bool = True) -> dict[str, Any]:
    """Wrap rendered Unicode art inside a standalone zero-CDN HTML preview."""
    if not art:
        raise ValueError("art cannot be empty.")
    bg = "#0f172a" if dark else "#f8fafc"
    fg = "#e2e8f0" if dark else "#0f172a"
    border = "#334155" if dark else "#cbd5e1"
    esc_title = html.escape(title, quote=True)
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{esc_title}</title>
<style>
  body {{ margin: 0; padding: 24px; background: {bg}; color: {fg}; font-family: ui-monospace, Menlo, Consolas, monospace; }}
  pre {{ display: inline-block; padding: 18px 22px; border: 1px solid {border}; border-radius: 10px; line-height: 1.3; font-size: 14px; }}
</style>
</head>
<body>
<pre>{html.escape(art)}</pre>
</body>
</html>"""
    return {"title": title, "dark": dark, "zero_cdn": True, "html": doc}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding ASCII table art function."""
    args = arguments or {}
    if name == "render_unicode_table":
        return render_unicode_table(
            headers=list(args["headers"]),
            rows=list(args["rows"]),
            aligns=args.get("aligns"),
            style=str(args.get("style", "single")),
        )
    if name == "render_flowchart":
        return render_flowchart(
            steps=list(args["steps"]),
            orientation=str(args.get("orientation", "vertical")),
            style=str(args.get("style", "rounded")),
        )
    if name == "render_tree_diagram":
        return render_tree_diagram(
            root=dict(args["root"]),
            ascii_only=bool(args.get("ascii_only", False)),
        )
    if name == "export_art_html":
        return export_art_html(
            art=str(args["art"]),
            title=str(args.get("title", "Unicode Art")),
            dark=bool(args.get("dark", True)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Unicode Box, Banner & Flowchart Renderer CLI")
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
