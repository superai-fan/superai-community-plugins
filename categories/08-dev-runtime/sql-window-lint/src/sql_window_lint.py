"""Pure-stdlib offline SQL window-function analyzer, linter, and index advisor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-sql-window-lint"

_ORDER_REQUIRED = {"ROW_NUMBER", "RANK", "DENSE_RANK", "NTILE", "PERCENT_RANK", "CUME_DIST", "LAG", "LEAD", "FIRST_VALUE", "LAST_VALUE", "NTH_VALUE"}
_AGG_FUNCS = {"SUM", "AVG", "COUNT", "MIN", "MAX"}
_WIN_CALL_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\([^()]*\)\s+OVER\s*\(", re.IGNORECASE)
_PARTITION_RE = re.compile(r"\bPARTITION\s+BY\s+(.+?)(?=\bORDER\s+BY\b|\bROWS\b|\bRANGE\b|\bGROUPS\b|$)", re.IGNORECASE | re.DOTALL)
_ORDER_RE = re.compile(r"\bORDER\s+BY\s+(.+?)(?=\bROWS\b|\bRANGE\b|\bGROUPS\b|$)", re.IGNORECASE | re.DOTALL)
_FRAME_RE = re.compile(r"\b(ROWS|RANGE|GROUPS)\s+(?:BETWEEN\s+.+?\s+AND\s+.+?|(?:UNBOUNDED\s+PRECEDING|CURRENT\s+ROW|\d+\s+PRECEDING))", re.IGNORECASE | re.DOTALL)
_FROM_TBL_RE = re.compile(r"\bFROM\s+([A-Za-z_][A-Za-z0-9_]*)", re.IGNORECASE)

_RULE_CATALOG: dict[str, dict[str, str]] = {
    "WN001": {"severity": "high", "title": "Ranking/offset window missing ORDER BY", "hint": "Add a deterministic ORDER BY clause (with a unique tie-breaker column)."},
    "WN002": {"severity": "medium", "title": "Implicit RANGE frame trap on running aggregate", "hint": "Specify 'ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW' to avoid summing tied peers."},
    "WN003": {"severity": "high", "title": "LAST_VALUE uses truncated default frame", "hint": "Add 'ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING' so LAST_VALUE sees the full partition."},
    "WN004": {"severity": "low", "title": "Multiple distinct window sort orders", "hint": "Align window specifications or reuse a named WINDOW clause to reduce redundant sorts."},
    "WN005": {"severity": "low", "title": "Unbounded window without PARTITION BY", "hint": "Verify global full-table sorting is intended; add PARTITION BY if scoped per entity."},
    "WN006": {"severity": "medium", "title": "Explicit RANGE frame with peer semantics", "hint": "Double-check whether ROWS is intended instead of RANGE for row-count windows."},
}

_PENALTY = {"high": 18, "medium": 10, "low": 4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_windows",
        "description": "Parse all OVER (...) window function specifications from a SQL query.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "lint_windows",
        "description": "Lint SQL window functions against rules WN001-WN006 and score query hygiene.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "suggest_indexes",
        "description": "Recommend composite B-tree indexes aligned to window PARTITION BY and ORDER BY columns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "table": {"type": "string"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "detect_redundant_sorts",
        "description": "Analyze distinct sort keys across window specs and identify consolidation opportunities.",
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
        "description": "Explain a rule code (WN001-WN006) or list all built-in rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
            },
        },
    },
]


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


def _clean_cols(clause: str) -> list[str]:
    cols: list[str] = []
    for part in clause.split(","):
        tok = part.strip().split()[0] if part.strip() else ""
        tok = tok.strip('"`[]')
        if "." in tok:
            tok = tok.split(".")[-1]
        if tok and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", tok):
            cols.append(tok)
    return cols


def parse_windows(sql: str) -> dict[str, Any]:
    """Parse all OVER (...) window specs from a SQL statement."""
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("sql must be a non-empty string")
    cleaned = re.sub(r"--[^\n]*", " ", sql)
    windows: list[dict[str, Any]] = []

    for m in _WIN_CALL_RE.finditer(cleaned):
        func_name = m.group(1).upper()
        open_idx = m.end() - 1
        close_idx = _match_paren(cleaned, open_idx)
        if close_idx == -1:
            continue
        spec = " ".join(cleaned[open_idx + 1 : close_idx].split())
        pm = _PARTITION_RE.search(spec)
        om = _ORDER_RE.search(spec)
        fm = _FRAME_RE.search(spec)
        part_cols = _clean_cols(pm.group(1)) if pm else []
        order_cols = _clean_cols(om.group(1)) if om else []
        frame_type = fm.group(1).upper() if fm else None
        frame_clause = fm.group(0).upper() if fm else None
        windows.append({
            "function": func_name,
            "raw_spec": spec,
            "partition_by": part_cols,
            "order_by": order_cols,
            "frame_type": frame_type,
            "frame_clause": frame_clause,
        })

    tm = _FROM_TBL_RE.search(cleaned)
    return {
        "window_count": len(windows),
        "primary_table": tm.group(1) if tm else None,
        "windows": windows,
    }


def _finding(code: str, func: str, detail: str) -> dict[str, str]:
    meta = _RULE_CATALOG[code]
    return {"code": code, "severity": meta["severity"], "function": func, "title": meta["title"], "detail": detail, "hint": meta["hint"]}


def lint_windows(sql: str) -> dict[str, Any]:
    """Lint window function specs against rules WN001-WN006."""
    parsed = parse_windows(sql)
    findings: list[dict[str, str]] = []
    sort_sigs: set[tuple[tuple[str, ...], tuple[str, ...]]] = set()

    for w in parsed["windows"]:
        fn = w["function"]
        pcols = w["partition_by"]
        ocols = w["order_by"]
        ftype = w["frame_type"]
        fclause = w["frame_clause"] or ""

        if fn in _ORDER_REQUIRED and not ocols:
            findings.append(_finding("WN001", fn, f"{fn}() has no ORDER BY clause inside OVER (...)"))
        if fn in _AGG_FUNCS and ocols and ftype is None:
            findings.append(_finding("WN002", fn, f"Running {fn}() with ORDER BY omits explicit ROWS frame (defaults to RANGE)"))
        if fn == "LAST_VALUE" and ocols and "UNBOUNDED FOLLOWING" not in fclause:
            findings.append(_finding("WN003", fn, "LAST_VALUE() without UNBOUNDED FOLLOWING returns current row value"))
        if not pcols and not ocols:
            findings.append(_finding("WN005", fn, f"{fn}() uses an empty global OVER () window"))
        if ftype == "RANGE":
            findings.append(_finding("WN006", fn, f"{fn}() uses explicit RANGE frame"))
        if pcols or ocols:
            sort_sigs.add((tuple(c.lower() for c in pcols), tuple(c.lower() for c in ocols)))

    if len(sort_sigs) >= 2:
        findings.append(_finding("WN004", "<query>", f"Found {len(sort_sigs)} distinct window sort specifications"))

    penalty = sum(_PENALTY.get(f["severity"], 5) for f in findings)
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "window_count": parsed["window_count"],
        "distinct_sort_orders": len(sort_sigs),
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
    }


def suggest_indexes(sql: str, table: str | None = None) -> dict[str, Any]:
    """Recommend composite B-tree indexes aligned to window PARTITION BY + ORDER BY."""
    parsed = parse_windows(sql)
    tbl = table or parsed["primary_table"] or "target_table"
    seen: set[tuple[str, ...]] = set()
    suggestions: list[dict[str, Any]] = []
    for w in parsed["windows"]:
        cols: list[str] = []
        for c in w["partition_by"] + w["order_by"]:
            if c not in cols:
                cols.append(c)
        if not cols:
            continue
        sig = tuple(c.lower() for c in cols)
        if sig in seen:
            continue
        seen.add(sig)
        idx_name = f"idx_{tbl}_{'_'.join(cols[:3])}"
        suggestions.append({
            "table": tbl,
            "index_name": idx_name,
            "columns": cols,
            "ddl": f"CREATE INDEX {idx_name} ON {tbl} ({', '.join(cols)});",
        })
    return {"table": tbl, "suggestion_count": len(suggestions), "suggestions": suggestions}


def detect_redundant_sorts(sql: str) -> dict[str, Any]:
    """Count distinct sort signatures across window functions."""
    parsed = parse_windows(sql)
    counts: Counter[str] = Counter()
    for w in parsed["windows"]:
        sig = f"PARTITION({','.join(w['partition_by'])}) ORDER({','.join(w['order_by'])})"
        counts[sig] += 1
    return {
        "window_count": parsed["window_count"],
        "distinct_sorts": len(counts),
        "extra_sorts": max(0, len(counts) - 1),
        "sort_groups": dict(counts),
    }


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
        if name == "parse_windows":
            result = parse_windows(payload["sql"])
        elif name == "lint_windows":
            result = lint_windows(payload["sql"])
        elif name == "suggest_indexes":
            result = suggest_indexes(payload["sql"], table=payload.get("table"))
        elif name == "detect_redundant_sorts":
            result = detect_redundant_sorts(payload["sql"])
        elif name == "explain_rule":
            result = explain_rule(payload.get("code"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline SQL window function linter")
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
