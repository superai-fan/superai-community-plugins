"""JSON Schema & SQL DDL parser producing data dictionaries, Mermaid ER, and row validation.

Pure-Python 3.12 stdlib implementation for the SuperAI community plugin ecosystem.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-table-schema-doc"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_data_dictionary",
        "description": "Parse SQL DDL or JSON Schema into structured tables and a Markdown data dictionary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "string", "description": "SQL DDL string or JSON Schema JSON string."},
                "source_type": {"type": "string", "enum": ["auto", "sql", "json_schema"], "default": "auto"},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "generate_mermaid_er",
        "description": "Generate a Mermaid erDiagram from SQL DDL or JSON Schema definitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "string"},
                "source_type": {"type": "string", "enum": ["auto", "sql", "json_schema"], "default": "auto"},
            },
            "required": ["schema"],
        },
    },
    {
        "name": "validate_sample_rows",
        "description": "Validate sample rows against a SQL DDL table or JSON Schema object.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema": {"type": "string"},
                "source_type": {"type": "string", "enum": ["auto", "sql", "json_schema"], "default": "auto"},
                "table": {"type": "string", "description": "Target table name (optional if only one table)."},
                "rows": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["schema", "rows"],
        },
    },
]

_CREATE_TABLE_RE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"]?(\w+)[`\"]?\s*\(",
    re.IGNORECASE,
)
_FK_RE = re.compile(
    r"FOREIGN\s+KEY\s*\(\s*[`\"]?(\w+)[`\"]?\s*\)\s*REFERENCES\s+[`\"]?(\w+)[`\"]?\s*\(\s*[`\"]?(\w+)[`\"]?\s*\)",
    re.IGNORECASE,
)
_INLINE_REF_RE = re.compile(r"REFERENCES\s+[`\"]?(\w+)[`\"]?\s*\(\s*[`\"]?(\w+)[`\"]?\s*\)", re.IGNORECASE)
_PK_CLAUSE_RE = re.compile(r"PRIMARY\s+KEY\s*\(([^)]+)\)", re.IGNORECASE)
_UNIQUE_CLAUSE_RE = re.compile(r"UNIQUE\s*(?:KEY\s+\w+\s*)?\(([^)]+)\)", re.IGNORECASE)
_DEFAULT_RE = re.compile(r"DEFAULT\s+('(?:''|[^'])*'|\"[^\"]*\"|[^\s,]+)", re.IGNORECASE)
_COMMENT_RE = re.compile(r"COMMENT\s+'((?:''|[^'])*)'", re.IGNORECASE)
_VARCHAR_LEN_RE = re.compile(r"(?:VAR)?CHAR\s*\(\s*(\d+)\s*\)", re.IGNORECASE)


def _split_top_level(body: str) -> list[str]:
    parts: list[str] = []
    cur: list[str] = []
    depth = 0
    in_quote: str | None = None
    for ch in body:
        if in_quote:
            cur.append(ch)
            if ch == in_quote:
                in_quote = None
            continue
        if ch in {"'", '"'}:
            in_quote = ch
            cur.append(ch)
        elif ch == "(":
            depth += 1
            cur.append(ch)
        elif ch == ")":
            depth = max(0, depth - 1)
            cur.append(ch)
        elif ch == "," and depth == 0:
            item = "".join(cur).strip()
            if item:
                parts.append(item)
            cur = []
        else:
            cur.append(ch)
    tail = "".join(cur).strip()
    if tail:
        parts.append(tail)
    return parts


def _parse_sql_ddl(ddl: str) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    tables: list[dict[str, Any]] = []
    relations: list[dict[str, str]] = []
    pos = 0
    while True:
        m = _CREATE_TABLE_RE.search(ddl, pos)
        if not m:
            break
        tname = m.group(1)
        idx = m.end()
        depth = 1
        while idx < len(ddl) and depth > 0:
            if ddl[idx] == "(":
                depth += 1
            elif ddl[idx] == ")":
                depth -= 1
            idx += 1
        body = ddl[m.end() : idx - 1]
        pos = idx

        columns: list[dict[str, Any]] = []
        col_by_name: dict[str, dict[str, Any]] = {}
        for item in _split_top_level(body):
            item_clean = re.sub(r"--[^\n]*", "", item).strip()
            if not item_clean:
                continue
            upper = item_clean.upper()
            if upper.startswith(("PRIMARY KEY", "FOREIGN KEY", "UNIQUE", "CONSTRAINT", "KEY ", "INDEX ", "CHECK ")):
                pk_m = _PK_CLAUSE_RE.search(item_clean)
                if pk_m:
                    for cname in [c.strip().strip('`"') for c in pk_m.group(1).split(",")]:
                        if cname in col_by_name:
                            col_by_name[cname]["primary_key"] = True
                            col_by_name[cname]["nullable"] = False
                fk_m = _FK_RE.search(item_clean)
                if fk_m:
                    lc, rt, rc = fk_m.group(1), fk_m.group(2), fk_m.group(3)
                    if lc in col_by_name:
                        col_by_name[lc]["foreign_key"] = f"{rt}.{rc}"
                    relations.append({"from_table": tname, "from_col": lc, "to_table": rt, "to_col": rc})
                uq_m = _UNIQUE_CLAUSE_RE.search(item_clean)
                if uq_m:
                    for cname in [c.strip().strip('`"') for c in uq_m.group(1).split(",")]:
                        if cname in col_by_name:
                            col_by_name[cname]["unique"] = True
                continue

            parts = item_clean.split(None, 2)
            if len(parts) < 2:
                continue
            cname = parts[0].strip('`"')
            ctype = parts[1]
            rest = parts[2] if len(parts) > 2 else ""
            # Merge length spec if separated by space
            if re.match(r"^\(\d+(?:,\s*\d+)?\)", rest):
                paren_end = rest.find(")") + 1
                ctype += rest[:paren_end]
                rest = rest[paren_end:].strip()
            rest_upper = rest.upper()
            def_m = _DEFAULT_RE.search(rest)
            com_m = _COMMENT_RE.search(rest)
            ref_m = _INLINE_REF_RE.search(rest)
            is_pk = "PRIMARY KEY" in rest_upper
            col_info: dict[str, Any] = {
                "name": cname,
                "type": ctype,
                "nullable": not ("NOT NULL" in rest_upper or is_pk),
                "primary_key": is_pk,
                "unique": "UNIQUE" in rest_upper or is_pk,
                "default": def_m.group(1) if def_m else "",
                "foreign_key": f"{ref_m.group(1)}.{ref_m.group(2)}" if ref_m else "",
                "description": com_m.group(1) if com_m else "",
            }
            len_m = _VARCHAR_LEN_RE.search(ctype)
            if len_m:
                col_info["max_length"] = int(len_m.group(1))
            if ref_m:
                relations.append({"from_table": tname, "from_col": cname, "to_table": ref_m.group(1), "to_col": ref_m.group(2)})
            columns.append(col_info)
            col_by_name[cname] = col_info
        tables.append({"name": tname, "columns": columns})
    if not tables:
        raise ValueError("No CREATE TABLE definitions found in SQL DDL")
    return tables, relations


def _parse_json_schema(raw: str) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    try:
        doc = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON Schema: {exc}") from exc
    if not isinstance(doc, dict):
        raise ValueError("JSON Schema root must be an object")

    tables: list[dict[str, Any]] = []
    relations: list[dict[str, str]] = []

    def _add_object_schema(name: str, obj: dict[str, Any]) -> None:
        props = obj.get("properties")
        if not isinstance(props, dict):
            return
        required = set(obj.get("required") or [])
        cols: list[dict[str, Any]] = []
        for pname, pspec in props.items():
            if not isinstance(pspec, dict):
                continue
            ref = pspec.get("$ref", "")
            ptype = pspec.get("type", "object" if ref else "any")
            if isinstance(ptype, list):
                ptype = "|".join(str(x) for x in ptype)
            col_info: dict[str, Any] = {
                "name": pname,
                "type": str(ptype),
                "nullable": pname not in required,
                "primary_key": bool(pspec.get("x-primary-key")) or pname == "id",
                "unique": bool(pspec.get("x-unique")) or pname == "id",
                "default": "" if "default" not in pspec else str(pspec["default"]),
                "foreign_key": "",
                "description": str(pspec.get("description", "")),
            }
            for k in ("enum", "minimum", "maximum", "maxLength", "minLength"):
                if k in pspec:
                    col_info[k] = pspec[k]
            if ref:
                target = str(ref).split("/")[-1]
                col_info["foreign_key"] = f"{target}.id"
                relations.append({"from_table": name, "from_col": pname, "to_table": target, "to_col": "id"})
            cols.append(col_info)
        tables.append({"name": name, "columns": cols})

    defs = doc.get("$defs") or doc.get("definitions") or {}
    if isinstance(defs, dict):
        for dname, dspec in defs.items():
            if isinstance(dspec, dict) and isinstance(dspec.get("properties"), dict):
                _add_object_schema(dname, dspec)
    if isinstance(doc.get("properties"), dict):
        _add_object_schema(str(doc.get("title") or "RootModel").replace(" ", "_"), doc)
    if not tables:
        raise ValueError("JSON Schema must define object 'properties'")
    return tables, relations


def _parse_schema(schema: Any, source_type: str) -> tuple[str, list[dict[str, Any]], list[dict[str, str]]]:
    if not isinstance(schema, str) or not schema.strip():
        raise ValueError("'schema' must be a non-empty string")
    st = source_type
    if st == "auto":
        st = "json_schema" if schema.lstrip().startswith("{") else "sql"
    if st == "sql":
        tables, rels = _parse_sql_ddl(schema)
        return st, tables, rels
    if st == "json_schema":
        tables, rels = _parse_json_schema(schema)
        return st, tables, rels
    raise ValueError(f"Unsupported source_type: {source_type}")


def _generate_data_dictionary(args: dict[str, Any]) -> dict[str, Any]:
    st, tables, rels = _parse_schema(args.get("schema"), str(args.get("source_type", "auto")))
    md_parts: list[str] = []
    for t in tables:
        md_parts.append(f"## Table: `{t['name']}`")
        md_parts.append("")
        md_parts.append("| Column | Type | Nullable | Keys | Default | Description |")
        md_parts.append("| --- | --- | --- | --- | --- | --- |")
        for c in t["columns"]:
            keys = []
            if c["primary_key"]:
                keys.append("PK")
            if c["foreign_key"]:
                keys.append(f"FK->{c['foreign_key']}")
            if c["unique"] and not c["primary_key"]:
                keys.append("UK")
            md_parts.append(
                f"| `{c['name']}` | `{c['type']}` | {'YES' if c['nullable'] else 'NO'} | "
                f"{', '.join(keys) or '-'} | {c['default'] or '-'} | {c['description'] or '-'} |"
            )
        md_parts.append("")
    return {
        "source_type": st,
        "table_count": len(tables),
        "relationship_count": len(rels),
        "tables": tables,
        "relationships": rels,
        "markdown": "\n".join(md_parts).rstrip(),
    }


def _generate_mermaid_er(args: dict[str, Any]) -> dict[str, Any]:
    st, tables, rels = _parse_schema(args.get("schema"), str(args.get("source_type", "auto")))
    lines: list[str] = ["erDiagram"]
    for t in tables:
        safe_name = re.sub(r"[^A-Za-z0-9_]", "_", t["name"])
        lines.append(f"  {safe_name} {{")
        for c in t["columns"]:
            safe_type = re.sub(r"[^A-Za-z0-9_]", "_", c["type"]).strip("_") or "any"
            safe_col = re.sub(r"[^A-Za-z0-9_]", "_", c["name"])
            tag = " PK" if c["primary_key"] else (" FK" if c["foreign_key"] else (" UK" if c["unique"] else ""))
            lines.append(f"    {safe_type} {safe_col}{tag}")
        lines.append("  }")
    for r in rels:
        ft = re.sub(r"[^A-Za-z0-9_]", "_", r["from_table"])
        tt = re.sub(r"[^A-Za-z0-9_]", "_", r["to_table"])
        lines.append(f'  {tt} ||--o{{ {ft} : "{r["from_col"]}"')
    return {"source_type": st, "mermaid": "\n".join(lines)}


def _matches_type(val: Any, col_type: str) -> bool:
    t = col_type.lower()
    if any(k in t for k in ("int", "serial", "integer")):
        return isinstance(val, int) and not isinstance(val, bool)
    if any(k in t for k in ("float", "double", "decimal", "numeric", "number", "real")):
        return isinstance(val, (int, float)) and not isinstance(val, bool)
    if any(k in t for k in ("bool", "boolean")):
        return isinstance(val, bool)
    if any(k in t for k in ("char", "text", "string", "uuid", "date", "time")):
        return isinstance(val, str)
    return True


def _validate_sample_rows(args: dict[str, Any]) -> dict[str, Any]:
    _, tables, _ = _parse_schema(args.get("schema"), str(args.get("source_type", "auto")))
    rows = args.get("rows")
    if not isinstance(rows, list):
        raise ValueError("'rows' must be a list of objects")
    target_name = args.get("table")
    if target_name:
        matches = [t for t in tables if t["name"].lower() == str(target_name).lower()]
        if not matches:
            raise ValueError(f"Unknown table: {target_name}")
        table = matches[0]
    else:
        table = tables[-1]

    pk_cols = [c["name"] for c in table["columns"] if c["primary_key"]]
    seen_pks: set[tuple[Any, ...]] = set()
    issues: list[dict[str, Any]] = []

    for ridx, row in enumerate(rows):
        if not isinstance(row, dict):
            issues.append({"row": ridx, "column": "*", "error": "Row must be an object"})
            continue
        for c in table["columns"]:
            cname = c["name"]
            val = row.get(cname)
            if val is None:
                if not c["nullable"]:
                    issues.append({"row": ridx, "column": cname, "error": "Required / NOT NULL value missing"})
                continue
            if not _matches_type(val, c["type"]):
                issues.append({"row": ridx, "column": cname, "error": f"Expected type {c['type']}, got {type(val).__name__}"})
                continue
            max_len = c.get("max_length") or c.get("maxLength")
            if max_len is not None and isinstance(val, str) and len(val) > int(max_len):
                issues.append({"row": ridx, "column": cname, "error": f"Length {len(val)} exceeds max {max_len}"})
            if "enum" in c and val not in c["enum"]:
                issues.append({"row": ridx, "column": cname, "error": f"Value {val!r} not in enum {c['enum']}"})
            if "minimum" in c and isinstance(val, (int, float)) and val < c["minimum"]:
                issues.append({"row": ridx, "column": cname, "error": f"Value {val} below minimum {c['minimum']}"})
            if "maximum" in c and isinstance(val, (int, float)) and val > c["maximum"]:
                issues.append({"row": ridx, "column": cname, "error": f"Value {val} above maximum {c['maximum']}"})
        if pk_cols and all(row.get(k) is not None for k in pk_cols):
            pk_key = tuple(row[k] for k in pk_cols)
            if pk_key in seen_pks:
                issues.append({"row": ridx, "column": ",".join(pk_cols), "error": f"Duplicate primary key {pk_key}"})
            seen_pks.add(pk_key)

    return {
        "table": table["name"],
        "row_count": len(rows),
        "valid": len(issues) == 0,
        "issue_count": len(issues),
        "issues": issues,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call and return a structured ok/result or ok/error envelope."""
    args = arguments if isinstance(arguments, dict) else {}
    dispatch = {
        "generate_data_dictionary": _generate_data_dictionary,
        "generate_mermaid_er": _generate_mermaid_er,
        "validate_sample_rows": _validate_sample_rows,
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
    parser = argparse.ArgumentParser(description="SuperAI table-schema-doc plugin CLI")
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
