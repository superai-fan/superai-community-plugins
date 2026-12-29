"""Pure-stdlib CSV/JSON to WCAG accessible HTML5 data table compiler and static table auditor."""

from __future__ import annotations

import argparse
import csv
import html
from html.parser import HTMLParser
import io
import json
import sys
from typing import Any

PLUGIN_ID = "superai-table-csv-a11y"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compile_csv_table_html",
        "description": "Compile CSV text into a WCAG-compliant zero-CDN HTML5 table with scopes and caption.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "csv_text": {"type": "string"},
                "caption": {"type": "string", "default": "Data Table"},
                "row_headers": {"type": "boolean", "default": True},
                "sortable": {"type": "boolean", "default": True},
                "sort_column": {"type": "string"},
                "sort_dir": {"type": "string", "enum": ["ascending", "descending"], "default": "ascending"},
                "include_totals": {"type": "boolean", "default": False},
            },
            "required": ["csv_text"],
        },
    },
    {
        "name": "compile_json_table_html",
        "description": "Compile a JSON array of row objects into an accessible zero-CDN HTML5 table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "object"}},
                "caption": {"type": "string", "default": "Data Table"},
                "columns": {"type": "array", "items": {"type": "string"}},
                "row_headers": {"type": "boolean", "default": True},
                "sortable": {"type": "boolean", "default": True},
                "include_totals": {"type": "boolean", "default": False},
            },
            "required": ["rows"],
        },
    },
    {
        "name": "audit_table_accessibility",
        "description": "Statically audit HTML table markup for captions, thead, th scope, and empty headers.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
    {
        "name": "inspect_table_dataset",
        "description": "Infer column types, empty counts, and numeric aggregates from CSV or JSON rows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "csv_text": {"type": "string"},
                "rows": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
]


def _parse_numeric(val: Any) -> float | None:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    text = str(val).strip().replace(",", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _parse_csv(csv_text: str) -> tuple[list[str], list[dict[str, str]]]:
    if not isinstance(csv_text, str) or not csv_text.strip():
        raise ValueError("csv_text must be a non-empty string")
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    if not reader.fieldnames:
        raise ValueError("CSV must contain a header row")
    headers = [str(h).strip() for h in reader.fieldnames if h is not None]
    rows: list[dict[str, str]] = []
    for raw in reader:
        rows.append({h: (raw.get(h) or "") for h in headers})
    return headers, rows


def _analyze_columns(headers: list[str], rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    stats: list[dict[str, Any]] = []
    for h in headers:
        non_empty = [r.get(h) for r in rows if r.get(h) not in (None, "")]
        empty_count = len(rows) - len(non_empty)
        nums = [_parse_numeric(v) for v in non_empty]
        is_numeric = bool(non_empty) and all(n is not None for n in nums)
        is_bool = bool(non_empty) and all(str(v).strip().lower() in {"true", "false"} for v in non_empty)
        entry: dict[str, Any] = {
            "column": h,
            "type": "number" if is_numeric else ("boolean" if is_bool else "text"),
            "non_empty_count": len(non_empty),
            "empty_count": empty_count,
        }
        if is_numeric:
            fvals = [float(n) for n in nums if n is not None]
            entry["min"] = round(min(fvals), 2)
            entry["max"] = round(max(fvals), 2)
            entry["sum"] = round(sum(fvals), 2)
        stats.append(entry)
    return stats


def _render_table_document(
    headers: list[str],
    rows: list[dict[str, Any]],
    caption: str,
    row_headers: bool,
    sortable: bool,
    sort_column: str | None,
    sort_dir: str,
    include_totals: bool,
) -> dict[str, Any]:
    col_stats = _analyze_columns(headers, rows)
    numeric_cols = {s["column"] for s in col_stats if s["type"] == "number"}
    sums = {s["column"]: s["sum"] for s in col_stats if s["type"] == "number"}

    ths: list[str] = []
    for h in headers:
        cls_attr = ' class="num"' if h in numeric_cols else ""
        if sortable:
            aria_sort = sort_dir if (sort_column and h == sort_column) else "none"
            sort_attr = f' aria-sort="{aria_sort}"'
        else:
            sort_attr = ""
        ths.append(f'<th scope="col"{cls_attr}{sort_attr}>{html.escape(h)}</th>')

    body_lines: list[str] = []
    for row in rows:
        cells: list[str] = []
        for idx, h in enumerate(headers):
            raw = row.get(h, "")
            safe = html.escape("" if raw is None else str(raw))
            cls_attr = ' class="num"' if h in numeric_cols else ""
            if idx == 0 and row_headers and h not in numeric_cols:
                cells.append(f'<th scope="row">{safe}</th>')
            else:
                cells.append(f"<td{cls_attr}>{safe}</td>")
        body_lines.append(f"<tr>{''.join(cells)}</tr>")

    tfoot = ""
    if include_totals and numeric_cols:
        foot_cells: list[str] = []
        for idx, h in enumerate(headers):
            if idx == 0 and h not in numeric_cols:
                foot_cells.append('<th scope="row">Total</th>')
            elif h in numeric_cols:
                tot = sums[h]
                txt = f"{int(tot):,}" if abs(tot - round(tot)) < 1e-6 else f"{tot:,.2f}"
                foot_cells.append(f'<td class="num"><strong>{txt}</strong></td>')
            else:
                foot_cells.append("<td></td>")
        tfoot = f"<tfoot><tr>{''.join(foot_cells)}</tr></tfoot>"

    safe_caption = html.escape(caption)
    page = (
        "<!DOCTYPE html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{safe_caption}</title>"
        "<style>"
        "body{font-family:system-ui,-apple-system,sans-serif;padding:24px;margin:0;background:#f8fafc;color:#0f172a}"
        ".wrap{overflow-x:auto;border:1px solid #cbd5e1;border-radius:8px;background:#fff}"
        ".wrap:focus{outline:3px solid #2563eb;outline-offset:2px}"
        "table{width:100%;border-collapse:collapse;font-size:14px}"
        "caption{text-align:left;font-weight:700;padding:12px 14px;color:#0f172a}"
        "th,td{padding:9px 12px;border-bottom:1px solid #e2e8f0;text-align:left}"
        "thead th{background:#f1f5f9;font-weight:600}"
        "tfoot td,tfoot th{background:#f8fafc;border-top:2px solid #cbd5e1}"
        ".num{text-align:right;font-variant-numeric:tabular-nums}"
        "</style></head><body>"
        f'<div class="wrap" role="region" aria-label="{safe_caption}" tabindex="0">'
        f"<table><caption>{safe_caption}</caption>"
        f"<thead><tr>{''.join(ths)}</tr></thead>"
        f"<tbody>{''.join(body_lines)}</tbody>"
        f"{tfoot}</table></div></body></html>"
    )
    return {
        "caption": caption,
        "column_count": len(headers),
        "row_count": len(rows),
        "columns": col_stats,
        "html": page,
    }


def compile_csv_table_html(
    csv_text: str,
    caption: str = "Data Table",
    row_headers: bool = True,
    sortable: bool = True,
    sort_column: str | None = None,
    sort_dir: str = "ascending",
    include_totals: bool = False,
) -> dict[str, Any]:
    headers, rows = _parse_csv(csv_text)
    return _render_table_document(headers, rows, caption, row_headers, sortable, sort_column, sort_dir, include_totals)


def compile_json_table_html(
    rows: list[dict[str, Any]],
    caption: str = "Data Table",
    columns: list[str] | None = None,
    row_headers: bool = True,
    sortable: bool = True,
    include_totals: bool = False,
) -> dict[str, Any]:
    if not isinstance(rows, list) or not rows:
        raise ValueError("rows must be a non-empty list")
    if columns:
        headers = [str(c) for c in columns]
    else:
        seen: list[str] = []
        for row in rows:
            if isinstance(row, dict):
                for k in row:
                    if str(k) not in seen:
                        seen.append(str(k))
        headers = seen
    if not headers:
        raise ValueError("Could not determine table columns")
    return _render_table_document(headers, rows, caption, row_headers, sortable, None, "ascending", include_totals)


class _TableAuditParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.table_count = 0
        self.caption_count = 0
        self.thead_count = 0
        self.th_count = 0
        self.th_missing_scope = 0
        self.empty_th_count = 0
        self.has_region_wrap = False
        self._in_th = False
        self._th_buf = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        amap = {k.lower(): ("" if v is None else v) for k, v in attrs}
        if amap.get("role") == "region" and amap.get("aria-label"):
            self.has_region_wrap = True
        if t == "table":
            self.table_count += 1
        elif t == "caption":
            self.caption_count += 1
        elif t == "thead":
            self.thead_count += 1
        elif t == "th":
            self.th_count += 1
            if amap.get("scope", "").lower() not in {"col", "row", "colgroup", "rowgroup"}:
                self.th_missing_scope += 1
            self._in_th = True
            self._th_buf = ""

    def handle_data(self, data: str) -> None:
        if self._in_th:
            self._th_buf += data

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "th" and self._in_th:
            if not self._th_buf.strip():
                self.empty_th_count += 1
            self._in_th = False


def audit_table_accessibility(markup: str) -> dict[str, Any]:
    if not isinstance(markup, str) or not markup.strip():
        raise ValueError("html must be a non-empty string")
    parser = _TableAuditParser()
    parser.feed(markup)
    issues: list[dict[str, str]] = []
    if parser.table_count == 0:
        issues.append({"severity": "error", "rule": "no-table", "message": "No <table> element found."})
    else:
        if parser.caption_count < parser.table_count:
            issues.append({"severity": "warning", "rule": "missing-caption", "message": "Add a <caption> to identify table purpose for screen readers."})
        if parser.thead_count < parser.table_count:
            issues.append({"severity": "warning", "rule": "missing-thead", "message": "Group header rows inside <thead>."})
        if parser.th_count == 0:
            issues.append({"severity": "error", "rule": "missing-th", "message": "Data table must use <th> elements for headers."})
        if parser.th_missing_scope > 0:
            issues.append({"severity": "warning", "rule": "missing-scope", "message": f"{parser.th_missing_scope} <th> element(s) lack explicit scope='col' or 'row'."})
        if parser.empty_th_count > 0:
            issues.append({"severity": "warning", "rule": "empty-header", "message": f"{parser.empty_th_count} <th> header cell(s) are empty."})

    penalty = sum(20 if i["severity"] == "error" else 10 for i in issues)
    return {
        "table_count": parser.table_count,
        "th_count": parser.th_count,
        "score": max(0, 100 - penalty),
        "passed": not any(i["severity"] == "error" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
    }


def inspect_table_dataset(csv_text: str | None = None, rows: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    if csv_text is not None:
        headers, parsed_rows = _parse_csv(csv_text)
    elif rows is not None and isinstance(rows, list) and rows:
        headers = list(dict.fromkeys(str(k) for r in rows if isinstance(r, dict) for k in r))
        parsed_rows = rows
    else:
        raise ValueError("Provide either csv_text or non-empty rows")
    return {
        "row_count": len(parsed_rows),
        "column_count": len(headers),
        "columns": _analyze_columns(headers, parsed_rows),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-table-csv-a11y."""
    args = arguments or {}
    if name == "compile_csv_table_html":
        if "csv_text" not in args:
            raise ValueError("Missing required argument: csv_text")
        return compile_csv_table_html(
            str(args["csv_text"]),
            caption=str(args.get("caption", "Data Table")),
            row_headers=bool(args.get("row_headers", True)),
            sortable=bool(args.get("sortable", True)),
            sort_column=args.get("sort_column"),
            sort_dir=str(args.get("sort_dir", "ascending")),
            include_totals=bool(args.get("include_totals", False)),
        )
    if name == "compile_json_table_html":
        if "rows" not in args:
            raise ValueError("Missing required argument: rows")
        return compile_json_table_html(
            args["rows"],
            caption=str(args.get("caption", "Data Table")),
            columns=args.get("columns"),
            row_headers=bool(args.get("row_headers", True)),
            sortable=bool(args.get("sortable", True)),
            include_totals=bool(args.get("include_totals", False)),
        )
    if name == "audit_table_accessibility":
        if "html" not in args:
            raise ValueError("Missing required argument: html")
        return audit_table_accessibility(str(args["html"]))
    if name == "inspect_table_dataset":
        return inspect_table_dataset(csv_text=args.get("csv_text"), rows=args.get("rows"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Accessible HTML Data Table & Scope Compiler")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
