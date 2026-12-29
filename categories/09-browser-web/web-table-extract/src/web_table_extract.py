"""Robust HTML table extractor handling colspan/rowspan, headers, types, and CSV/JSON/MD."""

from __future__ import annotations

import argparse
import csv
from html.parser import HTMLParser
import io
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-web-table-extract"

MAX_SPAN = 64
NULL_TOKENS = frozenset({"", "-", "—", "n/a", "na", "null", "none"})
BOOL_TOKENS = frozenset({"true", "false", "yes", "no"})
DATE_RE = re.compile(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:[T\s]\d{2}:\d{2}(?::\d{2})?)?$")
INT_RE = re.compile(r"^[+-]?\d{1,3}(?:,\d{3})*$|^[+-]?\d+$")
FLOAT_RE = re.compile(r"^[$€£¥]?[+-]?\d{1,3}(?:,\d{3})*(?:\.\d+)?%?$|^[$€£¥]?[+-]?\d+\.\d+%?$")
URL_RE = re.compile(r"^https?://\S+$", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_tables",
        "description": "Extract all HTML <table> elements with colspan/rowspan expansion, headers, and inferred types.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "Raw HTML content containing tables."},
                "snake_case_headers": {"type": "boolean", "default": False},
                "include_records": {"type": "boolean", "default": True},
            },
            "required": ["html"],
        },
    },
    {
        "name": "table_to_format",
        "description": "Extract a selected table by index and output it as CSV, JSON, or Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string"},
                "table_index": {"type": "integer", "default": 0, "minimum": 0},
                "format": {"type": "string", "enum": ["csv", "json", "markdown"], "default": "markdown"},
                "snake_case_headers": {"type": "boolean", "default": False},
                "safe_csv": {"type": "boolean", "default": True},
            },
            "required": ["html"],
        },
    },
    {
        "name": "infer_column_types",
        "description": "Infer primitive data types for columns in a header + row matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "headers": {"type": "array", "items": {"type": "string"}},
                "rows": {"type": "array", "description": "List of row lists."},
            },
            "required": ["headers", "rows"],
        },
    },
]


def _clamp_span(raw: str | None) -> int:
    if not raw:
        return 1
    try:
        val = int(raw.strip())
    except ValueError:
        return 1
    return max(1, min(val, MAX_SPAN))


def _normalize_cell_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _normalize_headers(raw_headers: list[str], snake_case: bool = False) -> list[str]:
    seen: dict[str, int] = {}
    out: list[str] = []
    for idx, h in enumerate(raw_headers):
        name = _normalize_cell_text(h) or f"column_{idx + 1}"
        if snake_case:
            name = re.sub(r"[^a-zA-Z0-9]+", "_", name).strip("_").lower() or f"column_{idx + 1}"
        count = seen.get(name, 0) + 1
        seen[name] = count
        out.append(name if count == 1 else f"{name}_{count}")
    return out


def _classify_scalar(value: str) -> str:
    s = value.strip()
    if s.lower() in NULL_TOKENS:
        return "null"
    if s.lower() in BOOL_TOKENS:
        return "boolean"
    if URL_RE.match(s):
        return "url"
    if DATE_RE.match(s):
        return "date"
    if INT_RE.match(s):
        return "integer"
    if FLOAT_RE.match(s):
        return "float"
    return "string"


def infer_column_types(headers: list[str], rows: list[list[Any]]) -> dict[str, str]:
    result: dict[str, str] = {}
    for col_idx, header in enumerate(headers):
        kinds = set()
        for row in rows:
            val = "" if col_idx >= len(row) or row[col_idx] is None else str(row[col_idx])
            k = _classify_scalar(val)
            if k != "null":
                kinds.add(k)
        if not kinds:
            result[header] = "null"
        elif len(kinds) == 1:
            result[header] = next(iter(kinds))
        elif kinds <= {"integer", "float"}:
            result[header] = "float"
        else:
            result[header] = "string"
    return result


class _TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._stack: list[dict[str, Any]] = []
        self.completed: list[dict[str, Any]] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs_list: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in {"script", "style", "noscript"}:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        attrs = {k.lower(): (v or "") for k, v in attrs_list}
        if t == "table":
            self._stack.append({
                "caption_parts": [],
                "in_caption": False,
                "in_thead": False,
                "rows": [],
                "current_row": None,
                "current_cell": None,
            })
            return
        if not self._stack:
            return
        cur = self._stack[-1]
        if t == "caption":
            cur["in_caption"] = True
        elif t == "thead":
            cur["in_thead"] = True
        elif t == "tr":
            cur["current_row"] = {"cells": [], "in_thead": cur["in_thead"], "all_th": True}
        elif t in {"th", "td"} and cur["current_row"] is not None:
            cur["current_cell"] = {
                "is_th": t == "th",
                "colspan": _clamp_span(attrs.get("colspan")),
                "rowspan": _clamp_span(attrs.get("rowspan")),
                "parts": [],
            }
        elif t == "br" and cur["current_cell"] is not None:
            cur["current_cell"]["parts"].append(" ")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in {"script", "style", "noscript"} and self._skip_depth:
            self._skip_depth -= 1
            return
        if self._skip_depth or not self._stack:
            return
        cur = self._stack[-1]
        if t == "caption":
            cur["in_caption"] = False
        elif t == "thead":
            cur["in_thead"] = False
        elif t in {"th", "td"} and cur["current_cell"] is not None and cur["current_row"] is not None:
            cell = cur["current_cell"]
            text = _normalize_cell_text("".join(cell["parts"]))
            if not cell["is_th"]:
                cur["current_row"]["all_th"] = False
            cur["current_row"]["cells"].append({
                "text": text,
                "colspan": cell["colspan"],
                "rowspan": cell["rowspan"],
                "is_th": cell["is_th"],
            })
            cur["current_cell"] = None
        elif t == "tr" and cur["current_row"] is not None:
            if cur["current_row"]["cells"]:
                cur["rows"].append(cur["current_row"])
            cur["current_row"] = None
        elif t == "table":
            table_data = self._stack.pop()
            self.completed.append(table_data)

    def handle_data(self, data: str) -> None:
        if self._skip_depth or not self._stack:
            return
        cur = self._stack[-1]
        if cur["in_caption"]:
            cur["caption_parts"].append(data)
        if cur["current_cell"] is not None:
            cur["current_cell"]["parts"].append(data)


def _expand_grid(raw_rows: list[dict[str, Any]]) -> tuple[list[list[str]], list[bool]]:
    grid: list[list[str]] = []
    header_flags: list[bool] = []
    active_spans: dict[tuple[int, int], str] = {}
    max_cols = 0

    for r_idx, row_info in enumerate(raw_rows):
        row_vals: list[str] = []
        col_idx = 0
        for cell in row_info["cells"]:
            while (r_idx, col_idx) in active_spans:
                row_vals.append(active_spans.pop((r_idx, col_idx)))
                col_idx += 1
            for cs in range(cell["colspan"]):
                row_vals.append(cell["text"])
                for rs in range(1, cell["rowspan"]):
                    active_spans[(r_idx + rs, col_idx + cs)] = cell["text"]
            col_idx += cell["colspan"]
        while (r_idx, col_idx) in active_spans:
            row_vals.append(active_spans.pop((r_idx, col_idx)))
            col_idx += 1
        max_cols = max(max_cols, len(row_vals))
        grid.append(row_vals)
        header_flags.append(bool(row_info["in_thead"] or row_info["all_th"]))

    for row in grid:
        if len(row) < max_cols:
            row.extend([""] * (max_cols - len(row)))
    return grid, header_flags


def extract_tables(
    raw_html: str,
    snake_case_headers: bool = False,
    include_records: bool = True,
) -> dict[str, Any]:
    parser = _TableParser()
    parser.feed(raw_html)
    parser.close()

    tables: list[dict[str, Any]] = []
    for idx, tdata in enumerate(parser.completed):
        if not tdata["rows"]:
            continue
        grid, header_flags = _expand_grid(tdata["rows"])
        if not grid:
            continue
        if header_flags[0] or len(grid) > 1:
            raw_headers = grid[0]
            data_rows = grid[1:]
        else:
            raw_headers = [f"column_{i + 1}" for i in range(len(grid[0]))]
            data_rows = grid
        headers = _normalize_headers(raw_headers, snake_case=snake_case_headers)
        col_types = infer_column_types(headers, data_rows)
        entry: dict[str, Any] = {
            "index": idx,
            "caption": _normalize_cell_text("".join(tdata["caption_parts"])),
            "headers": headers,
            "rows": data_rows,
            "row_count": len(data_rows),
            "column_count": len(headers),
            "column_types": col_types,
        }
        if include_records:
            entry["records"] = [dict(zip(headers, row)) for row in data_rows]
        tables.append(entry)
    return {"table_count": len(tables), "tables": tables}


def _safe_csv_cell(value: str) -> str:
    if value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def format_table(table: dict[str, Any], fmt: str = "markdown", safe_csv: bool = True) -> str:
    headers: list[str] = table["headers"]
    rows: list[list[str]] = table["rows"]
    if fmt == "json":
        return json.dumps(table.get("records") or [dict(zip(headers, r)) for r in rows], ensure_ascii=False, indent=2)
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow([_safe_csv_cell(h) if safe_csv else h for h in headers])
        for row in rows:
            writer.writerow([_safe_csv_cell(c) if safe_csv else c for c in row])
        return buf.getvalue().rstrip("\n")
    if fmt == "markdown":
        esc = lambda s: s.replace("|", "\\|")
        lines = [
            "| " + " | ".join(esc(h) for h in headers) + " |",
            "| " + " | ".join("---" for _ in headers) + " |",
        ]
        for row in rows:
            lines.append("| " + " | ".join(esc(c) for c in row) + " |")
        return "\n".join(lines)
    raise ValueError(f"Unsupported format: {fmt}")


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "extract_tables":
            raw_html = args.get("html")
            if not isinstance(raw_html, str):
                return {"ok": False, "error": "Argument 'html' must be a string."}
            return {
                "ok": True,
                "result": extract_tables(
                    raw_html,
                    snake_case_headers=bool(args.get("snake_case_headers", False)),
                    include_records=bool(args.get("include_records", True)),
                ),
            }
        if tool_name == "table_to_format":
            raw_html = args.get("html")
            if not isinstance(raw_html, str):
                return {"ok": False, "error": "Argument 'html' must be a string."}
            idx = int(args.get("table_index", 0))
            extracted = extract_tables(raw_html, snake_case_headers=bool(args.get("snake_case_headers", False)))
            if idx < 0 or idx >= extracted["table_count"]:
                return {"ok": False, "error": f"Table index {idx} out of range (found {extracted['table_count']})."}
            fmt = str(args.get("format", "markdown")).lower()
            table = extracted["tables"][idx]
            return {
                "ok": True,
                "result": {
                    "format": fmt,
                    "table_index": idx,
                    "headers": table["headers"],
                    "column_types": table["column_types"],
                    "output": format_table(table, fmt=fmt, safe_csv=bool(args.get("safe_csv", True))),
                },
            }
        if tool_name == "infer_column_types":
            headers = args.get("headers")
            rows = args.get("rows")
            if not isinstance(headers, list) or not isinstance(rows, list):
                return {"ok": False, "error": "Arguments 'headers' and 'rows' must be lists."}
            return {"ok": True, "result": infer_column_types([str(h) for h in headers], rows)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Web Table Extract MCP tool")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help(sys.stderr)
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}), file=sys.stderr)
        return 1
    res = handle_tool(args.tool, parsed_args)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
