"""Offline SQL CTE & alias static cleaner (superai-sql-cte-flatten)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sql-cte-flatten"

_SEVERITY_WEIGHTS = {"high": 18, "medium": 10, "low": 5}
_SQL_KEYWORDS = frozenset({
    "ON", "WHERE", "INNER", "LEFT", "RIGHT", "FULL", "CROSS", "JOIN",
    "GROUP", "ORDER", "HAVING", "LIMIT", "UNION", "SET", "USING", "AS",
})
_NORM_KEYWORDS = (
    "select", "distinct", "from", "where", "inner join", "left join",
    "right join", "full join", "cross join", "join", "on", "group by",
    "order by", "having", "limit", "with", "as", "and", "or", "union all",
)
_ALIAS_RE = re.compile(
    r"\b(?:FROM|JOIN)\s+(?P<table>[A-Za-z_][A-Za-z0-9_.]*)\s+(?:AS\s+)?(?P<alias>[A-Za-z_][A-Za-z0-9_]*)\b",
    re.IGNORECASE,
)
_DUP_JOIN_RE = re.compile(
    r"\bJOIN\s+([A-Za-z_][A-Za-z0-9_.]*)(?:\s+(?:AS\s+)?([A-Za-z_][A-Za-z0-9_]*))?\s+ON\s+([^;]+?)(?=\bJOIN\b|\bWHERE\b|\bGROUP\b|\bORDER\b|\bLIMIT\b|;|$)",
    re.IGNORECASE | re.DOTALL,
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_sql_hygiene",
        "description": "Audit SQL query for CF001-CF005 unused CTEs, aliases, and duplicate joins.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
    {
        "name": "find_unused_ctes",
        "description": "Identify unused and trivial pass-through wrapper CTE definitions.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
    {
        "name": "check_table_aliases",
        "description": "Inventory table aliases and flag unreferenced or duplicate alias names.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
    {
        "name": "normalize_sql",
        "description": "Normalize SQL keywords to uppercase and tidy whitespace/line breaks.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
    {
        "name": "score_readability",
        "description": "Compute readability grade, CTE counts, and alias hygiene metrics.",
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


def _extract_ctes(sql: str) -> tuple[list[dict[str, Any]], str]:
    with_m = re.match(r"^\s*WITH\s+(?:RECURSIVE\s+)?", sql, re.IGNORECASE)
    if not with_m:
        return [], sql
    pos = with_m.end()
    ctes: list[dict[str, Any]] = []
    while pos < len(sql):
        head = re.match(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s+AS\s*\(", sql[pos:], re.IGNORECASE)
        if not head:
            break
        name = head.group(1).lower()
        body_start = pos + head.end()
        depth = 1
        idx = body_start
        while idx < len(sql) and depth > 0:
            if sql[idx] == "(":
                depth += 1
            elif sql[idx] == ")":
                depth -= 1
            idx += 1
        body = sql[body_start : idx - 1].strip()
        ctes.append({"name": name, "body": body})
        pos = idx
        comma = re.match(r"\s*,", sql[pos:])
        if comma:
            pos += comma.end()
        else:
            break
    return ctes, sql[pos:].strip()


def _is_passthrough_cte(body: str) -> bool:
    norm = re.sub(r"\s+", " ", body.strip()).upper()
    return bool(re.fullmatch(r"SELECT\s+\*\s+FROM\s+[A-Z0-9_.]+", norm))


def find_unused_ctes(sql: str) -> dict[str, Any]:
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("sql must be a non-empty string")
    cleaned = _strip_comments(sql)
    ctes, main_query = _extract_ctes(cleaned)
    unused: list[str] = []
    passthrough: list[str] = []
    for idx, cte in enumerate(ctes):
        name = cte["name"]
        downstream = " ".join(c["body"] for c in ctes[idx + 1 :]) + " " + main_query
        if not re.search(rf"\b(?:FROM|JOIN)\s+{re.escape(name)}\b", downstream, re.IGNORECASE):
            unused.append(name)
        if _is_passthrough_cte(cte["body"]):
            passthrough.append(name)
    return {
        "cte_count": len(ctes),
        "unused_ctes": unused,
        "passthrough_ctes": passthrough,
    }


def check_table_aliases(sql: str) -> dict[str, Any]:
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("sql must be a non-empty string")
    cleaned = _strip_comments(sql)
    aliases: list[dict[str, str]] = []
    seen: dict[str, int] = {}
    duplicates: list[str] = []
    unreferenced: list[str] = []

    for m in _ALIAS_RE.finditer(cleaned):
        alias = m.group("alias")
        if alias.upper() in _SQL_KEYWORDS:
            continue
        low = alias.lower()
        table = m.group("table").lower()
        aliases.append({"table": table, "alias": low})
        seen[low] = seen.get(low, 0) + 1
        if seen[low] == 2:
            duplicates.append(low)
        if not re.search(rf"\b{re.escape(low)}\.", cleaned, re.IGNORECASE):
            unreferenced.append(low)
    return {
        "alias_count": len(aliases),
        "aliases": aliases,
        "duplicate_aliases": sorted(duplicates),
        "unreferenced_aliases": sorted(set(unreferenced)),
    }


def audit_sql_hygiene(sql: str) -> dict[str, Any]:
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("sql must be a non-empty string")
    cleaned = _strip_comments(sql)
    findings: list[dict[str, Any]] = []
    cte_info = find_unused_ctes(cleaned)
    alias_info = check_table_aliases(cleaned)

    for name in cte_info["unused_ctes"]:
        findings.append({
            "rule": "CF001",
            "severity": "medium",
            "subject": name,
            "message": f"CTE '{name}' is defined but never referenced.",
        })
    for name in cte_info["passthrough_ctes"]:
        findings.append({
            "rule": "CF004",
            "severity": "low",
            "subject": name,
            "message": f"CTE '{name}' is a trivial SELECT * pass-through wrapper.",
        })
    seen_joins: set[tuple[str, str]] = set()
    for m in _DUP_JOIN_RE.finditer(cleaned):
        tbl = m.group(1).lower()
        alias = m.group(2)
        cond_raw = m.group(3).lower()
        if alias and alias.upper() not in _SQL_KEYWORDS:
            cond_raw = re.sub(rf"\b{re.escape(alias.lower())}\.", f"{tbl}.", cond_raw)
        cond = re.sub(r"\s+", "", cond_raw)
        key = (tbl, cond)
        if key in seen_joins:
            findings.append({
                "rule": "CF002",
                "severity": "high",
                "subject": tbl,
                "message": f"Duplicate JOIN on '{tbl}' with identical condition.",
            })
        seen_joins.add(key)
    for alias in alias_info["unreferenced_aliases"]:
        findings.append({
            "rule": "CF003",
            "severity": "low",
            "subject": alias,
            "message": f"Table alias '{alias}' is declared but never qualified in columns.",
        })
    if re.search(r"\bSELECT\s+DISTINCT\b", cleaned, re.IGNORECASE) and re.search(r"\bGROUP\s+BY\b", cleaned, re.IGNORECASE):
        findings.append({
            "rule": "CF005",
            "severity": "medium",
            "subject": "DISTINCT+GROUP BY",
            "message": "Redundant SELECT DISTINCT combined with GROUP BY.",
        })

    penalty = sum(_SEVERITY_WEIGHTS.get(f["severity"], 5) for f in findings)
    score = max(0, 100 - penalty)
    by_rule: dict[str, int] = {}
    for f in findings:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    return {
        "score": score,
        "finding_count": len(findings),
        "by_rule": by_rule,
        "findings": findings,
    }


def normalize_sql(sql: str) -> dict[str, Any]:
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("sql must be a non-empty string")
    collapsed = re.sub(r"\s+", " ", sql.strip())
    out = collapsed
    for kw in sorted(_NORM_KEYWORDS, key=len, reverse=True):
        out = re.sub(rf"\b{re.escape(kw)}\b", kw.upper(), out, flags=re.IGNORECASE)
    for break_kw in ("FROM", "WHERE", "GROUP BY", "ORDER BY", "HAVING", "LIMIT", "LEFT JOIN", "INNER JOIN", "JOIN"):
        out = re.sub(rf"\s+\b({break_kw})\b", r"\n\1", out)
    return {"normalized_sql": out}


def score_readability(sql: str) -> dict[str, Any]:
    rep = audit_sql_hygiene(sql)
    cte_info = find_unused_ctes(sql)
    alias_info = check_table_aliases(sql)
    grade = "A" if rep["score"] >= 90 else ("B" if rep["score"] >= 75 else ("C" if rep["score"] >= 55 else "D"))
    return {
        "score": rep["score"],
        "grade": grade,
        "cte_count": cte_info["cte_count"],
        "alias_count": alias_info["alias_count"],
        "finding_count": rep["finding_count"],
        "by_rule": rep["by_rule"],
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "audit_sql_hygiene":
            result = audit_sql_hygiene(sql=params["sql"])
        elif name == "find_unused_ctes":
            result = find_unused_ctes(sql=params["sql"])
        elif name == "check_table_aliases":
            result = check_table_aliases(sql=params["sql"])
        elif name == "normalize_sql":
            result = normalize_sql(sql=params["sql"])
        elif name == "score_readability":
            result = score_readability(sql=params["sql"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SQL CTE & Alias Cleaner CLI")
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
