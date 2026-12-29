"""Pure-stdlib offline SQL subquery-to-CTE readability analyzer and refactorer."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-sql-cte-refactor"

_CTE_HEAD_RE = re.compile(r"(?:\bWITH(?:\s+RECURSIVE)?|,)\s*([A-Za-z_][A-Za-z0-9_]*)\s+AS\s*\(", re.IGNORECASE)
_SELECT_STAR_RE = re.compile(r"\bSELECT\s+\*", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_sql_complexity",
        "description": "Analyze SQL subquery nesting depth, CTEs, duplicate derived tables, and findings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "max_depth": {"type": "integer"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "find_unused_ctes",
        "description": "Find CTEs defined in a WITH clause that are never referenced downstream.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "detect_duplicates",
        "description": "Detect repeated normalized subqueries eligible for extraction into a shared CTE.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "suggest_cte_outline",
        "description": "Generate a refactored WITH-clause outline lifting derived subqueries into named CTEs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "score_maintainability",
        "description": "Compute a 0-100 SQL readability and maintainability scorecard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
            },
            "required": ["sql"],
        },
    },
]


def _strip_comments_and_strings(sql: str) -> str:
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("sql must be a non-empty string")
    out = re.sub(r"--[^\n]*", " ", sql)
    out = re.sub(r"/\*.*?\*/", " ", out, flags=re.DOTALL)
    out = re.sub(r"'(?:''|[^'])*'", "'<S>'", out)
    return out


def _match_paren(text: str, open_idx: int) -> int:
    depth = 0
    for i in range(open_idx, len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return i
    return -1


def _extract_ctes(sql: str) -> tuple[list[dict[str, Any]], str]:
    ctes: list[dict[str, Any]] = []
    pos = 0
    stripped = sql.lstrip()
    if not re.match(r"^WITH\b", stripped, re.IGNORECASE):
        return ctes, sql
    last_end = 0
    offset = len(sql) - len(stripped)
    pos = offset
    while pos < len(sql):
        m = _CTE_HEAD_RE.search(sql, pos)
        if not m:
            break
        if m.start() > last_end and last_end > 0 and sql[last_end:m.start()].strip() != "":
            break
        name = m.group(1)
        open_idx = m.end() - 1
        close_idx = _match_paren(sql, open_idx)
        if close_idx == -1:
            break
        body = sql[open_idx + 1 : close_idx].strip()
        ctes.append({"name": name, "body": body, "has_select_star": bool(_SELECT_STAR_RE.search(body))})
        last_end = close_idx + 1
        pos = last_end
        if pos < len(sql) and not sql[pos:].lstrip().startswith(","):
            break
    remainder = sql[last_end:].strip() if last_end else sql
    return ctes, remainder


def _extract_subqueries(sql: str) -> tuple[list[dict[str, Any]], int]:
    subqueries: list[dict[str, Any]] = []
    stack: list[tuple[int, bool]] = []
    max_depth = 0
    i = 0
    while i < len(sql):
        ch = sql[i]
        if ch == "(":
            look = sql[i + 1 : i + 25].lstrip().upper()
            is_sel = look.startswith("SELECT ") or look.startswith("SELECT\n") or look.startswith("WITH ")
            depth = sum(1 for _, flag in stack if flag) + (1 if is_sel else 0)
            stack.append((i, is_sel))
            if is_sel:
                max_depth = max(max_depth, depth)
        elif ch == ")" and stack:
            open_idx, is_sel = stack.pop()
            if is_sel:
                body = sql[open_idx + 1 : i].strip()
                after = sql[i + 1 : i + 30].lstrip()
                has_alias = bool(re.match(r"^(?:AS\s+)?[A-Za-z_][A-Za-z0-9_]*\b", after, re.IGNORECASE)) and not re.match(r"^(?:WHERE|GROUP|ORDER|LIMIT|JOIN|ON|UNION|INNER|LEFT|RIGHT|CROSS|HAVING|AND|OR)\b", after, re.IGNORECASE)
                before = sql[max(0, open_idx - 20) : open_idx].upper()
                is_derived = bool(re.search(r"\b(?:FROM|JOIN)\s*$", before))
                alias_m = re.match(r"^(?:AS\s+)?([A-Za-z_][A-Za-z0-9_]*)", after, re.IGNORECASE) if has_alias else None
                subqueries.append({
                    "body": body,
                    "norm": re.sub(r"\s+", " ", body).strip().lower(),
                    "depth": sum(1 for _, f in stack if f) + 1,
                    "is_derived_table": is_derived,
                    "alias": alias_m.group(1) if alias_m else None,
                    "missing_alias": is_derived and not has_alias,
                })
        i += 1
    return subqueries, max_depth


def find_unused_ctes(sql: str) -> dict[str, Any]:
    """Detect CTEs declared in WITH that are never referenced downstream."""
    cleaned = _strip_comments_and_strings(sql)
    ctes, main_query = _extract_ctes(cleaned)
    unused: list[str] = []
    for idx, cte in enumerate(ctes):
        name = cte["name"]
        downstream = " ".join(c["body"] for c in ctes[idx + 1 :]) + " " + main_query
        if not re.search(rf"\b(?:FROM|JOIN)\s+{re.escape(name)}\b", downstream, re.IGNORECASE):
            unused.append(name)
    return {"cte_count": len(ctes), "unused_count": len(unused), "unused_ctes": unused}


def detect_duplicates(sql: str) -> dict[str, Any]:
    """Identify repeated normalized subqueries eligible for shared CTE extraction."""
    cleaned = _strip_comments_and_strings(sql)
    subs, _ = _extract_subqueries(cleaned)
    counts = Counter(s["norm"] for s in subs if len(s["norm"]) >= 12)
    dupes = [{"subquery": body, "occurrences": cnt} for body, cnt in counts.items() if cnt >= 2]
    dupes.sort(key=lambda d: d["occurrences"], reverse=True)
    return {"duplicate_count": len(dupes), "duplicates": dupes}


def analyze_sql_complexity(sql: str, max_depth: int = 2) -> dict[str, Any]:
    """Analyze SQL nesting depth, CTE hygiene, duplicate derived tables, and findings."""
    cleaned = _strip_comments_and_strings(sql)
    ctes, main_query = _extract_ctes(cleaned)
    subs, depth = _extract_subqueries(main_query)
    unused = find_unused_ctes(sql)["unused_ctes"]
    dupes = detect_duplicates(sql)["duplicates"]
    findings: list[dict[str, Any]] = []

    if depth > max_depth:
        findings.append({"code": "CTE001", "severity": "high", "message": f"Subquery nesting depth {depth} exceeds limit {max_depth}"})
    for u in unused:
        findings.append({"code": "CTE002", "severity": "medium", "message": f"Unused CTE '{u}' is never referenced downstream"})
    for d in dupes:
        findings.append({"code": "CTE003", "severity": "medium", "message": f"Subquery repeated {d['occurrences']} times; extract into a shared CTE"})
    for s in subs:
        if s["missing_alias"]:
            findings.append({"code": "CTE004", "severity": "medium", "message": "Derived table subquery in FROM/JOIN lacks an explicit alias"})
    for c in ctes:
        if c["has_select_star"]:
            findings.append({"code": "CTE005", "severity": "low", "message": f"CTE '{c['name']}' uses SELECT *; prefer explicit column lists"})

    penalty = sum(20 if f["severity"] == "high" else 10 if f["severity"] == "medium" else 4 for f in findings)
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "cte_count": len(ctes),
        "subquery_count": len(subs),
        "max_nesting_depth": depth,
        "unused_ctes": unused,
        "duplicate_count": len(dupes),
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
    }


def suggest_cte_outline(sql: str) -> dict[str, Any]:
    """Generate a refactored WITH-clause skeleton lifting derived subqueries."""
    cleaned = _strip_comments_and_strings(sql)
    existing_ctes, main_query = _extract_ctes(cleaned)
    subs, _ = _extract_subqueries(main_query)
    derived = [s for s in subs if s["is_derived_table"]]
    lifted: list[str] = [f"{c['name']} AS (\n    {c['body']}\n)" for c in existing_ctes]
    seen_norm: dict[str, str] = {}
    rewritten = main_query
    for idx, sub in enumerate(derived, start=1):
        if sub["norm"] in seen_norm:
            continue
        alias = sub["alias"] or f"cte_step_{idx}"
        seen_norm[sub["norm"]] = alias
        lifted.append(f"{alias} AS (\n    {sub['body']}\n)")
        rewritten = rewritten.replace(f"({sub['body']})", alias, 1)

    if not lifted:
        return {"lifted_count": 0, "outline_sql": sql.strip()}
    outline = "WITH\n" + ",\n".join(lifted) + "\n" + rewritten.strip()
    return {"lifted_count": len(seen_norm), "outline_sql": outline}


def score_maintainability(sql: str) -> dict[str, Any]:
    """Return a compact SQL readability and maintainability scorecard."""
    rep = analyze_sql_complexity(sql)
    return {
        "score": rep["score"],
        "grade": rep["grade"],
        "max_nesting_depth": rep["max_nesting_depth"],
        "cte_count": rep["cte_count"],
        "finding_count": rep["finding_count"],
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "analyze_sql_complexity":
            result = analyze_sql_complexity(payload["sql"], max_depth=int(payload.get("max_depth", 2)))
        elif name == "find_unused_ctes":
            result = find_unused_ctes(payload["sql"])
        elif name == "detect_duplicates":
            result = detect_duplicates(payload["sql"])
        elif name == "suggest_cte_outline":
            result = suggest_cte_outline(payload["sql"])
        elif name == "score_maintainability":
            result = score_maintainability(payload["sql"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline SQL CTE readability refactorer")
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
