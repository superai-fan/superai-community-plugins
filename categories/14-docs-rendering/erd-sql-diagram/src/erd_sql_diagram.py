"""SQL DDL to Mermaid & SVG ER Diagrammer (SQL 建表语句转 ER 图渲染器).

Pure Python 3.12 standard-library plugin providing:
- CREATE TABLE SQL DDL parser (columns, types, PK, FK, UNIQUE, NOT NULL)
- Foreign-key referential integrity, primary-key, and duplicate-name auditing
- Mermaid erDiagram generator
- Zero-CDN pure-SVG ER diagram renderer with light and dark themes
"""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-erd-sql-diagram"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#f8fafc",
        "card": "#ffffff",
        "header": "#1e3a5f",
        "header_text": "#ffffff",
        "text": "#0f172a",
        "muted": "#64748b",
        "border": "#cbd5e1",
        "line": "#475569",
        "pk": "#b45309",
        "fk": "#1d4ed8",
        "uk": "#0f766e",
    },
    "dark": {
        "bg": "#0b1120",
        "card": "#111827",
        "header": "#1d4ed8",
        "header_text": "#f8fafc",
        "text": "#e2e8f0",
        "muted": "#94a3b8",
        "border": "#334155",
        "line": "#38bdf8",
        "pk": "#fbbf24",
        "fk": "#60a5fa",
        "uk": "#2dd4bf",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_sql_ddl",
        "description": "Parse SQL CREATE TABLE DDL into structured tables, columns, and foreign keys.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string", "description": "SQL DDL containing CREATE TABLE statements."},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "validate_sql_schema",
        "description": "Validate foreign-key references, primary keys, and duplicate table/column names.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "render_mermaid_erd",
        "description": "Render SQL DDL schema relationships as a Mermaid erDiagram block.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "render_svg_erd",
        "description": "Render a zero-CDN pure-SVG entity-relationship diagram from SQL DDL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
                "title": {"type": "string", "default": "Entity-Relationship Diagram"},
            },
            "required": ["sql"],
        },
    },
]


def _strip_comments(sql: str) -> str:
    no_block = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    return re.sub(r"--[^\n]*", "", no_block)


def _unquote(ident: str) -> str:
    cleaned = ident.strip().strip('`"[]')
    if "." in cleaned:
        cleaned = cleaned.split(".")[-1].strip('`"[]')
    return cleaned


def _split_top_level_commas(body: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in body:
        if ch == "(":
            depth += 1
        elif ch == ")" and depth > 0:
            depth -= 1
        elif ch == "," and depth == 0:
            seg = "".join(buf).strip()
            if seg:
                parts.append(seg)
            buf = []
            continue
        buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def parse_sql_ddl(sql: str) -> dict[str, Any]:
    """Parse CREATE TABLE DDL into structured tables, columns, and relationships."""
    if not isinstance(sql, str):
        raise ValueError("sql must be a string")

    cleaned = _strip_comments(sql)
    tables: list[dict[str, Any]] = []
    duplicate_tables: list[str] = []
    seen_tables: set[str] = set()

    for m in re.finditer(
        r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([A-Za-z0-9_.\"`\[\]]+)\s*\(",
        cleaned,
        re.IGNORECASE,
    ):
        tname = _unquote(m.group(1))
        if tname.lower() in seen_tables:
            duplicate_tables.append(tname)
        seen_tables.add(tname.lower())

        start = m.end()
        depth = 1
        pos = start
        while pos < len(cleaned) and depth > 0:
            if cleaned[pos] == "(":
                depth += 1
            elif cleaned[pos] == ")":
                depth -= 1
            pos += 1
        if depth != 0:
            continue

        body = cleaned[start : pos - 1]
        entries = _split_top_level_commas(body)
        columns: list[dict[str, Any]] = []
        col_map: dict[str, dict[str, Any]] = {}
        table_pks: list[str] = []
        table_fks: list[dict[str, str]] = []
        table_uks: list[str] = []
        dup_cols: list[str] = []

        for entry in entries:
            up = entry.strip().upper()
            stripped = entry.strip()
            if up.startswith(("CONSTRAINT ", "PRIMARY KEY", "FOREIGN KEY", "UNIQUE", "CHECK ", "KEY ", "INDEX ")):
                m_pk = re.search(r"PRIMARY\s+KEY\s*\(([^)]+)\)", stripped, re.IGNORECASE)
                if m_pk:
                    for c in m_pk.group(1).split(","):
                        table_pks.append(_unquote(c))
                    continue
                m_fk = re.search(
                    r"FOREIGN\s+KEY\s*\(([^)]+)\)\s*REFERENCES\s+([A-Za-z0-9_.\"`\[\]]+)\s*\(([^)]+)\)",
                    stripped,
                    re.IGNORECASE,
                )
                if m_fk:
                    table_fks.append(
                        {
                            "from_table": tname,
                            "from_column": _unquote(m_fk.group(1).split(",")[0]),
                            "to_table": _unquote(m_fk.group(2)),
                            "to_column": _unquote(m_fk.group(3).split(",")[0]),
                        }
                    )
                    continue
                m_uk = re.search(r"UNIQUE(?:\s+KEY|\s+INDEX)?(?:\s+\S+)?\s*\(([^)]+)\)", stripped, re.IGNORECASE)
                if m_uk:
                    for c in m_uk.group(1).split(","):
                        table_uks.append(_unquote(c))
                    continue
                continue

            m_col = re.match(r'^([A-Za-z0-9_"`\[\]]+)\s+([A-Za-z0-9_]+(?:\s*\([^)]*\))?)(.*)$', stripped)
            if not m_col:
                continue
            cname = _unquote(m_col.group(1))
            ctype = re.sub(r"\s+", "", m_col.group(2)).upper()
            rest = m_col.group(3)
            if cname.lower() in col_map:
                dup_cols.append(cname)

            is_pk = bool(re.search(r"\bPRIMARY\s+KEY\b", rest, re.IGNORECASE))
            is_uk = bool(re.search(r"\bUNIQUE\b", rest, re.IGNORECASE))
            is_nn = bool(re.search(r"\bNOT\s+NULL\b", rest, re.IGNORECASE)) or is_pk
            is_fk = False

            m_ref = re.search(r"\bREFERENCES\s+([A-Za-z0-9_.\"`\[\]]+)\s*\(([^)]+)\)", rest, re.IGNORECASE)
            if m_ref:
                is_fk = True
                table_fks.append(
                    {
                        "from_table": tname,
                        "from_column": cname,
                        "to_table": _unquote(m_ref.group(1)),
                        "to_column": _unquote(m_ref.group(2).split(",")[0]),
                    }
                )

            col_obj = {
                "name": cname,
                "type": ctype,
                "pk": is_pk,
                "fk": is_fk,
                "unique": is_uk,
                "not_null": is_nn,
            }
            columns.append(col_obj)
            col_map[cname.lower()] = col_obj

        for pk_name in table_pks:
            if pk_name.lower() in col_map:
                col_map[pk_name.lower()]["pk"] = True
                col_map[pk_name.lower()]["not_null"] = True
        for uk_name in table_uks:
            if uk_name.lower() in col_map:
                col_map[uk_name.lower()]["unique"] = True
        for fk in table_fks:
            if fk["from_column"].lower() in col_map:
                col_map[fk["from_column"].lower()]["fk"] = True

        tables.append(
            {
                "name": tname,
                "columns": columns,
                "foreign_keys": table_fks,
                "duplicate_columns": dup_cols,
            }
        )

    relationships = [fk for tbl in tables for fk in tbl["foreign_keys"]]
    return {
        "table_count": len(tables),
        "relationship_count": len(relationships),
        "duplicate_tables": sorted(set(duplicate_tables)),
        "tables": tables,
        "relationships": relationships,
    }


def validate_sql_schema(sql: str) -> dict[str, Any]:
    """Audit SQL DDL for missing PKs, broken FK targets, and duplicate names."""
    parsed = parse_sql_ddl(sql)
    tables_by_name = {t["name"].lower(): t for t in parsed["tables"]}
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    if parsed["table_count"] == 0:
        errors.append({"code": "NO_TABLES", "message": "No CREATE TABLE statements found."})

    for dt in parsed["duplicate_tables"]:
        errors.append({"code": "DUPLICATE_TABLE", "message": f"Duplicate table definition '{dt}'."})

    for tbl in parsed["tables"]:
        if not any(c["pk"] for c in tbl["columns"]):
            warnings.append({"code": "MISSING_PRIMARY_KEY", "message": f"Table '{tbl['name']}' has no PRIMARY KEY."})
        for dc in tbl["duplicate_columns"]:
            errors.append({"code": "DUPLICATE_COLUMN", "message": f"Table '{tbl['name']}' has duplicate column '{dc}'."})
        for fk in tbl["foreign_keys"]:
            tgt_tbl = tables_by_name.get(fk["to_table"].lower())
            if tgt_tbl is None:
                errors.append({"code": "BROKEN_FK_TABLE", "message": f"{fk['from_table']}.{fk['from_column']} references missing table '{fk['to_table']}'."})
            else:
                tgt_cols = {c["name"].lower() for c in tgt_tbl["columns"]}
                if fk["to_column"].lower() not in tgt_cols:
                    errors.append({"code": "BROKEN_FK_COLUMN", "message": f"{fk['from_table']}.{fk['from_column']} references missing column '{fk['to_table']}.{fk['to_column']}'."})

    return {
        "valid": len(errors) == 0,
        "table_count": parsed["table_count"],
        "relationship_count": parsed["relationship_count"],
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def _safe_mermaid_type(raw_type: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", raw_type).strip("_") or "TEXT"


def render_mermaid_erd(sql: str) -> dict[str, Any]:
    """Render parsed SQL schema as a Mermaid erDiagram string."""
    parsed = parse_sql_ddl(sql)
    lines = ["erDiagram"]
    tbl_col_nn: dict[tuple[str, str], bool] = {}

    for tbl in parsed["tables"]:
        lines.append(f"  {tbl['name']} {{")
        for col in tbl["columns"]:
            tbl_col_nn[(tbl["name"].lower(), col["name"].lower())] = bool(col["not_null"])
            tags = []
            if col["pk"]:
                tags.append("PK")
            elif col["fk"]:
                tags.append("FK")
            elif col["unique"]:
                tags.append("UK")
            suffix = f" {','.join(tags)}" if tags else ""
            lines.append(f"    {_safe_mermaid_type(col['type'])} {col['name']}{suffix}")
        lines.append("  }")

    for fk in parsed["relationships"]:
        is_req = tbl_col_nn.get((fk["from_table"].lower(), fk["from_column"].lower()), False)
        card = "}|--||" if is_req else "}o--||"
        lines.append(f'  {fk["from_table"]} {card} {fk["to_table"]} : "{fk["from_column"]}"')

    return {
        "table_count": parsed["table_count"],
        "relationship_count": parsed["relationship_count"],
        "mermaid": "\n".join(lines),
    }


def render_svg_erd(
    sql: str,
    theme: str = "light",
    title: str = "Entity-Relationship Diagram",
) -> dict[str, Any]:
    """Render a zero-CDN pure-SVG entity-relationship diagram from SQL DDL."""
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme: {theme}")
    pal = _THEMES[theme]
    parsed = parse_sql_ddl(sql)
    tables = parsed["tables"]

    box_w = 240
    header_h = 34
    row_h = 22
    gap_x = 76
    gap_y = 54
    pad_x = 32
    pad_top = 64

    n_cols = max(1, min(3, math.ceil(math.sqrt(max(1, len(tables))))))
    n_rows = max(1, math.ceil(len(tables) / n_cols))

    positions: dict[str, dict[str, float]] = {}
    row_heights: list[float] = [0.0] * n_rows
    for idx, tbl in enumerate(tables):
        r = idx // n_cols
        bh = header_h + max(1, len(tbl["columns"])) * row_h + 8
        row_heights[r] = max(row_heights[r], bh)

    y_offsets = [pad_top]
    for r in range(n_rows - 1):
        y_offsets.append(y_offsets[-1] + row_heights[r] + gap_y)

    for idx, tbl in enumerate(tables):
        r, c = divmod(idx, n_cols)
        bh = header_h + max(1, len(tbl["columns"])) * row_h + 8
        x = pad_x + c * (box_w + gap_x)
        y = y_offsets[r]
        positions[tbl["name"].lower()] = {"x": x, "y": y, "w": box_w, "h": bh}

    svg_w = max(360, pad_x * 2 + n_cols * box_w + max(0, n_cols - 1) * gap_x)
    svg_h = max(200, int(y_offsets[-1] + (row_heights[-1] if row_heights else 80) + 32))

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {svg_w} {svg_h}" width="{svg_w}" height="{svg_h}" '
        f'role="img" aria-label="{html.escape(title)}" font-family="Segoe UI, PingFang SC, sans-serif">',
        f"<title>{html.escape(title)}</title>",
        f'<rect width="{svg_w}" height="{svg_h}" rx="8" fill="{pal["bg"]}"/>',
        f'<text x="{pad_x}" y="36" font-size="18" font-weight="700" fill="{pal["text"]}">{html.escape(title)}</text>',
    ]

    # Relationship connectors drawn behind table boxes
    for fk in parsed["relationships"]:
        src = positions.get(fk["from_table"].lower())
        dst = positions.get(fk["to_table"].lower())
        if not src or not dst:
            continue
        x1 = src["x"] + src["w"] / 2
        y1 = src["y"] + src["h"] / 2
        x2 = dst["x"] + dst["w"] / 2
        y2 = dst["y"] + dst["h"] / 2
        mx = (x1 + x2) / 2
        parts.append(
            f'<path d="M {x1:.1f} {y1:.1f} C {mx:.1f} {y1:.1f}, {mx:.1f} {y2:.1f}, {x2:.1f} {y2:.1f}" '
            f'fill="none" stroke="{pal["line"]}" stroke-width="1.6" stroke-dasharray="4 3"/>'
        )

    for tbl in tables:
        pos = positions[tbl["name"].lower()]
        x, y, w, h = pos["x"], pos["y"], pos["w"], pos["h"]
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w}" height="{h}" rx="6" fill="{pal["card"]}" stroke="{pal["border"]}" stroke-width="1.2"/>')
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w}" height="{header_h}" rx="6" fill="{pal["header"]}"/>')
        parts.append(f'<text x="{x + 12:.1f}" y="{y + 22:.1f}" font-size="13" font-weight="700" fill="{pal["header_text"]}">{html.escape(tbl["name"])}</text>')

        cy = y + header_h + 17
        for col in tbl["columns"]:
            badge = ""
            bcolor = pal["muted"]
            if col["pk"]:
                badge, bcolor = "PK", pal["pk"]
            elif col["fk"]:
                badge, bcolor = "FK", pal["fk"]
            elif col["unique"]:
                badge, bcolor = "UK", pal["uk"]
            if badge:
                parts.append(f'<text x="{x + 10:.1f}" y="{cy:.1f}" font-size="10" font-weight="700" fill="{bcolor}">{badge}</text>')
            parts.append(f'<text x="{x + 34:.1f}" y="{cy:.1f}" font-size="11.5" fill="{pal["text"]}">{html.escape(col["name"])}</text>')
            parts.append(f'<text x="{x + w - 10:.1f}" y="{cy:.1f}" text-anchor="end" font-size="10" fill="{pal["muted"]}">{html.escape(col["type"])}</text>')
            cy += row_h

    parts.append("</svg>")
    svg = "\n".join(parts)
    return {
        "theme": theme,
        "table_count": len(tables),
        "relationship_count": parsed["relationship_count"],
        "svg_bytes": len(svg.encode("utf-8")),
        "svg": svg,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "parse_sql_ddl":
        return parse_sql_ddl(sql=args.get("sql", ""))
    if name == "validate_sql_schema":
        return validate_sql_schema(sql=args.get("sql", ""))
    if name == "render_mermaid_erd":
        return render_mermaid_erd(sql=args.get("sql", ""))
    if name == "render_svg_erd":
        return render_svg_erd(
            sql=args.get("sql", ""),
            theme=args.get("theme", "light"),
            title=args.get("title", "Entity-Relationship Diagram"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="SQL DDL to Mermaid & SVG ER Diagrammer CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, payload)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
