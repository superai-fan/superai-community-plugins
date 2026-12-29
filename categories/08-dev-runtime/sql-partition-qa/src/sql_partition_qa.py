"""Offline SQL table-partitioning and pruning advisor (superai-sql-partition-qa)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sql-partition-qa"

_PART_BY_HEAD_RE = re.compile(
    r"PARTITION\s+BY\s+(?P<strategy>RANGE|LIST|HASH|KEY)\s*\(",
    re.IGNORECASE,
)


def _extract_partition_by(ddl: str) -> tuple[str, str] | None:
    match = _PART_BY_HEAD_RE.search(ddl)
    if not match:
        return None
    strategy = match.group("strategy").upper()
    start = match.end()
    depth = 1
    idx = start
    while idx < len(ddl) and depth > 0:
        if ddl[idx] == "(":
            depth += 1
        elif ddl[idx] == ")":
            depth -= 1
        idx += 1
    if depth != 0:
        return None
    return strategy, ddl[start:idx - 1].strip()
_TABLE_NAME_RE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?P<table>[A-Za-z0-9_.\"`]+)",
    re.IGNORECASE,
)
_PART_COUNT_RE = re.compile(r"PARTITIONS\s+(?P<count>\d+)", re.IGNORECASE)
_PART_DEF_RE = re.compile(r"PARTITION\s+(?P<name>[A-Za-z0-9_]+)\s+VALUES", re.IGNORECASE)
_WHERE_RE = re.compile(r"\bWHERE\b(?P<cond>.+?)(?:\bGROUP\s+BY\b|\bORDER\s+BY\b|\bLIMIT\b|\bHAVING\b|;|$)", re.IGNORECASE | re.DOTALL)
_DATE_TAG_RE = re.compile(r"(20\d{2})[-_]?([01]\d)(?:[-_]?([0-3]\d))?")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_partition_ddl",
        "description": "Parse CREATE TABLE ... PARTITION BY DDL and flag partition key/bound risks.",
        "inputSchema": {
            "type": "object",
            "properties": {"ddl": {"type": "string"}},
            "required": ["ddl"],
        },
    },
    {
        "name": "analyze_partition_skew",
        "description": "Measure partition skew ratio, Gini coefficient, and hot/empty outliers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "partitions": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"name": {"type": "string"}, "rows": {"type": "integer"}},
                        "required": ["name", "rows"],
                    },
                },
                "max_skew_ratio": {"type": "number", "default": 3.0},
            },
            "required": ["partitions"],
        },
    },
    {
        "name": "check_query_pruning",
        "description": "Check SQL queries for missing or non-sargable partition pruning predicates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "partition_key": {"type": "string"},
                "queries": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["partition_key", "queries"],
        },
    },
    {
        "name": "recommend_partition_strategy",
        "description": "Recommend RANGE, LIST, or HASH partitioning from workload metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table_rows": {"type": "integer"},
                "has_timestamp_key": {"type": "boolean", "default": False},
                "retention_days": {"type": "integer", "default": 0},
                "discrete_cardinality": {"type": "integer", "default": 0},
                "point_lookup_key": {"type": "string", "default": ""},
            },
            "required": ["table_rows"],
        },
    },
    {
        "name": "plan_retention_drops",
        "description": "Generate dry-run DETACH/DROP SQL for partitions older than cutoff_yyyymm.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table": {"type": "string"},
                "partitions": {"type": "array", "items": {"type": "string"}},
                "cutoff_yyyymm": {"type": "string"},
                "dialect": {"type": "string", "enum": ["postgres", "mysql"], "default": "postgres"},
            },
            "required": ["table", "partitions", "cutoff_yyyymm"],
        },
    },
]


def _gini(values: list[float]) -> float:
    n = len(values)
    total = sum(values)
    if n == 0 or total <= 0:
        return 0.0
    ordered = sorted(values)
    acc = sum((2 * (idx + 1) - n - 1) * val for idx, val in enumerate(ordered))
    return round(acc / (n * total), 4)


def audit_partition_ddl(ddl: str) -> dict[str, Any]:
    if not isinstance(ddl, str) or not ddl.strip():
        raise ValueError("ddl must be a non-empty string")
    table_match = _TABLE_NAME_RE.search(ddl)
    table = table_match.group("table").strip('"`') if table_match else "<unknown>"
    parsed_pb = _extract_partition_by(ddl)
    if not parsed_pb:
        return {
            "table": table,
            "partitioned": False,
            "score": 40,
            "findings": [{
                "rule": "PT001",
                "severity": "medium",
                "message": "No PARTITION BY clause found in CREATE TABLE DDL.",
                "hint": "Add PARTITION BY RANGE/LIST/HASH if table exceeds large-scale thresholds.",
            }],
        }
    strategy, raw_key = parsed_pb
    upper_ddl = ddl.upper()
    findings: list[dict[str, Any]] = []
    # Check function wrapper on partition key.
    if "(" in raw_key and ")" in raw_key:
        findings.append({
            "rule": "PT002",
            "severity": "medium",
            "message": f"Expression key '{raw_key}' may prevent simple pruning unless queries mirror it.",
            "hint": "Prefer raw column keys where supported by the engine.",
        })
    part_names = _PART_DEF_RE.findall(ddl)
    count_match = _PART_COUNT_RE.search(ddl)
    part_count = int(count_match.group("count")) if count_match else len(part_names)
    if strategy == "RANGE" and "MAXVALUE" not in upper_ddl and "DEFAULT" not in upper_ddl and part_names:
        findings.append({
            "rule": "PT003",
            "severity": "high",
            "message": "RANGE partitioning lacks a DEFAULT/MAXVALUE catch-all partition.",
            "hint": "Add a catch-all or pre-create future partitions to prevent insert failures.",
        })
    if strategy == "HASH" and part_count > 0 and (part_count & (part_count - 1)) != 0:
        findings.append({
            "rule": "PT004",
            "severity": "low",
            "message": f"HASH partition count ({part_count}) is not a power of two.",
            "hint": "Use a power-of-two modulus for cleaner rebalance planning.",
        })
    if strategy == "LIST" and "DEFAULT" not in upper_ddl and part_names:
        findings.append({
            "rule": "PT005",
            "severity": "medium",
            "message": "LIST partitioning lacks a DEFAULT partition for unexpected values.",
            "hint": "Add a DEFAULT partition and monitor rows routed into it.",
        })
    if "PRIMARY KEY" in upper_ddl:
        pk_match = re.search(r"PRIMARY\s+KEY\s*\(([^)]+)\)", ddl, re.IGNORECASE)
        clean_key = re.sub(r"[^a-zA-Z0-9_]", "", raw_key.split(",")[0]).lower()
        if pk_match and clean_key and clean_key not in pk_match.group(1).lower():
            findings.append({
                "rule": "PT006",
                "severity": "high",
                "message": f"Primary key does not include partition key '{clean_key}'.",
                "hint": "Include the partition key in PRIMARY KEY / UNIQUE constraints.",
            })
    weights = {"high": 20, "medium": 10, "low": 5}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    return {
        "table": table,
        "partitioned": True,
        "strategy": strategy,
        "partition_key": raw_key,
        "partition_count": part_count,
        "score": score,
        "findings": findings,
    }


def analyze_partition_skew(partitions: list[dict[str, Any]], max_skew_ratio: float = 3.0) -> dict[str, Any]:
    if not isinstance(partitions, list) or not partitions:
        raise ValueError("partitions must be a non-empty list")
    if max_skew_ratio <= 0:
        raise ValueError("max_skew_ratio must be > 0")
    cleaned = []
    for item in partitions:
        rows = int(item["rows"])
        if rows < 0:
            raise ValueError("partition row count must be >= 0")
        cleaned.append({"name": str(item["name"]), "rows": rows})
    values = [float(p["rows"]) for p in cleaned]
    total = sum(values)
    mean = total / len(values)
    max_item = max(cleaned, key=lambda p: p["rows"])
    min_item = min(cleaned, key=lambda p: p["rows"])
    skew_ratio = round(max_item["rows"] / mean, 2) if mean > 0 else 0.0
    gini_val = _gini(values)
    hot = [p["name"] for p in cleaned if mean > 0 and (p["rows"] / mean) > max_skew_ratio]
    empty = [p["name"] for p in cleaned if p["rows"] == 0]
    verdict = "skewed" if hot else ("empty_partitions" if empty else "balanced")
    return {
        "partition_count": len(cleaned),
        "total_rows": int(total),
        "mean_rows": round(mean, 2),
        "max_partition": max_item,
        "min_partition": min_item,
        "skew_ratio": skew_ratio,
        "gini": gini_val,
        "hot_partitions": hot,
        "empty_partitions": empty,
        "verdict": verdict,
    }


def check_query_pruning(partition_key: str, queries: list[str]) -> dict[str, Any]:
    if not isinstance(partition_key, str) or not partition_key.strip():
        raise ValueError("partition_key must be a non-empty string")
    if not isinstance(queries, list) or not queries:
        raise ValueError("queries must be a non-empty list")
    key = partition_key.strip()
    key_re = re.compile(rf"\b{re.escape(key)}\b", re.IGNORECASE)
    wrapped_re = re.compile(rf"\b[A-Za-z_][A-Za-z0-9_]*\s*\([^)]*\b{re.escape(key)}\b[^)]*\)", re.IGNORECASE)
    or_bypass_re = re.compile(r"\bOR\b", re.IGNORECASE)
    results: list[dict[str, Any]] = []
    prunable_count = 0
    for idx, sql in enumerate(queries, start=1):
        match = _WHERE_RE.search(sql)
        if not match:
            results.append({
                "index": idx,
                "status": "full_scan",
                "reason": "Query has no WHERE clause.",
                "query": sql.strip(),
            })
            continue
        cond = match.group("cond")
        if not key_re.search(cond):
            results.append({
                "index": idx,
                "status": "full_scan",
                "reason": f"WHERE clause omits partition key '{key}'.",
                "query": sql.strip(),
            })
        elif wrapped_re.search(cond):
            results.append({
                "index": idx,
                "status": "non_sargable",
                "reason": f"Partition key '{key}' is wrapped in a function call.",
                "query": sql.strip(),
            })
        elif or_bypass_re.search(cond):
            results.append({
                "index": idx,
                "status": "partial_pruning",
                "reason": "OR predicate may weaken partition pruning.",
                "query": sql.strip(),
            })
        else:
            prunable_count += 1
            results.append({
                "index": idx,
                "status": "pruned",
                "reason": f"Predicate directly constrains '{key}'.",
                "query": sql.strip(),
            })
    return {
        "partition_key": key,
        "query_count": len(queries),
        "pruned_count": prunable_count,
        "pruning_ratio": round(prunable_count / len(queries), 2),
        "results": results,
    }


def recommend_partition_strategy(
    table_rows: int,
    has_timestamp_key: bool = False,
    retention_days: int = 0,
    discrete_cardinality: int = 0,
    point_lookup_key: str = "",
) -> dict[str, Any]:
    if table_rows < 0:
        raise ValueError("table_rows must be >= 0")
    if table_rows < 1_000_000 and retention_days <= 0:
        return {
            "strategy": "NONE",
            "rationale": "Table row count is modest; standard B-tree indexes are usually simpler and faster.",
            "suggested_key": point_lookup_key or "id",
            "granularity": "none",
        }
    if has_timestamp_key or retention_days > 0:
        gran = "daily" if (retention_days > 0 and retention_days <= 45) else ("monthly" if table_rows < 200_000_000 else "weekly")
        return {
            "strategy": "RANGE",
            "rationale": "Time-ordered data with retention benefits from fast partition DROP/DETACH pruning.",
            "suggested_key": "created_at",
            "granularity": gran,
        }
    if 2 <= discrete_cardinality <= 32:
        return {
            "strategy": "LIST",
            "rationale": "Low-cardinality discrete domain (e.g. region or tenant tier) maps cleanly to LIST partitions.",
            "suggested_key": point_lookup_key or "region_code",
            "granularity": f"{discrete_cardinality}_buckets",
        }
    return {
        "strategy": "HASH",
        "rationale": "High-cardinality point lookups distribute evenly across HASH partitions.",
        "suggested_key": point_lookup_key or "tenant_id",
        "granularity": "16_or_32_buckets",
    }


def plan_retention_drops(
    table: str,
    partitions: list[str],
    cutoff_yyyymm: str,
    dialect: str = "postgres",
) -> dict[str, Any]:
    if not isinstance(table, str) or not table.strip():
        raise ValueError("table must be a non-empty string")
    if not re.fullmatch(r"20\d{2}[01]\d", str(cutoff_yyyymm)):
        raise ValueError("cutoff_yyyymm must match YYYYMM format")
    if dialect not in {"postgres", "mysql"}:
        raise ValueError("dialect must be 'postgres' or 'mysql'")
    drop_candidates: list[str] = []
    retained: list[str] = []
    unmatched: list[str] = []
    statements: list[str] = []
    for part in partitions:
        m = _DATE_TAG_RE.search(part)
        if not m:
            unmatched.append(part)
            continue
        tag = f"{m.group(1)}{m.group(2)}"
        if tag < cutoff_yyyymm:
            drop_candidates.append(part)
            if dialect == "postgres":
                statements.append(f"ALTER TABLE {table} DETACH PARTITION {part} CONCURRENTLY;")
                statements.append(f"-- Archive before deleting: DROP TABLE {part};")
            else:
                statements.append(f"ALTER TABLE {table} DROP PARTITION {part};")
        else:
            retained.append(part)
    return {
        "table": table,
        "dialect": dialect,
        "cutoff_yyyymm": cutoff_yyyymm,
        "drop_candidates": sorted(drop_candidates),
        "retained": sorted(retained),
        "unmatched": sorted(unmatched),
        "plan_sql": "\n".join(statements),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "audit_partition_ddl":
            result = audit_partition_ddl(ddl=params["ddl"])
        elif name == "analyze_partition_skew":
            result = analyze_partition_skew(
                partitions=params["partitions"],
                max_skew_ratio=float(params.get("max_skew_ratio", 3.0)),
            )
        elif name == "check_query_pruning":
            result = check_query_pruning(
                partition_key=params["partition_key"],
                queries=params["queries"],
            )
        elif name == "recommend_partition_strategy":
            result = recommend_partition_strategy(
                table_rows=int(params["table_rows"]),
                has_timestamp_key=bool(params.get("has_timestamp_key", False)),
                retention_days=int(params.get("retention_days", 0)),
                discrete_cardinality=int(params.get("discrete_cardinality", 0)),
                point_lookup_key=str(params.get("point_lookup_key", "")),
            )
        elif name == "plan_retention_drops":
            result = plan_retention_drops(
                table=params["table"],
                partitions=params["partitions"],
                cutoff_yyyymm=str(params["cutoff_yyyymm"]),
                dialect=str(params.get("dialect", "postgres")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SQL Partition & Pruning QA CLI")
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
