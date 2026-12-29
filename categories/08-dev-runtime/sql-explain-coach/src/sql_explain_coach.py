"""Pure-stdlib offline SQLite/Postgres/MySQL EXPLAIN query plan parser and index advisor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sql-explain-coach"

_FINDING_CATALOG: dict[str, dict[str, str]] = {
    "QP001": {
        "severity": "high",
        "title": "Full sequential/table scan on large dataset",
        "remediation": "Add a selective B-tree index on the filter predicate columns or restrict the scanned range.",
    },
    "QP002": {
        "severity": "high",
        "title": "Nested loop join with high row estimate",
        "remediation": "Ensure the inner join key is indexed, or encourage a Hash/Merge Join with up-to-date statistics.",
    },
    "QP003": {
        "severity": "medium",
        "title": "Temporary or external disk sort / filesort",
        "remediation": "Align an index with the ORDER BY / GROUP BY columns (ESR rule) to avoid extra sorting.",
    },
    "QP004": {
        "severity": "medium",
        "title": "Severe planner row-estimate mismatch",
        "remediation": "Run ANALYZE / UPDATE STATISTICS or add extended multi-column statistics for correlated filters.",
    },
    "QP005": {
        "severity": "medium",
        "title": "Filter discards majority of scanned rows",
        "remediation": "Push selective filter columns into an index key or partial index to avoid wasted reads.",
    },
    "QP006": {
        "severity": "low",
        "title": "Dominant cost hotspot operator",
        "remediation": "Focus tuning effort on this operator first since it accounts for most of the estimated plan cost.",
    },
    "QP007": {
        "severity": "medium",
        "title": "Temporary table materialization in query plan",
        "remediation": "Rewrite correlated subqueries or align GROUP BY / DISTINCT columns with an existing index.",
    },
}

_SEVERITY_PENALTY = {"critical": 25, "high": 18, "medium": 10, "low": 4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_plan",
        "description": "Parse Postgres, MySQL, or SQLite EXPLAIN output into normalized nodes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plan_text": {"type": "string", "description": "Raw EXPLAIN output text or Postgres FORMAT JSON string."},
                "dialect": {"type": "string", "enum": ["auto", "postgres", "mysql", "sqlite"]},
            },
            "required": ["plan_text"],
        },
    },
    {
        "name": "diagnose_plan",
        "description": "Diagnose query plan bottlenecks (QP001-QP007) and compute a health score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plan_text": {"type": "string"},
                "dialect": {"type": "string", "enum": ["auto", "postgres", "mysql", "sqlite"]},
                "seq_scan_row_threshold": {"type": "integer"},
            },
            "required": ["plan_text"],
        },
    },
    {
        "name": "recommend_indexes",
        "description": "Recommend ESR-ordered composite B-tree indexes from a plan and optional SQL query.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plan_text": {"type": "string"},
                "query_sql": {"type": "string"},
                "dialect": {"type": "string", "enum": ["auto", "postgres", "mysql", "sqlite"]},
            },
            "required": ["plan_text"],
        },
    },
    {
        "name": "compare_plans",
        "description": "Compare before vs after EXPLAIN plans and report cost delta and regressions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before_plan": {"type": "string"},
                "after_plan": {"type": "string"},
                "dialect": {"type": "string", "enum": ["auto", "postgres", "mysql", "sqlite"]},
            },
            "required": ["before_plan", "after_plan"],
        },
    },
    {
        "name": "explain_finding",
        "description": "Explain a diagnostic finding code (QP001-QP007) or list all rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
            },
        },
    },
]

_PG_NODE_RE = re.compile(
    r"^(?P<indent>\s*)(?:->\s*)?(?P<op>[A-Za-z][A-Za-z0-9 _-]+?)(?:\s+on\s+(?P<table>[A-Za-z0-9_.\"]+))?\s*\(cost=(?P<startup>[\d.]+)\.\.(?P<total>[\d.]+)\s+rows=(?P<rows>\d+)\s+width=(?P<width>\d+)\)(?:\s*\(actual time=(?P<act_start>[\d.]+)\.\.(?P<act_end>[\d.]+)\s+rows=(?P<act_rows>\d+)\s+loops=(?P<loops>\d+)\))?",
)
_PG_REMOVED_RE = re.compile(r"Rows Removed by Filter:\s*(\d+)", re.IGNORECASE)
_PG_FILTER_RE = re.compile(r"(?:Filter|Index Cond|Hash Cond|Recheck Cond):\s*(.+)", re.IGNORECASE)
_PG_SORT_KEY_RE = re.compile(r"Sort Key:\s*(.+)", re.IGNORECASE)
_PG_SORT_METHOD_RE = re.compile(r"Sort Method:\s*(.+)", re.IGNORECASE)
_SQLITE_SCAN_RE = re.compile(r"\bSCAN(?:\s+TABLE)?\s+([A-Za-z0-9_]+)", re.IGNORECASE)
_SQLITE_SEARCH_RE = re.compile(r"\bSEARCH(?:\s+TABLE)?\s+([A-Za-z0-9_]+)(?:\s+USING\s+(?:COVERING\s+)?INDEX\s+([A-Za-z0-9_]+))?", re.IGNORECASE)

_EQ_PRED_RE = re.compile(r"(?:([A-Za-z_][A-Za-z0-9_]*)\.)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?!\s*\()(?:'[^']*'|\d+|[?$:]\w+|NULL|true|false)", re.IGNORECASE)
_RANGE_PRED_RE = re.compile(r"(?:([A-Za-z_][A-Za-z0-9_]*)\.)?([A-Za-z_][A-Za-z0-9_]*)\s*(?:>=|<=|>|<|BETWEEN\b|IN\s*\()", re.IGNORECASE)
_ORDER_BY_RE = re.compile(r"\bORDER\s+BY\s+(.+?)(?:\bLIMIT\b|\bOFFSET\b|;|$)", re.IGNORECASE | re.DOTALL)
_GROUP_BY_RE = re.compile(r"\bGROUP\s+BY\s+(.+?)(?:\bHAVING\b|\bORDER\b|\bLIMIT\b|;|$)", re.IGNORECASE | re.DOTALL)
_WHERE_RE = re.compile(r"\bWHERE\s+(.+?)(?:\bGROUP\b|\bHAVING\b|\bORDER\b|\bLIMIT\b|;|$)", re.IGNORECASE | re.DOTALL)
_FROM_TBL_RE = re.compile(r"\b(?:FROM|JOIN)\s+([A-Za-z_][A-Za-z0-9_]*)(?:\s+(?:AS\s+)?([A-Za-z_][A-Za-z0-9_]*))?", re.IGNORECASE)
_SQL_KEYWORDS = {"where", "on", "set", "and", "or", "inner", "left", "right", "join", "group", "order", "limit", "having"}


def _detect_dialect(plan_text: str, dialect: str) -> str:
    d = dialect.lower().strip()
    if d in ("postgres", "mysql", "sqlite"):
        return d
    stripped = plan_text.lstrip()
    if stripped.startswith("[") or stripped.startswith("{"):
        return "postgres"
    low = plan_text.lower()
    if "select_type" in low or "possible_keys" in low or "using filesort" in low or "using temporary" in low:
        return "mysql"
    if "use temp b-tree" in low or re.search(r"\b(?:scan|search)\s+(?:table\s+)?\w+", low):
        if "cost=" not in low:
            return "sqlite"
    return "postgres"


def _flatten_pg_json(node: dict[str, Any], depth: int, out: list[dict[str, Any]]) -> None:
    entry: dict[str, Any] = {
        "depth": depth,
        "operator": str(node.get("Node Type", "Unknown")),
        "table": str(node.get("Relation Name", "")) or None,
        "startup_cost": float(node.get("Startup Cost", 0.0)),
        "total_cost": float(node.get("Total Cost", 0.0)),
        "est_rows": int(node.get("Plan Rows", 0)),
        "actual_rows": int(node["Actual Rows"]) if "Actual Rows" in node else None,
        "actual_time_ms": float(node["Actual Total Time"]) if "Actual Total Time" in node else None,
        "loops": int(node.get("Actual Loops", 1)),
        "rows_removed": int(node["Rows Removed by Filter"]) if "Rows Removed by Filter" in node else None,
        "filter": node.get("Filter") or node.get("Index Cond") or None,
        "sort_key": node.get("Sort Key") or None,
        "sort_method": node.get("Sort Space Type") or node.get("Sort Method") or None,
        "index_name": node.get("Index Name") or None,
        "extra": "",
    }
    out.append(entry)
    for child in node.get("Plans", []) if isinstance(node.get("Plans"), list) else []:
        if isinstance(child, dict):
            _flatten_pg_json(child, depth + 1, out)


def _parse_pg_plan(plan_text: str) -> list[dict[str, Any]]:
    stripped = plan_text.lstrip()
    if stripped.startswith(("[", "{")):
        try:
            data = json.loads(plan_text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid Postgres JSON plan: {exc}") from exc
        if isinstance(data, list) and data and isinstance(data[0], dict) and "Plan" in data[0]:
            nodes: list[dict[str, Any]] = []
            _flatten_pg_json(data[0]["Plan"], 0, nodes)
            return nodes
        if isinstance(data, dict) and "Plan" in data:
            nodes = []
            _flatten_pg_json(data["Plan"], 0, nodes)
            return nodes
        raise ValueError("JSON plan must contain a top-level 'Plan' object")

    nodes = []
    for raw in plan_text.splitlines():
        if not raw.strip():
            continue
        m = _PG_NODE_RE.match(raw)
        if m:
            indent_len = len(m.group("indent"))
            nodes.append({
                "depth": indent_len // 2,
                "operator": m.group("op").strip(),
                "table": (m.group("table") or "").strip('"') or None,
                "startup_cost": float(m.group("startup")),
                "total_cost": float(m.group("total")),
                "est_rows": int(m.group("rows")),
                "actual_rows": int(m.group("act_rows")) if m.group("act_rows") else None,
                "actual_time_ms": float(m.group("act_end")) if m.group("act_end") else None,
                "loops": int(m.group("loops")) if m.group("loops") else 1,
                "rows_removed": None,
                "filter": None,
                "sort_key": None,
                "sort_method": None,
                "index_name": None,
                "extra": "",
            })
            continue
        if not nodes:
            continue
        cur = nodes[-1]
        rm = _PG_REMOVED_RE.search(raw)
        if rm:
            cur["rows_removed"] = int(rm.group(1))
        fm = _PG_FILTER_RE.search(raw)
        if fm:
            cur["filter"] = fm.group(1).strip()
        sk = _PG_SORT_KEY_RE.search(raw)
        if sk:
            cur["sort_key"] = sk.group(1).strip()
        sm = _PG_SORT_METHOD_RE.search(raw)
        if sm:
            cur["sort_method"] = sm.group(1).strip()
    return nodes


def _parse_mysql_plan(plan_text: str) -> list[dict[str, Any]]:
    lines = [ln.strip() for ln in plan_text.splitlines() if ln.strip() and not set(ln.strip()) <= {"+", "-", "="}]
    nodes: list[dict[str, Any]] = []
    headers: list[str] = []
    for ln in lines:
        if "|" in ln:
            cols = [c.strip() for c in ln.strip("|").split("|")]
            if not headers and any(c.lower() in ("select_type", "table", "possible_keys") for c in cols):
                headers = [c.lower() for c in cols]
                continue
            if headers and len(cols) >= len(headers):
                row = dict(zip(headers, cols))
                access_type = row.get("type", "").upper()
                rows_val = int(re.sub(r"\D", "", row.get("rows", "0")) or "0")
                extra = row.get("extra", "")
                key = row.get("key", "")
                nodes.append({
                    "depth": len(nodes),
                    "operator": f"MySQL {access_type or 'SCAN'}",
                    "table": row.get("table") or None,
                    "startup_cost": 0.0,
                    "total_cost": float(rows_val),
                    "est_rows": rows_val,
                    "actual_rows": None,
                    "actual_time_ms": None,
                    "loops": 1,
                    "rows_removed": None,
                    "filter": None,
                    "sort_key": None,
                    "sort_method": "filesort" if "filesort" in extra.lower() else None,
                    "index_name": key if key and key.upper() != "NULL" else None,
                    "extra": extra,
                })
    return nodes


def _parse_sqlite_plan(plan_text: str) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    for raw in plan_text.splitlines():
        line = raw.strip()
        if not line:
            continue
        clean = re.sub(r"^\d+\|\d+\|\d+\|", "", line).strip()
        clean = re.sub(r"^[|`\-\s]+", "", clean).strip()
        if not clean:
            continue
        low = clean.lower()
        table = None
        idx_name = None
        op = clean
        if "use temp b-tree" in low:
            op = "TEMP B-TREE"
        else:
            sm = _SQLITE_SEARCH_RE.search(clean)
            scm = _SQLITE_SCAN_RE.search(clean)
            if sm:
                table = sm.group(1)
                idx_name = sm.group(2)
                op = "INDEX SEARCH" if idx_name else "SEARCH"
            elif scm:
                table = scm.group(1)
                op = "SCAN"
        nodes.append({
            "depth": 0,
            "operator": op,
            "table": table,
            "startup_cost": 0.0,
            "total_cost": 10000.0 if op == "SCAN" else (500.0 if op == "TEMP B-TREE" else 10.0),
            "est_rows": 10000 if op == "SCAN" else 10,
            "actual_rows": None,
            "actual_time_ms": None,
            "loops": 1,
            "rows_removed": None,
            "filter": None,
            "sort_key": None,
            "sort_method": "temp b-tree" if op == "TEMP B-TREE" else None,
            "index_name": idx_name,
            "extra": clean,
        })
    return nodes


def parse_plan(plan_text: str, dialect: str = "auto") -> dict[str, Any]:
    """Parse an offline EXPLAIN query plan into normalized nodes."""
    if not isinstance(plan_text, str) or not plan_text.strip():
        raise ValueError("plan_text must be a non-empty string")
    resolved = _detect_dialect(plan_text, dialect)
    if resolved == "mysql":
        nodes = _parse_mysql_plan(plan_text)
    elif resolved == "sqlite":
        nodes = _parse_sqlite_plan(plan_text)
    else:
        nodes = _parse_pg_plan(plan_text)
    if not nodes:
        raise ValueError(f"Could not parse any plan operators for dialect '{resolved}'")
    total_cost = max((n["total_cost"] for n in nodes), default=0.0)
    actual_time = max((n["actual_time_ms"] for n in nodes if n["actual_time_ms"] is not None), default=None)
    tables = sorted({n["table"] for n in nodes if n.get("table")})
    return {
        "dialect": resolved,
        "node_count": len(nodes),
        "total_cost": round(total_cost, 2),
        "actual_time_ms": round(actual_time, 3) if actual_time is not None else None,
        "tables": tables,
        "nodes": nodes,
    }


def _make_finding(code: str, operator: str, table: str | None, detail: str) -> dict[str, Any]:
    meta = _FINDING_CATALOG[code]
    return {
        "code": code,
        "severity": meta["severity"],
        "title": meta["title"],
        "operator": operator,
        "table": table,
        "detail": detail,
        "remediation": meta["remediation"],
    }


def diagnose_plan(
    plan_text: str,
    dialect: str = "auto",
    seq_scan_row_threshold: int = 1000,
) -> dict[str, Any]:
    """Diagnose query plan anti-patterns and score plan health."""
    parsed = parse_plan(plan_text, dialect=dialect)
    findings: list[dict[str, Any]] = []
    root_cost = parsed["total_cost"] or 1.0

    for node in parsed["nodes"]:
        op_low = node["operator"].lower()
        extra_low = str(node.get("extra", "")).lower()
        tbl = node.get("table")

        # QP001: full table / sequential scan
        is_seq = (
            "seq scan" in op_low
            or op_low == "scan"
            or op_low.endswith(" all")
            or ("full scan" in op_low)
        )
        if is_seq and node["est_rows"] >= seq_scan_row_threshold:
            findings.append(_make_finding(
                "QP001", node["operator"], tbl,
                f"Full scan on '{tbl or 'table'}' estimates {node['est_rows']} rows (threshold {seq_scan_row_threshold})",
            ))

        # QP002: nested loop with large outer/total row estimate
        if "nested loop" in op_low and node["est_rows"] >= seq_scan_row_threshold:
            findings.append(_make_finding(
                "QP002", node["operator"], tbl,
                f"Nested loop join estimates {node['est_rows']} rows",
            ))

        # QP003: disk sort / temp b-tree / filesort
        sort_m = str(node.get("sort_method") or "").lower()
        if (
            "external merge" in sort_m
            or "disk" in sort_m
            or "filesort" in sort_m
            or "temp b-tree" in sort_m
            or "using filesort" in extra_low
        ):
            findings.append(_make_finding(
                "QP003", node["operator"], tbl,
                f"Sort spill/filesort detected ({node.get('sort_method') or 'filesort'})",
            ))

        # QP007: temporary table materialization
        if "using temporary" in extra_low or "materialize" in op_low:
            findings.append(_make_finding(
                "QP007", node["operator"], tbl,
                f"Temporary materialization detected in {node['operator']}",
            ))

        # QP004: row estimate mismatch
        act = node.get("actual_rows")
        est = node.get("est_rows", 0)
        if act is not None and est > 0:
            ratio = max(act / max(1, est), est / max(1, act))
            if ratio >= 10.0:
                findings.append(_make_finding(
                    "QP004", node["operator"], tbl,
                    f"Estimated {est} rows vs actual {act} rows ({ratio:.1f}x drift)",
                ))

        # QP005: heavy filter discard
        removed = node.get("rows_removed")
        if removed is not None and act is not None and (removed + act) > 0:
            discard_pct = (removed / (removed + act)) * 100.0
            if removed >= 500 and discard_pct >= 80.0:
                findings.append(_make_finding(
                    "QP005", node["operator"], tbl,
                    f"Filter discarded {removed} rows ({discard_pct:.1f}% of scanned rows)",
                ))

        # QP006: dominant cost node (skip trivial single-node sqlite scans)
        if parsed["node_count"] >= 2 and node["total_cost"] >= 0.7 * root_cost and root_cost >= 100.0:
            findings.append(_make_finding(
                "QP006", node["operator"], tbl,
                f"Operator cost {node['total_cost']} is >=70% of total plan cost {root_cost}",
            ))

    penalty = sum(_SEVERITY_PENALTY.get(f["severity"], 5) for f in findings)
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "dialect": parsed["dialect"],
        "total_cost": parsed["total_cost"],
        "actual_time_ms": parsed["actual_time_ms"],
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
        "tables": parsed["tables"],
    }


def _clean_col_list(clause: str) -> list[tuple[str | None, str]]:
    cols: list[tuple[str | None, str]] = []
    for part in clause.split(","):
        tok = part.strip().split()[0].strip('"`[]();')
        if not tok:
            continue
        if "." in tok:
            tbl, col = tok.split(".", 1)
            cols.append((tbl.strip('"`'), col.strip('"`')))
        else:
            cols.append((None, tok))
    return cols


def recommend_indexes(
    plan_text: str,
    query_sql: str | None = None,
    dialect: str = "auto",
) -> dict[str, Any]:
    """Generate ESR-ordered composite B-tree index recommendations."""
    parsed = parse_plan(plan_text, dialect=dialect)
    eq_cols: dict[str, list[str]] = {}
    sort_cols: dict[str, list[str]] = {}
    range_cols: dict[str, list[str]] = {}
    alias_map: dict[str, str] = {}
    default_table = parsed["tables"][0] if parsed["tables"] else "target_table"

    def add_col(bucket: dict[str, list[str]], tbl_hint: str | None, col: str) -> None:
        if col.lower() in _SQL_KEYWORDS or not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", col):
            return
        tbl = alias_map.get(tbl_hint or "", tbl_hint or default_table)
        lst = bucket.setdefault(tbl, [])
        if col not in lst:
            lst.append(col)

    # Extract predicates from plan filter/sort nodes
    for node in parsed["nodes"]:
        tbl = node.get("table") or default_table
        flt = node.get("filter")
        if flt:
            for t_h, c in _EQ_PRED_RE.findall(str(flt)):
                add_col(eq_cols, t_h or tbl, c)
            for t_h, c in _RANGE_PRED_RE.findall(str(flt)):
                add_col(range_cols, t_h or tbl, c)
        sk = node.get("sort_key")
        if isinstance(sk, list):
            for s in sk:
                for t_h, c in _clean_col_list(str(s)):
                    add_col(sort_cols, t_h or tbl, c)
        elif isinstance(sk, str):
            for t_h, c in _clean_col_list(sk):
                add_col(sort_cols, t_h or tbl, c)

    # Enrich from optional SQL query text
    if isinstance(query_sql, str) and query_sql.strip():
        for tbl_name, alias in _FROM_TBL_RE.findall(query_sql):
            if tbl_name.lower() not in _SQL_KEYWORDS:
                default_table = default_table or tbl_name
                if alias and alias.lower() not in _SQL_KEYWORDS:
                    alias_map[alias] = tbl_name
        wm = _WHERE_RE.search(query_sql)
        if wm:
            where_txt = wm.group(1)
            for t_h, c in _EQ_PRED_RE.findall(where_txt):
                add_col(eq_cols, t_h, c)
            for t_h, c in _RANGE_PRED_RE.findall(where_txt):
                add_col(range_cols, t_h, c)
        om = _ORDER_BY_RE.search(query_sql)
        if om:
            for t_h, c in _clean_col_list(om.group(1)):
                add_col(sort_cols, t_h, c)
        gm = _GROUP_BY_RE.search(query_sql)
        if gm:
            for t_h, c in _clean_col_list(gm.group(1)):
                add_col(sort_cols, t_h, c)

    all_tables = sorted(set(eq_cols) | set(sort_cols) | set(range_cols))
    recommendations: list[dict[str, Any]] = []
    for tbl in all_tables:
        ordered: list[str] = []
        for col in eq_cols.get(tbl, []) + sort_cols.get(tbl, []) + range_cols.get(tbl, []):
            if col not in ordered:
                ordered.append(col)
        if not ordered:
            continue
        idx_name = f"idx_{tbl}_{'_'.join(ordered[:3])}"
        cols_sql = ", ".join(ordered)
        if parsed["dialect"] == "postgres":
            ddl = f"CREATE INDEX CONCURRENTLY {idx_name} ON {tbl} ({cols_sql});"
        else:
            ddl = f"CREATE INDEX {idx_name} ON {tbl} ({cols_sql});"
        recommendations.append({
            "table": tbl,
            "index_name": idx_name,
            "columns": ordered,
            "esr_breakdown": {
                "equality": eq_cols.get(tbl, []),
                "sort": sort_cols.get(tbl, []),
                "range": range_cols.get(tbl, []),
            },
            "ddl": ddl,
        })
    return {
        "dialect": parsed["dialect"],
        "recommendation_count": len(recommendations),
        "recommendations": recommendations,
    }


def compare_plans(before_plan: str, after_plan: str, dialect: str = "auto") -> dict[str, Any]:
    """Compare before and after EXPLAIN plans and compute improvement metrics."""
    b_diag = diagnose_plan(before_plan, dialect=dialect)
    a_diag = diagnose_plan(after_plan, dialect=dialect)
    b_cost = b_diag["total_cost"]
    a_cost = a_diag["total_cost"]
    delta_pct = round(((a_cost - b_cost) / b_cost) * 100.0, 2) if b_cost > 0 else 0.0
    b_codes = {f["code"] for f in b_diag["findings"]}
    a_codes = {f["code"] for f in a_diag["findings"]}
    if a_cost < b_cost * 0.9 or len(a_diag["findings"]) < len(b_diag["findings"]):
        verdict = "improved"
    elif a_cost > b_cost * 1.1 or len(a_diag["findings"]) > len(b_diag["findings"]):
        verdict = "regressed"
    else:
        verdict = "unchanged"
    return {
        "verdict": verdict,
        "cost_before": b_cost,
        "cost_after": a_cost,
        "cost_delta_pct": delta_pct,
        "score_before": b_diag["score"],
        "score_after": a_diag["score"],
        "resolved_codes": sorted(b_codes - a_codes),
        "new_codes": sorted(a_codes - b_codes),
    }


def explain_finding(code: str | None = None) -> dict[str, Any]:
    """Explain one diagnostic finding code or list all built-in codes."""
    if not code:
        return {"count": len(_FINDING_CATALOG), "rules": _FINDING_CATALOG}
    key = code.strip().upper()
    if key not in _FINDING_CATALOG:
        raise ValueError(f"Unknown finding code: {code}")
    return {"code": key, **_FINDING_CATALOG[key]}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "parse_plan":
            result = parse_plan(payload["plan_text"], dialect=str(payload.get("dialect", "auto")))
        elif name == "diagnose_plan":
            result = diagnose_plan(
                payload["plan_text"],
                dialect=str(payload.get("dialect", "auto")),
                seq_scan_row_threshold=int(payload.get("seq_scan_row_threshold", 1000)),
            )
        elif name == "recommend_indexes":
            result = recommend_indexes(
                payload["plan_text"],
                query_sql=payload.get("query_sql"),
                dialect=str(payload.get("dialect", "auto")),
            )
        elif name == "compare_plans":
            result = compare_plans(payload["before_plan"], payload["after_plan"], dialect=str(payload.get("dialect", "auto")))
        elif name == "explain_finding":
            result = explain_finding(payload.get("code"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline SQL EXPLAIN plan coach")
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
