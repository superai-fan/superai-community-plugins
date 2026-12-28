"""Offline HTML <table> extractor with rowspan/colspan expansion to CSV, TSV, JSON, and Markdown."""

from __future__ import annotations

import argparse
import csv
from html.parser import HTMLParser
import io
import json
import sys
from typing import Any

PLUGIN_ID = "superai-html-table-csv"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_html_tables",
        "description": "Parse HTML <table> elements with rowspan/colspan grid expansion into rectangular 2D matrices.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "fill_spans": {"type": "boolean"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "table_to_csv",
        "description": "Convert a selected HTML <table> into RFC 4180 CSV or TSV text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "table_index": {"type": "integer"},
                "delimiter": {"type": "string"},
                "fill_spans": {"type": "boolean"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "table_to_json",
        "description": "Convert a selected HTML <table> into keyed JSON records using the header row.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "table_index": {"type": "integer"},
                "fill_spans": {"type": "boolean"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "table_to_markdown",
        "description": "Convert a selected HTML <table> into a GitHub-Flavored Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "table_index": {"type": "integer"},
                "fill_spans": {"type": "boolean"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "table_extract_summary",
        "description": "Summarize all extracted HTML tables with row/column counts, captions, and span metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
]


def _parse_span(raw: str | None) -> int:
    if raw is None or not raw.strip().isdigit():
        return 1
    return max(1, min(100, int(raw.strip())))


class _TableParser(HTMLParser):
    """Collect raw table rows/cells while supporting nested tables cleanly."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[dict[str, Any]] = []
        self._table_stack: list[dict[str, Any]] = []
        self._in_caption = False
        self._in_cell = False
        self._cell_buf: list[str] = []
        self._cell_meta: dict[str, Any] = {}
        self._caption_buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): ("" if v is None else v) for k, v in attrs}
        if t == "table":
            tbl: dict[str, Any] = {"caption": None, "rows": [], "id": attr_map.get("id", "").strip() or None}
            self._table_stack.append(tbl)
            return
        if not self._table_stack:
            return
        cur = self._table_stack[-1]
        if len(self._table_stack) == 1:
            if t == "caption":
                self._in_caption = True
                self._caption_buf = []
            elif t == "tr":
                cur["rows"].append([])
            elif t in {"th", "td"}:
                if not cur["rows"]:
                    cur["rows"].append([])
                self._in_cell = True
                self._cell_buf = []
                self._cell_meta = {
                    "is_header": t == "th",
                    "rowspan": _parse_span(attr_map.get("rowspan")),
                    "colspan": _parse_span(attr_map.get("colspan")),
                }
            elif t == "br" and self._in_cell:
                self._cell_buf.append(" ")

    def handle_data(self, data: str) -> None:
        if len(self._table_stack) == 1:
            if self._in_caption:
                self._caption_buf.append(data)
            elif self._in_cell:
                self._cell_buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if not self._table_stack:
            return
        if len(self._table_stack) == 1:
            cur = self._table_stack[-1]
            if t == "caption" and self._in_caption:
                cur["caption"] = " ".join("".join(self._caption_buf).split()) or None
                self._in_caption = False
            elif t in {"th", "td"} and self._in_cell:
                text = " ".join("".join(self._cell_buf).split())
                cur["rows"][-1].append(
                    {
                        "text": text,
                        "is_header": self._cell_meta["is_header"],
                        "rowspan": self._cell_meta["rowspan"],
                        "colspan": self._cell_meta["colspan"],
                    }
                )
                self._in_cell = False
                self._cell_buf = []
        if t == "table":
            finished = self._table_stack.pop()
            if not self._table_stack:
                self.tables.append(finished)


def _expand_table(raw_table: dict[str, Any], fill_spans: bool = True) -> dict[str, Any]:
    grid: dict[tuple[int, int], str] = {}
    max_row = 0
    max_col = 0
    span_cells = 0

    for r_idx, row in enumerate(raw_table["rows"]):
        c_idx = 0
        for cell in row:
            while (r_idx, c_idx) in grid:
                c_idx += 1
            rs = cell["rowspan"]
            cs = cell["colspan"]
            if rs > 1 or cs > 1:
                span_cells += 1
            for dr in range(rs):
                for dc in range(cs):
                    val = cell["text"] if (dr == 0 and dc == 0) or fill_spans else ""
                    grid[(r_idx + dr, c_idx + dc)] = val
                    max_row = max(max_row, r_idx + dr + 1)
                    max_col = max(max_col, c_idx + dc + 1)
            c_idx += cs

    matrix = [[grid.get((r, c), "") for c in range(max_col)] for r in range(max_row)]
    return {
        "id": raw_table["id"],
        "caption": raw_table["caption"],
        "row_count": max_row,
        "col_count": max_col,
        "span_cell_count": span_cells,
        "rows": matrix,
    }


def _parse_all_tables(html: str, fill_spans: bool = True) -> list[dict[str, Any]]:
    parser = _TableParser()
    parser.feed(html)
    parser.close()
    return [_expand_table(t, fill_spans=fill_spans) for t in parser.tables]


def _pick_table(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    fill = bool(args.get("fill_spans", True))
    tables = _parse_all_tables(html, fill_spans=fill)
    if not tables:
        raise ValueError("No <table> element found in HTML")
    idx = args.get("table_index", 0)
    if not isinstance(idx, int) or idx < 0 or idx >= len(tables):
        raise ValueError(f"table_index {idx} out of range (found {len(tables)} table(s))")
    return tables[idx]


def _extract_html_tables(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    fill = bool(args.get("fill_spans", True))
    tables = _parse_all_tables(html, fill_spans=fill)
    return {"table_count": len(tables), "tables": tables}


def _table_to_csv(args: dict[str, Any]) -> dict[str, Any]:
    tbl = _pick_table(args)
    delim = str(args.get("delimiter", ","))
    if len(delim) != 1:
        raise ValueError("delimiter must be a single character")
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=delim, lineterminator="\n")
    for row in tbl["rows"]:
        writer.writerow(row)
    return {
        "row_count": tbl["row_count"],
        "col_count": tbl["col_count"],
        "delimiter": delim,
        "csv": buf.getvalue(),
    }


def _table_to_json(args: dict[str, Any]) -> dict[str, Any]:
    tbl = _pick_table(args)
    if not tbl["rows"]:
        return {"headers": [], "record_count": 0, "records": []}
    raw_headers = tbl["rows"][0]
    headers: list[str] = []
    seen: dict[str, int] = {}
    for idx, h in enumerate(raw_headers):
        name = h.strip() or f"col_{idx + 1}"
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 1
        headers.append(name)
    records = [dict(zip(headers, row)) for row in tbl["rows"][1:]]
    return {
        "headers": headers,
        "record_count": len(records),
        "records": records,
    }


def _table_to_markdown(args: dict[str, Any]) -> dict[str, Any]:
    tbl = _pick_table(args)
    if not tbl["rows"]:
        return {"row_count": 0, "markdown": ""}
    def esc_cell(val: str) -> str:
        return val.replace("|", "\\|").replace("\n", " ")
    header = "| " + " | ".join(esc_cell(c) for c in tbl["rows"][0]) + " |"
    sep = "| " + " | ".join("---" for _ in tbl["rows"][0]) + " |"
    body = ["| " + " | ".join(esc_cell(c) for c in row) + " |" for row in tbl["rows"][1:]]
    return {
        "row_count": tbl["row_count"],
        "col_count": tbl["col_count"],
        "markdown": "\n".join([header, sep, *body]),
    }


def _table_extract_summary(args: dict[str, Any]) -> dict[str, Any]:
    html = args.get("html")
    if not isinstance(html, str):
        raise ValueError("html must be a string")
    tables = _parse_all_tables(html, fill_spans=True)
    items = [
        {
            "index": i,
            "id": t["id"],
            "caption": t["caption"],
            "row_count": t["row_count"],
            "col_count": t["col_count"],
            "span_cell_count": t["span_cell_count"],
            "headers": t["rows"][0] if t["rows"] else [],
        }
        for i, t in enumerate(tables)
    ]
    return {"table_count": len(items), "tables": items}


_HANDLERS = {
    "extract_html_tables": _extract_html_tables,
    "table_to_csv": _table_to_csv,
    "table_to_json": _table_to_json,
    "table_to_markdown": _table_to_markdown,
    "table_extract_summary": _table_extract_summary,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    args = {} if arguments is None else arguments
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        result = handler(args)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline HTML table to CSV/JSON/Markdown extractor.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool <name>"}))
        return 1
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}))
        return 1
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
