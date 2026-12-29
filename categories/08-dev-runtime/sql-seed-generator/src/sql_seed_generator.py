"""Pure-stdlib deterministic SQL fixture and INSERT generator from CREATE TABLE DDL."""

from __future__ import annotations

import argparse
import datetime
import json
import random
import re
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-sql-seed-generator"

_CREATE_TBL_RE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([`\"\[]?[A-Za-z_][A-Za-z0-9_.]*[`\"\]]?)\s*\(",
    re.IGNORECASE,
)
_INLINE_REF_RE = re.compile(
    r"\bREFERENCES\s+([`\"\[]?[A-Za-z_][A-Za-z0-9_.]*[`\"\]]?)\s*\(([^)]+)\)",
    re.IGNORECASE,
)
_TBL_FK_RE = re.compile(
    r"FOREIGN\s+KEY\s*\(([^)]+)\)\s*REFERENCES\s+([`\"\[]?[A-Za-z_][A-Za-z0-9_.]*[`\"\]]?)\s*\(([^)]+)\)",
    re.IGNORECASE,
)
_TBL_PK_RE = re.compile(r"PRIMARY\s+KEY\s*\(([^)]+)\)", re.IGNORECASE)
_TBL_UQ_RE = re.compile(r"UNIQUE\s*(?:KEY|INDEX)?\s*(?:\w+\s*)?\(([^)]+)\)", re.IGNORECASE)
_CHECK_IN_RE = re.compile(r"CHECK\s*\(\s*([`\"\[]?\w+[`\"\]]?)\s+IN\s*\(([^)]+)\)\s*\)", re.IGNORECASE)
_ENUM_RE = re.compile(r"\bENUM\s*\(([^)]+)\)", re.IGNORECASE)
_LEN_RE = re.compile(r"\(\s*(\d+)(?:\s*,\s*(\d+))?\s*\)")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_ddl",
        "description": "Parse CREATE TABLE DDL statements into tables, columns, PK, FK, UNIQUE, CHECK, and ENUM specs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ddl": {"type": "string", "description": "SQL DDL containing one or more CREATE TABLE statements."},
            },
            "required": ["ddl"],
        },
    },
    {
        "name": "order_tables",
        "description": "Topologically sort tables parent-before-child based on foreign keys and detect FK cycles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ddl": {"type": "string"},
            },
            "required": ["ddl"],
        },
    },
    {
        "name": "generate_inserts",
        "description": "Generate reproducible SQL INSERT INTO statements honoring FK/UNIQUE/CHECK/ENUM constraints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ddl": {"type": "string"},
                "rows_per_table": {"type": "integer"},
                "seed": {"type": "integer"},
                "include_boundary": {"type": "boolean"},
            },
            "required": ["ddl"],
        },
    },
    {
        "name": "generate_json_fixtures",
        "description": "Generate deterministic fixture rows as structured JSON ordered parent-before-child.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ddl": {"type": "string"},
                "rows_per_table": {"type": "integer"},
                "seed": {"type": "integer"},
            },
            "required": ["ddl"],
        },
    },
    {
        "name": "generate_boundary_cases",
        "description": "Generate explicit edge-case rows (NULLs, empty/max strings, zero, enum extremes) per table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ddl": {"type": "string"},
            },
            "required": ["ddl"],
        },
    },
]


def _clean_ident(raw: str) -> str:
    return raw.strip().strip('`"[]').split(".")[-1]


def _split_top_level(text: str) -> list[str]:
    items: list[str] = []
    depth = 0
    in_quote: str | None = None
    buf: list[str] = []
    for ch in text:
        if in_quote:
            buf.append(ch)
            if ch == in_quote:
                in_quote = None
            continue
        if ch in ("'", '"'):
            in_quote = ch
            buf.append(ch)
        elif ch == "(":
            depth += 1
            buf.append(ch)
        elif ch == ")":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == "," and depth == 0:
            part = "".join(buf).strip()
            if part:
                items.append(part)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        items.append(tail)
    return items


def _extract_quoted_values(raw: str) -> list[str]:
    return [tok.strip().strip("'\"") for tok in raw.split(",") if tok.strip()]


def _extract_body(ddl: str, open_paren_idx: int) -> str:
    depth = 0
    in_quote: str | None = None
    for idx in range(open_paren_idx, len(ddl)):
        ch = ddl[idx]
        if in_quote:
            if ch == in_quote:
                in_quote = None
            continue
        if ch in ("'", '"'):
            in_quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return ddl[open_paren_idx + 1 : idx]
    raise ValueError("Unbalanced parentheses in CREATE TABLE statement")


def _parse_single_table(name: str, body: str) -> dict[str, Any]:
    columns: list[dict[str, Any]] = []
    col_map: dict[str, dict[str, Any]] = {}
    foreign_keys: list[dict[str, str]] = []
    pk_cols: list[str] = []
    unique_cols: set[str] = set()

    for part in _split_top_level(body):
        up = part.upper().lstrip()
        if up.startswith(("CONSTRAINT ", "FOREIGN KEY", "PRIMARY KEY", "UNIQUE ", "UNIQUE(", "CHECK ", "CHECK(")):
            fkm = _TBL_FK_RE.search(part)
            if fkm:
                local_c = _clean_ident(fkm.group(1).split(",")[0])
                ref_t = _clean_ident(fkm.group(2))
                ref_c = _clean_ident(fkm.group(3).split(",")[0])
                foreign_keys.append({"column": local_c, "ref_table": ref_t, "ref_column": ref_c})
                continue
            pkm = _TBL_PK_RE.search(part)
            if pkm and "PRIMARY KEY" in up[:30]:
                pk_cols.extend(_clean_ident(c) for c in pkm.group(1).split(","))
                continue
            uqm = _TBL_UQ_RE.search(part)
            if uqm and "UNIQUE" in up[:30]:
                unique_cols.update(_clean_ident(c) for c in uqm.group(1).split(","))
                continue
            ckm = _CHECK_IN_RE.search(part)
            if ckm:
                cname = _clean_ident(ckm.group(1))
                if cname in col_map:
                    col_map[cname]["enum_values"] = _extract_quoted_values(ckm.group(2))
            continue

        tokens = part.split(None, 2)
        if len(tokens) < 2:
            continue
        col_name = _clean_ident(tokens[0])
        rest = " ".join(tokens[1:])
        raw_type_tok = tokens[1]
        base_type = re.split(r"[\( ]", raw_type_tok, maxsplit=1)[0].upper()
        lm = _LEN_RE.search(rest)
        max_len = int(lm.group(1)) if lm else None
        scale = int(lm.group(2)) if (lm and lm.group(2)) else None
        enum_vals: list[str] = []
        em = _ENUM_RE.search(rest)
        if em:
            enum_vals = _extract_quoted_values(em.group(1))
            base_type = "ENUM"
        ckm = _CHECK_IN_RE.search(rest)
        if ckm:
            enum_vals = _extract_quoted_values(ckm.group(2))

        rest_up = rest.upper()
        is_pk = "PRIMARY KEY" in rest_up
        is_unique = is_pk or ("UNIQUE" in rest_up)
        nullable = not (is_pk or "NOT NULL" in rest_up)

        col_spec: dict[str, Any] = {
            "name": col_name,
            "type": base_type,
            "max_length": max_len,
            "scale": scale,
            "nullable": nullable,
            "primary_key": is_pk,
            "unique": is_unique,
            "enum_values": enum_vals,
        }
        columns.append(col_spec)
        col_map[col_name] = col_spec
        if is_pk:
            pk_cols.append(col_name)
        if is_unique:
            unique_cols.add(col_name)

        irm = _INLINE_REF_RE.search(rest)
        if irm:
            foreign_keys.append({
                "column": col_name,
                "ref_table": _clean_ident(irm.group(1)),
                "ref_column": _clean_ident(irm.group(2).split(",")[0]),
            })

    for pk in pk_cols:
        if pk in col_map:
            col_map[pk]["primary_key"] = True
            col_map[pk]["nullable"] = False
            col_map[pk]["unique"] = True
    for uq in unique_cols:
        if uq in col_map:
            col_map[uq]["unique"] = True

    return {
        "name": name,
        "columns": columns,
        "primary_keys": list(dict.fromkeys(pk_cols)),
        "foreign_keys": foreign_keys,
    }


def parse_ddl(ddl: str) -> dict[str, Any]:
    """Parse CREATE TABLE DDL statements into structured table definitions."""
    if not isinstance(ddl, str) or not ddl.strip():
        raise ValueError("ddl must be a non-empty string")
    cleaned = re.sub(r"--[^\n]*", "", ddl)
    tables: list[dict[str, Any]] = []
    for match in _CREATE_TBL_RE.finditer(cleaned):
        tbl_name = _clean_ident(match.group(1))
        body = _extract_body(cleaned, match.end() - 1)
        tables.append(_parse_single_table(tbl_name, body))
    if not tables:
        raise ValueError("No CREATE TABLE statements found in ddl")
    return {"table_count": len(tables), "tables": tables}


def _topo_sort(tables: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    names = [t["name"] for t in tables]
    name_set = set(names)
    deps: dict[str, set[str]] = {n: set() for n in names}
    children: dict[str, set[str]] = {n: set() for n in names}
    for tbl in tables:
        for fk in tbl["foreign_keys"]:
            ref = fk["ref_table"]
            if ref in name_set and ref != tbl["name"]:
                deps[tbl["name"]].add(ref)
                children[ref].add(tbl["name"])

    indeg = {n: len(deps[n]) for n in names}
    queue = deque(sorted(n for n, d in indeg.items() if d == 0))
    order: list[str] = []
    while queue:
        cur = queue.popleft()
        order.append(cur)
        for ch in sorted(children[cur]):
            indeg[ch] -= 1
            if indeg[ch] == 0:
                queue.append(ch)
    blocked = sorted(name_set - set(order))
    return order, blocked


def order_tables(ddl: str) -> dict[str, Any]:
    """Topologically order tables parent-before-child and report FK cycles."""
    parsed = parse_ddl(ddl)
    order, blocked = _topo_sort(parsed["tables"])
    return {
        "has_fk_cycle": len(blocked) > 0,
        "insert_order": order,
        "blocked_tables": blocked,
    }


def _synth_value(col: dict[str, Any], row_idx: int, tbl_name: str, rng: random.Random) -> Any:
    cname = col["name"].lower()
    ctype = col["type"].upper()
    if col["enum_values"]:
        return col["enum_values"][row_idx % len(col["enum_values"])]
    if col["primary_key"] and any(t in ctype for t in ("INT", "SERIAL", "BIGINT", "SMALLINT")):
        return row_idx + 1
    if "BOOL" in ctype:
        return (row_idx % 2) == 0
    if any(t in ctype for t in ("INT", "SERIAL", "NUMERIC", "DECIMAL", "FLOAT", "DOUBLE", "REAL")):
        if any(t in ctype for t in ("DECIMAL", "NUMERIC", "FLOAT", "DOUBLE", "REAL")):
            return round(10.0 + row_idx * 7.25 + rng.randint(0, 9), col["scale"] or 2)
        return row_idx + 1 if col["unique"] else rng.randint(1, 500)
    if "DATE" in ctype and "TIME" not in ctype:
        dt = datetime.date(2026, 1, 1) + datetime.timedelta(days=row_idx * 3)
        return dt.isoformat()
    if "TIME" in ctype:
        dt = datetime.datetime(2026, 1, 1, 9, 0, 0) + datetime.timedelta(hours=row_idx * 5)
        return dt.isoformat(sep=" ")
    if "UUID" in ctype:
        return f"00000000-0000-4000-8000-{row_idx + 1:012d}"
    if "JSON" in ctype:
        return json.dumps({"seq": row_idx + 1, "table": tbl_name})
    if "email" in cname:
        return f"{tbl_name}_{row_idx + 1}@example.test"
    if "url" in cname or "homepage" in cname:
        return f"https://example.com/{tbl_name}/{row_idx + 1}"
    if "phone" in cname:
        return f"+1-555-01{row_idx % 100:02d}"
    val = f"{tbl_name}_{cname}_{row_idx + 1}"
    if col["max_length"] and len(val) > col["max_length"]:
        val = val[: col["max_length"]]
    return val


def _sql_literal(val: Any) -> str:
    if val is None:
        return "NULL"
    if isinstance(val, bool):
        return "TRUE" if val else "FALSE"
    if isinstance(val, (int, float)):
        return str(val)
    escaped = str(val).replace("'", "''")
    return f"'{escaped}'"


def _generate_rows_internal(
    ddl: str,
    rows_per_table: int,
    seed: int,
    include_boundary: bool = False,
) -> tuple[list[str], dict[str, list[dict[str, Any]]], list[str]]:
    if rows_per_table < 1 or rows_per_table > 500:
        raise ValueError("rows_per_table must be between 1 and 500")
    parsed = parse_ddl(ddl)
    order, blocked = _topo_sort(parsed["tables"])
    if blocked:
        raise ValueError(f"Foreign-key cycle detected involving tables: {blocked}")
    tbl_map = {t["name"]: t for t in parsed["tables"]}
    rng = random.Random(seed)
    generated: dict[str, list[dict[str, Any]]] = {}

    for tname in order:
        tbl = tbl_map[tname]
        fk_lookup = {fk["column"]: fk for fk in tbl["foreign_keys"]}
        rows: list[dict[str, Any]] = []
        for idx in range(rows_per_table):
            row: dict[str, Any] = {}
            for col in tbl["columns"]:
                cname = col["name"]
                if include_boundary and idx == rows_per_table - 1 and col["nullable"] and cname not in fk_lookup:
                    row[cname] = None
                elif cname in fk_lookup:
                    fk = fk_lookup[cname]
                    parent_rows = generated.get(fk["ref_table"], [])
                    if parent_rows:
                        chosen = parent_rows[idx % len(parent_rows)]
                        row[cname] = chosen.get(fk["ref_column"], idx + 1)
                    else:
                        row[cname] = idx + 1
                else:
                    row[cname] = _synth_value(col, idx, tname, rng)
            rows.append(row)
        generated[tname] = rows
    return order, generated, blocked


def generate_inserts(
    ddl: str,
    rows_per_table: int = 3,
    seed: int = 42,
    include_boundary: bool = False,
) -> dict[str, Any]:
    """Generate deterministic SQL INSERT statements ordered parent-first."""
    order, generated, _ = _generate_rows_internal(ddl, rows_per_table, seed, include_boundary)
    stmts: list[str] = []
    for tname in order:
        for row in generated[tname]:
            cols = ", ".join(row.keys())
            vals = ", ".join(_sql_literal(v) for v in row.values())
            stmts.append(f"INSERT INTO {tname} ({cols}) VALUES ({vals});")
    return {
        "seed": seed,
        "insert_order": order,
        "statement_count": len(stmts),
        "statements": stmts,
        "sql": "\n".join(stmts),
    }


def generate_json_fixtures(ddl: str, rows_per_table: int = 3, seed: int = 42) -> dict[str, Any]:
    """Generate deterministic fixture rows as JSON ordered parent-first."""
    order, generated, _ = _generate_rows_internal(ddl, rows_per_table, seed, include_boundary=False)
    return {
        "seed": seed,
        "insert_order": order,
        "fixtures": generated,
    }


def generate_boundary_cases(ddl: str) -> dict[str, Any]:
    """Generate explicit boundary/edge-case records for each table."""
    parsed = parse_ddl(ddl)
    cases: dict[str, list[dict[str, Any]]] = {}
    for tbl in parsed["tables"]:
        min_row: dict[str, Any] = {}
        max_row: dict[str, Any] = {}
        for col in tbl["columns"]:
            cname = col["name"]
            ctype = col["type"].upper()
            if col["enum_values"]:
                min_row[cname] = col["enum_values"][0]
                max_row[cname] = col["enum_values"][-1]
            elif any(t in ctype for t in ("INT", "SERIAL")):
                min_row[cname] = 1 if col["primary_key"] else 0
                max_row[cname] = 2147483647
            elif "BOOL" in ctype:
                min_row[cname] = False
                max_row[cname] = True
            else:
                min_row[cname] = None if col["nullable"] else ""
                max_len = min(col["max_length"] or 64, 64)
                max_row[cname] = "x" * max_len
        cases[tbl["name"]] = [min_row, max_row]
    return {"table_count": len(cases), "boundary_cases": cases}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "parse_ddl":
            result = parse_ddl(payload["ddl"])
        elif name == "order_tables":
            result = order_tables(payload["ddl"])
        elif name == "generate_inserts":
            result = generate_inserts(
                payload["ddl"],
                rows_per_table=int(payload.get("rows_per_table", 3)),
                seed=int(payload.get("seed", 42)),
                include_boundary=bool(payload.get("include_boundary", False)),
            )
        elif name == "generate_json_fixtures":
            result = generate_json_fixtures(
                payload["ddl"],
                rows_per_table=int(payload.get("rows_per_table", 3)),
                seed=int(payload.get("seed", 42)),
            )
        elif name == "generate_boundary_cases":
            result = generate_boundary_cases(payload["ddl"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline deterministic SQL fixture generator")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to run")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, arguments)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
