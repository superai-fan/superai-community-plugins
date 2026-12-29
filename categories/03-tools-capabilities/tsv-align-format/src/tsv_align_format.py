"""Pure-stdlib CJK-aware tabular formatter and cross-format converter."""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import unicodedata
from typing import Any

PLUGIN_ID = "superai-tsv-align-format"

_NUM_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d+)?|\.\d+)%?$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "format_table",
        "description": "Format JSON/CSV/TSV/Markdown tables with CJK-aware alignment, sorting, and style.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "data": {"type": "array"},
                "input_format": {"type": "string", "enum": ["auto", "json", "csv", "tsv", "markdown"]},
                "style": {"type": "string", "enum": ["markdown", "box", "compact", "csv", "tsv"]},
                "sort_by": {"type": "string"},
                "descending": {"type": "boolean"},
                "max_col_width": {"type": "integer"},
                "right_align_numbers": {"type": "boolean"},
            },
        },
    },
    {
        "name": "convert_table",
        "description": "Convert tables across json, csv, tsv, and markdown with optional column subsetting.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "data": {"type": "array"},
                "input_format": {"type": "string", "enum": ["auto", "json", "csv", "tsv", "markdown"]},
                "output_format": {"type": "string", "enum": ["json", "csv", "tsv", "markdown"]},
                "columns": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["output_format"],
        },
    },
    {
        "name": "measure_display_widths",
        "description": "Compute East-Asian display widths and optimal padding budgets per column.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "data": {"type": "array"},
                "input_format": {"type": "string", "enum": ["auto", "json", "csv", "tsv", "markdown"]},
            },
        },
    },
    {
        "name": "transpose_table",
        "description": "Transpose rows and columns of a table and format in the chosen style.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "data": {"type": "array"},
                "input_format": {"type": "string", "enum": ["auto", "json", "csv", "tsv", "markdown"]},
                "style": {"type": "string", "enum": ["markdown", "box", "compact", "csv", "tsv"]},
            },
        },
    },
    {
        "name": "wrap_table_cells",
        "description": "Render a multi-line box table wrapping long cells at CJK-aware display widths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "data": {"type": "array"},
                "input_format": {"type": "string", "enum": ["auto", "json", "csv", "tsv", "markdown"]},
                "max_col_width": {"type": "integer"},
            },
        },
    },
]


def _char_width(ch: str) -> int:
    if unicodedata.category(ch) in ("Mn", "Me", "Cf"):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def _display_width(text: str) -> int:
    return sum(_char_width(ch) for ch in text)


def _truncate_width(text: str, max_w: int) -> str:
    if _display_width(text) <= max_w:
        return text
    if max_w <= 1:
        return "."[:max_w]
    out: list[str] = []
    cur = 0
    for ch in text:
        w = _char_width(ch)
        if cur + w > max_w - 1:
            break
        out.append(ch)
        cur += w
    return "".join(out) + "…"


def _wrap_width(text: str, max_w: int) -> list[str]:
    if max_w < 2:
        max_w = 2
    lines: list[str] = []
    for raw_line in (text.splitlines() or [""]):
        if _display_width(raw_line) <= max_w:
            lines.append(raw_line)
            continue
        buf: list[str] = []
        cur = 0
        for ch in raw_line:
            w = _char_width(ch)
            if cur + w > max_w and buf:
                lines.append("".join(buf))
                buf = [ch]
                cur = w
            else:
                buf.append(ch)
                cur += w
        if buf:
            lines.append("".join(buf))
    return lines or [""]


def _pad_cell(text: str, width: int, right_align: bool = False) -> str:
    gap = max(0, width - _display_width(text))
    return (" " * gap + text) if right_align else (text + " " * gap)


def _is_numeric_col(col_values: list[str]) -> bool:
    non_empty = [v.strip() for v in col_values if v.strip()]
    return bool(non_empty) and all(_NUM_RE.match(v) for v in non_empty)


def _detect_input_format(text: str) -> str:
    s = text.strip()
    if not s:
        raise ValueError("Empty table input")
    if s[0] in "[{":
        return "json"
    lines = [ln for ln in s.splitlines() if ln.strip()]
    if len(lines) >= 2 and lines[0].strip().startswith("|") and re.match(r"^\|[\s:|-]+\|?$", lines[1].strip()):
        return "markdown"
    if "\t" in lines[0]:
        return "tsv"
    return "csv"


def _parse_table(text: str | None = None, data: list[Any] | None = None, input_format: str = "auto") -> tuple[list[str], list[list[str]]]:
    if data is not None:
        if not isinstance(data, list) or not data:
            raise ValueError("data must be a non-empty list of objects or rows")
        if isinstance(data[0], dict):
            headers: list[str] = []
            for row in data:
                if isinstance(row, dict):
                    for k in row.keys():
                        if str(k) not in headers:
                            headers.append(str(k))
            rows = [["" if row.get(h) is None else str(row.get(h)) for h in headers] for row in data]
            return headers, rows
        headers = [str(x) for x in data[0]]
        width = len(headers)
        rows = [[("" if x is None else str(x)) for x in (list(r) + [""] * width)[:width]] for r in data[1:]]
        return headers, rows

    if not isinstance(text, str) or not text.strip():
        raise ValueError("Provide either 'text' or 'data'")
    fmt = _detect_input_format(text) if input_format == "auto" else input_format
    if fmt == "json":
        parsed = json.loads(text)
        return _parse_table(data=parsed)
    if fmt == "markdown":
        raw_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        if len(raw_lines) < 2:
            raise ValueError("Markdown table requires at least header and separator lines")

        def split_md(line: str) -> list[str]:
            body = line.strip()
            if body.startswith("|"):
                body = body[1:]
            if body.endswith("|"):
                body = body[:-1]
            return [c.strip().replace("\\|", "|") for c in body.split("|")]

        headers = split_md(raw_lines[0])
        start_idx = 2 if re.match(r"^[\s:|=-]+$", raw_lines[1].replace("|", "")) else 1
        rows = []
        for ln in raw_lines[start_idx:]:
            cells = split_md(ln)
            padded = (cells + [""] * len(headers))[: len(headers)]
            rows.append(padded)
        return headers, rows
    if fmt in ("csv", "tsv"):
        delim = "\t" if fmt == "tsv" else ","
        reader = csv.reader(io.StringIO(text.strip("\r\n")), delimiter=delim)
        raw = [r for r in reader if any(c.strip() for c in r)]
        if not raw:
            raise ValueError("No rows found in CSV/TSV input")
        headers = [h.strip() for h in raw[0]]
        width = len(headers)
        rows = [(r + [""] * width)[:width] for r in raw[1:]]
        return headers, rows
    raise ValueError(f"Unsupported input_format: {fmt!r}")


def _sort_rows(headers: list[str], rows: list[list[str]], sort_by: str | None, descending: bool) -> list[list[str]]:
    if not sort_by:
        return rows
    if sort_by not in headers:
        raise ValueError(f"sort_by column {sort_by!r} not found in {headers}")
    col_idx = headers.index(sort_by)

    def key_fn(r: list[str]) -> tuple[int, Any]:
        val = r[col_idx].strip()
        try:
            return (0, float(val.rstrip("%")))
        except ValueError:
            return (1, val.lower())

    return sorted(rows, key=key_fn, reverse=descending)


def _render_style(
    headers: list[str],
    rows: list[list[str]],
    style: str,
    max_col_width: int | None,
    right_align_numbers: bool,
) -> str:
    if style == "csv" or style == "tsv":
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter="\t" if style == "tsv" else ",", lineterminator="\n")
        writer.writerow(headers)
        writer.writerows(rows)
        return buf.getvalue()

    def norm_cell(s: str) -> str:
        single = s.replace("\n", " ")
        return _truncate_width(single, max_col_width) if max_col_width else single

    proc_h = [norm_cell(h) for h in headers]
    proc_r = [[norm_cell(c) for c in r] for r in rows]
    ncols = len(headers)
    widths = [max([_display_width(proc_h[c])] + [_display_width(r[c]) for r in proc_r]) for c in range(ncols)]
    num_flags = [right_align_numbers and _is_numeric_col([r[c] for r in proc_r]) for c in range(ncols)]

    if style == "markdown":
        h_line = "| " + " | ".join(_pad_cell(proc_h[c], widths[c]) for c in range(ncols)) + " |"
        sep_cells = [("-" * max(3, widths[c] - 1) + ":") if num_flags[c] else ("-" * max(3, widths[c])) for c in range(ncols)]
        s_line = "| " + " | ".join(sep_cells) + " |"
        body = ["| " + " | ".join(_pad_cell(r[c], widths[c], num_flags[c]) for c in range(ncols)) + " |" for r in proc_r]
        return "\n".join([h_line, s_line] + body)

    if style == "compact":
        h_line = "  ".join(_pad_cell(proc_h[c], widths[c]) for c in range(ncols)).rstrip()
        s_line = "  ".join("-" * widths[c] for c in range(ncols))
        body = ["  ".join(_pad_cell(r[c], widths[c], num_flags[c]) for c in range(ncols)).rstrip() for r in proc_r]
        return "\n".join([h_line, s_line] + body)

    if style == "box":
        top = "┌" + "┬".join("─" * (w + 2) for w in widths) + "┐"
        mid = "├" + "┼".join("─" * (w + 2) for w in widths) + "┤"
        bot = "└" + "┴".join("─" * (w + 2) for w in widths) + "┘"
        h_line = "│ " + " │ ".join(_pad_cell(proc_h[c], widths[c]) for c in range(ncols)) + " │"
        body = ["│ " + " │ ".join(_pad_cell(r[c], widths[c], num_flags[c]) for c in range(ncols)) + " │" for r in proc_r]
        return "\n".join([top, h_line, mid] + body + [bot])

    raise ValueError(f"Unsupported style: {style!r}")


def format_table(
    text: str | None = None,
    data: list[Any] | None = None,
    input_format: str = "auto",
    style: str = "markdown",
    sort_by: str | None = None,
    descending: bool = False,
    max_col_width: int | None = None,
    right_align_numbers: bool = True,
) -> dict[str, Any]:
    """Format a table with CJK double-width alignment."""
    headers, rows = _parse_table(text=text, data=data, input_format=input_format)
    rows = _sort_rows(headers, rows, sort_by, descending)
    formatted = _render_style(headers, rows, style, max_col_width, right_align_numbers)
    return {
        "style": style,
        "row_count": len(rows),
        "column_count": len(headers),
        "columns": headers,
        "formatted": formatted,
    }


def convert_table(
    output_format: str,
    text: str | None = None,
    data: list[Any] | None = None,
    input_format: str = "auto",
    columns: list[str] | None = None,
) -> dict[str, Any]:
    """Convert a table across json, csv, tsv, and markdown."""
    if output_format not in ("json", "csv", "tsv", "markdown"):
        raise ValueError("output_format must be json, csv, tsv, or markdown")
    headers, rows = _parse_table(text=text, data=data, input_format=input_format)
    if columns:
        missing = [c for c in columns if c not in headers]
        if missing:
            raise ValueError(f"Unknown column(s): {missing}")
        idxs = [headers.index(c) for c in columns]
        headers = list(columns)
        rows = [[r[i] for i in idxs] for r in rows]
    if output_format == "json":
        objs = [dict(zip(headers, r)) for r in rows]
        out_str = json.dumps(objs, ensure_ascii=False, indent=2)
    else:
        out_str = _render_style(headers, rows, output_format, None, True)
    return {"output_format": output_format, "row_count": len(rows), "columns": headers, "output": out_str}


def measure_display_widths(
    text: str | None = None,
    data: list[Any] | None = None,
    input_format: str = "auto",
) -> dict[str, Any]:
    """Measure CJK-aware display widths for every column."""
    headers, rows = _parse_table(text=text, data=data, input_format=input_format)
    metrics: list[dict[str, Any]] = []
    for c, h in enumerate(headers):
        col_vals = [r[c] for r in rows]
        all_w = [_display_width(h)] + [_display_width(v) for v in col_vals]
        metrics.append({
            "column": h,
            "header_width": _display_width(h),
            "max_display_width": max(all_w),
            "is_numeric": _is_numeric_col(col_vals),
            "contains_wide_chars": any(_display_width(s) > len(s) for s in [h] + col_vals),
        })
    return {"row_count": len(rows), "column_count": len(headers), "total_min_width": sum(m["max_display_width"] for m in metrics), "columns": metrics}


def transpose_table(
    text: str | None = None,
    data: list[Any] | None = None,
    input_format: str = "auto",
    style: str = "markdown",
) -> dict[str, Any]:
    """Transpose rows and columns of a table."""
    headers, rows = _parse_table(text=text, data=data, input_format=input_format)
    new_headers = ["field"] + [f"row_{i + 1}" for i in range(len(rows))]
    new_rows = [[headers[c]] + [rows[r][c] for r in range(len(rows))] for c in range(len(headers))]
    formatted = _render_style(new_headers, new_rows, style, None, True)
    return {"row_count": len(new_rows), "column_count": len(new_headers), "formatted": formatted}


def wrap_table_cells(
    text: str | None = None,
    data: list[Any] | None = None,
    input_format: str = "auto",
    max_col_width: int = 24,
) -> dict[str, Any]:
    """Render a boxed multi-line table wrapping cells safely at CJK widths."""
    if max_col_width < 4 or max_col_width > 120:
        raise ValueError("max_col_width must be between 4 and 120")
    headers, rows = _parse_table(text=text, data=data, input_format=input_format)
    ncols = len(headers)
    widths = [min(max_col_width, max([_display_width(headers[c])] + [_display_width(r[c]) for r in rows])) for c in range(ncols)]
    top = "┌" + "┬".join("─" * (w + 2) for w in widths) + "┐"
    mid = "├" + "┼".join("─" * (w + 2) for w in widths) + "┤"
    bot = "└" + "┴".join("─" * (w + 2) for w in widths) + "┘"

    def emit_row(cells: list[str]) -> list[str]:
        wrapped = [_wrap_width(cells[c], widths[c]) for c in range(ncols)]
        height = max(len(w) for w in wrapped)
        out_r = []
        for ln in range(height):
            parts = [_pad_cell(wrapped[c][ln] if ln < len(wrapped[c]) else "", widths[c]) for c in range(ncols)]
            out_r.append("│ " + " │ ".join(parts) + " │")
        return out_r

    lines = [top] + emit_row(headers) + [mid]
    for r in rows:
        lines.extend(emit_row(r))
    lines.append(bot)
    return {"row_count": len(rows), "line_count": len(lines), "formatted": "\n".join(lines)}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "format_table":
            res = format_table(
                text=args.get("text"),
                data=args.get("data"),
                input_format=str(args.get("input_format", "auto")),
                style=str(args.get("style", "markdown")),
                sort_by=args.get("sort_by"),
                descending=bool(args.get("descending", False)),
                max_col_width=int(args["max_col_width"]) if args.get("max_col_width") is not None else None,
                right_align_numbers=bool(args.get("right_align_numbers", True)),
            )
        elif tool_name == "convert_table":
            res = convert_table(
                output_format=str(args["output_format"]),
                text=args.get("text"),
                data=args.get("data"),
                input_format=str(args.get("input_format", "auto")),
                columns=args.get("columns"),
            )
        elif tool_name == "measure_display_widths":
            res = measure_display_widths(
                text=args.get("text"),
                data=args.get("data"),
                input_format=str(args.get("input_format", "auto")),
            )
        elif tool_name == "transpose_table":
            res = transpose_table(
                text=args.get("text"),
                data=args.get("data"),
                input_format=str(args.get("input_format", "auto")),
                style=str(args.get("style", "markdown")),
            )
        elif tool_name == "wrap_table_cells":
            res = wrap_table_cells(
                text=args.get("text"),
                data=args.get("data"),
                input_format=str(args.get("input_format", "auto")),
                max_col_width=int(args.get("max_col_width", 24)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="CJK-aware table formatter")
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
