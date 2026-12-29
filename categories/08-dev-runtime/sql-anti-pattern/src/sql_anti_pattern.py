"""Pure-stdlib offline SQL query performance and correctness anti-pattern linter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-sql-anti-pattern"

_RULE_CATALOG: dict[str, dict[str, str]] = {
    "SA001": {"severity": "high", "title": "Leading-wildcard LIKE prevents B-tree index usage", "hint": "Use prefix LIKE 'term%', a trigram/inverted index, or full-text search."},
    "SA002": {"severity": "high", "title": "Function applied to column in WHERE predicate", "hint": "Rewrite into a range predicate or add a matching functional/expression index."},
    "SA003": {"severity": "medium", "title": "Cross-column OR predicate may break index scan", "hint": "Consider rewriting disjoint OR branches as UNION ALL queries or using composite indexes."},
    "SA004": {"severity": "critical", "title": "NOT IN (SELECT ...) NULL-poisoning trap", "hint": "Replace with NOT EXISTS (...) so a single NULL in the subquery does not empty the result."},
    "SA005": {"severity": "critical", "title": "Direct = NULL or != NULL comparison", "hint": "Use 'IS NULL' or 'IS NOT NULL' for SQL three-valued NULL logic."},
    "SA006": {"severity": "low", "title": "SELECT * fetches unnecessary columns", "hint": "List explicit columns to enable covering indexes and reduce network/memory overhead."},
    "SA007": {"severity": "medium", "title": "SELECT DISTINCT may mask duplicate join fan-out", "hint": "Verify join cardinality or replace DISTINCT with EXISTS/semi-join."},
    "SA008": {"severity": "medium", "title": "Deep OFFSET pagination degrades linearly", "hint": "Switch to keyset/cursor pagination using an indexed monotonic column."},
    "SA009": {"severity": "low", "title": "UNION triggers hidden sort/deduplication", "hint": "Use UNION ALL when duplicates are impossible or acceptable."},
    "SA010": {"severity": "medium", "title": "Implicit comma-join risks accidental Cartesian product", "hint": "Use explicit INNER JOIN ... ON ... syntax for clarity and join-condition safety."},
    "SA011": {"severity": "high", "title": "ORDER BY RANDOM()/RAND() forces full-table shuffle", "hint": "Sample by indexed numeric ID range or precomputed random bucket instead."},
    "SA012": {"severity": "medium", "title": "Arithmetic expression on column in WHERE predicate", "hint": "Move arithmetic to the right-hand literal side so the index on the column remains usable."},
}

_PENALTY = {"critical": 25, "high": 16, "medium": 10, "low": 4}

_LEADING_LIKE_RE = re.compile(r"\bLIKE\s+'%[^']*'", re.IGNORECASE)
_FUNC_WHERE_RE = re.compile(r"\bWHERE\b.+?\b(LOWER|UPPER|DATE|YEAR|MONTH|CAST|COALESCE|SUBSTR|SUBSTRING|TRIM)\s*\(\s*([A-Za-z_][A-Za-z0-9_.]*)", re.IGNORECASE | re.DOTALL)
_OR_CROSS_COL_RE = re.compile(r"\bWHERE\b[^;]*\b([A-Za-z_][A-Za-z0-9_.]*)\s*=\s*[^;\n]+\bOR\b\s*([A-Za-z_][A-Za-z0-9_.]*)\s*=", re.IGNORECASE)
_NOT_IN_SUB_RE = re.compile(r"\bNOT\s+IN\s*\(\s*SELECT\b", re.IGNORECASE)
_EQ_NULL_RE = re.compile(r"(?:=|!=|<>)\s*NULL\b", re.IGNORECASE)
_SELECT_STAR_RE = re.compile(r"\bSELECT\s+\*", re.IGNORECASE)
_DISTINCT_RE = re.compile(r"\bSELECT\s+DISTINCT\b", re.IGNORECASE)
_OFFSET_RE = re.compile(r"\bOFFSET\s+(\d+)", re.IGNORECASE)
_UNION_RE = re.compile(r"\bUNION\b(?!\s+ALL\b)", re.IGNORECASE)
_COMMA_JOIN_RE = re.compile(r"\bFROM\s+[A-Za-z_][A-Za-z0-9_.]*(?:\s+(?:AS\s+)?[A-Za-z_][A-Za-z0-9_]*)?\s*,\s*[A-Za-z_][A-Za-z0-9_.]*", re.IGNORECASE)
_ORDER_RAND_RE = re.compile(r"\bORDER\s+BY\s+(?:RAND|RANDOM)\s*\(\s*\)", re.IGNORECASE)
_ARITH_COL_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_.]*)\s*[+\-*/]\s*\d+\s*(?:=|!=|<>|>=|<=|>|<)", re.IGNORECASE)

_REWRITE_EXAMPLES: dict[str, str] = {
    "SA001": "WHERE name LIKE 'term%' -- or use a trigram/GIN index for substring search",
    "SA002": "WHERE created_at >= '2026-01-01' AND created_at < '2027-01-01'",
    "SA003": "SELECT ... WHERE col_a = :a UNION ALL SELECT ... WHERE col_b = :b AND col_a <> :a",
    "SA004": "WHERE NOT EXISTS (SELECT 1 FROM other o WHERE o.id = t.other_id)",
    "SA005": "WHERE deleted_at IS NULL",
    "SA006": "SELECT id, name, status FROM table_name",
    "SA007": "WHERE EXISTS (SELECT 1 FROM child c WHERE c.parent_id = p.id)",
    "SA008": "WHERE id > :last_seen_id ORDER BY id ASC LIMIT 20",
    "SA009": "SELECT ... UNION ALL SELECT ...",
    "SA010": "FROM table_a a INNER JOIN table_b b ON a.b_id = b.id",
    "SA011": "WHERE id >= :random_id ORDER BY id LIMIT 10",
    "SA012": "WHERE amount > :threshold - 10",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_query",
        "description": "Audit a SQL query string for performance and correctness anti-patterns (SA001-SA009).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "max_offset": {"type": "integer"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "lint_batch",
        "description": "Audit multiple named SQL queries and rank worst-scoring queries first.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "queries": {"type": "object", "description": "Mapping of query label to SQL text."},
                "max_offset": {"type": "integer"},
            },
            "required": ["queries"],
        },
    },
    {
        "name": "check_sargability",
        "description": "Return only SARGability/index-breaking findings (SA001-SA003).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "check_correctness",
        "description": "Return only NULL/correctness trap findings (SA004-SA005).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "explain_rule",
        "description": "Explain a rule code (SA001-SA012) or list all built-in rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
            },
        },
    },
    {
        "name": "suggest_rewrites",
        "description": "Return concrete SQL rewrite patterns for anti-patterns detected in a query.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
            },
            "required": ["sql"],
        },
    },
]


def _clean_sql(sql: str) -> str:
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("sql must be a non-empty string")
    out = re.sub(r"--[^\n]*", " ", sql)
    out = re.sub(r"/\*.*?\*/", " ", out, flags=re.DOTALL)
    return out


def _finding(code: str, detail: str) -> dict[str, str]:
    meta = _RULE_CATALOG[code]
    return {"code": code, "severity": meta["severity"], "title": meta["title"], "detail": detail, "hint": meta["hint"]}


def lint_query(sql: str, max_offset: int = 100) -> dict[str, Any]:
    """Audit a single SQL query against rules SA001-SA009."""
    cleaned = _clean_sql(sql)
    findings: list[dict[str, str]] = []

    if _LEADING_LIKE_RE.search(cleaned):
        findings.append(_finding("SA001", "Leading wildcard LIKE '%...' prevents standard B-tree index prefix lookup"))

    # Check function-on-column inside WHERE clause (before GROUP/ORDER/LIMIT).
    where_m = re.search(r"\bWHERE\b(.+?)(?:\bGROUP\s+BY\b|\bORDER\s+BY\b|\bLIMIT\b|;|$)", cleaned, re.IGNORECASE | re.DOTALL)
    if where_m:
        wtxt = "WHERE " + where_m.group(1)
        seen_funcs: set[tuple[str, str]] = set()
        for fm in _FUNC_WHERE_RE.finditer(wtxt):
            pair = (fm.group(1).upper(), fm.group(2).lower())
            if pair not in seen_funcs:
                seen_funcs.add(pair)
                findings.append(_finding("SA002", f"Function {pair[0]}({fm.group(2)}) wraps column inside WHERE predicate"))
        om = _OR_CROSS_COL_RE.search(wtxt)
        if om and om.group(1).lower() != om.group(2).lower():
            findings.append(_finding("SA003", f"OR combines distinct columns '{om.group(1)}' and '{om.group(2)}'"))

    if _NOT_IN_SUB_RE.search(cleaned):
        findings.append(_finding("SA004", "NOT IN (SELECT ...) returns zero rows if subquery emits any NULL"))
    if _EQ_NULL_RE.search(cleaned):
        findings.append(_finding("SA005", "Comparison using '= NULL' or '!= NULL' always evaluates to UNKNOWN"))
    if _SELECT_STAR_RE.search(cleaned):
        findings.append(_finding("SA006", "SELECT * detected; project explicit columns"))
    if _DISTINCT_RE.search(cleaned):
        findings.append(_finding("SA007", "SELECT DISTINCT detected; confirm join cardinality"))
    off_m = _OFFSET_RE.search(cleaned)
    if off_m and int(off_m.group(1)) >= max_offset:
        findings.append(_finding("SA008", f"OFFSET {off_m.group(1)} exceeds threshold {max_offset}"))
    if _UNION_RE.search(cleaned):
        findings.append(_finding("SA009", "UNION without ALL triggers extra sort/deduplication"))
    if _COMMA_JOIN_RE.search(cleaned):
        findings.append(_finding("SA010", "Implicit comma-join in FROM clause risks accidental Cartesian product"))
    if _ORDER_RAND_RE.search(cleaned):
        findings.append(_finding("SA011", "ORDER BY RAND()/RANDOM() sorts the full table on every request"))
    if where_m and _ARITH_COL_RE.search(where_m.group(1)):
        findings.append(_finding("SA012", "Arithmetic operation applied directly to a column inside WHERE"))

    penalty = sum(_PENALTY.get(f["severity"], 5) for f in findings)
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "counts_by_code": dict(Counter(f["code"] for f in findings)),
        "findings": findings,
    }


def lint_batch(queries: dict[str, str], max_offset: int = 100) -> dict[str, Any]:
    """Audit multiple named SQL queries and rank lowest score first."""
    if not isinstance(queries, dict) or not queries:
        raise ValueError("queries must be a non-empty object")
    rows: list[dict[str, Any]] = []
    for name, sql in sorted(queries.items()):
        rep = lint_query(sql, max_offset=max_offset)
        rows.append({"name": name, "score": rep["score"], "grade": rep["grade"], "finding_count": rep["finding_count"]})
    rows.sort(key=lambda r: r["score"])
    return {"query_count": len(rows), "total_findings": sum(r["finding_count"] for r in rows), "queries": rows}


def check_sargability(sql: str) -> dict[str, Any]:
    """Return only SA001-SA003 index-breaking findings."""
    rep = lint_query(sql)
    hits = [f for f in rep["findings"] if f["code"] in ("SA001", "SA002", "SA003")]
    return {"sargable": len(hits) == 0, "count": len(hits), "findings": hits}


def check_correctness(sql: str) -> dict[str, Any]:
    """Return only SA004-SA005 NULL/logic correctness trap findings."""
    rep = lint_query(sql)
    hits = [f for f in rep["findings"] if f["code"] in ("SA004", "SA005")]
    return {"safe": len(hits) == 0, "count": len(hits), "findings": hits}


def explain_rule(code: str | None = None) -> dict[str, Any]:
    """Explain one rule code or list all built-in rules."""
    if not code:
        return {"count": len(_RULE_CATALOG), "rules": _RULE_CATALOG}
    key = code.strip().upper()
    if key not in _RULE_CATALOG:
        raise ValueError(f"Unknown rule code: {code}")
    return {"code": key, **_RULE_CATALOG[key]}


def suggest_rewrites(sql: str) -> dict[str, Any]:
    """Return concrete SQL rewrite templates for each detected anti-pattern."""
    rep = lint_query(sql)
    suggestions: list[dict[str, str]] = []
    seen_codes: set[str] = set()
    for f in rep["findings"]:
        code = f["code"]
        if code in seen_codes:
            continue
        seen_codes.add(code)
        suggestions.append({
            "code": code,
            "severity": f["severity"],
            "title": f["title"],
            "rewrite_example": _REWRITE_EXAMPLES.get(code, f["hint"]),
        })
    return {
        "score": rep["score"],
        "grade": rep["grade"],
        "suggestion_count": len(suggestions),
        "suggestions": suggestions,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "lint_query":
            result = lint_query(payload["sql"], max_offset=int(payload.get("max_offset", 100)))
        elif name == "lint_batch":
            result = lint_batch(payload["queries"], max_offset=int(payload.get("max_offset", 100)))
        elif name == "check_sargability":
            result = check_sargability(payload["sql"])
        elif name == "check_correctness":
            result = check_correctness(payload["sql"])
        elif name == "suggest_rewrites":
            result = suggest_rewrites(payload["sql"])
        elif name == "explain_rule":
            result = explain_rule(payload.get("code"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline SQL query anti-pattern linter")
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
