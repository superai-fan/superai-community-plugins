"""Offline SQL query complexity & join-risk analyzer (superai-sql-cte-material)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sql-cte-material"

_SEVERITY_WEIGHTS = {"high": 20, "medium": 10, "low": 5}
_CROSS_JOIN_RE = re.compile(r"\bCROSS\s+JOIN\b", re.IGNORECASE)
_JOIN_KW_RE = re.compile(r"\b(?:INNER|LEFT|RIGHT|FULL|OUTER|CROSS)?\s*JOIN\b", re.IGNORECASE)
_LIKE_LEAD_WILD_RE = re.compile(r"\bLIKE\s+'%[^']*'", re.IGNORECASE)
_FUNC_WHERE_RE = re.compile(r"\bWHERE\b.+?\b(LOWER|UPPER|DATE|YEAR|MONTH|SUBSTR|CAST)\s*\(", re.IGNORECASE | re.DOTALL)
_SELECT_STAR_RE = re.compile(r"\bSELECT\s+(?:DISTINCT\s+)?\*", re.IGNORECASE)
_CTE_DEF_RE = re.compile(r"(?:\bWITH\b(?:\s+RECURSIVE)?|,)\s*([A-Za-z_][A-Za-z0-9_]*)\s+AS\s*\(", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_query_complexity",
        "description": "Audit SQL query for QM001-QM006 join, predicate, nesting, and CTE issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "max_joins": {"type": "integer", "default": 3},
                "max_nesting": {"type": "integer", "default": 2},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "audit_query_batch",
        "description": "Score multiple {name, sql} queries and rank highest-risk SQL statements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "queries": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"name": {"type": "string"}, "sql": {"type": "string"}},
                        "required": ["name", "sql"],
                    },
                }
            },
            "required": ["queries"],
        },
    },
    {
        "name": "check_cte_materialization",
        "description": "Count CTE references and recommend MATERIALIZED vs inline hints.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
    {
        "name": "detect_join_risks",
        "description": "Detect cartesian joins, missing ON/USING clauses, and deep join chains.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "max_joins": {"type": "integer", "default": 3},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "suggest_query_rewrites",
        "description": "Emit targeted SQL rewrite hints for QM001-QM006 findings.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
]


def _strip_comments(sql: str) -> str:
    no_block = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    return "\n".join(line[: line.find("--")] if "--" in line else line for line in no_block.splitlines())


def _subquery_depth(sql: str) -> int:
    # Track nesting depth of parenthesized SELECT blocks.
    max_depth = 0
    stack: list[bool] = []
    tokens = re.finditer(r"\(\s*SELECT\b|\(|\)", sql, re.IGNORECASE)
    cur_selects = 0
    for m in tokens:
        txt = m.group(0).upper()
        if txt.startswith("(") and "SELECT" in txt:
            stack.append(True)
            cur_selects += 1
            max_depth = max(max_depth, cur_selects)
        elif txt == "(":
            stack.append(False)
        elif txt == ")" and stack:
            if stack.pop():
                cur_selects -= 1
    return max_depth


def check_cte_materialization(sql: str) -> dict[str, Any]:
    if not isinstance(sql, str):
        raise ValueError("sql must be a string")
    cleaned = _strip_comments(sql)
    cte_names = [m.group(1).lower() for m in _CTE_DEF_RE.finditer(cleaned)]
    rows: list[dict[str, Any]] = []
    for name in dict.fromkeys(cte_names):
        refs = len(re.findall(rf"\b(?:FROM|JOIN)\s+{re.escape(name)}\b", cleaned, re.IGNORECASE))
        hint = "AS MATERIALIZED" if refs >= 2 else "AS NOT MATERIALIZED"
        rows.append({
            "cte": name,
            "reference_count": refs,
            "recommend_materialize": refs >= 2,
            "suggested_hint": hint,
        })
    return {
        "cte_count": len(rows),
        "materialization_candidates": sum(1 for r in rows if r["recommend_materialize"]),
        "ctes": rows,
    }


def _find_missing_on_joins(sql: str) -> int:
    # Split on JOIN keywords and inspect non-CROSS segments for ON / USING.
    parts = re.split(r"\b(?:INNER|LEFT|RIGHT|FULL|OUTER|CROSS)?\s*JOIN\b", sql, flags=re.IGNORECASE)
    joins = _JOIN_KW_RE.findall(sql)
    missing = 0
    for idx, kw in enumerate(joins):
        if "CROSS" in kw.upper():
            continue
        segment = parts[idx + 1] if idx + 1 < len(parts) else ""
        if not re.search(r"\b(ON|USING)\b", segment, re.IGNORECASE):
            missing += 1
    return missing


def analyze_query_complexity(sql: str, max_joins: int = 3, max_nesting: int = 2) -> dict[str, Any]:
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("sql must be a non-empty string")
    cleaned = _strip_comments(sql)
    findings: list[dict[str, Any]] = []

    cross_count = len(_CROSS_JOIN_RE.findall(cleaned))
    missing_on = _find_missing_on_joins(cleaned)
    total_joins = len(_JOIN_KW_RE.findall(cleaned))
    depth = _subquery_depth(cleaned)
    cte_info = check_cte_materialization(cleaned)

    if cross_count > 0 or missing_on > 0:
        findings.append({
            "rule": "QM001",
            "severity": "high",
            "message": f"Detected {cross_count} CROSS JOIN(s) and {missing_on} JOIN(s) without ON/USING.",
            "rewrite": "Add explicit ON/USING join keys or pre-aggregate lookup rows.",
        })
    if total_joins > max_joins:
        findings.append({
            "rule": "QM002",
            "severity": "medium",
            "message": f"Query performs {total_joins} joins (limit {max_joins}), risking row fan-out.",
            "rewrite": "Pre-aggregate child tables inside CTEs before joining.",
        })
    if _LIKE_LEAD_WILD_RE.search(cleaned):
        findings.append({
            "rule": "QM003",
            "severity": "medium",
            "message": "Leading-wildcard LIKE '%...' blocks B-tree index prefix scans.",
            "rewrite": "Use trigram/full-text indexing or prefix-anchored LIKE 'term%'.",
        })
    fm = _FUNC_WHERE_RE.search(cleaned)
    if fm:
        findings.append({
            "rule": "QM003",
            "severity": "medium",
            "message": f"Function wrapper '{fm.group(1).upper()}(...)' inside WHERE prevents simple index seeks.",
            "rewrite": "Rewrite as a range predicate or add a matching expression index.",
        })
    if depth > max_nesting:
        findings.append({
            "rule": "QM004",
            "severity": "medium",
            "message": f"Subquery nesting depth is {depth} (limit {max_nesting}).",
            "rewrite": "Flatten nested subqueries into readable named CTEs or joins.",
        })
    for cte in cte_info["ctes"]:
        if cte["recommend_materialize"]:
            findings.append({
                "rule": "QM005",
                "severity": "low",
                "message": f"CTE '{cte['cte']}' is referenced {cte['reference_count']} times.",
                "rewrite": f"Consider declaring {cte['cte']} AS MATERIALIZED (...) to avoid recomputation.",
            })
    if total_joins > 0 and _SELECT_STAR_RE.search(cleaned):
        findings.append({
            "rule": "QM006",
            "severity": "low",
            "message": "SELECT * combined with JOIN transfers unnecessary/duplicate columns.",
            "rewrite": "List explicit projected columns needed by the caller.",
        })

    penalty = sum(_SEVERITY_WEIGHTS.get(f["severity"], 5) for f in findings)
    score = max(0, 100 - penalty)
    by_rule: dict[str, int] = {}
    for f in findings:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    return {
        "score": score,
        "join_count": total_joins,
        "subquery_depth": depth,
        "cte_count": cte_info["cte_count"],
        "finding_count": len(findings),
        "by_rule": by_rule,
        "findings": findings,
    }


def audit_query_batch(queries: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for entry in queries:
        name = str(entry.get("name", "<query>"))
        rep = analyze_query_complexity(entry.get("sql", ""))
        rows.append({
            "name": name,
            "score": rep["score"],
            "join_count": rep["join_count"],
            "finding_count": rep["finding_count"],
        })
    rows.sort(key=lambda r: (r["score"], -r["finding_count"], r["name"]))
    return {
        "query_count": len(rows),
        "average_score": round(sum(r["score"] for r in rows) / len(rows), 2),
        "ranked_queries": rows,
    }


def detect_join_risks(sql: str, max_joins: int = 3) -> dict[str, Any]:
    rep = analyze_query_complexity(sql, max_joins=max_joins)
    hits = [f for f in rep["findings"] if f["rule"] in {"QM001", "QM002"}]
    return {"join_count": rep["join_count"], "risk_count": len(hits), "findings": hits}


def suggest_query_rewrites(sql: str) -> dict[str, Any]:
    rep = analyze_query_complexity(sql)
    rewrites = [
        {"rule": f["rule"], "severity": f["severity"], "rewrite": f["rewrite"], "reason": f["message"]}
        for f in rep["findings"]
    ]
    return {"score": rep["score"], "rewrite_count": len(rewrites), "rewrites": rewrites}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "analyze_query_complexity":
            result = analyze_query_complexity(
                sql=params["sql"],
                max_joins=int(params.get("max_joins", 3)),
                max_nesting=int(params.get("max_nesting", 2)),
            )
        elif name == "audit_query_batch":
            result = audit_query_batch(queries=params["queries"])
        elif name == "check_cte_materialization":
            result = check_cte_materialization(sql=params["sql"])
        elif name == "detect_join_risks":
            result = detect_join_risks(sql=params["sql"], max_joins=int(params.get("max_joins", 3)))
        elif name == "suggest_query_rewrites":
            result = suggest_query_rewrites(sql=params["sql"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SQL Query Complexity & Join QA CLI")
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
