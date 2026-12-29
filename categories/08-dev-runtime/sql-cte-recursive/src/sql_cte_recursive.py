"""Offline SQL WITH RECURSIVE safety & cycle linter (superai-sql-cte-recursive)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sql-cte-recursive"

_SEVERITY_WEIGHTS = {"high": 20, "medium": 10, "low": 5}
_DEPTH_GUARD_RE = re.compile(r"\b(?:depth|level|lvl|iter|step)\s*(?:<|<=)\s*\d+|\bMAXRECURSION\b", re.IGNORECASE)
_CYCLE_CLAUSE_RE = re.compile(r"\bCYCLE\b", re.IGNORECASE)
_PATH_CONCAT_RE = re.compile(r"\|\||CONCAT\s*\(", re.IGNORECASE)
_PATH_GUARD_RE = re.compile(r"\bANY\s*\(|\bNOT\s+IN\b|\bPOSITION\s*\(|\bSTRPOS\s*\(|\bINSTR\s*\(", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_recursive_sql",
        "description": "Audit WITH RECURSIVE SQL queries for RC001-RC006 safety issues.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
    {
        "name": "audit_recursive_batch",
        "description": "Audit multiple {name, sql} recursive queries and rank safety scores.",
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
        "name": "extract_recursive_ctes",
        "description": "Parse anchor/recursive members, union kind, depth guards, and CYCLE clauses.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
    {
        "name": "suggest_safe_guards",
        "description": "Generate depth-cap and CYCLE guard SQL snippets for unsafe recursive CTEs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "max_depth": {"type": "integer", "default": 10},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "score_recursion_risk",
        "description": "Compute safety score, risk tier, and rule summary for a recursive SQL query.",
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


def _parse_recursive_ctes(sql: str) -> tuple[list[dict[str, Any]], str]:
    if not isinstance(sql, str):
        raise ValueError("sql must be a string")
    cleaned = _strip_comments(sql)
    rec_m = re.match(r"^\s*WITH\s+RECURSIVE\s+", cleaned, re.IGNORECASE)
    if not rec_m:
        return [], cleaned
    pos = rec_m.end()
    ctes: list[dict[str, Any]] = []
    while pos < len(cleaned):
        head = re.match(r"\s*([A-Za-z_][A-Za-z0-9_]*)(?:\s*\([^)]*\))?\s+AS\s*\(", cleaned[pos:], re.IGNORECASE)
        if not head:
            break
        name = head.group(1).lower()
        body_start = pos + head.end()
        depth = 1
        idx = body_start
        while idx < len(cleaned) and depth > 0:
            if cleaned[idx] == "(":
                depth += 1
            elif cleaned[idx] == ")":
                depth -= 1
            idx += 1
        body = cleaned[body_start : idx - 1].strip()
        pos = idx
        after = cleaned[pos:]
        tail_cycle = bool(re.match(r"\s*(?:SEARCH\b.*?)?\bCYCLE\b", after, re.IGNORECASE | re.DOTALL))
        union_m = re.search(r"\bUNION\s+(ALL\s+)?", body, re.IGNORECASE)
        if union_m:
            union_kind = "UNION ALL" if union_m.group(1) else "UNION"
            anchor = body[: union_m.start()].strip()
            rec_part = body[union_m.end() :].strip()
        else:
            union_kind = "NONE"
            anchor = body
            rec_part = ""
        self_ref = bool(re.search(rf"\b(?:FROM|JOIN)\s+{re.escape(name)}\b", rec_part or anchor, re.IGNORECASE))
        has_depth = bool(_DEPTH_GUARD_RE.search(rec_part)) or bool(_DEPTH_GUARD_RE.search(after))
        has_cycle = tail_cycle or bool(_CYCLE_CLAUSE_RE.search(body))
        has_path_concat = bool(_PATH_CONCAT_RE.search(rec_part))
        has_path_guard = bool(_PATH_GUARD_RE.search(rec_part))
        ctes.append({
            "name": name,
            "union_kind": union_kind,
            "self_ref": self_ref,
            "has_depth_guard": has_depth,
            "has_cycle_clause": has_cycle,
            "has_path_concat": has_path_concat,
            "has_path_guard": has_path_guard,
        })
        comma = re.match(r"\s*,", cleaned[pos:])
        if comma:
            pos += comma.end()
        else:
            break
    return ctes, cleaned[pos:].strip()


def extract_recursive_ctes(sql: str) -> dict[str, Any]:
    ctes, outer = _parse_recursive_ctes(sql)
    has_outer_limit = bool(re.search(r"\b(LIMIT|TOP|FETCH\s+FIRST)\b", outer, re.IGNORECASE))
    return {"cte_count": len(ctes), "has_outer_limit": has_outer_limit, "ctes": ctes}


def audit_recursive_sql(sql: str) -> dict[str, Any]:
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("sql must be a non-empty string")
    ctes, outer = _parse_recursive_ctes(sql)
    findings: list[dict[str, Any]] = []
    if not ctes:
        return {"score": 100, "cte_count": 0, "finding_count": 0, "by_rule": {}, "findings": []}
    for cte in ctes:
        name = cte["name"]
        if cte["union_kind"] == "NONE":
            findings.append({
                "rule": "RC003",
                "severity": "medium",
                "cte": name,
                "message": f"Recursive CTE '{name}' lacks UNION / UNION ALL anchor split.",
            })
            continue
        if not cte["self_ref"]:
            findings.append({
                "rule": "RC006",
                "severity": "low",
                "cte": name,
                "message": f"CTE '{name}' is declared RECURSIVE but never references itself.",
            })
            continue
        if not cte["has_depth_guard"] and not cte["has_cycle_clause"] and not cte["has_path_guard"]:
            findings.append({
                "rule": "RC001",
                "severity": "high",
                "cte": name,
                "message": f"Recursive CTE '{name}' lacks a depth cap, CYCLE clause, or visited-node guard.",
            })
        if cte["union_kind"] == "UNION ALL" and not cte["has_cycle_clause"] and not cte["has_path_guard"]:
            findings.append({
                "rule": "RC002",
                "severity": "high",
                "cte": name,
                "message": f"Recursive CTE '{name}' uses UNION ALL without cycle detection.",
            })
        if cte["has_path_concat"] and not cte["has_depth_guard"]:
            findings.append({
                "rule": "RC004",
                "severity": "medium",
                "cte": name,
                "message": f"Recursive CTE '{name}' concatenates a path string without a depth cap.",
            })
    if not re.search(r"\b(LIMIT|TOP|FETCH\s+FIRST)\b", outer, re.IGNORECASE):
        findings.append({
            "rule": "RC005",
            "severity": "low",
            "cte": "<outer>",
            "message": "Outer query reading recursive CTE omits LIMIT / FETCH FIRST cap.",
        })
    penalty = sum(_SEVERITY_WEIGHTS.get(f["severity"], 5) for f in findings)
    score = max(0, 100 - penalty)
    by_rule: dict[str, int] = {}
    for f in findings:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    return {
        "score": score,
        "cte_count": len(ctes),
        "finding_count": len(findings),
        "by_rule": by_rule,
        "findings": findings,
    }


def suggest_safe_guards(sql: str, max_depth: int = 10) -> dict[str, Any]:
    if max_depth < 1:
        raise ValueError("max_depth must be >= 1")
    ctes, _ = _parse_recursive_ctes(sql)
    suggestions: list[dict[str, Any]] = []
    for cte in ctes:
        if cte["self_ref"] and not (cte["has_depth_guard"] or cte["has_cycle_clause"]):
            suggestions.append({
                "cte": cte["name"],
                "depth_guard": f"WHERE prev.depth < {max_depth}",
                "cycle_clause": f"CYCLE id SET is_cycle USING path",
            })
    return {"suggestion_count": len(suggestions), "suggestions": suggestions}


def score_recursion_risk(sql: str) -> dict[str, Any]:
    rep = audit_recursive_sql(sql)
    tier = "safe" if rep["score"] >= 90 else ("caution" if rep["score"] >= 65 else "high_risk")
    return {
        "score": rep["score"],
        "risk_tier": tier,
        "cte_count": rep["cte_count"],
        "finding_count": rep["finding_count"],
        "by_rule": rep["by_rule"],
    }


def audit_recursive_batch(queries: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for entry in queries:
        name = str(entry.get("name", "<query>"))
        rep = audit_recursive_sql(entry.get("sql", ""))
        rows.append({"name": name, "score": rep["score"], "finding_count": rep["finding_count"], "by_rule": rep["by_rule"]})
    rows.sort(key=lambda r: (r["score"], -r["finding_count"], r["name"]))
    return {
        "query_count": len(rows),
        "average_score": round(sum(r["score"] for r in rows) / len(rows), 2),
        "ranked_queries": rows,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "audit_recursive_sql":
            result = audit_recursive_sql(sql=params["sql"])
        elif name == "audit_recursive_batch":
            result = audit_recursive_batch(queries=params["queries"])
        elif name == "extract_recursive_ctes":
            result = extract_recursive_ctes(sql=params["sql"])
        elif name == "suggest_safe_guards":
            result = suggest_safe_guards(sql=params["sql"], max_depth=int(params.get("max_depth", 10)))
        elif name == "score_recursion_risk":
            result = score_recursion_risk(sql=params["sql"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SQL Recursive CTE Safety Linter CLI")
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
