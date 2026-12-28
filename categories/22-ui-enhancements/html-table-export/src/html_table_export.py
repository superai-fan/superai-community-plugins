"""HTML Table Extractor to CSV/JSON/Markdown (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from html.parser import HTMLParser
from typing import Any

PLUGIN_ID = "superai-html-table-export"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_html_tables",
        "description": (
            "Extract all HTML tables with colspan and rowspan expansion into normalized "
            "rectangular row matrices with caption and header metadata."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML markup containing one or more tables."},
                "repeat_merged": {
                    "type": "boolean",
                    "description": "Repeat merged cell text across spanned slots (default true).",
                },
            },
            "required": ["html"],
        },
    },
    {
        "name": "table_to_json",
        "description": (
            "Convert a selected HTML table into a list of JSON record dicts keyed by "
            "header column names (duplicate headers disambiguated)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML markup containing tables."},
                "table_index": {"type": "integer", "description": "Zero-based table index (default 0)."},
                "repeat_merged": {"type": "boolean", "description": "Repeat merged cell values."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "table_to_csv",
        "description": (
            "Convert a selected HTML table into RFC 4180 CSV text using stdlib csv.writer."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML markup containing tables."},
                "table_index": {"type": "integer", "description": "Zero-based table index (default 0)."},
                "delimiter": {"type": "string", "description": "CSV delimiter (default ',')."},
                "repeat_merged": {"type": "boolean", "description": "Repeat merged cell values."},
            },
            "required": ["html"],
        },
    },
    {
        "name": "table_to_markdown",
        "description": (
            "Convert a selected HTML table into a GitHub-Flavored Markdown table with "
            "escaped pipe characters."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "HTML markup containing tables."},
                "table_index": {"type": "integer", "description": "Zero-based table index (default 0)."},
                "repeat_merged": {"type": "boolean", "description": "Repeat merged cell values."},
            },
            "required": ["html"],
        },
    },
]


class _TableParser(HTMLParser):
    """Captures top-level and sequential HTML tables with cell spans."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[dict[str, Any]] = []
        self._table_depth = 0
        self._cur_table: dict[str, Any] | None = None
        self._in_caption = False
        self._caption_parts: list[str] = []
        self._in_row = False
        self._cur_row: list[dict[str, Any]] = []
        self._in_cell = False
        self._cell_meta: dict[str, Any] = {}
        self._cell_parts: list[str] = []
        self._in_thead = False

    def _safe_span(self, raw: str | None) -> int:
        if not raw:
            return 1
        try:
            val = int(raw.strip())
            return max(1, min(val, 64))
        except ValueError:
            return 1

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        amap = {k.lower(): ("" if v is None else str(v)) for k, v in attrs}
        if t == "table":
            self._table_depth += 1
            if self._table_depth == 1:
                self._cur_table = {"caption": "", "rows": [], "has_thead": False}
        elif self._table_depth == 1 and self._cur_table is not None:
            if t == "caption":
                self._in_caption = True
                self._caption_parts = []
            elif t == "thead":
                self._in_thead = True
                self._cur_table["has_thead"] = True
            elif t == "tr":
                self._in_row = True
                self._cur_row = []
            elif t in {"td", "th"} and self._in_row:
                self._in_cell = True
                self._cell_parts = []
                self._cell_meta = {
                    "is_header": t == "th" or self._in_thead,
                    "colspan": self._safe_span(amap.get("colspan")),
                    "rowspan": self._safe_span(amap.get("rowspan")),
                }
            elif t == "br" and self._in_cell:
                self._cell_parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in {"td", "th"} and self._in_cell and self._table_depth == 1:
            text = " ".join("".join(self._cell_parts).split())
            self._cur_row.append({**self._cell_meta, "text": text})
            self._in_cell = False
        elif t == "tr" and self._in_row and self._table_depth == 1 and self._cur_table is not None:
            if self._cur_row:
                self._cur_table["rows"].append(self._cur_row)
            self._in_row = False
        elif t == "thead" and self._table_depth == 1:
            self._in_thead = False
        elif t == "caption" and self._in_caption and self._table_depth == 1 and self._cur_table is not None:
            self._cur_table["caption"] = " ".join("".join(self._caption_parts).split())
            self._in_caption = False
        elif t == "table" and self._table_depth > 0:
            if self._table_depth == 1 and self._cur_table is not None:
                self.tables.append(self._cur_table)
                self._cur_table = None
            self._table_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._table_depth != 1:
            return
        if self._in_cell:
            self._cell_parts.append(data)
        elif self._in_caption:
            self._caption_parts.append(data)


def _expand_spans(raw_rows: list[list[dict[str, Any]]], repeat_merged: bool) -> tuple[list[list[str]], int]:
    """Expand colspan and rowspan cells into a rectangular 2D string grid."""
    grid: list[dict[int, str]] = []
    max_cols = 0

    for r_idx, row in enumerate(raw_rows):
        while len(grid) <= r_idx:
            grid.append({})
        col_cursor = 0
        for cell in row:
            while col_cursor in grid[r_idx]:
                col_cursor += 1
            colspan = cell["colspan"]
            rowspan = cell["rowspan"]
            val = cell["text"]
            for dr in range(rowspan):
                target_r = r_idx + dr
                while len(grid) <= target_r:
                    grid.append({})
                for dc in range(colspan):
                    target_c = col_cursor + dc
                    if dr == 0 and dc == 0:
                        grid[target_r][target_c] = val
                    else:
                        grid[target_r][target_c] = val if repeat_merged else ""
            col_cursor += colspan
            max_cols = max(max_cols, col_cursor)

    matrix: list[list[str]] = []
    for row_map in grid:
        if not row_map:
            continue
        matrix.append([row_map.get(c, "") for c in range(max_cols)])
    return matrix, max_cols


def extract_html_tables(html_markup: str, repeat_merged: bool = True) -> dict[str, Any]:
    """Extract all HTML tables into rectangular matrices with spans expanded."""
    if not isinstance(html_markup, str):
        raise ValueError("html must be a string.")
    parser = _TableParser()
    parser.feed(html_markup)
    parser.close()

    extracted: list[dict[str, Any]] = []
    for idx, tbl in enumerate(parser.tables):
        raw_rows = tbl["rows"]
        matrix, col_count = _expand_spans(raw_rows, repeat_merged=repeat_merged)
        first_row_all_th = bool(raw_rows) and all(c["is_header"] for c in raw_rows[0])
        has_header = tbl["has_thead"] or first_row_all_th
        extracted.append({
            "index": idx,
            "caption": tbl["caption"],
            "has_header": has_header,
            "row_count": len(matrix),
            "col_count": col_count,
            "rows": matrix,
        })
    return {
        "plugin_id": PLUGIN_ID,
        "table_count": len(extracted),
        "tables": extracted,
    }


def _select_table(html_markup: str, table_index: int, repeat_merged: bool) -> dict[str, Any]:
    res = extract_html_tables(html_markup, repeat_merged=repeat_merged)
    if res["table_count"] == 0:
        raise ValueError("No <table> element found in HTML input.")
    if table_index < 0 or table_index >= res["table_count"]:
        raise ValueError(f"table_index {table_index} out of range (found {res['table_count']} table(s)).")
    return res["tables"][table_index]


def _unique_headers(header_row: list[str]) -> list[str]:
    counts: dict[str, int] = {}
    unique: list[str] = []
    for idx, raw in enumerate(header_row):
        name = raw.strip() or f"col_{idx + 1}"
        count = counts.get(name, 0) + 1
        counts[name] = count
        unique.append(name if count == 1 else f"{name}_{count}")
    return unique


def table_to_json(
    html_markup: str,
    table_index: int = 0,
    repeat_merged: bool = True,
) -> dict[str, Any]:
    """Convert an HTML table into a list of JSON record objects."""
    tbl = _select_table(html_markup, table_index, repeat_merged)
    rows = tbl["rows"]
    if not rows:
        return {"plugin_id": PLUGIN_ID, "caption": tbl["caption"], "headers": [], "records": []}
    headers = _unique_headers(rows[0])
    records = [
        {headers[c]: (r[c] if c < len(r) else "") for c in range(len(headers))}
        for r in rows[1:]
    ]
    return {
        "plugin_id": PLUGIN_ID,
        "caption": tbl["caption"],
        "headers": headers,
        "record_count": len(records),
        "records": records,
    }


def table_to_csv(
    html_markup: str,
    table_index: int = 0,
    delimiter: str = ",",
    repeat_merged: bool = True,
) -> dict[str, Any]:
    """Convert an HTML table into RFC 4180 CSV text."""
    tbl = _select_table(html_markup, table_index, repeat_merged)
    delim = delimiter[0] if delimiter else ","
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=delim, lineterminator="\n")
    for row in tbl["rows"]:
        writer.writerow(row)
    return {
        "plugin_id": PLUGIN_ID,
        "caption": tbl["caption"],
        "row_count": tbl["row_count"],
        "col_count": tbl["col_count"],
        "csv": buf.getvalue(),
    }


def table_to_markdown(
    html_markup: str,
    table_index: int = 0,
    repeat_merged: bool = True,
) -> dict[str, Any]:
    """Convert an HTML table into a GitHub-Flavored Markdown table."""
    tbl = _select_table(html_markup, table_index, repeat_merged)
    rows = tbl["rows"]
    if not rows:
        return {"plugin_id": PLUGIN_ID, "markdown": ""}
    def esc(cell: str) -> str:
        return cell.replace("|", "\\|").replace("\n", " ")

    header = rows[0]
    lines = [
        "| " + " | ".join(esc(c) for c in header) + " |",
        "| " + " | ".join("---" for _ in header) + " |",
    ]
    for r in rows[1:]:
        lines.append("| " + " | ".join(esc(c) for c in r) + " |")
    prefix = f"### {tbl['caption']}\n\n" if tbl["caption"] else ""
    return {
        "plugin_id": PLUGIN_ID,
        "row_count": len(rows),
        "markdown": prefix + "\n".join(lines) + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "extract_html_tables":
        return extract_html_tables(
            html_markup=args.get("html", ""),
            repeat_merged=bool(args.get("repeat_merged", True)),
        )
    if name == "table_to_json":
        return table_to_json(
            html_markup=args.get("html", ""),
            table_index=int(args.get("table_index", 0)),
            repeat_merged=bool(args.get("repeat_merged", True)),
        )
    if name == "table_to_csv":
        return table_to_csv(
            html_markup=args.get("html", ""),
            table_index=int(args.get("table_index", 0)),
            delimiter=str(args.get("delimiter", ",")),
            repeat_merged=bool(args.get("repeat_merged", True)),
        )
    if name == "table_to_markdown":
        return table_to_markdown(
            html_markup=args.get("html", ""),
            table_index=int(args.get("table_index", 0)),
            repeat_merged=bool(args.get("repeat_merged", True)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="HTML Table Extractor to CSV/JSON/Markdown CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        print(json.dumps(handle_tool_call(parsed.tool, payload), ensure_ascii=False, indent=2))
        return 0

    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
