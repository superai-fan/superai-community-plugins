"""Markdown Table Formatter, Sorter & Linter (Markdown 表格对齐排序与规范整理器).

Pure Python 3.12 standard-library plugin providing:
- GFM pipe-table parsing respecting escaped pipes
- Ragged-row and delimiter-syntax linting
- CJK/East-Asian-width-aware column padding and alignment formatting
- Numeric/lexical sorting and CSV/JSON conversion
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import unicodedata
from typing import Any

PLUGIN_ID = "superai-md-table-beautify"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_markdown_table",
        "description": "Lint a GFM Markdown table for ragged rows and malformed delimiter lines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "format_markdown_table",
        "description": "Beautify and pad a GFM Markdown table with CJK-aware display widths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "default_align": {"type": "string", "enum": ["left", "center", "right"], "default": "left"},
            },
            "required": ["markdown"],
        },
    },
    {
        "name": "sort_markdown_table",
        "description": "Sort a GFM Markdown table by column name or 0-based index and reformat.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "sort_by": {"description": "Column header name or 0-based integer index."},
                "descending": {"type": "boolean", "default": False},
            },
            "required": ["markdown", "sort_by"],
        },
    },
    {
        "name": "convert_markdown_table",
        "description": "Convert a GFM Markdown table into CSV or JSON format.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string"},
                "output_format": {"type": "string", "enum": ["csv", "json"], "default": "json"},
            },
            "required": ["markdown"],
        },
    },
]


def _display_width(text: str) -> int:
    width = 0
    for ch in text:
        if unicodedata.combining(ch):
            continue
        eaw = unicodedata.east_asian_width(ch)
        width += 2 if eaw in ("W", "F") else 1
    return width


def _pad(text: str, target_width: int, align: str) -> str:
    extra = max(0, target_width - _display_width(text))
    if align == "right":
        return (" " * extra) + text
    if align == "center":
        left = extra // 2
        right = extra - left
        return (" " * left) + text + (" " * right)
    return text + (" " * extra)


def _split_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith(r"\|"):
        stripped = stripped[:-1]
    parts = re.split(r"(?<!\\)\|", stripped)
    return [p.strip() for p in parts]


def _parse_align(cell: str) -> str | None:
    s = cell.strip()
    if not re.fullmatch(r":?-{1,}:?", s):
        return None
    if s.startswith(":") and s.endswith(":"):
        return "center"
    if s.endswith(":"):
        return "right"
    return "left"


def _parse_raw_table(markdown: str) -> tuple[list[str], list[str], list[list[str]], list[dict[str, str]]]:
    lines = [ln for ln in markdown.replace("\r\n", "\n").splitlines() if ln.strip()]
    issues: list[dict[str, str]] = []
    if len(lines) < 2:
        raise ValueError("Markdown table requires at least header and delimiter rows")

    headers = _split_row(lines[0])
    delim_cells = _split_row(lines[1])
    aligns: list[str] = []
    for idx, dc in enumerate(delim_cells):
        al = _parse_align(dc)
        if al is None:
            issues.append({"severity": "error", "code": "INVALID_DELIMITER", "message": f"Delimiter cell #{idx + 1} '{dc}' is invalid."})
            aligns.append("left")
        else:
            aligns.append(al)

    if len(delim_cells) != len(headers):
        issues.append({"severity": "error", "code": "DELIMITER_WIDTH_MISMATCH", "message": f"Header has {len(headers)} cols, delimiter has {len(delim_cells)}."})

    rows: list[list[str]] = []
    for r_idx, line in enumerate(lines[2:], start=3):
        cells = _split_row(line)
        if len(cells) != len(headers):
            issues.append({"severity": "warning", "code": "RAGGED_ROW", "message": f"Line {r_idx} has {len(cells)} cols (expected {len(headers)})."})
        padded = (cells + [""] * len(headers))[: len(headers)]
        rows.append(padded)

    aligns = (aligns + ["left"] * len(headers))[: len(headers)]
    return headers, aligns, rows, issues


def _render_gfm(headers: list[str], aligns: list[str], rows: list[list[str]]) -> str:
    widths = [max(3, _display_width(h)) for h in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], _display_width(cell))

    header_line = "| " + " | ".join(_pad(headers[i], widths[i], aligns[i]) for i in range(len(headers))) + " |"
    delim_cells: list[str] = []
    for i, w in enumerate(widths):
        if aligns[i] == "center":
            delim_cells.append(":" + ("-" * max(1, w - 2)) + ":")
        elif aligns[i] == "right":
            delim_cells.append(("-" * max(2, w - 1)) + ":")
        else:
            delim_cells.append("-" * w)
    delim_line = "| " + " | ".join(delim_cells) + " |"
    body_lines = [
        "| " + " | ".join(_pad(row[i], widths[i], aligns[i]) for i in range(len(headers))) + " |"
        for row in rows
    ]
    return "\n".join([header_line, delim_line] + body_lines)


def lint_markdown_table(markdown: str) -> dict[str, Any]:
    """Audit a GFM Markdown table for ragged rows and delimiter syntax issues."""
    if not isinstance(markdown, str):
        raise ValueError("markdown must be a string")
    headers, aligns, rows, issues = _parse_raw_table(markdown)
    return {
        "valid": not any(i["severity"] == "error" for i in issues),
        "column_count": len(headers),
        "row_count": len(rows),
        "alignments": aligns,
        "issue_count": len(issues),
        "issues": issues,
    }


def format_markdown_table(markdown: str, default_align: str = "left") -> dict[str, Any]:
    """Align and pad a GFM Markdown table using CJK-aware display widths."""
    if default_align not in ("left", "center", "right"):
        raise ValueError(f"Unsupported default_align: {default_align}")
    headers, aligns, rows, issues = _parse_raw_table(markdown)
    eff_aligns = [default_align if (a == "left" and default_align != "left") else a for a in aligns]
    formatted = _render_gfm(headers, eff_aligns, rows)
    return {
        "column_count": len(headers),
        "row_count": len(rows),
        "fixed_issues": len(issues),
        "markdown": formatted,
    }


def _try_float(val: str) -> float | None:
    s = val.replace(",", "").replace("%", "").strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def sort_markdown_table(
    markdown: str,
    sort_by: Any,
    descending: bool = False,
) -> dict[str, Any]:
    """Sort a GFM Markdown table numerically or lexicographically and reformat."""
    headers, aligns, rows, _ = _parse_raw_table(markdown)
    if isinstance(sort_by, int):
        col_idx = sort_by
    elif isinstance(sort_by, str) and sort_by.isdigit() and sort_by not in headers:
        col_idx = int(sort_by)
    elif sort_by in headers:
        col_idx = headers.index(sort_by)
    else:
        raise ValueError(f"Sort column '{sort_by}' not found")
    if col_idx < 0 or col_idx >= len(headers):
        raise ValueError(f"Sort column index {col_idx} out of range")

    vals = [r[col_idx] for r in rows]
    numeric_mode = bool(vals) and all(_try_float(v) is not None for v in vals if v.strip())

    def _key(row: list[str]) -> tuple[int, Any]:
        raw = row[col_idx]
        if numeric_mode:
            num = _try_float(raw)
            return (1, 0.0) if num is None else (0, num)
        return (0, raw.lower())

    sorted_rows = sorted(rows, key=_key, reverse=descending)
    return {
        "sort_column": headers[col_idx],
        "numeric_sort": numeric_mode,
        "descending": descending,
        "row_count": len(sorted_rows),
        "markdown": _render_gfm(headers, aligns, sorted_rows),
    }


def convert_markdown_table(markdown: str, output_format: str = "json") -> dict[str, Any]:
    """Convert a GFM Markdown table into normalized CSV or JSON."""
    if output_format not in ("csv", "json"):
        raise ValueError(f"Unsupported output_format: {output_format}")
    headers, _, rows, _ = _parse_raw_table(markdown)
    if output_format == "json":
        records = [{headers[i]: row[i] for i in range(len(headers))} for row in rows]
        return {
            "output_format": "json",
            "row_count": len(records),
            "data": records,
            "text": json.dumps(records, ensure_ascii=False, indent=2),
        }

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return {
        "output_format": "csv",
        "row_count": len(rows),
        "text": buf.getvalue().strip(),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "lint_markdown_table":
        return lint_markdown_table(markdown=args.get("markdown", ""))
    if name == "format_markdown_table":
        return format_markdown_table(markdown=args.get("markdown", ""), default_align=args.get("default_align", "left"))
    if name == "sort_markdown_table":
        return sort_markdown_table(
            markdown=args.get("markdown", ""),
            sort_by=args.get("sort_by", 0),
            descending=bool(args.get("descending", False)),
        )
    if name == "convert_markdown_table":
        return convert_markdown_table(markdown=args.get("markdown", ""), output_format=args.get("output_format", "json"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Markdown Table Formatter, Sorter & Linter CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, payload)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
