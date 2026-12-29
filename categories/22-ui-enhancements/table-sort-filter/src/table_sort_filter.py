"""Pure-stdlib multi-column data table query, sort, facet, summary, and pagination engine."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-table-sort-filter"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "query_table_rows",
        "description": "Filter, search, multi-column sort (nulls last), and paginate UI table rows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "object"}},
                "search": {"type": "string", "default": ""},
                "filters": {"type": "array", "items": {"type": "object"}, "default": []},
                "sort": {"type": "array", "items": {"type": "object"}, "default": []},
                "page": {"type": "integer", "minimum": 1, "default": 1},
                "page_size": {"type": "integer", "minimum": 1, "default": 25},
            },
            "required": ["rows"],
        },
    },
    {
        "name": "compute_table_facets",
        "description": "Compute top-N categorical facet counts for data-grid filter sidebars.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "object"}},
                "columns": {"type": "array", "items": {"type": "string"}},
                "top_n": {"type": "integer", "minimum": 1, "default": 10},
            },
            "required": ["rows", "columns"],
        },
    },
    {
        "name": "summarize_table_columns",
        "description": "Infer column types and compute min, max, mean, distinct, and null counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["rows"],
        },
    },
    {
        "name": "build_pagination_window",
        "description": "Build a UI pagination window with ellipsis markers and item range text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_items": {"type": "integer", "minimum": 0},
                "page": {"type": "integer", "minimum": 1, "default": 1},
                "page_size": {"type": "integer", "minimum": 1, "default": 20},
                "sibling_count": {"type": "integer", "minimum": 0, "default": 1},
            },
            "required": ["total_items"],
        },
    },
]


def _matches_filter(row: dict[str, Any], flt: dict[str, Any]) -> bool:
    col = str(flt.get("column", ""))
    op = str(flt.get("op", "eq")).lower()
    target = flt.get("value")
    val = row.get(col)

    if op == "eq":
        return val == target
    if op == "neq":
        return val != target
    if op == "is_null":
        return val is None or val == ""
    if op == "not_null":
        return val is not None and val != ""
    if op == "in":
        return isinstance(target, list) and val in target
    if op == "contains":
        if val is None or target is None:
            return False
        if isinstance(val, list):
            return target in val
        return str(target).lower() in str(val).lower()
    if val is None or target is None:
        return False
    if op in {"gt", "gte", "lt", "lte"}:
        try:
            a = float(val) if not isinstance(val, bool) else float(int(val))
            b = float(target) if not isinstance(target, bool) else float(int(target))
        except (ValueError, TypeError):
            a_s, b_s = str(val).lower(), str(target).lower()
            if op == "gt":
                return a_s > b_s
            if op == "gte":
                return a_s >= b_s
            if op == "lt":
                return a_s < b_s
            return a_s <= b_s
        if op == "gt":
            return a > b
        if op == "gte":
            return a >= b
        if op == "lt":
            return a < b
        return a <= b
    raise ValueError(f"Unsupported filter op '{op}'")


def _apply_multi_sort(rows: list[dict[str, Any]], sort_spec: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = list(rows)
    # Apply stable sorts from lowest priority to highest
    for spec in reversed(sort_spec):
        col = str(spec.get("column", ""))
        desc = str(spec.get("dir", "asc")).lower() in {"desc", "descending"}
        non_null = [r for r in result if r.get(col) is not None and r.get(col) != ""]
        nulls = [r for r in result if r.get(col) is None or r.get(col) == ""]

        def sort_key(row: dict[str, Any]) -> tuple[int, Any]:
            v = row.get(col)
            if isinstance(v, bool):
                return (0, int(v))
            if isinstance(v, (int, float)):
                return (1, float(v))
            return (2, str(v).lower())

        non_null.sort(key=sort_key, reverse=desc)
        result = non_null + nulls
    return result


def build_pagination_window(
    total_items: int,
    page: int = 1,
    page_size: int = 20,
    sibling_count: int = 1,
) -> dict[str, Any]:
    """Compute UI pagination controls, ellipsis markers, and item range."""
    if total_items < 0 or page_size < 1:
        raise ValueError("Require total_items >= 0 and page_size >= 1")
    total_pages = max(1, math.ceil(total_items / page_size)) if total_items > 0 else 1
    cur = max(1, min(total_pages, int(page)))

    if total_items == 0:
        return {
            "total_items": 0,
            "page": 1,
            "page_size": page_size,
            "total_pages": 1,
            "has_prev": False,
            "has_next": False,
            "start_index": 0,
            "end_index": 0,
            "range_label": "0 of 0",
            "pages": [1],
        }

    start_idx = (cur - 1) * page_size + 1
    end_idx = min(total_items, cur * page_size)
    wanted = {1, total_pages}
    for p in range(max(1, cur - sibling_count), min(total_pages, cur + sibling_count) + 1):
        wanted.add(p)

    sorted_p = sorted(wanted)
    tokens: list[int | str] = []
    prev = 0
    for p in sorted_p:
        if prev and p - prev > 1:
            tokens.append("...")
        tokens.append(p)
        prev = p

    return {
        "total_items": total_items,
        "page": cur,
        "page_size": page_size,
        "total_pages": total_pages,
        "has_prev": cur > 1,
        "has_next": cur < total_pages,
        "start_index": start_idx,
        "end_index": end_idx,
        "range_label": f"{start_idx}-{end_idx} of {total_items}",
        "pages": tokens,
    }


def query_table_rows(
    rows: list[dict[str, Any]],
    search: str = "",
    filters: list[dict[str, Any]] | None = None,
    sort: list[dict[str, Any]] | None = None,
    page: int = 1,
    page_size: int = 25,
) -> dict[str, Any]:
    """Run search, multi-filter, multi-sort, and pagination over row objects."""
    if not isinstance(rows, list):
        raise ValueError("rows must be a list")
    filtered = [r for r in rows if isinstance(r, dict)]

    q = search.strip().lower()
    if q:
        filtered = [
            r for r in filtered
            if any(q in str(v).lower() for v in r.values() if v is not None)
        ]

    for flt in filters or []:
        filtered = [r for r in filtered if _matches_filter(r, flt)]

    if sort:
        filtered = _apply_multi_sort(filtered, sort)

    pag = build_pagination_window(len(filtered), page=page, page_size=page_size)
    offset = (pag["page"] - 1) * page_size
    page_rows = filtered[offset : offset + page_size]

    return {
        "total_source_rows": len(rows),
        "filtered_count": len(filtered),
        "pagination": pag,
        "rows": page_rows,
    }


def compute_table_facets(
    rows: list[dict[str, Any]],
    columns: list[str],
    top_n: int = 10,
) -> dict[str, Any]:
    """Compute top-N value-frequency facets per requested column."""
    if not isinstance(rows, list) or not isinstance(columns, list) or not columns:
        raise ValueError("rows must be a list and columns must be a non-empty list")
    facets: dict[str, dict[str, Any]] = {}
    for col in columns:
        counts: Counter[str] = Counter()
        nulls = 0
        for row in rows:
            if not isinstance(row, dict):
                continue
            val = row.get(col)
            if val is None or val == "":
                nulls += 1
            elif isinstance(val, list):
                for item in val:
                    counts[str(item)] += 1
            else:
                counts[str(val)] += 1
        facets[col] = {
            "distinct_count": len(counts),
            "null_count": nulls,
            "values": [{"value": k, "count": c} for k, c in counts.most_common(max(1, top_n))],
        }
    return {
        "row_count": len(rows),
        "facets": facets,
    }


def summarize_table_columns(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Infer column types and summary stats across row objects."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("rows must be a non-empty list")
    cols = list(dict.fromkeys(str(k) for r in rows if isinstance(r, dict) for k in r))
    summaries: list[dict[str, Any]] = []

    for col in cols:
        non_null = [r.get(col) for r in rows if isinstance(r, dict) and r.get(col) not in (None, "")]
        null_count = len(rows) - len(non_null)
        distinct = len({json.dumps(v, sort_keys=True, ensure_ascii=False) for v in non_null})
        if non_null and all(isinstance(v, bool) for v in non_null):
            summaries.append({"column": col, "type": "boolean", "null_count": null_count, "distinct_count": distinct, "true_count": sum(1 for v in non_null if v is True)})
        elif non_null and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in non_null):
            nums = [float(v) for v in non_null]
            summaries.append(
                {
                    "column": col,
                    "type": "number",
                    "null_count": null_count,
                    "distinct_count": distinct,
                    "min": round(min(nums), 2),
                    "max": round(max(nums), 2),
                    "mean": round(statistics.mean(nums), 2),
                }
            )
        else:
            summaries.append({"column": col, "type": "text", "null_count": null_count, "distinct_count": distinct})

    return {
        "row_count": len(rows),
        "column_count": len(cols),
        "columns": summaries,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-table-sort-filter."""
    args = arguments or {}
    if name == "query_table_rows":
        if "rows" not in args:
            raise ValueError("Missing required argument: rows")
        return query_table_rows(
            args["rows"],
            search=str(args.get("search", "")),
            filters=args.get("filters"),
            sort=args.get("sort"),
            page=int(args.get("page", 1)),
            page_size=int(args.get("page_size", 25)),
        )
    if name == "compute_table_facets":
        if "rows" not in args or "columns" not in args:
            raise ValueError("Missing required arguments: rows, columns")
        return compute_table_facets(args["rows"], args["columns"], top_n=int(args.get("top_n", 10)))
    if name == "summarize_table_columns":
        if "rows" not in args:
            raise ValueError("Missing required argument: rows")
        return summarize_table_columns(args["rows"])
    if name == "build_pagination_window":
        if "total_items" not in args:
            raise ValueError("Missing required argument: total_items")
        return build_pagination_window(
            int(args["total_items"]),
            page=int(args.get("page", 1)),
            page_size=int(args.get("page_size", 20)),
            sibling_count=int(args.get("sibling_count", 1)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-Column Table Query & Facet Engine")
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
