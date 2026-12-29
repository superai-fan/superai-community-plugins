"""Pure-stdlib relational DDL normalization checker and anti-pattern advisor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from typing import Any

PLUGIN_ID = "superai-sql-schema-normalize"

_RULE_CATALOG: dict[str, dict[str, str]] = {
    "SN001": {
        "severity": "critical",
        "nf": "1NF",
        "title": "Missing primary key",
        "remediation": "Add a stable single or composite PRIMARY KEY to uniquely identify every row.",
    },
    "SN002": {
        "severity": "high",
        "nf": "3NF",
        "title": "Foreign key lacks leading index",
        "remediation": "Create a B-tree index starting with the FK column to prevent full scans on joins and deletes.",
    },
    "SN003": {
        "severity": "medium",
        "nf": "1NF",
        "title": "Repeating numbered column group",
        "remediation": "Extract numbered columns (e.g., tag1, tag2, tag3) into a child join table.",
    },
    "SN004": {
        "severity": "medium",
        "nf": "1NF",
        "title": "Potential CSV/multi-value list column",
        "remediation": "Normalize comma-separated lists into a dedicated mapping table or typed relation.",
    },
    "SN005": {
        "severity": "high",
        "nf": "precision",
        "title": "Floating-point type used for monetary column",
        "remediation": "Replace FLOAT/DOUBLE/REAL with exact DECIMAL(p, s) or integer minor units (cents).",
    },
    "SN006": {
        "severity": "medium",
        "nf": "integrity",
        "title": "Nullable foreign-key join column",
        "remediation": "Declare FK columns NOT NULL unless optional association is explicitly required.",
    },
    "SN007": {
        "severity": "low",
        "nf": "3NF",
        "title": "Overly wide table (>20 columns)",
        "remediation": "Vertically partition rarely accessed or domain-distinct column groups into satellite tables.",
    },
    "SN008": {
        "severity": "medium",
        "nf": "EAV",
        "title": "Entity-Attribute-Value (EAV) anti-pattern detected",
        "remediation": "Model known attributes as typed columns or reserve JSONB for truly sparse metadata.",
    },
}

_SEVERITY_PENALTY = {"critical": 25, "high": 15, "medium": 8, "low": 4}
_MONEY_HINTS = ("price", "amount", "cost", "total", "balance", "salary", "fee", "revenue", "tax")
_CSV_HINTS = ("tags", "ids", "list", "csv", "roles", "categories", "emails", "phones")
_CREATE_TBL_RE = re.compile(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([`\"\[]?[A-Za-z_][A-Za-z0-9_.]*[`\"\]]?)\s*\(", re.IGNORECASE)
_CREATE_IDX_RE = re.compile(r"CREATE\s+(?:UNIQUE\s+)?INDEX\s+(?:IF\s+NOT\s+EXISTS\s+)?\S+\s+ON\s+([`\"\[]?[A-Za-z_][A-Za-z0-9_.]*[`\"\]]?)\s*\(([^)]+)\)", re.IGNORECASE)
_TBL_FK_RE = re.compile(r"FOREIGN\s+KEY\s*\(([^)]+)\)\s*REFERENCES\s+([`\"\[]?[A-Za-z_][A-Za-z0-9_.]*[`\"\]]?)\s*\(([^)]+)\)", re.IGNORECASE)
_INLINE_REF_RE = re.compile(r"\bREFERENCES\s+([`\"\[]?[A-Za-z_][A-Za-z0-9_.]*[`\"\]]?)\s*\(([^)]+)\)", re.IGNORECASE)
_TBL_PK_RE = re.compile(r"PRIMARY\s+KEY\s*\(([^)]+)\)", re.IGNORECASE)
_NUM_SUFFIX_RE = re.compile(r"^([a-z_]+?)_?(\d+)$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_normalization",
        "description": "Audit CREATE TABLE/INDEX DDL for 1NF-3NF readiness and relational anti-patterns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ddl": {"type": "string", "description": "SQL DDL containing CREATE TABLE and optional CREATE INDEX statements."},
                "wide_threshold": {"type": "integer"},
            },
            "required": ["ddl"],
        },
    },
    {
        "name": "find_antipatterns",
        "description": "Return anti-pattern findings filtered by minimum severity or specific rule codes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ddl": {"type": "string"},
                "codes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["ddl"],
        },
    },
    {
        "name": "suggest_fk_indexes",
        "description": "Generate CREATE INDEX statements for foreign-key columns missing a leading index.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ddl": {"type": "string"},
            },
            "required": ["ddl"],
        },
    },
    {
        "name": "score_normal_forms",
        "description": "Compute per-table 1NF, 2NF, and 3NF readiness scores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ddl": {"type": "string"},
            },
            "required": ["ddl"],
        },
    },
    {
        "name": "explain_rule",
        "description": "Explain a normalization rule code (SN001-SN008) or list all built-in rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
            },
        },
    },
]


def _clean(ident: str) -> str:
    return ident.strip().strip('`"[]').split(".")[-1]


def _split_top(text: str) -> list[str]:
    out: list[str] = []
    depth = 0
    quote: str | None = None
    buf: list[str] = []
    for ch in text:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
            buf.append(ch)
        elif ch == "(":
            depth += 1
            buf.append(ch)
        elif ch == ")":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == "," and depth == 0:
            s = "".join(buf).strip()
            if s:
                out.append(s)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        out.append(tail)
    return out


def _extract_paren(text: str, open_idx: int) -> str:
    depth = 0
    quote: str | None = None
    for i in range(open_idx, len(text)):
        ch = text[i]
        if quote:
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return text[open_idx + 1 : i]
    raise ValueError("Unbalanced parentheses in SQL DDL")


def _parse_schema(ddl: str) -> tuple[list[dict[str, Any]], dict[str, set[str]]]:
    if not isinstance(ddl, str) or not ddl.strip():
        raise ValueError("ddl must be a non-empty string")
    cleaned = re.sub(r"--[^\n]*", "", ddl)
    indexes: dict[str, set[str]] = defaultdict(set)
    for im in _CREATE_IDX_RE.finditer(cleaned):
        tname = _clean(im.group(1)).lower()
        cols = [_clean(c.split()[0]) for c in im.group(2).split(",") if c.strip()]
        if cols:
            indexes[tname].add(cols[0].lower())

    tables: list[dict[str, Any]] = []
    for tm in _CREATE_TBL_RE.finditer(cleaned):
        tname = _clean(tm.group(1))
        body = _extract_paren(cleaned, tm.end() - 1)
        columns: list[dict[str, Any]] = []
        pks: list[str] = []
        fks: list[dict[str, str]] = []
        for part in _split_top(body):
            up = part.upper().lstrip()
            if up.startswith(("CONSTRAINT ", "FOREIGN KEY", "PRIMARY KEY", "UNIQUE ", "CHECK ")):
                fkm = _TBL_FK_RE.search(part)
                if fkm:
                    fks.append({"column": _clean(fkm.group(1).split(",")[0]), "ref_table": _clean(fkm.group(2)), "ref_column": _clean(fkm.group(3).split(",")[0])})
                pkm = _TBL_PK_RE.search(part)
                if pkm and "PRIMARY KEY" in up[:30]:
                    pks.extend(_clean(c) for c in pkm.group(1).split(","))
                continue
            toks = part.split(None, 2)
            if len(toks) < 2:
                continue
            cname = _clean(toks[0])
            rest = " ".join(toks[1:])
            base_type = re.split(r"[\( ]", toks[1], maxsplit=1)[0].upper()
            rest_up = rest.upper()
            is_pk = "PRIMARY KEY" in rest_up
            nullable = not (is_pk or "NOT NULL" in rest_up)
            if is_pk:
                pks.append(cname)
            irm = _INLINE_REF_RE.search(rest)
            if irm:
                fks.append({"column": cname, "ref_table": _clean(irm.group(1)), "ref_column": _clean(irm.group(2).split(",")[0])})
            columns.append({"name": cname, "type": base_type, "nullable": nullable, "primary_key": is_pk})
        if pks:
            indexes[tname.lower()].add(pks[0].lower())
        tables.append({"name": tname, "columns": columns, "primary_keys": list(dict.fromkeys(pks)), "foreign_keys": fks})
    if not tables:
        raise ValueError("No CREATE TABLE statements found in ddl")
    return tables, indexes


def _finding(code: str, table: str, detail: str, column: str | None = None) -> dict[str, Any]:
    meta = _RULE_CATALOG[code]
    return {
        "code": code,
        "severity": meta["severity"],
        "nf": meta["nf"],
        "table": table,
        "column": column,
        "title": meta["title"],
        "detail": detail,
        "remediation": meta["remediation"],
    }


def audit_normalization(ddl: str, wide_threshold: int = 20) -> dict[str, Any]:
    """Audit SQL DDL for 1NF-3NF readiness and relational anti-patterns."""
    tables, indexes = _parse_schema(ddl)
    findings: list[dict[str, Any]] = []

    for tbl in tables:
        tname = tbl["name"]
        cols = tbl["columns"]
        col_map = {c["name"].lower(): c for c in cols}
        lead_indexed = indexes.get(tname.lower(), set())

        if not tbl["primary_keys"]:
            findings.append(_finding("SN001", tname, f"Table '{tname}' defines no PRIMARY KEY"))

        for fk in tbl["foreign_keys"]:
            fc = fk["column"]
            if fc.lower() not in lead_indexed:
                findings.append(_finding("SN002", tname, f"Foreign key '{fc}' -> {fk['ref_table']}({fk['ref_column']}) has no leading index", column=fc))
            cinfo = col_map.get(fc.lower())
            if cinfo and cinfo["nullable"]:
                findings.append(_finding("SN006", tname, f"Foreign key column '{fc}' is nullable", column=fc))

        prefix_groups: dict[str, list[str]] = defaultdict(list)
        for col in cols:
            low = col["name"].lower()
            ctype = col["type"].upper()
            sm = _NUM_SUFFIX_RE.match(low)
            if sm:
                prefix_groups[sm.group(1)].append(col["name"])
            if any(h in low for h in _MONEY_HINTS) and ctype in ("FLOAT", "DOUBLE", "REAL"):
                findings.append(_finding("SN005", tname, f"Monetary column '{col['name']}' uses imprecise type {ctype}", column=col["name"]))
            if any(low == h or low.endswith("_" + h) for h in _CSV_HINTS) and any(t in ctype for t in ("CHAR", "TEXT", "STRING")):
                findings.append(_finding("SN004", tname, f"Column '{col['name']}' ({ctype}) may store delimited multi-value lists", column=col["name"]))

        for prefix, members in sorted(prefix_groups.items()):
            if len(members) >= 3:
                findings.append(_finding("SN003", tname, f"Repeating column group '{prefix}*': {members}"))

        if len(cols) > wide_threshold:
            findings.append(_finding("SN007", tname, f"Table has {len(cols)} columns (threshold {wide_threshold})"))

        col_names_low = set(col_map.keys())
        eav_score = sum(1 for k in ("entity_id", "attribute", "attr_name", "key", "meta_key", "value", "attr_value", "meta_value") if k in col_names_low)
        if eav_score >= 3 or ({"entity_id", "key", "value"} <= col_names_low) or ({"entity_id", "attribute", "value"} <= col_names_low):
            findings.append(_finding("SN008", tname, f"Table '{tname}' matches Entity-Attribute-Value shape"))

    penalty = sum(_SEVERITY_PENALTY.get(f["severity"], 5) for f in findings)
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "table_count": len(tables),
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
    }


def find_antipatterns(ddl: str, codes: list[str] | None = None) -> dict[str, Any]:
    """Return normalization anti-pattern findings optionally filtered by rule codes."""
    aud = audit_normalization(ddl)
    if codes:
        allow = {str(c).strip().upper() for c in codes}
        filtered = [f for f in aud["findings"] if f["code"] in allow]
    else:
        filtered = aud["findings"]
    return {"count": len(filtered), "findings": filtered}


def suggest_fk_indexes(ddl: str) -> dict[str, Any]:
    """Generate CREATE INDEX DDL for foreign keys lacking a leading index."""
    tables, indexes = _parse_schema(ddl)
    suggestions: list[dict[str, str]] = []
    for tbl in tables:
        tname = tbl["name"]
        lead_indexed = indexes.get(tname.lower(), set())
        for fk in tbl["foreign_keys"]:
            fc = fk["column"]
            if fc.lower() not in lead_indexed:
                idx_name = f"idx_{tname}_{fc}"
                suggestions.append({
                    "table": tname,
                    "column": fc,
                    "index_name": idx_name,
                    "ddl": f"CREATE INDEX {idx_name} ON {tname} ({fc});",
                })
    return {"suggestion_count": len(suggestions), "suggestions": suggestions}


def score_normal_forms(ddl: str) -> dict[str, Any]:
    """Compute per-table 1NF, 2NF, and 3NF readiness scores."""
    tables, _ = _parse_schema(ddl)
    aud = audit_normalization(ddl)
    by_table: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for f in aud["findings"]:
        by_table[f["table"]].append(f)

    scores: list[dict[str, Any]] = []
    for tbl in tables:
        tname = tbl["name"]
        tf = by_table.get(tname, [])
        nf1 = max(0, 100 - sum(40 if f["code"] == "SN001" else 20 for f in tf if f["nf"] == "1NF"))
        nf2 = max(0, 100 - (15 if len(tbl["primary_keys"]) > 1 else 0))
        nf3 = max(0, 100 - sum(25 if f["code"] == "SN002" else 15 for f in tf if f["nf"] in ("3NF", "EAV")))
        scores.append({"table": tname, "nf1_score": nf1, "nf2_score": nf2, "nf3_score": nf3})
    return {"table_count": len(scores), "tables": scores}


def explain_rule(code: str | None = None) -> dict[str, Any]:
    """Explain one normalization rule code or list all rules."""
    if not code:
        return {"count": len(_RULE_CATALOG), "rules": _RULE_CATALOG}
    key = code.strip().upper()
    if key not in _RULE_CATALOG:
        raise ValueError(f"Unknown rule code: {code}")
    return {"code": key, **_RULE_CATALOG[key]}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_normalization":
            result = audit_normalization(payload["ddl"], wide_threshold=int(payload.get("wide_threshold", 20)))
        elif name == "find_antipatterns":
            result = find_antipatterns(payload["ddl"], codes=payload.get("codes"))
        elif name == "suggest_fk_indexes":
            result = suggest_fk_indexes(payload["ddl"])
        elif name == "score_normal_forms":
            result = score_normal_forms(payload["ddl"])
        elif name == "explain_rule":
            result = explain_rule(payload.get("code"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline SQL schema normalizer and advisor")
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
