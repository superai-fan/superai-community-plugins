"""Offline SQL temporal/time-series query linter & SCD-2 checker (superai-sql-temporal-lint)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sql-temporal-lint"

_SEVERITY_WEIGHTS = {"high": 18, "medium": 10, "low": 5}
_BETWEEN_RE = re.compile(
    r"(?P<col>[A-Za-z_][A-Za-z0-9_.]*)\s+BETWEEN\s+'(?P<start>[^']+)'\s+AND\s+'(?P<end>[^']+)'",
    re.IGNORECASE,
)
_NAIVE_TZ_RE = re.compile(r"\b(LOCALTIMESTAMP|LOCALTIME|GETDATE\s*\(|SYSDATE)\b", re.IGNORECASE)
_DATE_WRAP_RE = re.compile(r"\bDATE\s*\(\s*([A-Za-z_][A-Za-z0-9_.]*)\s*\)\s*(?:=|>=|<=|>|<|BETWEEN)", re.IGNORECASE)
_DST_HOUR_RE = re.compile(r"INTERVAL\s+'(?:24|48|72)\s+hours?'", re.IGNORECASE)
_END_OF_DAY_RE = re.compile(r"'[^']*23:59:59(?:\.9+)?'", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_temporal_sql",
        "description": "Audit SQL query for TM001-TM004 and TM006 temporal/timezone bugs.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
    {
        "name": "audit_temporal_batch",
        "description": "Lint multiple {name, sql} queries and rank temporal hygiene scores.",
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
        "name": "validate_scd2_ranges",
        "description": "Validate SCD Type-2 {entity_id, valid_from, valid_to} rows for overlaps and gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "entity_id": {"type": "string"},
                            "valid_from": {"type": "string"},
                            "valid_to": {"type": ["string", "null"]},
                        },
                        "required": ["entity_id", "valid_from"],
                    },
                },
                "flag_gaps": {"type": "boolean", "default": True},
            },
            "required": ["rows"],
        },
    },
    {
        "name": "rewrite_half_open",
        "description": "Rewrite inclusive BETWEEN date/timestamp predicates to half-open ranges.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
    {
        "name": "score_temporal_hygiene",
        "description": "Compute grade, rule counts, and rewrite summary for a temporal SQL query.",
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


def lint_temporal_sql(sql: str) -> dict[str, Any]:
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("sql must be a non-empty string")
    cleaned = _strip_comments(sql)
    findings: list[dict[str, Any]] = []

    for m in _BETWEEN_RE.finditer(cleaned):
        col = m.group("col")
        start = m.group("start")
        end = m.group("end")
        findings.append({
            "rule": "TM001",
            "severity": "medium",
            "match": m.group(0),
            "message": f"Inclusive BETWEEN on '{col}' can double-count or truncate boundary timestamps.",
            "rewrite": f"{col} >= '{start}' AND {col} < '{end}'",
        })
    for m in _NAIVE_TZ_RE.finditer(cleaned):
        findings.append({
            "rule": "TM002",
            "severity": "medium",
            "match": m.group(1),
            "message": f"Timezone-naive clock call '{m.group(1)}' depends on session timezone.",
            "rewrite": "Use CURRENT_TIMESTAMP AT TIME ZONE 'UTC' or explicit TIMESTAMPTZ.",
        })
    for m in _DATE_WRAP_RE.finditer(cleaned):
        findings.append({
            "rule": "TM003",
            "severity": "medium",
            "match": m.group(0),
            "message": f"DATE({m.group(1)}) wrapper prevents range index scans.",
            "rewrite": f"{m.group(1)} >= '<day_start>' AND {m.group(1)} < '<next_day>'",
        })
    for m in _DST_HOUR_RE.finditer(cleaned):
        findings.append({
            "rule": "TM004",
            "severity": "low",
            "match": m.group(0),
            "message": f"Fixed-hour '{m.group(0)}' drifts by 1 hour across DST transitions.",
            "rewrite": "Use calendar INTERVAL '1 day' (or 'N days') in local-timezone math.",
        })
    for m in _END_OF_DAY_RE.finditer(cleaned):
        findings.append({
            "rule": "TM006",
            "severity": "high",
            "match": m.group(0),
            "message": f"Upper bound {m.group(0)} misses fractional sub-second timestamps.",
            "rewrite": "Use '<next_day> 00:00:00' with strict '<' comparison.",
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


def audit_temporal_batch(queries: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for entry in queries:
        name = str(entry.get("name", "<query>"))
        rep = lint_temporal_sql(entry.get("sql", ""))
        rows.append({
            "name": name,
            "score": rep["score"],
            "finding_count": rep["finding_count"],
        })
    rows.sort(key=lambda r: (r["score"], -r["finding_count"], r["name"]))
    return {
        "query_count": len(rows),
        "average_score": round(sum(r["score"] for r in rows) / len(rows), 2),
        "ranked_queries": rows,
    }


def validate_scd2_ranges(rows: list[dict[str, Any]], flag_gaps: bool = True) -> dict[str, Any]:
    if not isinstance(rows, list) or not rows:
        raise ValueError("rows must be a non-empty list")
    by_entity: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        eid = str(row["entity_id"])
        vf = str(row["valid_from"])
        vt_raw = row.get("valid_to")
        vt = str(vt_raw) if vt_raw not in (None, "") else None
        by_entity.setdefault(eid, []).append({"valid_from": vf, "valid_to": vt})

    overlaps: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    inversions: list[dict[str, Any]] = []

    for eid, spans in sorted(by_entity.items()):
        spans.sort(key=lambda s: s["valid_from"])
        for span in spans:
            if span["valid_to"] is not None and span["valid_to"] <= span["valid_from"]:
                inversions.append({"entity_id": eid, **span})
        for idx in range(len(spans) - 1):
            cur = spans[idx]
            nxt = spans[idx + 1]
            if cur["valid_to"] is None:
                overlaps.append({"entity_id": eid, "first": cur, "second": nxt, "reason": "open_ended_before_next"})
            elif cur["valid_to"] > nxt["valid_from"]:
                overlaps.append({"entity_id": eid, "first": cur, "second": nxt, "reason": "range_overlap"})
            elif flag_gaps and cur["valid_to"] < nxt["valid_from"]:
                gaps.append({"entity_id": eid, "gap_from": cur["valid_to"], "gap_to": nxt["valid_from"]})

    valid = not overlaps and not inversions and (not gaps if flag_gaps else True)
    return {
        "valid": valid,
        "entity_count": len(by_entity),
        "overlap_count": len(overlaps),
        "gap_count": len(gaps),
        "inversion_count": len(inversions),
        "overlaps": overlaps,
        "gaps": gaps,
        "inversions": inversions,
    }


def rewrite_half_open(sql: str) -> dict[str, Any]:
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("sql must be a non-empty string")
    changes = 0

    def repl(match: re.Match[str]) -> str:
        nonlocal changes
        changes += 1
        return f"{match.group('col')} >= '{match.group('start')}' AND {match.group('col')} < '{match.group('end')}'"

    rewritten = _BETWEEN_RE.sub(repl, sql)
    return {"rewrite_count": changes, "rewritten_sql": rewritten}


def score_temporal_hygiene(sql: str) -> dict[str, Any]:
    rep = lint_temporal_sql(sql)
    grade = "A" if rep["score"] >= 90 else ("B" if rep["score"] >= 75 else ("C" if rep["score"] >= 55 else "D"))
    return {
        "score": rep["score"],
        "grade": grade,
        "finding_count": rep["finding_count"],
        "by_rule": rep["by_rule"],
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "lint_temporal_sql":
            result = lint_temporal_sql(sql=params["sql"])
        elif name == "audit_temporal_batch":
            result = audit_temporal_batch(queries=params["queries"])
        elif name == "validate_scd2_ranges":
            result = validate_scd2_ranges(rows=params["rows"], flag_gaps=bool(params.get("flag_gaps", True)))
        elif name == "rewrite_half_open":
            result = rewrite_half_open(sql=params["sql"])
        elif name == "score_temporal_hygiene":
            result = score_temporal_hygiene(sql=params["sql"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SQL Temporal & SCD-2 Linter CLI")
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
