"""CSV/TSV profiler, cleaner, and pivot-table aggregator.

Pure-Python 3.12 stdlib implementation for the SuperAI community plugin ecosystem.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import datetime as dt
import io
import json
import re
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-csv-pivot-cleaner"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "profile_table",
        "description": "Profile CSV/TSV data: column types, missing rates, uniqueness, and numeric statistics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"type": "string", "description": "CSV or TSV text content."},
                "delimiter": {"type": "string", "description": "Optional explicit delimiter."},
            },
            "required": ["data"],
        },
    },
    {
        "name": "clean_table",
        "description": "Trim, deduplicate, fill missing values, coerce types, and normalize dates in CSV/TSV data.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"type": "string"},
                "delimiter": {"type": "string"},
                "trim": {"type": "boolean", "default": True},
                "dedup": {"type": "boolean", "default": True},
                "dedup_columns": {"type": "array", "items": {"type": "string"}},
                "fill_missing": {"type": "object", "description": "Column -> literal or 'mean'/'median'/'mode'."},
                "type_coerce": {"type": "object", "description": "Column -> 'int'|'float'|'bool'|'str'."},
                "normalize_dates": {"type": "array", "items": {"type": "string"}},
                "output_format": {"type": "string", "enum": ["csv", "markdown", "json"], "default": "csv"},
            },
            "required": ["data"],
        },
    },
    {
        "name": "pivot_table",
        "description": "Aggregate CSV/TSV values by row index and optional pivot column.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "data": {"type": "string"},
                "delimiter": {"type": "string"},
                "index": {"type": "string", "description": "Row group column name."},
                "columns": {"type": "string", "description": "Optional column pivot field."},
                "values": {"type": "string", "description": "Numeric or countable value column."},
                "agg": {"type": "string", "enum": ["sum", "count", "avg", "min", "max"], "default": "sum"},
                "output_format": {"type": "string", "enum": ["csv", "markdown", "json"], "default": "markdown"},
            },
            "required": ["data", "index", "values"],
        },
    },
]

_MISSING_TOKENS = frozenset({"", "na", "n/a", "null", "none", "nan"})
_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y.%m.%d",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%Y%m%d",
    "%d-%m-%Y",
)
_BOOL_TRUE = frozenset({"true", "yes", "y", "1"})
_BOOL_FALSE = frozenset({"false", "no", "n", "0"})


def _detect_delimiter(data: str, explicit: str | None) -> str:
    if explicit:
        return "\t" if explicit == "\\t" else explicit
    first_line = next((ln for ln in data.splitlines() if ln.strip()), "")
    if "\t" in first_line and first_line.count("\t") >= first_line.count(","):
        return "\t"
    return ","


def _parse_rows(data: str, delimiter: str | None = None) -> tuple[list[str], list[dict[str, str]], str]:
    if not isinstance(data, str) or not data.strip():
        raise ValueError("'data' must be a non-empty CSV/TSV string")
    delim = _detect_delimiter(data, delimiter)
    reader = csv.DictReader(io.StringIO(data.strip()), delimiter=delim)
    if not reader.fieldnames:
        raise ValueError("Unable to parse header row from data")
    headers = [h.strip() for h in reader.fieldnames]
    rows: list[dict[str, str]] = []
    for raw in reader:
        row: dict[str, str] = {}
        for orig, clean in zip(reader.fieldnames, headers):
            val = raw.get(orig)
            row[clean] = "" if val is None else str(val)
        rows.append(row)
    return headers, rows, delim


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    return str(value).strip().lower() in _MISSING_TOKENS


def _parse_date_iso(text: str) -> str | None:
    s = text.strip()
    if not s:
        return None
    for fmt in _DATE_FORMATS:
        try:
            return dt.datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _infer_type(values: list[str]) -> str:
    non_empty = [v.strip() for v in values if not _is_missing(v)]
    if not non_empty:
        return "empty"
    if all(re.fullmatch(r"[+-]?\d+", v) for v in non_empty):
        return "int"
    try:
        for v in non_empty:
            float(v)
        return "float"
    except ValueError:
        pass
    if all(v.lower() in (_BOOL_TRUE | _BOOL_FALSE) for v in non_empty):
        return "bool"
    if all(_parse_date_iso(v) is not None for v in non_empty):
        return "date"
    return "string"


def _format_output(headers: list[str], rows: list[dict[str, Any]], fmt: str) -> str | list[dict[str, Any]]:
    if fmt == "json":
        return rows
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=headers, lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({h: r.get(h, "") for h in headers})
        return buf.getvalue().rstrip("\n")
    if fmt == "markdown":
        head = "| " + " | ".join(headers) + " |"
        sep = "| " + " | ".join("---" for _ in headers) + " |"
        body = [
            "| " + " | ".join(str(r.get(h, "")).replace("|", "\\|") for h in headers) + " |"
            for r in rows
        ]
        return "\n".join([head, sep, *body])
    raise ValueError(f"Unsupported output_format: {fmt}")


def _profile_table(args: dict[str, Any]) -> dict[str, Any]:
    headers, rows, delim = _parse_rows(args.get("data", ""), args.get("delimiter"))
    columns: list[dict[str, Any]] = []
    for col in headers:
        vals = [r[col] for r in rows]
        missing = sum(1 for v in vals if _is_missing(v))
        non_empty = [v.strip() for v in vals if not _is_missing(v)]
        inferred = _infer_type(vals)
        info: dict[str, Any] = {
            "name": col,
            "inferred_type": inferred,
            "missing_count": missing,
            "missing_ratio": round(missing / len(rows), 4) if rows else 0.0,
            "unique_count": len(set(non_empty)),
            "samples": non_empty[:3],
        }
        if inferred in {"int", "float"} and non_empty:
            nums = [float(v) for v in non_empty]
            info["numeric_stats"] = {
                "min": min(nums),
                "max": max(nums),
                "avg": round(statistics.fmean(nums), 4),
            }
        columns.append(info)
    return {
        "delimiter": "tab" if delim == "\t" else delim,
        "row_count": len(rows),
        "column_count": len(headers),
        "columns": columns,
    }


def _clean_table(args: dict[str, Any]) -> dict[str, Any]:
    headers, rows, _ = _parse_rows(args.get("data", ""), args.get("delimiter"))
    trim = bool(args.get("trim", True))
    dedup = bool(args.get("dedup", True))
    dedup_cols = args.get("dedup_columns") or headers
    fill_map = args.get("fill_missing") or {}
    coerce_map = args.get("type_coerce") or {}
    date_cols = set(args.get("normalize_dates") or [])
    out_fmt = str(args.get("output_format", "csv"))

    working: list[dict[str, Any]] = []
    for row in rows:
        item: dict[str, Any] = {}
        for col in headers:
            v = row[col]
            item[col] = v.strip() if trim else v
        working.append(item)

    removed_dups = 0
    if dedup:
        for c in dedup_cols:
            if c not in headers:
                raise ValueError(f"dedup_columns contains unknown column: {c}")
        seen: set[tuple[Any, ...]] = set()
        deduped: list[dict[str, Any]] = []
        for r in working:
            key = tuple(r[c] for c in dedup_cols)
            if key in seen:
                removed_dups += 1
                continue
            seen.add(key)
            deduped.append(r)
        working = deduped

    filled_cells = 0
    for col, strategy in fill_map.items():
        if col not in headers:
            continue
        non_missing = [r[col] for r in working if not _is_missing(r[col])]
        replacement: Any = strategy
        if strategy in {"mean", "median"} and non_missing:
            nums = [float(x) for x in non_missing]
            stat_val = statistics.fmean(nums) if strategy == "mean" else statistics.median(nums)
            replacement = round(stat_val, 4)
        elif strategy == "mode" and non_missing:
            replacement = Counter(non_missing).most_common(1)[0][0]
        for r in working:
            if _is_missing(r[col]):
                r[col] = replacement
                filled_cells += 1

    normalized_dates = 0
    for col in date_cols:
        if col not in headers:
            continue
        for r in working:
            if _is_missing(r[col]):
                continue
            iso = _parse_date_iso(str(r[col]))
            if iso:
                r[col] = iso
                normalized_dates += 1

    coerced_cells = 0
    for col, target in coerce_map.items():
        if col not in headers:
            continue
        for r in working:
            if _is_missing(r[col]):
                continue
            raw = str(r[col]).strip()
            if target == "int":
                r[col] = int(float(raw))
                coerced_cells += 1
            elif target == "float":
                r[col] = float(raw)
                coerced_cells += 1
            elif target == "bool":
                low = raw.lower()
                if low in _BOOL_TRUE:
                    r[col] = True
                elif low in _BOOL_FALSE:
                    r[col] = False
                else:
                    raise ValueError(f"Cannot coerce {raw!r} in column '{col}' to bool")
                coerced_cells += 1
            elif target == "str":
                r[col] = raw
                coerced_cells += 1
            else:
                raise ValueError(f"Unsupported coercion type '{target}' for column '{col}'")

    return {
        "input_rows": len(rows),
        "output_rows": len(working),
        "removed_duplicates": removed_dups,
        "filled_cells": filled_cells,
        "normalized_dates": normalized_dates,
        "coerced_cells": coerced_cells,
        "output_format": out_fmt,
        "output": _format_output(headers, working, out_fmt),
    }


def _aggregate(vals: list[str], agg: str) -> Any:
    if agg == "count":
        return len([v for v in vals if not _is_missing(v)])
    nums = [float(v) for v in vals if not _is_missing(v)]
    if not nums:
        return 0
    if agg == "sum":
        return round(sum(nums), 4)
    if agg == "avg":
        return round(statistics.fmean(nums), 4)
    if agg == "min":
        return min(nums)
    if agg == "max":
        return max(nums)
    raise ValueError(f"Unsupported aggregation: {agg}")


def _pivot_table(args: dict[str, Any]) -> dict[str, Any]:
    headers, rows, _ = _parse_rows(args.get("data", ""), args.get("delimiter"))
    index_col = str(args.get("index", ""))
    pivot_col = args.get("columns")
    value_col = str(args.get("values", ""))
    agg = str(args.get("agg", "sum"))
    out_fmt = str(args.get("output_format", "markdown"))

    if index_col not in headers:
        raise ValueError(f"Unknown index column: {index_col}")
    if value_col not in headers:
        raise ValueError(f"Unknown values column: {value_col}")
    if pivot_col is not None and pivot_col not in headers:
        raise ValueError(f"Unknown pivot column: {pivot_col}")

    if pivot_col is None:
        buckets: dict[str, list[str]] = defaultdict(list)
        for r in rows:
            buckets[r[index_col].strip()].append(r[value_col].strip())
        out_headers = [index_col, f"{agg}_{value_col}"]
        out_rows = [
            {index_col: k, f"{agg}_{value_col}": _aggregate(buckets[k], agg)}
            for k in sorted(buckets.keys())
        ]
    else:
        grid: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
        col_keys: set[str] = set()
        for r in rows:
            rk = r[index_col].strip()
            ck = r[pivot_col].strip()
            col_keys.add(ck)
            grid[rk][ck].append(r[value_col].strip())
        sorted_cols = sorted(col_keys)
        out_headers = [index_col, *sorted_cols]
        out_rows = []
        for rk in sorted(grid.keys()):
            row_obj: dict[str, Any] = {index_col: rk}
            for ck in sorted_cols:
                row_obj[ck] = _aggregate(grid[rk].get(ck, []), agg) if ck in grid[rk] else 0
            out_rows.append(row_obj)

    return {
        "index": index_col,
        "columns": pivot_col,
        "values": value_col,
        "agg": agg,
        "row_count": len(out_rows),
        "output_format": out_fmt,
        "output": _format_output(out_headers, out_rows, out_fmt),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a structured ok/result or ok/error envelope."""
    args = arguments if isinstance(arguments, dict) else {}
    dispatch = {
        "profile_table": _profile_table,
        "clean_table": _clean_table,
        "pivot_table": _pivot_table,
    }
    handler = dispatch.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        return {"ok": True, "result": handler(args)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="SuperAI csv-pivot-cleaner plugin CLI")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, args_obj)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
