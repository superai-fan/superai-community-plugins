"""Pure-stdlib in-memory SQLite-backed CSV/TSV query engine with strict read-only guards."""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sqlite3
import statistics
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-csv-sql-query"

_BLOCKED_KEYWORDS: frozenset[str] = frozenset({
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "REPLACE",
    "TRUNCATE", "ATTACH", "DETACH", "PRAGMA", "VACUUM", "REINDEX",
    "LOAD_EXTENSION", "ANALYZE", "BEGIN", "COMMIT", "ROLLBACK", "SAVEPOINT",
    "RELEASE",
})

_ALLOWED_AUTHORIZER_ACTIONS: frozenset[int] = frozenset({
    sqlite3.SQLITE_SELECT,
    sqlite3.SQLITE_READ,
    sqlite3.SQLITE_FUNCTION,
    getattr(sqlite3, "SQLITE_RECURSIVE", 33),
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "query_csv",
        "description": "Load CSV/TSV data into :memory: SQLite and run a read-only SQL query.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "csv_text": {"type": "string", "description": "Single table CSV/TSV loaded as table_name (default 'data')."},
                "tables": {"type": "object", "description": "Mapping of table_name -> CSV/TSV text."},
                "table_name": {"type": "string"},
                "sql": {"type": "string"},
                "delimiter": {"type": "string"},
                "output_format": {"type": "string", "enum": ["json", "markdown", "csv", "tsv"]},
                "max_rows": {"type": "integer"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "profile_table",
        "description": "Infer column types and compute profiling statistics for CSV/TSV data.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "csv_text": {"type": "string"},
                "delimiter": {"type": "string"},
                "top_k": {"type": "integer"},
            },
            "required": ["csv_text"],
        },
    },
    {
        "name": "convert_tabular",
        "description": "Convert CSV/TSV data into json, markdown, csv, or tsv format.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "csv_text": {"type": "string"},
                "delimiter": {"type": "string"},
                "output_format": {"type": "string", "enum": ["json", "markdown", "csv", "tsv"]},
                "limit": {"type": "integer"},
            },
            "required": ["csv_text", "output_format"],
        },
    },
    {
        "name": "check_sql_safety",
        "description": "Check whether a SQL query satisfies the strict read-only guardrail.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "join_tables",
        "description": "Join two CSV/TSV tables on a key column using in-memory SQLite.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "left_csv": {"type": "string"},
                "right_csv": {"type": "string"},
                "on": {"type": "string"},
                "join_type": {"type": "string", "enum": ["inner", "left", "cross"]},
                "delimiter": {"type": "string"},
                "output_format": {"type": "string", "enum": ["json", "markdown", "csv", "tsv"]},
            },
            "required": ["left_csv", "right_csv"],
        },
    },
]


def _quote_ident(name: str) -> str:
    if not name or "\x00" in name:
        raise ValueError(f"Invalid identifier: {name!r}")
    return '"' + name.replace('"', '""') + '"'


def _strip_comments_and_strings(sql: str) -> str:
    out: list[str] = []
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if sql.startswith("--", i):
            nl = sql.find("\n", i)
            i = n if nl == -1 else nl + 1
            out.append(" ")
            continue
        if sql.startswith("/*", i):
            end = sql.find("*/", i + 2)
            i = n if end == -1 else end + 2
            out.append(" ")
            continue
        if ch in ("'", '"'):
            quote = ch
            i += 1
            while i < n:
                if sql[i] == quote:
                    if i + 1 < n and sql[i + 1] == quote:
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            out.append(" ")
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def check_sql_safety(sql: str) -> dict[str, Any]:
    """Validate that sql is a single read-only SELECT/WITH statement."""
    if not isinstance(sql, str) or not sql.strip():
        return {"safe": False, "reason": "SQL query must be a non-empty string", "blocked_tokens": []}
    cleaned = _strip_comments_and_strings(sql).strip()
    if not cleaned:
        return {"safe": False, "reason": "SQL contains no executable tokens", "blocked_tokens": []}
    trimmed = cleaned[:-1].strip() if cleaned.endswith(";") else cleaned
    if ";" in trimmed:
        return {"safe": False, "reason": "Multiple SQL statements are blocked", "blocked_tokens": [";"]}
    words = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", trimmed.upper())
    if not words:
        return {"safe": False, "reason": "Could not parse SQL statement", "blocked_tokens": []}
    if words[0] not in ("SELECT", "WITH", "VALUES"):
        return {"safe": False, "reason": f"Only SELECT/WITH/VALUES queries are allowed (got {words[0]})", "blocked_tokens": [words[0]]}
    blocked = sorted({w for w in words if w in _BLOCKED_KEYWORDS})
    if blocked:
        return {"safe": False, "reason": f"Blocked write/admin keyword(s): {', '.join(blocked)}", "blocked_tokens": blocked}
    return {"safe": True, "reason": "Read-only query permitted", "statement_type": words[0], "blocked_tokens": []}


def _detect_delimiter(text: str) -> str:
    sample = "\n".join(text.splitlines()[:10])
    if "\t" in sample and sample.count("\t") >= sample.count(","):
        return "\t"
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|")
        return dialect.delimiter
    except csv.Error:
        return ","


def _parse_tabular(csv_text: str, delimiter: str | None = None) -> tuple[list[str], list[list[str]], str]:
    if not isinstance(csv_text, str) or not csv_text.strip():
        raise ValueError("csv_text must be a non-empty string")
    delim = delimiter if delimiter else _detect_delimiter(csv_text)
    reader = csv.reader(io.StringIO(csv_text.strip("\r\n")), delimiter=delim)
    raw_rows = list(reader)
    if not raw_rows:
        raise ValueError("No rows found in CSV/TSV input")
    headers = [h.strip() or f"col_{i + 1}" for i, h in enumerate(raw_rows[0])]
    # Deduplicate headers safely
    seen: dict[str, int] = {}
    unique_headers: list[str] = []
    for h in headers:
        if h in seen:
            seen[h] += 1
            unique_headers.append(f"{h}_{seen[h]}")
        else:
            seen[h] = 0
            unique_headers.append(h)
    width = len(unique_headers)
    data_rows: list[list[str]] = []
    for r in raw_rows[1:]:
        if not any(cell.strip() for cell in r):
            continue
        padded = r[:width] + [""] * max(0, width - len(r))
        data_rows.append(padded)
    return unique_headers, data_rows, delim


def _infer_cell(raw: str) -> tuple[str, Any]:
    val = raw.strip()
    if val == "" or val.lower() in ("null", "none", "na", "n/a"):
        return "NULL", None
    if re.fullmatch(r"[+-]?\d+", val):
        return "INTEGER", int(val)
    if re.fullmatch(r"[+-]?(?:\d+\.\d+|\d+[eE][+-]?\d+|\d+\.\d+[eE][+-]?\d+)", val):
        return "REAL", float(val)
    return "TEXT", val


def _infer_schema(headers: list[str], rows: list[list[str]]) -> tuple[list[str], list[list[Any]]]:
    col_types: list[set[str]] = [set() for _ in headers]
    typed_rows: list[list[Any]] = []
    for r in rows:
        t_row: list[Any] = []
        for idx, cell in enumerate(r):
            ctype, parsed = _infer_cell(cell)
            if ctype != "NULL":
                col_types[idx].add(ctype)
            t_row.append(parsed)
        typed_rows.append(t_row)

    sql_types: list[str] = []
    for tset in col_types:
        if not tset or "TEXT" in tset:
            sql_types.append("TEXT")
        elif "REAL" in tset:
            sql_types.append("REAL")
        else:
            sql_types.append("INTEGER")

    # Normalize integers to floats for REAL columns or strings for TEXT columns
    normalized_rows: list[list[Any]] = []
    for r in typed_rows:
        norm: list[Any] = []
        for idx, val in enumerate(r):
            if val is None:
                norm.append(None)
            elif sql_types[idx] == "TEXT":
                norm.append(str(rows[len(normalized_rows)][idx]))
            elif sql_types[idx] == "REAL":
                norm.append(float(val))
            else:
                norm.append(int(val))
        normalized_rows.append(norm)
    return sql_types, normalized_rows


def _readonly_authorizer(action: int, arg1: Any, arg2: Any, db_name: Any, trigger: Any) -> int:
    if action in _ALLOWED_AUTHORIZER_ACTIONS:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def _load_tables(conn: sqlite3.Connection, tables_map: dict[str, str], delimiter: str | None) -> dict[str, dict[str, Any]]:
    metadata: dict[str, dict[str, Any]] = {}
    for tname, csv_text in tables_map.items():
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", tname):
            raise ValueError(f"Invalid table name {tname!r}: use letters, digits, underscores")
        headers, rows, delim = _parse_tabular(csv_text, delimiter=delimiter)
        sql_types, typed_rows = _infer_schema(headers, rows)
        cols_ddl = ", ".join(f"{_quote_ident(h)} {t}" for h, t in zip(headers, sql_types))
        conn.execute(f"CREATE TABLE {_quote_ident(tname)} ({cols_ddl})")
        if typed_rows:
            placeholders = ", ".join("?" for _ in headers)
            conn.executemany(
                f"INSERT INTO {_quote_ident(tname)} VALUES ({placeholders})",
                typed_rows,
            )
        metadata[tname] = {
            "columns": [{"name": h, "type": t} for h, t in zip(headers, sql_types)],
            "row_count": len(typed_rows),
            "delimiter": delim,
        }
    return metadata


def _format_results(columns: list[str], rows: list[list[Any]], output_format: str) -> str:
    if output_format == "json":
        objs = [dict(zip(columns, r)) for r in rows]
        return json.dumps(objs, ensure_ascii=False, indent=2)
    if output_format in ("csv", "tsv"):
        sep = "\t" if output_format == "tsv" else ","
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=sep, lineterminator="\n")
        writer.writerow(columns)
        for r in rows:
            writer.writerow(["" if v is None else v for v in r])
        return buf.getvalue()
    if output_format == "markdown":
        def esc(val: Any) -> str:
            return "" if val is None else str(val).replace("|", "\\|").replace("\n", " ")

        header = "| " + " | ".join(esc(c) for c in columns) + " |"
        rule = "| " + " | ".join("---" for _ in columns) + " |"
        body = ["| " + " | ".join(esc(v) for v in r) + " |" for r in rows]
        return "\n".join([header, rule] + body)
    raise ValueError(f"Unsupported output_format: {output_format!r}")


def query_csv(
    sql: str,
    csv_text: str | None = None,
    tables: dict[str, str] | None = None,
    table_name: str = "data",
    delimiter: str | None = None,
    output_format: str = "json",
    max_rows: int = 500,
) -> dict[str, Any]:
    """Execute a safe read-only SQL query over one or more CSV/TSV strings in :memory: SQLite."""
    safety = check_sql_safety(sql)
    if not safety["safe"]:
        raise ValueError(f"SQL rejected by read-only guard: {safety['reason']}")
    if max_rows < 1 or max_rows > 5000:
        raise ValueError("max_rows must be between 1 and 5000")
    if output_format not in ("json", "markdown", "csv", "tsv"):
        raise ValueError("output_format must be json, markdown, csv, or tsv")

    table_inputs: dict[str, str] = {}
    if isinstance(tables, dict) and tables:
        table_inputs = {str(k): str(v) for k, v in tables.items()}
    elif csv_text is not None:
        table_inputs = {table_name: csv_text}
    else:
        raise ValueError("Provide either 'csv_text' or 'tables'")

    conn = sqlite3.Connection(":memory:")
    try:
        loaded = _load_tables(conn, table_inputs, delimiter=delimiter)
        conn.set_authorizer(_readonly_authorizer)
        cur = conn.execute(sql)
        columns = [desc[0] for desc in (cur.description or [])]
        fetched = cur.fetchmany(max_rows + 1)
        truncated = len(fetched) > max_rows
        rows = [list(r) for r in fetched[:max_rows]]
    except sqlite3.Error as exc:
        raise ValueError(f"SQLite execution error: {exc}") from exc
    finally:
        conn.close()

    return {
        "tables": loaded,
        "columns": columns,
        "row_count": len(rows),
        "truncated": truncated,
        "rows": rows,
        "records": [dict(zip(columns, r)) for r in rows],
        "output_format": output_format,
        "formatted": _format_results(columns, rows, output_format),
    }


def profile_table(csv_text: str, delimiter: str | None = None, top_k: int = 5) -> dict[str, Any]:
    """Infer schema and compute column profiling statistics for CSV/TSV input."""
    if top_k < 1 or top_k > 25:
        raise ValueError("top_k must be between 1 and 25")
    headers, rows, delim = _parse_tabular(csv_text, delimiter=delimiter)
    sql_types, typed_rows = _infer_schema(headers, rows)
    total = len(typed_rows)
    profiles: list[dict[str, Any]] = []
    for idx, (col, ctype) in enumerate(zip(headers, sql_types)):
        vals = [r[idx] for r in typed_rows]
        non_null = [v for v in vals if v is not None]
        null_count = total - len(non_null)
        distinct_count = len(set(non_null))
        counter = Counter(non_null)
        entry: dict[str, Any] = {
            "column": col,
            "inferred_type": ctype,
            "null_count": null_count,
            "null_ratio": round(null_count / total, 4) if total else 0.0,
            "distinct_count": distinct_count,
            "top_values": [{"value": v, "count": c} for v, c in counter.most_common(top_k)],
        }
        if ctype in ("INTEGER", "REAL") and non_null:
            nums = [float(v) for v in non_null]
            entry["min"] = min(nums)
            entry["max"] = max(nums)
            entry["mean"] = round(statistics.fmean(nums), 4)
        profiles.append(entry)
    return {"delimiter": delim, "row_count": total, "column_count": len(headers), "columns": profiles}


def convert_tabular(
    csv_text: str,
    output_format: str,
    delimiter: str | None = None,
    limit: int | None = None,
) -> dict[str, Any]:
    """Convert CSV/TSV text into json, markdown, csv, or tsv."""
    if output_format not in ("json", "markdown", "csv", "tsv"):
        raise ValueError("output_format must be json, markdown, csv, or tsv")
    headers, rows, delim = _parse_tabular(csv_text, delimiter=delimiter)
    _, typed_rows = _infer_schema(headers, rows)
    if limit is not None:
        if limit < 0:
            raise ValueError("limit must be >= 0")
        typed_rows = typed_rows[:limit]
    return {
        "source_delimiter": delim,
        "output_format": output_format,
        "row_count": len(typed_rows),
        "columns": headers,
        "formatted": _format_results(headers, typed_rows, output_format),
    }


def join_tables(
    left_csv: str,
    right_csv: str,
    on: str | None = None,
    join_type: str = "inner",
    delimiter: str | None = None,
    output_format: str = "json",
) -> dict[str, Any]:
    """Join two CSV/TSV tables in :memory: SQLite."""
    if join_type not in ("inner", "left", "cross"):
        raise ValueError("join_type must be inner, left, or cross")
    if join_type != "cross" and not on:
        raise ValueError("Column 'on' is required for inner and left joins")
    if join_type == "cross":
        sql = "SELECT * FROM left_tbl CROSS JOIN right_tbl"
    else:
        col_q = _quote_ident(on)  # type: ignore[arg-type]
        kw = "INNER JOIN" if join_type == "inner" else "LEFT JOIN"
        sql = f"SELECT * FROM left_tbl {kw} right_tbl ON left_tbl.{col_q} = right_tbl.{col_q}"
    return query_csv(
        sql=sql,
        tables={"left_tbl": left_csv, "right_tbl": right_csv},
        delimiter=delimiter,
        output_format=output_format,
    )


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "query_csv":
            res = query_csv(
                sql=args["sql"],
                csv_text=args.get("csv_text"),
                tables=args.get("tables"),
                table_name=str(args.get("table_name", "data")),
                delimiter=args.get("delimiter"),
                output_format=str(args.get("output_format", "json")),
                max_rows=int(args.get("max_rows", 500)),
            )
        elif tool_name == "profile_table":
            res = profile_table(
                csv_text=args["csv_text"],
                delimiter=args.get("delimiter"),
                top_k=int(args.get("top_k", 5)),
            )
        elif tool_name == "convert_tabular":
            res = convert_tabular(
                csv_text=args["csv_text"],
                output_format=str(args["output_format"]),
                delimiter=args.get("delimiter"),
                limit=int(args["limit"]) if args.get("limit") is not None else None,
            )
        elif tool_name == "check_sql_safety":
            res = check_sql_safety(sql=args["sql"])
        elif tool_name == "join_tables":
            res = join_tables(
                left_csv=args["left_csv"],
                right_csv=args["right_csv"],
                on=args.get("on"),
                join_type=str(args.get("join_type", "inner")),
                delimiter=args.get("delimiter"),
                output_format=str(args.get("output_format", "json")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="In-memory SQLite CSV/TSV query engine")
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
