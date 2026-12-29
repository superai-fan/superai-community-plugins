"""Structured Dataset-to-HTML/Markdown Table Widget Builder (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-table-filter-widget"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_table_spec",
        "description": "Infer column types, sort/filter metadata, numeric bar sparklines (inline SVG), and pagination plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "object"}},
                "columns": {"type": "array", "items": {"type": "string"}},
                "page": {"type": "integer", "minimum": 1, "default": 1},
                "page_size": {"type": "integer", "minimum": 1, "maximum": 500, "default": 20},
                "filters": {"type": "object", "description": "Map of column -> substring or {min, max, eq}."},
                "sort_by": {"type": "string"},
                "sort_dir": {"type": "string", "enum": ["asc", "desc"], "default": "asc"},
            },
            "required": ["rows"],
        },
    },
    {
        "name": "render_html_table",
        "description": "Render a clean escaped, self-contained HTML table widget with inline SVG numeric bar sparklines and pagination info.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "object"}},
                "columns": {"type": "array", "items": {"type": "string"}},
                "title": {"type": "string", "default": "Data Table"},
                "theme": {"type": "string", "enum": ["dark", "light"], "default": "dark"},
                "page": {"type": "integer", "minimum": 1, "default": 1},
                "page_size": {"type": "integer", "minimum": 1, "maximum": 500, "default": 20},
                "filters": {"type": "object"},
                "sort_by": {"type": "string"},
                "sort_dir": {"type": "string", "enum": ["asc", "desc"], "default": "asc"},
                "sparklines": {"type": "boolean", "default": True},
            },
            "required": ["rows"],
        },
    },
    {
        "name": "render_markdown_table",
        "description": "Render a filtered, sorted, paginated GFM Markdown table with optional numeric bar glyphs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "object"}},
                "columns": {"type": "array", "items": {"type": "string"}},
                "page": {"type": "integer", "minimum": 1, "default": 1},
                "page_size": {"type": "integer", "minimum": 1, "maximum": 500, "default": 20},
                "filters": {"type": "object"},
                "sort_by": {"type": "string"},
                "sort_dir": {"type": "string", "enum": ["asc", "desc"], "default": "asc"},
                "bar_glyphs": {"type": "boolean", "default": False},
            },
            "required": ["rows"],
        },
    },
]


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and not math.isnan(value)


def _validate_rows_and_cols(args: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    rows = args.get("rows")
    if not isinstance(rows, list):
        raise ValueError("rows must be a list of objects")
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"rows[{idx}] must be an object")
    req_cols = args.get("columns")
    if req_cols is not None:
        if not isinstance(req_cols, list) or not all(isinstance(c, str) for c in req_cols):
            raise ValueError("columns must be a list of strings")
        cols = list(req_cols)
    else:
        seen: dict[str, None] = {}
        for row in rows:
            for k in row.keys():
                seen.setdefault(str(k), None)
        cols = list(seen.keys())
    return rows, cols


def _apply_filters(rows: list[dict[str, Any]], filters: Any) -> list[dict[str, Any]]:
    if not filters:
        return list(rows)
    if not isinstance(filters, dict):
        raise ValueError("filters must be an object")
    out: list[dict[str, Any]] = []
    for row in rows:
        matched = True
        for col, rule in filters.items():
            val = row.get(col)
            if isinstance(rule, dict):
                if "eq" in rule and val != rule["eq"]:
                    matched = False
                if "min" in rule and (not _is_number(val) or val < rule["min"]):
                    matched = False
                if "max" in rule and (not _is_number(val) or val > rule["max"]):
                    matched = False
                if "contains" in rule and str(rule["contains"]).lower() not in str(val or "").lower():
                    matched = False
            else:
                if str(rule).lower() not in str(val if val is not None else "").lower():
                    matched = False
            if not matched:
                break
        if matched:
            out.append(row)
    return out


def _apply_sort(rows: list[dict[str, Any]], sort_by: str | None, sort_dir: str) -> list[dict[str, Any]]:
    if sort_dir not in {"asc", "desc"}:
        raise ValueError("sort_dir must be 'asc' or 'desc'")
    if not sort_by:
        return rows
    reverse = sort_dir == "desc"

    def _key(row: dict[str, Any]) -> tuple[int, Any]:
        val = row.get(sort_by)
        if val is None:
            return (2, "")
        if _is_number(val):
            return (0, float(val))
        return (1, str(val).lower())

    return sorted(rows, key=_key, reverse=reverse)


def _paginate(rows: list[dict[str, Any]], page: int, page_size: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if page < 1:
        raise ValueError("page must be >= 1")
    if not (1 <= page_size <= 500):
        raise ValueError("page_size must be between 1 and 500")
    total = len(rows)
    total_pages = max(1, math.ceil(total / page_size))
    safe_page = min(page, total_pages)
    offset = (safe_page - 1) * page_size
    sliced = rows[offset:offset + page_size]
    plan = {
        "page": safe_page,
        "page_size": page_size,
        "total_rows": total,
        "total_pages": total_pages,
        "offset": offset,
        "has_prev": safe_page > 1,
        "has_next": safe_page < total_pages,
    }
    return sliced, plan


def _svg_sparkline(value: float, max_val: float, color: str = "#38bdf8") -> str:
    ratio = 0.0 if max_val <= 0 else max(0.0, min(1.0, value / max_val))
    width = 64
    bar_w = int(round(ratio * width))
    return (
        f'<svg class="spark" width="{width}" height="10" viewBox="0 0 {width} 10" '
        f'aria-hidden="true"><rect width="{width}" height="10" rx="3" fill="currentColor" opacity="0.14"/>'
        f'<rect width="{bar_w}" height="10" rx="3" fill="{color}"/></svg>'
    )


def _infer_column_meta(rows: list[dict[str, Any]], cols: list[str]) -> list[dict[str, Any]]:
    meta: list[dict[str, Any]] = []
    for col in cols:
        values = [r.get(col) for r in rows if r.get(col) is not None]
        if not values:
            meta.append({"name": col, "type": "null", "filter_kind": "none", "non_null": 0})
            continue
        if all(isinstance(v, bool) for v in values):
            meta.append({"name": col, "type": "boolean", "filter_kind": "select", "options": [True, False], "non_null": len(values)})
        elif all(_is_number(v) for v in values):
            nums = [float(v) for v in values]
            meta.append({
                "name": col,
                "type": "number",
                "filter_kind": "range",
                "min": min(nums),
                "max": max(nums),
                "avg": round(sum(nums) / len(nums), 3),
                "non_null": len(nums),
            })
        else:
            distinct = sorted({str(v) for v in values})
            entry: dict[str, Any] = {
                "name": col,
                "type": "string",
                "filter_kind": "select" if len(distinct) <= 12 else "text",
                "distinct_count": len(distinct),
                "non_null": len(values),
            }
            if len(distinct) <= 12:
                entry["options"] = distinct
            meta.append(entry)
    return meta


def _prepare(args: dict[str, Any]) -> tuple[list[str], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
    rows, cols = _validate_rows_and_cols(args)
    filtered = _apply_filters(rows, args.get("filters"))
    sort_by = args.get("sort_by")
    sort_dir = str(args.get("sort_dir", "asc") or "asc")
    sorted_rows = _apply_sort(filtered, str(sort_by) if sort_by else None, sort_dir)
    page_rows, pagination = _paginate(sorted_rows, int(args.get("page", 1)), int(args.get("page_size", 20)))
    col_meta = _infer_column_meta(filtered, cols)
    return cols, filtered, page_rows, pagination, col_meta


def _build_table_spec(args: dict[str, Any]) -> dict[str, Any]:
    cols, _filtered, page_rows, pagination, col_meta = _prepare(args)
    return {
        "columns": col_meta,
        "sort": {
            "sort_by": args.get("sort_by"),
            "sort_dir": str(args.get("sort_dir", "asc") or "asc"),
        },
        "pagination": pagination,
        "rows": [{c: r.get(c) for c in cols} for r in page_rows],
    }


def _render_html_table(args: dict[str, Any]) -> dict[str, Any]:
    theme = str(args.get("theme", "dark") or "dark")
    if theme not in {"dark", "light"}:
        raise ValueError("theme must be 'dark' or 'light'")
    title = str(args.get("title", "Data Table") or "Data Table")
    use_spark = bool(args.get("sparklines", True))
    sort_by = args.get("sort_by")
    sort_dir = str(args.get("sort_dir", "asc") or "asc")
    cols, _filtered, page_rows, pagination, col_meta = _prepare(args)
    col_map = {m["name"]: m for m in col_meta}

    is_light = theme == "light"
    vars_css = (
        "--bg:#f8fafc;--panel:#ffffff;--fg:#0f172a;--muted:#64748b;--border:#e2e8f0;--accent:#2563eb;"
        if is_light
        else "--bg:#0f172a;--panel:#1e293b;--fg:#e2e8f0;--muted:#94a3b8;--border:#334155;--accent:#38bdf8;"
    )
    spark_color = "#2563eb" if is_light else "#38bdf8"

    ths: list[str] = []
    for c in cols:
        arrow = ""
        if sort_by == c:
            arrow = " ▲" if sort_dir == "asc" else " ▼"
        m = col_map[c]
        ths.append(f'<th data-type="{m["type"]}" data-filter="{m["filter_kind"]}">{html.escape(c)}{arrow}</th>')

    trs: list[str] = []
    for row in page_rows:
        tds: list[str] = []
        for c in cols:
            val = row.get(c)
            m = col_map[c]
            if m["type"] == "number" and _is_number(val):
                spark = _svg_sparkline(float(val), float(m["max"]), spark_color) if use_spark else ""
                tds.append(f'<td class="num"><span>{html.escape(str(val))}</span>{spark}</td>')
            else:
                tds.append(f'<td>{html.escape("" if val is None else str(val))}</td>')
        trs.append(f'<tr>{"".join(tds)}</tr>')

    if not trs:
        trs.append(f'<tr><td class="empty" colspan="{max(1, len(cols))}">No matching rows</td></tr>')

    pager = (
        f'Page {pagination["page"]} / {pagination["total_pages"]} '
        f'· {pagination["total_rows"]} row(s)'
    )
    doc = (
        "<!doctype html>\n"
        f'<html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
        "<style>"
        f":root{{{vars_css}}}"
        "body{margin:0;padding:18px;background:var(--bg);color:var(--fg);font-family:system-ui,sans-serif;}"
        ".card{background:var(--panel);border:1px solid var(--border);border-radius:10px;overflow:hidden;}"
        ".top,.foot{display:flex;justify-content:space-between;align-items:center;padding:10px 14px;font-size:12px;color:var(--muted);}"
        ".top{border-bottom:1px solid var(--border);font-weight:600;color:var(--fg);font-size:14px;}"
        ".foot{border-top:1px solid var(--border);}"
        "table{width:100%;border-collapse:collapse;font-size:13px;}"
        "th,td{padding:8px 12px;text-align:left;border-bottom:1px solid var(--border);}"
        "th{color:var(--muted);font-weight:600;font-size:12px;text-transform:uppercase;letter-spacing:.04em;}"
        "td.num{white-space:nowrap;font-variant-numeric:tabular-nums;}td.num .spark{margin-left:8px;vertical-align:middle;}"
        "td.empty{text-align:center;color:var(--muted);padding:18px;}"
        "</style></head><body>"
        f'<div class="card"><div class="top"><span>{html.escape(title)}</span>'
        f'<span>{len(cols)} col(s)</span></div>'
        f'<table><thead><tr>{"".join(ths)}</tr></thead><tbody>{"".join(trs)}</tbody></table>'
        f'<div class="foot"><span>{html.escape(pager)}</span>'
        f'<span>prev={str(pagination["has_prev"]).lower()} next={str(pagination["has_next"]).lower()}</span></div>'
        "</div></body></html>"
    )
    return {"theme": theme, "pagination": pagination, "html": doc}


def _render_markdown_table(args: dict[str, Any]) -> dict[str, Any]:
    bar_glyphs = bool(args.get("bar_glyphs", False))
    cols, _filtered, page_rows, pagination, col_meta = _prepare(args)
    if not cols:
        return {"pagination": pagination, "markdown": "_Empty dataset_"}
    col_map = {m["name"]: m for m in col_meta}
    header = "| " + " | ".join(c.replace("|", "\\|") for c in cols) + " |"
    sep = "| " + " | ".join("---:" if col_map[c]["type"] == "number" else "---" for c in cols) + " |"
    body: list[str] = []
    for row in page_rows:
        cells: list[str] = []
        for c in cols:
            val = row.get(c)
            m = col_map[c]
            txt = "" if val is None else str(val).replace("|", "\\|").replace("\n", " ")
            if bar_glyphs and m["type"] == "number" and _is_number(val) and m["max"] > 0:
                blocks = max(0, min(8, int(round((float(val) / float(m["max"])) * 8))))
                txt = f"{txt} {'█' * blocks}{'░' * (8 - blocks)}"
            cells.append(txt)
        body.append("| " + " | ".join(cells) + " |")
    footer = f"\n_Page {pagination['page']}/{pagination['total_pages']} ({pagination['total_rows']} rows)_"
    md = "\n".join([header, sep, *body]) + footer
    return {"pagination": pagination, "markdown": md}


_HANDLERS = {
    "build_table_spec": _build_table_spec,
    "render_html_table": _render_html_table,
    "render_markdown_table": _render_markdown_table,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        return {"ok": True, "result": handler(arguments)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Interactive Table & Sparkline Widget MCP plugin")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    res = handle_tool(ns.tool, parsed_args)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
