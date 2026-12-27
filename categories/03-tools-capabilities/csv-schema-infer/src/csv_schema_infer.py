"""Pure-stdlib CSV/TSV dialect sniffer, semantic schema profiler, and JSON Schema/DDL emitter."""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import statistics
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-csv-schema-infer"

_INT_RE = re.compile(r"^[+-]?\d+$")
_FLOAT_RE = re.compile(r"^[+-]?(?:\d+\.\d+|\d+[eE][+-]?\d+|\d+\.\d+[eE][+-]?\d+)$")
_BOOL_TOKENS = frozenset({"true", "false", "yes", "no"})
_NULL_TOKENS = frozenset({"", "null", "none", "na", "n/a", "nan", "-"})
_DATE_RE = re.compile(r"^\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])$")
_ISO_DT_RE = re.compile(r"^\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?$")
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
_UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "sniff_dialect",
        "description": "Detect CSV/TSV delimiter, quotechar, line ending, header row, and row-width consistency.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "csv_text": {"type": "string"},
            },
            "required": ["csv_text"],
        },
    },
    {
        "name": "infer_schema",
        "description": "Infer semantic column types, null/cardinality/skew/outlier stats, and candidate primary keys.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "csv_text": {"type": "string"},
                "delimiter": {"type": "string"},
                "enum_max_cardinality": {"type": "integer"},
            },
            "required": ["csv_text"],
        },
    },
    {
        "name": "find_dirty_rows",
        "description": "Detect ragged rows, duplicate records, and minority type mismatches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "csv_text": {"type": "string"},
                "delimiter": {"type": "string"},
                "max_issues": {"type": "integer"},
            },
            "required": ["csv_text"],
        },
    },
    {
        "name": "emit_json_schema",
        "description": "Generate a JSON Schema Draft 2020-12 description for rows in a CSV/TSV file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "csv_text": {"type": "string"},
                "title": {"type": "string"},
                "delimiter": {"type": "string"},
            },
            "required": ["csv_text"],
        },
    },
    {
        "name": "emit_sql_ddl",
        "description": "Generate a SQL CREATE TABLE statement for postgres, mysql, or sqlite.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "csv_text": {"type": "string"},
                "table_name": {"type": "string"},
                "dialect": {"type": "string", "enum": ["postgres", "mysql", "sqlite"]},
                "delimiter": {"type": "string"},
            },
            "required": ["csv_text"],
        },
    },
]


def _detect_dialect(csv_text: str) -> dict[str, Any]:
    if not isinstance(csv_text, str) or not csv_text.strip():
        raise ValueError("csv_text must be a non-empty string")
    line_ending = "CRLF" if "\r\n" in csv_text else ("CR" if "\r" in csv_text else "LF")
    sample = "\n".join(csv_text.splitlines()[:20])
    delimiter = ","
    quotechar = '"'
    has_header = True
    try:
        sniffer = csv.Sniffer()
        dialect = sniffer.sniff(sample, delimiters=",\t;|")
        delimiter = dialect.delimiter
        quotechar = dialect.quotechar or '"'
        has_header = sniffer.has_header(sample)
    except csv.Error:
        counts = {d: sample.count(d) for d in (",", "\t", ";", "|")}
        delimiter = max(counts, key=lambda k: counts[k]) if max(counts.values()) > 0 else ","
    return {
        "delimiter": delimiter,
        "delimiter_name": {"\t": "tab", ",": "comma", ";": "semicolon", "|": "pipe"}.get(delimiter, delimiter),
        "quotechar": quotechar,
        "line_ending": line_ending,
        "has_header": has_header,
    }


def _read_rows(csv_text: str, delimiter: str | None = None) -> tuple[list[str], list[list[str]], dict[str, Any]]:
    info = _detect_dialect(csv_text)
    delim = delimiter if delimiter else info["delimiter"]
    info["delimiter"] = delim
    reader = csv.reader(io.StringIO(csv_text.strip("\r\n")), delimiter=delim, quotechar=info["quotechar"])
    all_rows = [r for r in reader if any(c.strip() for c in r)]
    if not all_rows:
        raise ValueError("No non-empty rows found in CSV/TSV")
    headers = [h.strip() or f"col_{i + 1}" for i, h in enumerate(all_rows[0])]
    return headers, all_rows[1:], info


def _classify_cell_type(raw: str) -> str:
    val = raw.strip()
    if val.lower() in _NULL_TOKENS:
        return "null"
    if val.lower() in _BOOL_TOKENS:
        return "boolean"
    if _INT_RE.match(val):
        return "integer"
    if _FLOAT_RE.match(val):
        return "float"
    if _UUID_RE.match(val):
        return "uuid"
    if _EMAIL_RE.match(val):
        return "email"
    if _ISO_DT_RE.match(val):
        return "iso_datetime"
    if _DATE_RE.match(val):
        return "date"
    return "string"


def _resolve_column_type(type_counts: Counter[str], values: list[str], enum_max_cardinality: int) -> str:
    non_null_counts = {k: v for k, v in type_counts.items() if k != "null"}
    if not non_null_counts:
        return "null"
    if set(non_null_counts.keys()) == {"integer", "float"}:
        return "float"
    total_nn = sum(non_null_counts.values())
    top_type, top_cnt = max(non_null_counts.items(), key=lambda kv: kv[1])
    if top_type == "string":
        unique_vals = set(v.strip() for v in values if v.strip().lower() not in _NULL_TOKENS)
        if 1 < len(unique_vals) <= enum_max_cardinality and total_nn >= len(unique_vals) * 2:
            return "enum"
    if top_cnt / total_nn >= 0.85:
        return top_type
    return "string"


def _numeric_stats(values: list[str]) -> dict[str, Any]:
    nums: list[float] = []
    for raw in values:
        s = raw.strip()
        if s.lower() in _NULL_TOKENS:
            continue
        try:
            nums.append(float(s))
        except ValueError:
            continue
    if not nums:
        return {}
    svals = sorted(nums)
    n = len(nums)
    mean = statistics.fmean(nums)
    pop_sd = math.sqrt(statistics.pvariance(nums))
    q1 = svals[int(0.25 * (n - 1))]
    q3 = svals[int(0.75 * (n - 1))]
    iqr = q3 - q1
    lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    outlier_count = sum(1 for x in nums if x < lo or x > hi)
    skew = 0.0
    if pop_sd > 0 and n >= 3:
        skew = round(sum((x - mean) ** 3 for x in nums) / n / (pop_sd ** 3), 4)
    return {
        "min": round(svals[0], 4),
        "max": round(svals[-1], 4),
        "mean": round(mean, 4),
        "stdev": round(pop_sd, 4),
        "skewness": skew,
        "outlier_count": outlier_count,
    }


def sniff_dialect(csv_text: str) -> dict[str, Any]:
    """Detect dialect details and row-width consistency."""
    headers, rows, info = _read_rows(csv_text)
    widths = Counter(len(r) for r in rows)
    ragged = sum(cnt for w, cnt in widths.items() if w != len(headers))
    return {
        **info,
        "header_count": len(headers),
        "headers": headers,
        "data_row_count": len(rows),
        "ragged_row_count": ragged,
        "consistent_widths": ragged == 0,
    }


def infer_schema(
    csv_text: str,
    delimiter: str | None = None,
    enum_max_cardinality: int = 10,
) -> dict[str, Any]:
    """Infer semantic types, nullability, cardinality, numeric skew/outliers, and candidate PKs."""
    headers, rows, info = _read_rows(csv_text, delimiter=delimiter)
    total = len(rows)
    columns_out: list[dict[str, Any]] = []
    candidate_pks: list[str] = []

    for col_idx, name in enumerate(headers):
        col_vals = [r[col_idx] if col_idx < len(r) else "" for r in rows]
        t_counts = Counter(_classify_cell_type(v) for v in col_vals)
        inferred = _resolve_column_type(t_counts, col_vals, enum_max_cardinality)
        null_count = t_counts.get("null", 0)
        non_null_vals = [v.strip() for v in col_vals if v.strip().lower() not in _NULL_TOKENS]
        unique_count = len(set(non_null_vals))
        max_len = max((len(v) for v in non_null_vals), default=0)

        col_entry: dict[str, Any] = {
            "name": name,
            "type": inferred,
            "nullable": null_count > 0,
            "null_count": null_count,
            "null_ratio": round(null_count / total, 4) if total else 0.0,
            "distinct_count": unique_count,
            "cardinality_ratio": round(unique_count / total, 4) if total else 0.0,
            "max_length": max_len,
            "observed_types": dict(t_counts),
            "samples": list(dict.fromkeys(non_null_vals))[:5],
        }
        if inferred == "enum":
            col_entry["enum_values"] = sorted(set(non_null_vals))
        if inferred in ("integer", "float"):
            col_entry["numeric_stats"] = _numeric_stats(col_vals)
        if total > 0 and null_count == 0 and unique_count == total and inferred in ("integer", "uuid", "string"):
            candidate_pks.append(name)
        columns_out.append(col_entry)

    return {
        "dialect": info["delimiter_name"],
        "row_count": total,
        "column_count": len(headers),
        "candidate_primary_keys": candidate_pks,
        "columns": columns_out,
    }


def find_dirty_rows(
    csv_text: str,
    delimiter: str | None = None,
    max_issues: int = 100,
) -> dict[str, Any]:
    """Flag ragged rows, duplicate rows, and cell-level type mismatches."""
    headers, rows, _ = _read_rows(csv_text, delimiter=delimiter)
    schema = infer_schema(csv_text, delimiter=delimiter)
    expected_types = [c["type"] for c in schema["columns"]]
    issues: list[dict[str, Any]] = []
    seen_rows: dict[tuple[str, ...], int] = {}
    dup_count = 0

    for row_idx, r in enumerate(rows, start=2):
        if len(r) != len(headers):
            if len(issues) < max_issues:
                issues.append({
                    "line": row_idx,
                    "kind": "ragged_row",
                    "expected_cols": len(headers),
                    "actual_cols": len(r),
                })
        sig = tuple(c.strip() for c in r)
        if sig in seen_rows:
            dup_count += 1
            if len(issues) < max_issues:
                issues.append({"line": row_idx, "kind": "duplicate_row", "first_seen_line": seen_rows[sig]})
        else:
            seen_rows[sig] = row_idx

        for col_idx, exp_t in enumerate(expected_types):
            if col_idx >= len(r) or exp_t in ("string", "enum", "null"):
                continue
            actual_t = _classify_cell_type(r[col_idx])
            if actual_t == "null" or actual_t == exp_t:
                continue
            if exp_t == "float" and actual_t == "integer":
                continue
            if len(issues) < max_issues:
                issues.append({
                    "line": row_idx,
                    "kind": "type_mismatch",
                    "column": headers[col_idx],
                    "expected": exp_t,
                    "actual": actual_t,
                    "value": r[col_idx],
                })

    return {
        "data_row_count": len(rows),
        "duplicate_row_count": dup_count,
        "issue_count": len(issues),
        "clean": len(issues) == 0,
        "issues": issues,
    }


def emit_json_schema(csv_text: str, title: str = "CsvRecord", delimiter: str | None = None) -> dict[str, Any]:
    """Emit a JSON Schema Draft 2020-12 object schema for CSV rows."""
    inferred = infer_schema(csv_text, delimiter=delimiter)
    properties: dict[str, Any] = {}
    required: list[str] = []
    for col in inferred["columns"]:
        ctype = col["type"]
        prop: dict[str, Any] = {}
        if ctype == "integer":
            prop["type"] = "integer"
        elif ctype == "float":
            prop["type"] = "number"
        elif ctype == "boolean":
            prop["type"] = "boolean"
        elif ctype == "enum":
            prop["type"] = "string"
            prop["enum"] = col.get("enum_values", [])
        elif ctype in ("date", "iso_datetime", "email", "uuid"):
            prop["type"] = "string"
            prop["format"] = "date-time" if ctype == "iso_datetime" else ctype
        else:
            prop["type"] = "string"
        if col["nullable"]:
            prop["type"] = [prop["type"], "null"]
        else:
            required.append(col["name"])
        properties[col["name"]] = prop

    schema_doc = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": title,
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }
    return {"title": title, "json_schema": schema_doc}


def _sql_type_for_dialect(ctype: str, max_len: int, dialect: str) -> str:
    if ctype == "integer":
        return "INTEGER" if dialect == "sqlite" else "BIGINT"
    if ctype == "float":
        return "REAL" if dialect == "sqlite" else "DOUBLE PRECISION" if dialect == "postgres" else "DOUBLE"
    if ctype == "boolean":
        return "INTEGER" if dialect == "sqlite" else "BOOLEAN"
    if ctype == "date":
        return "TEXT" if dialect == "sqlite" else "DATE"
    if ctype == "iso_datetime":
        return "TEXT" if dialect == "sqlite" else ("TIMESTAMPTZ" if dialect == "postgres" else "DATETIME")
    if ctype == "uuid" and dialect == "postgres":
        return "UUID"
    if dialect == "sqlite":
        return "TEXT"
    varchar_len = max(32, min(255, ((max_len + 15) // 16) * 16))
    return f"VARCHAR({varchar_len})" if max_len <= 255 else "TEXT"


def emit_sql_ddl(
    csv_text: str,
    table_name: str = "imported_data",
    dialect: str = "postgres",
    delimiter: str | None = None,
) -> dict[str, Any]:
    """Generate a SQL CREATE TABLE DDL statement from inferred CSV schema."""
    if dialect not in ("postgres", "mysql", "sqlite"):
        raise ValueError("dialect must be 'postgres', 'mysql', or 'sqlite'")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", table_name):
        raise ValueError(f"Invalid table_name: {table_name!r}")
    inferred = infer_schema(csv_text, delimiter=delimiter)
    q = "`" if dialect == "mysql" else '"'
    lines: list[str] = []
    for col in inferred["columns"]:
        stype = _sql_type_for_dialect(col["type"], col["max_length"], dialect)
        null_clause = "" if col["nullable"] else " NOT NULL"
        pk_note = " PRIMARY KEY" if inferred["candidate_primary_keys"] and col["name"] == inferred["candidate_primary_keys"][0] else ""
        lines.append(f"  {q}{col['name']}{q} {stype}{null_clause}{pk_note}")
    ddl = f"CREATE TABLE {q}{table_name}{q} (\n" + ",\n".join(lines) + "\n);"
    return {
        "table_name": table_name,
        "dialect": dialect,
        "candidate_primary_keys": inferred["candidate_primary_keys"],
        "ddl": ddl,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "sniff_dialect":
            res = sniff_dialect(csv_text=args["csv_text"])
        elif tool_name == "infer_schema":
            res = infer_schema(
                csv_text=args["csv_text"],
                delimiter=args.get("delimiter"),
                enum_max_cardinality=int(args.get("enum_max_cardinality", 10)),
            )
        elif tool_name == "find_dirty_rows":
            res = find_dirty_rows(
                csv_text=args["csv_text"],
                delimiter=args.get("delimiter"),
                max_issues=int(args.get("max_issues", 100)),
            )
        elif tool_name == "emit_json_schema":
            res = emit_json_schema(
                csv_text=args["csv_text"],
                title=str(args.get("title", "CsvRecord")),
                delimiter=args.get("delimiter"),
            )
        elif tool_name == "emit_sql_ddl":
            res = emit_sql_ddl(
                csv_text=args["csv_text"],
                table_name=str(args.get("table_name", "imported_data")),
                dialect=str(args.get("dialect", "postgres")),
                delimiter=args.get("delimiter"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="CSV dialect sniffer & schema inferer")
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
