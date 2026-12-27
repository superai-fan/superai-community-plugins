"""Pure-stdlib ERD schema parser, integrity validator, Mermaid and SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-diagram-erd-forge"
_SVG_NS = "http://www.w3.org/2000/svg"
_FONT = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "card": "#f8fafc",
        "header": "#1e3a8a",
        "header_text": "#ffffff",
        "border": "#cbd5e1",
        "text": "#0f172a",
        "muted": "#64748b",
        "pk": "#b45309",
        "fk": "#0369a1",
        "edge": "#475569",
        "orphan_border": "#dc2626",
    },
    "dark": {
        "bg": "#0f172a",
        "card": "#1e293b",
        "header": "#3b82f6",
        "header_text": "#f8fafc",
        "border": "#475569",
        "text": "#e2e8f0",
        "muted": "#94a3b8",
        "pk": "#fbbf24",
        "fk": "#38bdf8",
        "edge": "#94a3b8",
        "orphan_border": "#f87171",
    },
}

_CREATE_RE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([`\"\[]?[\w.]+[`\"\]]?)\s*\((.*?)\)\s*;",
    re.IGNORECASE | re.DOTALL,
)
_FK_CLAUSE_RE = re.compile(
    r"(?:CONSTRAINT\s+[\w`\"\]]+\s+)?FOREIGN\s+KEY\s*\(\s*([`\"\[]?[\w]+[`\"\]]?)\s*\)\s*"
    r"REFERENCES\s+([`\"\[]?[\w.]+[`\"\]]?)\s*\(\s*([`\"\[]?[\w]+[`\"\]]?)\s*\)",
    re.IGNORECASE,
)
_PK_CLAUSE_RE = re.compile(
    r"(?:CONSTRAINT\s+[\w`\"\]]+\s+)?PRIMARY\s+KEY\s*\(([^)]+)\)",
    re.IGNORECASE,
)
_INLINE_REF_RE = re.compile(
    r"REFERENCES\s+([`\"\[]?[\w.]+[`\"\]]?)(?:\s*\(\s*([`\"\[]?[\w]+[`\"\]]?)\s*\))?",
    re.IGNORECASE,
)
_COL_RE = re.compile(
    r"^\s*([`\"\[]?[\w]+[`\"\]]?)\s+([A-Za-z][A-Za-z0-9_]*(?:\s*\([^)]*\))?)(.*)$",
    re.DOTALL,
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_ddl",
        "description": "Parse SQL CREATE TABLE DDL into a normalized ERD schema JSON structure.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ddl": {"type": "string"},
            },
            "required": ["ddl"],
        },
    },
    {
        "name": "validate_schema",
        "description": "Validate ERD schema or DDL for missing PKs, dangling FKs, type mismatches, and orphan tables.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tables": {"type": "array"},
                "relations": {"type": "array"},
                "ddl": {"type": "string"},
            },
        },
    },
    {
        "name": "compute_layout",
        "description": "Compute auto-layout grid node coordinates and edge anchors for an ERD schema.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tables": {"type": "array"},
                "relations": {"type": "array"},
                "ddl": {"type": "string"},
                "columns": {"type": "integer"},
                "gap_x": {"type": "integer"},
                "gap_y": {"type": "integer"},
            },
        },
    },
    {
        "name": "render_mermaid_erd",
        "description": "Render Mermaid erDiagram syntax from structured tables/relations or SQL DDL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tables": {"type": "array"},
                "relations": {"type": "array"},
                "ddl": {"type": "string"},
                "title": {"type": "string"},
            },
        },
    },
    {
        "name": "render_svg_erd",
        "description": "Render an accessible dark/light SVG entity-relationship diagram.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tables": {"type": "array"},
                "relations": {"type": "array"},
                "ddl": {"type": "string"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "columns": {"type": "integer"},
            },
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _strip_ident(name: str) -> str:
    cleaned = name.strip().strip('`"[]')
    return cleaned.split(".")[-1]


def _split_top_level(body: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    in_quote: str | None = None
    for ch in body:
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
            item = "".join(buf).strip()
            if item:
                parts.append(item)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _base_type(dtype: str) -> str:
    t = dtype.strip().lower().split("(")[0].strip()
    aliases = {
        "integer": "int",
        "int4": "int",
        "bigint": "bigint",
        "int8": "bigint",
        "smallint": "int",
        "serial": "int",
        "bigserial": "bigint",
        "varchar": "text",
        "char": "text",
        "nvarchar": "text",
        "character varying": "text",
        "string": "text",
        "boolean": "bool",
        "timestamptz": "timestamp",
        "datetime": "timestamp",
    }
    return aliases.get(t, t)


def parse_ddl(ddl: str) -> dict[str, Any]:
    """Parse SQL CREATE TABLE statements into normalized tables and relations."""
    if not isinstance(ddl, str) or not ddl.strip():
        raise ValueError("ddl must be a non-empty string")
    no_comments = re.sub(r"--[^\n]*", "", ddl)
    no_comments = re.sub(r"/\*.*?\*/", "", no_comments, flags=re.DOTALL)
    # Append trailing semicolon only if a CREATE TABLE lacks one.
    text = no_comments.strip()
    if not text.endswith(";"):
        text += ";"

    tables: list[dict[str, Any]] = []
    relations: list[dict[str, Any]] = []
    for match in _CREATE_RE.finditer(text):
        tname = _strip_ident(match.group(1))
        body = match.group(2)
        cols: list[dict[str, Any]] = []
        pk_cols: set[str] = set()
        for raw_item in _split_top_level(body):
            upper = raw_item.upper()
            pk_match = _PK_CLAUSE_RE.match(raw_item)
            if pk_match:
                for c in pk_match.group(1).split(","):
                    pk_cols.add(_strip_ident(c))
                continue
            fk_match = _FK_CLAUSE_RE.match(raw_item)
            if fk_match:
                src_col = _strip_ident(fk_match.group(1))
                dst_tbl = _strip_ident(fk_match.group(2))
                dst_col = _strip_ident(fk_match.group(3))
                relations.append({
                    "from_table": tname,
                    "from_column": src_col,
                    "to_table": dst_tbl,
                    "to_column": dst_col,
                    "cardinality": "many_to_one",
                })
                continue
            if upper.startswith(("UNIQUE ", "UNIQUE(", "CHECK ", "CHECK(", "INDEX ", "KEY ")):
                continue
            col_match = _COL_RE.match(raw_item)
            if not col_match:
                continue
            cname = _strip_ident(col_match.group(1))
            ctype = col_match.group(2).strip()
            rest = col_match.group(3)
            rest_up = rest.upper()
            is_pk = "PRIMARY KEY" in rest_up
            is_unique = "UNIQUE" in rest_up
            not_null = "NOT NULL" in rest_up or is_pk
            if is_pk:
                pk_cols.add(cname)
            ref_match = _INLINE_REF_RE.search(rest)
            if ref_match:
                dst_tbl = _strip_ident(ref_match.group(1))
                dst_col = _strip_ident(ref_match.group(2)) if ref_match.group(2) else "id"
                relations.append({
                    "from_table": tname,
                    "from_column": cname,
                    "to_table": dst_tbl,
                    "to_column": dst_col,
                    "cardinality": "one_to_one" if is_unique else "many_to_one",
                })
            cols.append({
                "name": cname,
                "type": ctype,
                "pk": is_pk,
                "fk": ref_match is not None,
                "unique": is_unique,
                "nullable": not not_null,
            })

        fk_set = {r["from_column"] for r in relations if r["from_table"] == tname}
        for col in cols:
            if col["name"] in pk_cols:
                col["pk"] = True
                col["nullable"] = False
            if col["name"] in fk_set:
                col["fk"] = True
        tables.append({"name": tname, "columns": cols})

    if not tables:
        raise ValueError("No valid CREATE TABLE statements found in ddl")
    return {"tables": tables, "relations": relations}


def _normalize_schema(
    tables: list[dict[str, Any]] | None = None,
    relations: list[dict[str, Any]] | None = None,
    ddl: str | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if ddl is not None:
        parsed = parse_ddl(ddl)
        return parsed["tables"], parsed["relations"]
    if not isinstance(tables, list) or not tables:
        raise ValueError("Provide either non-empty 'tables' or 'ddl'")
    norm_tables: list[dict[str, Any]] = []
    norm_rels: list[dict[str, Any]] = list(relations or [])
    for idx, tbl in enumerate(tables):
        if not isinstance(tbl, dict) or not tbl.get("name"):
            raise ValueError(f"tables[{idx}] must be an object with 'name'")
        tname = str(tbl["name"]).strip()
        cols: list[dict[str, Any]] = []
        for col in tbl.get("columns", []):
            if not isinstance(col, dict) or not col.get("name"):
                raise ValueError(f"Invalid column definition in table {tname!r}")
            cols.append({
                "name": str(col["name"]).strip(),
                "type": str(col.get("type", "text")).strip(),
                "pk": bool(col.get("pk", False)),
                "fk": bool(col.get("fk", False)),
                "unique": bool(col.get("unique", False)),
                "nullable": bool(col.get("nullable", not col.get("pk", False))),
            })
            if col.get("references"):
                ref = str(col["references"])
                if "." in ref:
                    rt, rc = ref.split(".", 1)
                else:
                    rt, rc = ref, "id"
                norm_rels.append({
                    "from_table": tname,
                    "from_column": str(col["name"]).strip(),
                    "to_table": rt.strip(),
                    "to_column": rc.strip(),
                    "cardinality": "one_to_one" if col.get("unique") else "many_to_one",
                })
        norm_tables.append({"name": tname, "columns": cols})
    return norm_tables, norm_rels


def validate_schema(
    tables: list[dict[str, Any]] | None = None,
    relations: list[dict[str, Any]] | None = None,
    ddl: str | None = None,
) -> dict[str, Any]:
    """Validate referential integrity, PKs, duplicate names, FK types, and orphans."""
    norm_tables, norm_rels = _normalize_schema(tables, relations, ddl)
    issues: list[dict[str, Any]] = []
    table_map: dict[str, dict[str, dict[str, Any]]] = {}
    for tbl in norm_tables:
        tname = tbl["name"]
        if tname in table_map:
            issues.append({"severity": "error", "code": "duplicate_table", "table": tname, "message": f"Duplicate table {tname}"})
            continue
        col_map: dict[str, dict[str, Any]] = {}
        pk_count = 0
        for col in tbl["columns"]:
            cname = col["name"]
            if cname in col_map:
                issues.append({"severity": "error", "code": "duplicate_column", "table": tname, "column": cname, "message": f"Duplicate column {tname}.{cname}"})
            col_map[cname] = col
            if col["pk"]:
                pk_count += 1
        if pk_count == 0:
            issues.append({"severity": "warning", "code": "missing_primary_key", "table": tname, "message": f"Table {tname} has no primary key"})
        table_map[tname] = col_map

    connected: set[str] = set()
    for rel in norm_rels:
        ft, fc = rel["from_table"], rel["from_column"]
        tt, tc = rel["to_table"], rel["to_column"]
        if ft not in table_map or fc not in table_map.get(ft, {}):
            issues.append({"severity": "error", "code": "dangling_fk_source", "relation": rel, "message": f"FK source {ft}.{fc} does not exist"})
            continue
        if tt not in table_map or tc not in table_map.get(tt, {}):
            issues.append({"severity": "error", "code": "dangling_fk_target", "relation": rel, "message": f"FK target {tt}.{tc} does not exist"})
            continue
        connected.add(ft)
        connected.add(tt)
        src_t = _base_type(table_map[ft][fc]["type"])
        dst_t = _base_type(table_map[tt][tc]["type"])
        if src_t != dst_t:
            issues.append({
                "severity": "warning",
                "code": "fk_type_mismatch",
                "relation": rel,
                "message": f"FK type mismatch: {ft}.{fc} ({src_t}) -> {tt}.{tc} ({dst_t})",
            })

    orphans = [t["name"] for t in norm_tables if len(norm_tables) > 1 and t["name"] not in connected]
    for orph in orphans:
        issues.append({"severity": "info", "code": "orphan_table", "table": orph, "message": f"Table {orph} has no relationships"})

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "table_count": len(norm_tables),
        "relation_count": len(norm_rels),
        "orphan_tables": orphans,
        "error_count": errors,
        "issue_count": len(issues),
        "issues": issues,
    }


def compute_layout(
    tables: list[dict[str, Any]] | None = None,
    relations: list[dict[str, Any]] | None = None,
    ddl: str | None = None,
    columns: int | None = None,
    gap_x: int = 80,
    gap_y: int = 56,
) -> dict[str, Any]:
    """Compute auto-layout grid positions for ERD tables and edge anchors."""
    norm_tables, norm_rels = _normalize_schema(tables, relations, ddl)
    n = len(norm_tables)
    grid_cols = max(1, int(columns)) if columns else max(1, math.ceil(math.sqrt(n)))
    margin = 40
    header_h = 34
    row_h = 24

    # Sort tables with higher relationship degree first for cleaner central placement.
    degree: dict[str, int] = {t["name"]: 0 for t in norm_tables}
    for r in norm_rels:
        if r["from_table"] in degree:
            degree[r["from_table"]] += 1
        if r["to_table"] in degree:
            degree[r["to_table"]] += 1
    ordered = sorted(norm_tables, key=lambda t: (-degree[t["name"]], t["name"]))

    sizes: dict[str, tuple[int, int]] = {}
    for tbl in ordered:
        max_chars = max([len(tbl["name"]) + 4] + [len(c["name"]) + len(c["type"]) + 8 for c in tbl["columns"]])
        node_w = max(210, min(380, max_chars * 8 + 28))
        node_h = header_h + max(1, len(tbl["columns"])) * row_h + 10
        sizes[tbl["name"]] = (node_w, node_h)

    rows_count = math.ceil(n / grid_cols)
    col_widths = [0] * grid_cols
    row_heights = [0] * rows_count
    for idx, tbl in enumerate(ordered):
        r, c = divmod(idx, grid_cols)
        tw, th = sizes[tbl["name"]]
        col_widths[c] = max(col_widths[c], tw)
        row_heights[r] = max(row_heights[r], th)

    nodes: list[dict[str, Any]] = []
    node_map: dict[str, dict[str, Any]] = {}
    for idx, tbl in enumerate(ordered):
        r, c = divmod(idx, grid_cols)
        x = margin + sum(col_widths[:c]) + c * gap_x
        y = margin + 40 + sum(row_heights[:r]) + r * gap_y
        tw, th = sizes[tbl["name"]]
        node = {
            "name": tbl["name"],
            "x": x,
            "y": y,
            "width": tw,
            "height": th,
            "header_height": header_h,
            "row_height": row_h,
            "degree": degree[tbl["name"]],
            "columns": tbl["columns"],
        }
        nodes.append(node)
        node_map[tbl["name"]] = node

    edges: list[dict[str, Any]] = []
    for rel in norm_rels:
        src = node_map.get(rel["from_table"])
        dst = node_map.get(rel["to_table"])
        if not src or not dst:
            continue
        sx = src["x"] + src["width"] if src["x"] < dst["x"] else src["x"]
        dx = dst["x"] if src["x"] < dst["x"] else dst["x"] + dst["width"]
        sy = src["y"] + src["header_height"] + src["row_height"] // 2
        dy = dst["y"] + dst["header_height"] + dst["row_height"] // 2
        for ci, col in enumerate(src["columns"]):
            if col["name"] == rel["from_column"]:
                sy = src["y"] + src["header_height"] + ci * row_h + row_h // 2 + 4
                break
        for ci, col in enumerate(dst["columns"]):
            if col["name"] == rel["to_column"]:
                dy = dst["y"] + dst["header_height"] + ci * row_h + row_h // 2 + 4
                break
        edges.append({
            **rel,
            "x1": sx,
            "y1": sy,
            "x2": dx,
            "y2": dy,
        })

    canvas_w = margin * 2 + sum(col_widths) + max(0, grid_cols - 1) * gap_x
    canvas_h = margin * 2 + 40 + sum(row_heights) + max(0, rows_count - 1) * gap_y
    return {
        "width": canvas_w,
        "height": canvas_h,
        "grid_columns": grid_cols,
        "nodes": nodes,
        "edges": edges,
    }


def _mermaid_type(dtype: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", dtype.strip()) or "string"


def render_mermaid_erd(
    tables: list[dict[str, Any]] | None = None,
    relations: list[dict[str, Any]] | None = None,
    ddl: str | None = None,
    title: str = "",
) -> dict[str, Any]:
    """Render standard Mermaid erDiagram syntax."""
    norm_tables, norm_rels = _normalize_schema(tables, relations, ddl)
    lines: list[str] = []
    if title:
        lines.append("---")
        lines.append(f"title: {title}")
        lines.append("---")
    lines.append("erDiagram")
    for tbl in norm_tables:
        lines.append(f"    {tbl['name']} {{")
        for col in tbl["columns"]:
            flags: list[str] = []
            if col["pk"]:
                flags.append("PK")
            if col["fk"]:
                flags.append("FK")
            if col["unique"] and not col["pk"]:
                flags.append("UK")
            suffix = f" {','.join(flags)}" if flags else ""
            lines.append(f"        {_mermaid_type(col['type'])} {col['name']}{suffix}")
        lines.append("    }")
    for rel in norm_rels:
        sym = "||--||" if rel.get("cardinality") == "one_to_one" else "||--o{"
        lines.append(
            f'    {rel["to_table"]} {sym} {rel["from_table"]} : "{rel["from_column"]}"'
        )
    return {
        "format": "mermaid",
        "table_count": len(norm_tables),
        "relation_count": len(norm_rels),
        "mermaid": "\n".join(lines),
    }


def render_svg_erd(
    tables: list[dict[str, Any]] | None = None,
    relations: list[dict[str, Any]] | None = None,
    ddl: str | None = None,
    title: str = "Entity-Relationship Diagram",
    theme: str = "light",
    columns: int | None = None,
) -> dict[str, Any]:
    """Render an accessible dark/light SVG ERD with XML escaping and tooltips."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    layout = compute_layout(tables, relations, ddl, columns=columns)
    w, h = layout["width"], layout["height"]
    desc = f"ERD with {len(layout['nodes'])} tables and {len(layout['edges'])} relationships."
    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'role="img" aria-labelledby="erd-title erd-desc" style="font-family:{_FONT};background:{th["bg"]}">',
        f'<title id="erd-title">{_esc(title)}</title>',
        f'<desc id="erd-desc">{_esc(desc)}</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="40" y="34" fill="{th["text"]}" font-size="18" font-weight="700">{_esc(title)}</text>',
    ]

    for edge in layout["edges"]:
        mx = (edge["x1"] + edge["x2"]) / 2.0
        d = f"M {edge['x1']:.1f} {edge['y1']:.1f} C {mx:.1f} {edge['y1']:.1f}, {mx:.1f} {edge['y2']:.1f}, {edge['x2']:.1f} {edge['y2']:.1f}"
        tip = f"{edge['from_table']}.{edge['from_column']} -> {edge['to_table']}.{edge['to_column']}"
        parts.append(f'<path d="{d}" fill="none" stroke="{th["edge"]}" stroke-width="1.8"><title>{_esc(tip)}</title></path>')
        parts.append(f'<circle cx="{edge["x2"]:.1f}" cy="{edge["y2"]:.1f}" r="3.5" fill="{th["fk"]}"/>')

    for node in layout["nodes"]:
        is_orphan = len(layout["nodes"]) > 1 and node["degree"] == 0
        stroke = th["orphan_border"] if is_orphan else th["border"]
        x, y, nw, nh = node["x"], node["y"], node["width"], node["height"]
        hh, rh = node["header_height"], node["row_height"]
        parts.append(f'<g class="erd-table">')
        parts.append(f'<rect x="{x}" y="{y}" width="{nw}" height="{nh}" rx="6" fill="{th["card"]}" stroke="{stroke}" stroke-width="1.5"/>')
        parts.append(f'<rect x="{x}" y="{y}" width="{nw}" height="{hh}" rx="6" fill="{th["header"]}"/>')
        parts.append(f'<text x="{x + 12}" y="{y + 22}" fill="{th["header_text"]}" font-size="13" font-weight="700">{_esc(node["name"])}</text>')
        for ci, col in enumerate(node["columns"]):
            ry = y + hh + ci * rh + 18
            badge = "PK " if col["pk"] else ("FK " if col["fk"] else "   ")
            b_color = th["pk"] if col["pk"] else (th["fk"] if col["fk"] else th["muted"])
            parts.append(f'<text x="{x + 10}" y="{ry}" fill="{b_color}" font-size="11" font-weight="700">{badge.strip()}</text>')
            parts.append(f'<text x="{x + 34}" y="{ry}" fill="{th["text"]}" font-size="11.5">{_esc(col["name"])}</text>')
            parts.append(f'<text x="{x + nw - 10}" y="{ry}" text-anchor="end" fill="{th["muted"]}" font-size="10.5">{_esc(col["type"])}</text>')
        parts.append("</g>")

    parts.append("</svg>")
    return {
        "format": "svg",
        "theme": t_key,
        "width": w,
        "height": h,
        "table_count": len(layout["nodes"]),
        "relation_count": len(layout["edges"]),
        "accessible": True,
        "svg": "\n".join(parts),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "parse_ddl":
            res = parse_ddl(payload["ddl"])
        elif name == "validate_schema":
            res = validate_schema(payload.get("tables"), payload.get("relations"), payload.get("ddl"))
        elif name == "compute_layout":
            res = compute_layout(
                payload.get("tables"),
                payload.get("relations"),
                payload.get("ddl"),
                columns=payload.get("columns"),
                gap_x=int(payload.get("gap_x", 80)),
                gap_y=int(payload.get("gap_y", 56)),
            )
        elif name == "render_mermaid_erd":
            res = render_mermaid_erd(
                payload.get("tables"),
                payload.get("relations"),
                payload.get("ddl"),
                title=str(payload.get("title", "")),
            )
        elif name == "render_svg_erd":
            res = render_svg_erd(
                payload.get("tables"),
                payload.get("relations"),
                payload.get("ddl"),
                title=str(payload.get("title", "Entity-Relationship Diagram")),
                theme=str(payload.get("theme", "light")),
                columns=payload.get("columns"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="ERD schema analyzer and SVG/Mermaid generator")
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
