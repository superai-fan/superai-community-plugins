"""Pure-stdlib ASCII/Unicode diagram, CJK-aligned table, tree, and Gantt renderer."""

from __future__ import annotations

import argparse
import json
import math
import sys
import unicodedata
from typing import Any

PLUGIN_ID = "superai-ascii-canvas-studio"

_SPARK_BLOCKS = "▁▂▃▄▅▆▇█"

_BOX_STYLES: dict[str, dict[str, str]] = {
    "unicode": {
        "tl": "┌", "tr": "┐", "bl": "└", "br": "┘",
        "h": "─", "v": "│", "cross": "┼",
        "tm": "┬", "bm": "┴", "lm": "├", "rm": "┤",
        "r_arrow": "─►", "d_arrow": "▼",
        "bar_fill": "█", "bar_empty": "░",
        "branch": "├── ", "last": "└── ", "pipe": "│   ", "space": "    ",
        "milestone": "◆",
    },
    "ascii": {
        "tl": "+", "tr": "+", "bl": "+", "br": "+",
        "h": "-", "v": "|", "cross": "+",
        "tm": "+", "bm": "+", "lm": "+", "rm": "+",
        "r_arrow": "->", "d_arrow": "v",
        "bar_fill": "#", "bar_empty": "-",
        "branch": "|-- ", "last": "`-- ", "pipe": "|   ", "space": "    ",
        "milestone": "*",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "render_box_flowchart",
        "description": "Render horizontal or vertical ASCII/Unicode box flowcharts with CJK alignment.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array"},
                "direction": {"type": "string", "enum": ["horizontal", "vertical"]},
                "style": {"type": "string", "enum": ["unicode", "ascii"]},
                "max_box_width": {"type": "integer"},
                "title": {"type": "string"},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "render_table",
        "description": "Render CJK double-width aligned tables in unicode, ascii, or markdown style.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "headers": {"type": "array", "items": {"type": "string"}},
                "rows": {"type": "array"},
                "alignments": {"type": "array", "items": {"type": "string"}},
                "style": {"type": "string", "enum": ["unicode", "ascii", "markdown"]},
                "max_col_width": {"type": "integer"},
            },
            "required": ["headers", "rows"],
        },
    },
    {
        "name": "render_sparkline_bars",
        "description": "Render inline sparklines, progress bars, and labeled horizontal bar charts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}},
                "labels": {"type": "array", "items": {"type": "string"}},
                "progress_items": {"type": "array", "items": {"type": "object"}},
                "bar_width": {"type": "integer"},
                "style": {"type": "string", "enum": ["unicode", "ascii"]},
                "title": {"type": "string"},
            },
        },
    },
    {
        "name": "render_tree",
        "description": "Render a hierarchical tree view with optional annotations and depth cap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "object"},
                "style": {"type": "string", "enum": ["unicode", "ascii"]},
                "max_depth": {"type": "integer"},
            },
            "required": ["root"],
        },
    },
    {
        "name": "render_gantt",
        "description": "Render an ASCII/Unicode Gantt timeline chart with tick ruler and milestone markers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "timeline_width": {"type": "integer"},
                "style": {"type": "string", "enum": ["unicode", "ascii"]},
                "title": {"type": "string"},
            },
            "required": ["tasks"],
        },
    },
]


def display_width(text: str) -> int:
    """Calculate terminal display width treating CJK wide/fullwidth chars as 2."""
    total = 0
    for ch in text:
        if unicodedata.combining(ch):
            continue
        ea = unicodedata.east_asian_width(ch)
        total += 2 if ea in ("W", "F") else 1
    return total


def _pad(text: str, target_width: int, align: str = "left") -> str:
    extra = max(0, target_width - display_width(text))
    if align == "right":
        return " " * extra + text
    if align == "center":
        left = extra // 2
        return " " * left + text + " " * (extra - left)
    return text + " " * extra


def _wrap_text(text: str, max_width: int) -> list[str]:
    if max_width < 2:
        max_width = 2
    lines: list[str] = []
    for para in str(text).splitlines() or [""]:
        if not para:
            lines.append("")
            continue
        cur: list[str] = []
        cur_w = 0
        for ch in para:
            cw = display_width(ch)
            if cur and cur_w + cw > max_width:
                lines.append("".join(cur).rstrip())
                cur = []
                cur_w = 0
                if ch == " ":
                    continue
            cur.append(ch)
            cur_w += cw
        if cur:
            lines.append("".join(cur).rstrip())
    return lines or [""]


def _get_style(style: str) -> dict[str, str]:
    key = (style or "unicode").strip().lower()
    if key not in _BOX_STYLES:
        raise ValueError("style must be 'unicode' or 'ascii'")
    return _BOX_STYLES[key]


def render_box_flowchart(
    steps: list[Any],
    direction: str = "horizontal",
    style: str = "unicode",
    max_box_width: int = 24,
    title: str = "",
) -> dict[str, Any]:
    """Render horizontal or vertical ASCII/Unicode box flowcharts."""
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list")
    if direction not in ("horizontal", "vertical"):
        raise ValueError("direction must be 'horizontal' or 'vertical'")
    ch = _get_style(style)
    bw_cap = max(6, min(60, int(max_box_width)))

    boxes: list[list[str]] = []
    for idx, step in enumerate(steps):
        label = step.get("label", f"Step {idx + 1}") if isinstance(step, dict) else str(step)
        wrapped = _wrap_text(label, bw_cap)
        if isinstance(step, dict) and step.get("detail"):
            wrapped.extend(_wrap_text(str(step["detail"]), bw_cap))
        boxes.append(wrapped)

    box_h = max(len(b) for b in boxes)
    inner_widths = [max(display_width(ln) for ln in b) for b in boxes]

    out: list[str] = []
    if title:
        out.append(title)
        out.append("")

    if direction == "horizontal":
        padded_boxes: list[list[str]] = []
        for b, iw in zip(boxes, inner_widths):
            lines = b + [""] * (box_h - len(b))
            top = ch["tl"] + ch["h"] * (iw + 2) + ch["tr"]
            mids = [f"{ch['v']} {_pad(ln, iw, 'center')} {ch['v']}" for ln in lines]
            bot = ch["bl"] + ch["h"] * (iw + 2) + ch["br"]
            padded_boxes.append([top, *mids, bot])
        arrow = f" {ch['r_arrow']} "
        blank_conn = " " * display_width(arrow)
        total_rows = box_h + 2
        mid_row = total_rows // 2
        for r in range(total_rows):
            conn = arrow if r == mid_row else blank_conn
            out.append(conn.join(pb[r] for pb in padded_boxes))
    else:
        max_iw = max(inner_widths)
        pad_center = " " * ((max_iw + 4) // 2)
        for bi, b in enumerate(boxes):
            out.append(ch["tl"] + ch["h"] * (max_iw + 2) + ch["tr"])
            for ln in b:
                out.append(f"{ch['v']} {_pad(ln, max_iw, 'center')} {ch['v']}")
            out.append(ch["bl"] + ch["h"] * (max_iw + 2) + ch["br"])
            if bi < len(boxes) - 1:
                out.append(f"{pad_center}{ch['v']}")
                out.append(f"{pad_center}{ch['d_arrow']}")

    text = "\n".join(out)
    return {
        "style": style,
        "direction": direction,
        "step_count": len(steps),
        "max_line_width": max(display_width(ln) for ln in out),
        "text": text,
    }


def render_table(
    headers: list[str],
    rows: list[list[Any]],
    alignments: list[str] | None = None,
    style: str = "unicode",
    max_col_width: int = 32,
) -> dict[str, Any]:
    """Render a CJK double-width aligned table with wrapping."""
    if not isinstance(headers, list) or not headers:
        raise ValueError("headers must be a non-empty list")
    if not isinstance(rows, list):
        raise ValueError("rows must be a list of lists")
    if style not in ("unicode", "ascii", "markdown"):
        raise ValueError("style must be 'unicode', 'ascii', or 'markdown'")
    n_cols = len(headers)
    aligns = [
        (alignments[i] if alignments and i < len(alignments) and alignments[i] in ("left", "center", "right") else "left")
        for i in range(n_cols)
    ]
    cap = max(4, min(80, int(max_col_width)))

    wrapped_hdr = [_wrap_text(str(h), cap) for h in headers]
    wrapped_rows: list[list[list[str]]] = []
    for row in rows:
        padded_row = list(row) + [""] * max(0, n_cols - len(row))
        wrapped_rows.append([_wrap_text(str(padded_row[i]), cap) for i in range(n_cols)])

    col_widths: list[int] = []
    for ci in range(n_cols):
        w = max(display_width(ln) for ln in wrapped_hdr[ci])
        for wrow in wrapped_rows:
            w = max(w, max(display_width(ln) for ln in wrow[ci]))
        col_widths.append(w)

    out: list[str] = []
    if style == "markdown":
        def fmt_md_row(cells: list[str]) -> str:
            return "| " + " | ".join(_pad(cells[i], col_widths[i], aligns[i]) for i in range(n_cols)) + " |"

        out.append(fmt_md_row([" ".join(h) for h in wrapped_hdr]))
        seps: list[str] = []
        for w, al in zip(col_widths, aligns):
            if al == "center":
                seps.append(":" + "-" * max(1, w - 2) + ":")
            elif al == "right":
                seps.append("-" * max(1, w - 1) + ":")
            else:
                seps.append("-" * max(3, w))
        out.append("| " + " | ".join(seps) + " |")
        for wrow in wrapped_rows:
            out.append(fmt_md_row([" ".join(c) for c in wrow]))
    else:
        ch = _get_style(style)
        top = ch["tl"] + ch["tm"].join(ch["h"] * (w + 2) for w in col_widths) + ch["tr"]
        mid = ch["lm"] + ch["cross"].join(ch["h"] * (w + 2) for w in col_widths) + ch["rm"]
        bot = ch["bl"] + ch["bm"].join(ch["h"] * (w + 2) for w in col_widths) + ch["br"]

        def emit_row(wcells: list[list[str]]) -> None:
            rh = max(len(c) for c in wcells)
            for li in range(rh):
                parts = [
                    " " + _pad(wcells[ci][li] if li < len(wcells[ci]) else "", col_widths[ci], aligns[ci]) + " "
                    for ci in range(n_cols)
                ]
                out.append(ch["v"] + ch["v"].join(parts) + ch["v"])

        out.append(top)
        emit_row(wrapped_hdr)
        out.append(mid)
        for ri, wrow in enumerate(wrapped_rows):
            emit_row(wrow)
            if ri < len(wrapped_rows) - 1:
                pass
        out.append(bot)

    return {
        "style": style,
        "column_count": n_cols,
        "row_count": len(rows),
        "column_widths": col_widths,
        "text": "\n".join(out),
    }


def render_sparkline_bars(
    values: list[float] | None = None,
    labels: list[str] | None = None,
    progress_items: list[dict[str, Any]] | None = None,
    bar_width: int = 24,
    style: str = "unicode",
    title: str = "",
) -> dict[str, Any]:
    """Render inline sparkline, labeled horizontal bars, and/or progress bars."""
    ch = _get_style(style)
    bw = max(6, min(60, int(bar_width)))
    out: list[str] = []
    if title:
        out.append(title)
    spark = ""

    if values:
        nums = [float(v) for v in values]
        if any(not math.isfinite(v) for v in nums):
            raise ValueError("values must be finite numbers")
        lo, hi = min(nums), max(nums)
        span = hi - lo if not math.isclose(hi, lo) else 1.0
        if style == "unicode":
            spark = "".join(_SPARK_BLOCKS[min(7, int(((v - lo) / span) * 7.99))] for v in nums)
        else:
            chars = ".:-=+*#@"
            spark = "".join(chars[min(7, int(((v - lo) / span) * 7.99))] for v in nums)
        out.append(f"Sparkline: {spark}  (min={lo:g}, max={hi:g}, last={nums[-1]:g})")
        if labels:
            lw = max(display_width(str(lb)) for lb in labels)
            max_abs = max(max(abs(v) for v in nums), 1e-9)
            for idx, v in enumerate(nums):
                lb = str(labels[idx]) if idx < len(labels) else f"#{idx + 1}"
                filled = max(0, min(bw, int(round((max(0.0, v) / max_abs) * bw))))
                bar = ch["bar_fill"] * filled + ch["bar_empty"] * (bw - filled)
                out.append(f"{_pad(lb, lw)}  {bar}  {v:g}")

    if progress_items:
        lw = max(display_width(str(it.get("label", ""))) for it in progress_items)
        for it in progress_items:
            lb = str(it.get("label", "Task"))
            pct = max(0.0, min(100.0, float(it.get("percent", 0.0))))
            filled = int(round((pct / 100.0) * bw))
            bar = ch["bar_fill"] * filled + ch["bar_empty"] * (bw - filled)
            out.append(f"{_pad(lb, lw)}  [{bar}] {pct:5.1f}%")

    if not out or (title and len(out) == 1):
        raise ValueError("Provide values and/or progress_items")
    return {
        "style": style,
        "sparkline": spark,
        "text": "\n".join(out),
    }


def render_tree(
    root: dict[str, Any],
    style: str = "unicode",
    max_depth: int | None = None,
) -> dict[str, Any]:
    """Render a hierarchical tree with branch connectors and optional notes."""
    if not isinstance(root, dict) or not root.get("name"):
        raise ValueError("root must be an object with 'name'")
    ch = _get_style(style)
    lines: list[str] = []
    node_count = 0

    def walk(node: dict[str, Any], prefix: str, depth: int, is_last: bool, is_root: bool) -> None:
        nonlocal node_count
        node_count += 1
        note = f"  ({node['note']})" if node.get("note") else ""
        if is_root:
            lines.append(f"{node['name']}{note}")
            child_prefix = ""
        else:
            conn = ch["last"] if is_last else ch["branch"]
            lines.append(f"{prefix}{conn}{node['name']}{note}")
            child_prefix = prefix + (ch["space"] if is_last else ch["pipe"])
        children = node.get("children") or []
        if max_depth is not None and depth >= max_depth:
            if children:
                lines.append(f"{child_prefix}{ch['last']}... ({len(children)} more)")
            return
        for idx, child in enumerate(children):
            if isinstance(child, str):
                child = {"name": child}
            walk(child, child_prefix, depth + 1, idx == len(children) - 1, False)

    walk(root, "", 0, True, True)
    return {
        "style": style,
        "node_count": node_count,
        "text": "\n".join(lines),
    }


def render_gantt(
    tasks: list[dict[str, Any]],
    timeline_width: int = 40,
    style: str = "unicode",
    title: str = "",
) -> dict[str, Any]:
    """Render an ASCII/Unicode Gantt timeline chart with tick ruler."""
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list")
    ch = _get_style(style)
    tw = max(12, min(80, int(timeline_width)))

    parsed: list[dict[str, Any]] = []
    for idx, t in enumerate(tasks):
        if not isinstance(t, dict) or "name" not in t or "start" not in t:
            raise ValueError(f"tasks[{idx}] must include 'name' and 'start'")
        start = float(t["start"])
        milestone = bool(t.get("milestone", False))
        end = start if milestone else float(t.get("end", start + 1.0))
        if end < start:
            raise ValueError(f"tasks[{idx}]: end must be >= start")
        parsed.append({"name": str(t["name"]), "start": start, "end": end, "milestone": milestone})

    min_t = min(t["start"] for t in parsed)
    max_t = max(t["end"] for t in parsed)
    span = max_t - min_t if not math.isclose(max_t, min_t) else 1.0
    lw = max(display_width(t["name"]) for t in parsed)

    out: list[str] = []
    if title:
        out.append(title)
    ruler = f"{_pad('Task', lw)}  {min_t:g}" + " " * max(1, tw - len(f"{min_t:g}") - len(f"{max_t:g}")) + f"{max_t:g}"
    out.append(ruler)
    out.append(f"{' ' * lw}  {ch['h'] * tw}")

    for t in parsed:
        row = list(ch["bar_empty"] * tw)
        if t["milestone"]:
            pos = max(0, min(tw - 1, int(round(((t["start"] - min_t) / span) * (tw - 1)))))
            row[pos] = ch["milestone"]
            label_dur = f"@{t['start']:g}"
        else:
            p1 = max(0, min(tw - 1, int(math.floor(((t["start"] - min_t) / span) * (tw - 1)))))
            p2 = max(p1, min(tw - 1, int(round(((t["end"] - min_t) / span) * (tw - 1)))))
            for p in range(p1, p2 + 1):
                row[p] = ch["bar_fill"]
            label_dur = f"{t['end'] - t['start']:g}"
        out.append(f"{_pad(t['name'], lw)}  {''.join(row)}  {label_dur}")

    return {
        "style": style,
        "task_count": len(parsed),
        "span": [min_t, max_t],
        "text": "\n".join(out),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "render_box_flowchart":
            res = render_box_flowchart(
                payload["steps"],
                direction=str(payload.get("direction", "horizontal")),
                style=str(payload.get("style", "unicode")),
                max_box_width=int(payload.get("max_box_width", 24)),
                title=str(payload.get("title", "")),
            )
        elif name == "render_table":
            res = render_table(
                payload["headers"],
                payload["rows"],
                alignments=payload.get("alignments"),
                style=str(payload.get("style", "unicode")),
                max_col_width=int(payload.get("max_col_width", 32)),
            )
        elif name == "render_sparkline_bars":
            res = render_sparkline_bars(
                values=payload.get("values"),
                labels=payload.get("labels"),
                progress_items=payload.get("progress_items"),
                bar_width=int(payload.get("bar_width", 24)),
                style=str(payload.get("style", "unicode")),
                title=str(payload.get("title", "")),
            )
        elif name == "render_tree":
            res = render_tree(
                payload["root"],
                style=str(payload.get("style", "unicode")),
                max_depth=payload.get("max_depth"),
            )
        elif name == "render_gantt":
            res = render_gantt(
                payload["tasks"],
                timeline_width=int(payload.get("timeline_width", 40)),
                style=str(payload.get("style", "unicode")),
                title=str(payload.get("title", "")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="ASCII/Unicode diagram and layout renderer")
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
