"""Offline SQL schema and query type-safety linter (superai-sql-type-safety)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sql-type-safety"

_SEVERITY_WEIGHTS = {"high": 18, "medium": 10, "low": 5}
_MONEY_COLS = ("amount", "price", "balance", "total", "fee", "cost", "revenue", "salary", "tax", "refund")
_FLOAT_TYPES = frozenset({"FLOAT", "DOUBLE", "REAL", "FLOAT4", "FLOAT8", "DOUBLE PRECISION"})
_NARROW_VARCHAR_MINS = {"email": 254, "url": 512, "uri": 512, "slug": 64, "code": 32, "phone": 32}

_TABLE_START_RE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?P<table>[A-Za-z0-9_.\"`]+)\s*\(",
    re.IGNORECASE,
)
_COL_RE = re.compile(
    r"^(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s+(?P<type>[A-Za-z]+(?:\s+PRECISION|\s+WITHOUT\s+TIME\s+ZONE|\s+WITH\s+TIME\s+ZONE)?(?:\s*\(\s*\d+(?:\s*,\s*\d+)?\s*\))?)(?P<rest>.*)$",
    re.IGNORECASE,
)
_JOIN_RE = re.compile(
    r"(?:FROM|JOIN)\s+(?P<table>[A-Za-z0-9_.\"`]+)(?:\s+(?:AS\s+)?(?P<alias>[A-Za-z_][A-Za-z0-9_]*))?",
    re.IGNORECASE,
)
_ON_EQ_RE = re.compile(
    r"\b([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)\s*=\s*([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)",
)
_SQL_KEYWORDS = frozenset({"ON", "WHERE", "INNER", "LEFT", "RIGHT", "FULL", "CROSS", "JOIN", "GROUP", "ORDER", "SET", "USING"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_schema_types",
        "description": "Audit CREATE TABLE DDL for TS001-TS006 column type safety issues.",
        "inputSchema": {
            "type": "object",
            "properties": {"ddl": {"type": "string"}},
            "required": ["ddl"],
        },
    },
    {
        "name": "check_join_type_safety",
        "description": "Detect TS007 implicit join-key type mismatches across SQL queries and DDL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ddl": {"type": "string"},
                "queries": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["ddl", "queries"],
        },
    },
    {
        "name": "extract_column_catalog",
        "description": "Parse normalized table, column, and SQL type metadata from DDL.",
        "inputSchema": {
            "type": "object",
            "properties": {"ddl": {"type": "string"}},
            "required": ["ddl"],
        },
    },
    {
        "name": "suggest_type_upgrades",
        "description": "Generate ALTER TABLE upgrade statements for risky column types.",
        "inputSchema": {
            "type": "object",
            "properties": {"ddl": {"type": "string"}},
            "required": ["ddl"],
        },
    },
    {
        "name": "score_schema_precision",
        "description": "Compute precision hygiene score and rule counts across tables.",
        "inputSchema": {
            "type": "object",
            "properties": {"ddl": {"type": "string"}},
            "required": ["ddl"],
        },
    },
]


def _extract_tables(ddl: str) -> dict[str, list[dict[str, Any]]]:
    if not isinstance(ddl, str):
        raise ValueError("ddl must be a string")
    tables: dict[str, list[dict[str, Any]]] = {}
    pos = 0
    while True:
        match = _TABLE_START_RE.search(ddl, pos)
        if not match:
            break
        table_name = match.group("table").strip('"`').lower().split(".")[-1]
        start = match.end()
        depth = 1
        idx = start
        while idx < len(ddl) and depth > 0:
            if ddl[idx] == "(":
                depth += 1
            elif ddl[idx] == ")":
                depth -= 1
            idx += 1
        body = ddl[start:idx - 1]
        pos = idx
        cols: list[dict[str, Any]] = []
        pk_cols: set[str] = set()
        parts = _split_top_level_commas(body)
        for part in parts:
            stripped = part.strip()
            if not stripped:
                continue
            upper = stripped.upper()
            if upper.startswith(("PRIMARY KEY", "CONSTRAINT", "UNIQUE", "FOREIGN KEY", "CHECK", "INDEX", "KEY ")):
                pk_m = re.search(r"PRIMARY\s+KEY\s*\(([^)]+)\)", stripped, re.IGNORECASE)
                if pk_m:
                    for col_name in pk_m.group(1).split(","):
                        pk_cols.add(col_name.strip('"` ').lower())
                continue
            cm = _COL_RE.match(stripped)
            if not cm:
                continue
            col_name = cm.group("name").lower()
            raw_type = re.sub(r"\s+", " ", cm.group("type").strip().upper())
            rest = cm.group("rest").upper()
            base_type = raw_type.split("(", 1)[0].strip()
            len_match = re.search(r"\((\d+)", raw_type)
            length = int(len_match.group(1)) if len_match else None
            is_pk = "PRIMARY KEY" in rest
            if is_pk:
                pk_cols.add(col_name)
            cols.append({
                "name": col_name,
                "raw_type": raw_type,
                "base_type": base_type,
                "length": length,
                "not_null": "NOT NULL" in rest or is_pk,
                "is_primary_key": is_pk,
            })
        for col in cols:
            if col["name"] in pk_cols:
                col["is_primary_key"] = True
                col["not_null"] = True
        tables[table_name] = cols
    return tables


def _split_top_level_commas(text: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    if buf:
        parts.append("".join(buf))
    return parts


def _type_family(base_type: str) -> str:
    if base_type in {"INT", "INTEGER", "INT4", "SMALLINT", "TINYINT", "MEDIUMINT"}:
        return "int32"
    if base_type in {"BIGINT", "INT8"}:
        return "int64"
    if base_type in _FLOAT_TYPES:
        return "float"
    if base_type in {"DECIMAL", "NUMERIC"}:
        return "decimal"
    if base_type in {"VARCHAR", "CHAR", "TEXT", "CHARACTER"}:
        return "string"
    if base_type == "UUID":
        return "uuid"
    if "TIMESTAMP" in base_type or base_type == "DATETIME":
        return "timestamp"
    return base_type.lower()


def _make_finding(
    rule: str,
    severity: str,
    table: str,
    column: str,
    message: str,
    upgrade_type: str = "",
) -> dict[str, Any]:
    return {
        "rule": rule,
        "severity": severity,
        "table": table,
        "column": column,
        "message": message,
        "upgrade_type": upgrade_type,
    }


def lint_schema_types(ddl: str) -> dict[str, Any]:
    tables = _extract_tables(ddl)
    findings: list[dict[str, Any]] = []
    for table, cols in sorted(tables.items()):
        for col in cols:
            name = col["name"]
            base = col["base_type"]
            raw = col["raw_type"]
            length = col["length"]
            if base in _FLOAT_TYPES and any(tok in name for tok in _MONEY_COLS):
                findings.append(_make_finding(
                    "TS001", "high", table, name,
                    f"Monetary column '{table}.{name}' uses approximate {raw}.",
                    upgrade_type="NUMERIC(18, 4)",
                ))
            if base in {"INT", "INTEGER", "INT4"} and (col["is_primary_key"] or name == "id" or name.endswith("_id")):
                findings.append(_make_finding(
                    "TS002", "medium", table, name,
                    f"Identifier '{table}.{name}' uses 32-bit {raw} with overflow risk.",
                    upgrade_type="BIGINT",
                ))
            if base in {"TIMESTAMP", "DATETIME"} and "WITH TIME ZONE" not in raw:
                findings.append(_make_finding(
                    "TS003", "medium", table, name,
                    f"Column '{table}.{name}' uses timezone-naive {raw}.",
                    upgrade_type="TIMESTAMPTZ",
                ))
            if base == "VARCHAR" and length is not None:
                for col_hint, min_len in _NARROW_VARCHAR_MINS.items():
                    if col_hint in name and length < min_len:
                        findings.append(_make_finding(
                            "TS004", "low", table, name,
                            f"Column '{table}.{name}' is VARCHAR({length}), narrower than recommended {min_len}.",
                            upgrade_type=f"VARCHAR({min_len})",
                        ))
                        break
            if (name.endswith("_id") or name.startswith("is_")) and not col["not_null"]:
                findings.append(_make_finding(
                    "TS005", "low", table, name,
                    f"Key/flag column '{table}.{name}' allows NULL values.",
                    upgrade_type=f"{raw} NOT NULL",
                ))
            if base == "CHAR" and (length or 0) > 8:
                findings.append(_make_finding(
                    "TS006", "low", table, name,
                    f"Column '{table}.{name}' uses fixed-width {raw} padding.",
                    upgrade_type=f"VARCHAR({length})",
                ))
            elif base == "TEXT" and col["is_primary_key"]:
                findings.append(_make_finding(
                    "TS006", "medium", table, name,
                    f"Primary key '{table}.{name}' uses unbounded TEXT type.",
                    upgrade_type="UUID",
                ))
    penalty = sum(_SEVERITY_WEIGHTS.get(f["severity"], 5) for f in findings)
    score = max(0, 100 - penalty)
    by_rule: dict[str, int] = {}
    for f in findings:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    return {
        "table_count": len(tables),
        "finding_count": len(findings),
        "score": score,
        "by_rule": by_rule,
        "findings": findings,
    }


def check_join_type_safety(ddl: str, queries: list[str]) -> dict[str, Any]:
    tables = _extract_tables(ddl)
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    col_types: dict[str, dict[str, str]] = {
        tbl: {c["name"]: c["raw_type"] for c in cols} for tbl, cols in tables.items()
    }
    mismatches: list[dict[str, Any]] = []
    for idx, sql in enumerate(queries, start=1):
        alias_map: dict[str, str] = {}
        for m in _JOIN_RE.finditer(sql):
            tbl = m.group("table").strip('"`').lower().split(".")[-1]
            alias = m.group("alias")
            alias_map[tbl] = tbl
            if alias and alias.upper() not in _SQL_KEYWORDS:
                alias_map[alias.lower()] = tbl
        for left_ref, left_col, right_ref, right_col in _ON_EQ_RE.findall(sql):
            lt = alias_map.get(left_ref.lower(), left_ref.lower())
            rt = alias_map.get(right_ref.lower(), right_ref.lower())
            lc = left_col.lower()
            rc = right_col.lower()
            l_raw = col_types.get(lt, {}).get(lc)
            r_raw = col_types.get(rt, {}).get(rc)
            if not l_raw or not r_raw:
                continue
            lf = _type_family(l_raw.split("(", 1)[0].strip())
            rf = _type_family(r_raw.split("(", 1)[0].strip())
            if lf != rf:
                severity = "medium" if {lf, rf} == {"int32", "int64"} else "high"
                mismatches.append({
                    "rule": "TS007",
                    "severity": severity,
                    "query_index": idx,
                    "left": f"{lt}.{lc} ({l_raw})",
                    "right": f"{rt}.{rc} ({r_raw})",
                    "message": f"Implicit join cast between {lf} and {rf} on {lt}.{lc} = {rt}.{rc}.",
                })
    return {
        "query_count": len(queries),
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
    }


def extract_column_catalog(ddl: str) -> dict[str, Any]:
    tables = _extract_tables(ddl)
    return {"table_count": len(tables), "tables": tables}


def suggest_type_upgrades(ddl: str) -> dict[str, Any]:
    report = lint_schema_types(ddl)
    statements: list[str] = []
    for f in report["findings"]:
        if f["upgrade_type"]:
            statements.append(
                f"ALTER TABLE {f['table']} ALTER COLUMN {f['column']} TYPE {f['upgrade_type']};"
            )
    return {
        "score": report["score"],
        "action_count": len(statements),
        "alter_sql": "\n".join(statements),
        "actions": statements,
    }


def score_schema_precision(ddl: str) -> dict[str, Any]:
    report = lint_schema_types(ddl)
    by_sev = {"high": 0, "medium": 0, "low": 0}
    for f in report["findings"]:
        by_sev[f["severity"]] = by_sev.get(f["severity"], 0) + 1
    grade = "A" if report["score"] >= 90 else ("B" if report["score"] >= 75 else ("C" if report["score"] >= 55 else "D"))
    return {
        "table_count": report["table_count"],
        "score": report["score"],
        "grade": grade,
        "by_severity": by_sev,
        "by_rule": report["by_rule"],
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "lint_schema_types":
            result = lint_schema_types(ddl=params["ddl"])
        elif name == "check_join_type_safety":
            result = check_join_type_safety(ddl=params["ddl"], queries=params["queries"])
        elif name == "extract_column_catalog":
            result = extract_column_catalog(ddl=params["ddl"])
        elif name == "suggest_type_upgrades":
            result = suggest_type_upgrades(ddl=params["ddl"])
        elif name == "score_schema_precision":
            result = score_schema_precision(ddl=params["ddl"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SQL Type Safety Linter CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as err:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {err}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
