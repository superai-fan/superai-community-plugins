"""Pure-stdlib offline SQL UPSERT, MERGE, and ON CONFLICT idempotency linter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sql-merge-lint"

_ON_CONFLICT_RE = re.compile(
    r"INSERT\s+INTO\s+([`\"\[]?[A-Za-z_][A-Za-z0-9_.]*[`\"\]]?)\s*\(([^)]+)\).*?ON\s+CONFLICT\s*(?:\(([^)]+)\))?\s+DO\s+(NOTHING|UPDATE\s+SET\s+.+?)(?:;|$)",
    re.IGNORECASE | re.DOTALL,
)
_DUP_KEY_RE = re.compile(
    r"INSERT\s+INTO\s+([`\"\[]?[A-Za-z_][A-Za-z0-9_.]*[`\"\]]?)\s*\(([^)]+)\).*?ON\s+DUPLICATE\s+KEY\s+UPDATE\s+(.+?)(?:;|$)",
    re.IGNORECASE | re.DOTALL,
)
_MERGE_RE = re.compile(
    r"MERGE\s+INTO\s+([`\"\[]?[A-Za-z_][A-Za-z0-9_.]*[`\"\]]?)(?:\s+(?:AS\s+)?([A-Za-z_][A-Za-z0-9_]*))?\s+USING\s+.+?\s+ON\s+(.+?)\s+WHEN\b",
    re.IGNORECASE | re.DOTALL,
)
_RULE_CATALOG: dict[str, dict[str, str]] = {
    "MG001": {"severity": "high", "title": "Non-unique conflict/match key target", "hint": "Ensure ON CONFLICT or MERGE ON keys are backed by a PRIMARY KEY or UNIQUE constraint."},
    "MG002": {"severity": "high", "title": "Nullable conflict/match key column", "hint": "Match keys must be NOT NULL to avoid duplicate NULL rows on repeated upserts."},
    "MG003": {"severity": "high", "title": "Self-overwrite no-op assignment", "hint": "Assign EXCLUDED.<col> (or source.<col>) instead of overwriting a column with itself."},
    "MG004": {"severity": "critical", "title": "Non-idempotent additive update clause", "hint": "Replaying the statement doubles counts; set absolute values or guard with an event-id ledger."},
    "MG005": {"severity": "low", "title": "Missing updated_at timestamp bump", "hint": "Set updated_at = CURRENT_TIMESTAMP in update clauses for accurate CDC and debugging."},
    "MG006": {"severity": "medium", "title": "Unconditional DO UPDATE without IS DISTINCT FROM guard", "hint": "Add a WHERE guard checking values actually changed to prevent unnecessary WAL/write amplification."},
    "MG007": {"severity": "medium", "title": "ON CONFLICT omits explicit target columns", "hint": "Specify explicit conflict columns so unrelated constraint errors are not swallowed."},
}
_PENALTY = {"critical": 25, "high": 16, "medium": 10, "low": 4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_upsert",
        "description": "Lint SQL UPSERT/MERGE/ON CONFLICT statements against rules MG001-MG007.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "unique_keys": {"type": "array", "items": {"type": "string"}},
                "nullable_cols": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "parse_upsert",
        "description": "Parse UPSERT/MERGE statement kind, target table, match keys, and SET assignments.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "check_idempotency",
        "description": "Focus on idempotency hazards (MG001-MG004) in SQL upsert/merge statements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "unique_keys": {"type": "array", "items": {"type": "string"}},
                "nullable_cols": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "suggest_safe_upsert",
        "description": "Generate a hardened idempotent PostgreSQL INSERT ... ON CONFLICT template.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table": {"type": "string"},
                "key_cols": {"type": "array", "items": {"type": "string"}},
                "update_cols": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["table", "key_cols", "update_cols"],
        },
    },
    {
        "name": "explain_rule",
        "description": "Explain a rule code (MG001-MG007) or list all built-in rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
            },
        },
    },
]


def _clean_ident(raw: str) -> str:
    return raw.strip().strip('`"[]').split(".")[-1]


def _parse_assignments(set_clause: str) -> list[dict[str, str]]:
    core = re.split(r"\bWHERE\b", set_clause, maxsplit=1, flags=re.IGNORECASE)[0]
    out: list[dict[str, str]] = []
    for part in core.split(","):
        if "=" not in part:
            continue
        lhs, rhs = part.split("=", 1)
        out.append({"column": _clean_ident(lhs), "expr": rhs.strip()})
    return out


def parse_upsert(sql: str) -> dict[str, Any]:
    """Parse ON CONFLICT, ON DUPLICATE KEY UPDATE, or MERGE INTO SQL text."""
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("sql must be a non-empty string")
    cleaned = " ".join(re.sub(r"--[^\n]*", " ", sql).split())

    m = _ON_CONFLICT_RE.search(cleaned)
    if m:
        tbl = _clean_ident(m.group(1))
        insert_cols = [_clean_ident(c) for c in m.group(2).split(",") if c.strip()]
        target_cols = [_clean_ident(c) for c in (m.group(3) or "").split(",") if c.strip()]
        action_raw = m.group(4).strip()
        action = "do_nothing" if action_raw.upper() == "NOTHING" else "do_update"
        set_part = action_raw[10:].strip() if action == "do_update" else ""
        has_where = bool(re.search(r"\bWHERE\b", set_part, re.IGNORECASE))
        return {
            "kind": "on_conflict",
            "table": tbl,
            "insert_columns": insert_cols,
            "conflict_keys": target_cols,
            "action": action,
            "has_where_guard": has_where,
            "assignments": _parse_assignments(set_part) if set_part else [],
        }

    dm = _DUP_KEY_RE.search(cleaned)
    if dm:
        tbl = _clean_ident(dm.group(1))
        insert_cols = [_clean_ident(c) for c in dm.group(2).split(",") if c.strip()]
        set_part = dm.group(3).strip()
        return {
            "kind": "duplicate_key",
            "table": tbl,
            "insert_columns": insert_cols,
            "conflict_keys": [],
            "action": "do_update",
            "has_where_guard": False,
            "assignments": _parse_assignments(set_part),
        }

    mm = _MERGE_RE.search(cleaned)
    if mm:
        tbl = _clean_ident(mm.group(1))
        on_clause = mm.group(3).strip()
        keys = list(dict.fromkeys(re.findall(r"(?:\w+\.)?([A-Za-z_][A-Za-z0-9_]*)\s*=", on_clause)))
        set_m = re.search(r"\bUPDATE\s+SET\s+(.+?)(?:\bWHEN\b|;|$)", cleaned, re.IGNORECASE)
        set_part = set_m.group(1).strip() if set_m else ""
        has_and_guard = bool(re.search(r"\bWHEN\s+MATCHED\s+AND\b", cleaned, re.IGNORECASE))
        return {
            "kind": "merge",
            "table": tbl,
            "insert_columns": [],
            "conflict_keys": keys,
            "action": "do_update" if set_part else "do_nothing",
            "has_where_guard": has_and_guard,
            "assignments": _parse_assignments(set_part) if set_part else [],
        }

    raise ValueError("No ON CONFLICT, ON DUPLICATE KEY UPDATE, or MERGE INTO statement found")


def _finding(code: str, detail: str, column: str | None = None) -> dict[str, Any]:
    meta = _RULE_CATALOG[code]
    return {"code": code, "severity": meta["severity"], "column": column, "title": meta["title"], "detail": detail, "hint": meta["hint"]}


def lint_upsert(
    sql: str,
    unique_keys: list[str] | None = None,
    nullable_cols: list[str] | None = None,
) -> dict[str, Any]:
    """Lint SQL UPSERT/MERGE statements against rules MG001-MG007."""
    parsed = parse_upsert(sql)
    findings: list[dict[str, Any]] = []
    uniq_set = {k.lower() for k in unique_keys} if unique_keys is not None else None
    null_set = {c.lower() for c in (nullable_cols or [])}

    if parsed["kind"] == "on_conflict" and not parsed["conflict_keys"]:
        findings.append(_finding("MG007", "ON CONFLICT omits explicit target column list"))

    for key in parsed["conflict_keys"]:
        if uniq_set is not None and key.lower() not in uniq_set:
            findings.append(_finding("MG001", f"Conflict/match key '{key}' is not backed by a UNIQUE/PK index", column=key))
        if key.lower() in null_set:
            findings.append(_finding("MG002", f"Conflict/match key '{key}' is nullable", column=key))

    if parsed["action"] == "do_update":
        updated_names = {a["column"].lower() for a in parsed["assignments"]}
        for asn in parsed["assignments"]:
            col = asn["column"]
            expr = asn["expr"]
            expr_clean = _clean_ident(expr) if re.match(r"^[A-Za-z_][A-Za-z0-9_.]*$", expr) else ""
            if expr_clean.lower() == col.lower() and "excluded." not in expr.lower() and "src." not in expr.lower():
                findings.append(_finding("MG003", f"Column '{col}' appears assigned to itself ({col} = {expr})", column=col))
            if re.search(rf"\b{re.escape(col)}\s*[+\-*/]", expr, re.IGNORECASE):
                findings.append(_finding("MG004", f"Column '{col}' uses non-idempotent arithmetic update ({expr})", column=col))
        if "updated_at" not in updated_names and "modified_at" not in updated_names:
            findings.append(_finding("MG005", "Update clause does not refresh updated_at/modified_at timestamp"))
        if not parsed["has_where_guard"] and parsed["kind"] in ("on_conflict", "merge"):
            findings.append(_finding("MG006", "DO UPDATE lacks a WHERE / AND change-detection guard"))

    penalty = sum(_PENALTY.get(f["severity"], 5) for f in findings)
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "kind": parsed["kind"],
        "table": parsed["table"],
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
    }


def check_idempotency(
    sql: str,
    unique_keys: list[str] | None = None,
    nullable_cols: list[str] | None = None,
) -> dict[str, Any]:
    """Return only MG001-MG004 idempotency-critical findings."""
    rep = lint_upsert(sql, unique_keys=unique_keys, nullable_cols=nullable_cols)
    hits = [f for f in rep["findings"] if f["code"] in ("MG001", "MG002", "MG003", "MG004")]
    return {"idempotent": len(hits) == 0, "count": len(hits), "findings": hits}


def suggest_safe_upsert(table: str, key_cols: list[str], update_cols: list[str]) -> dict[str, Any]:
    """Generate a hardened idempotent PostgreSQL INSERT ... ON CONFLICT template."""
    if not key_cols or not update_cols:
        raise ValueError("key_cols and update_cols must be non-empty lists")
    all_cols = list(dict.fromkeys(key_cols + update_cols))
    placeholders = ", ".join(f":{c}" for c in all_cols)
    set_lines = [f"    {c} = EXCLUDED.{c}" for c in update_cols]
    set_lines.append("    updated_at = CURRENT_TIMESTAMP")
    guards = " OR ".join(f"{table}.{c} IS DISTINCT FROM EXCLUDED.{c}" for c in update_cols)
    sql = (
        f"INSERT INTO {table} ({', '.join(all_cols)})\n"
        f"VALUES ({placeholders})\n"
        f"ON CONFLICT ({', '.join(key_cols)}) DO UPDATE SET\n"
        + ",\n".join(set_lines)
        + f"\nWHERE {guards};"
    )
    return {"table": table, "sql": sql}


def explain_rule(code: str | None = None) -> dict[str, Any]:
    """Explain one rule code or list all built-in rules."""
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
        if name == "lint_upsert":
            result = lint_upsert(payload["sql"], unique_keys=payload.get("unique_keys"), nullable_cols=payload.get("nullable_cols"))
        elif name == "parse_upsert":
            result = parse_upsert(payload["sql"])
        elif name == "check_idempotency":
            result = check_idempotency(payload["sql"], unique_keys=payload.get("unique_keys"), nullable_cols=payload.get("nullable_cols"))
        elif name == "suggest_safe_upsert":
            result = suggest_safe_upsert(str(payload["table"]), list(payload["key_cols"]), list(payload["update_cols"]))
        elif name == "explain_rule":
            result = explain_rule(payload.get("code"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline SQL upsert and merge linter")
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
