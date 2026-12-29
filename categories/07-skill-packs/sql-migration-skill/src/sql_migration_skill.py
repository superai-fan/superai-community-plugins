"""Pure-stdlib zero-downtime SQL schema migration planner, linter, and runbook builder."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sql-migration-skill"

_VALID_DIALECTS = ("postgres", "mysql", "sqlite", "generic")
_VALID_OPERATIONS = (
    "rename_column",
    "change_type",
    "add_not_null",
    "drop_column",
    "add_index",
    "split_table",
)

_LINE_COMMENT_RE = re.compile(r"--[^\n]*")
_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)

_DROP_TABLE_RE = re.compile(r"\bDROP\s+TABLE\s+(?:IF\s+EXISTS\s+)?([A-Za-z0-9_.\"`]+)", re.IGNORECASE)
_TRUNCATE_RE = re.compile(r"\bTRUNCATE\s+(?:TABLE\s+)?([A-Za-z0-9_.\"`]+)", re.IGNORECASE)
_DROP_COL_RE = re.compile(
    r"\bALTER\s+TABLE\s+([A-Za-z0-9_.\"`]+)\s+DROP\s+(?:COLUMN\s+)?(?:IF\s+EXISTS\s+)?([A-Za-z0-9_\"`]+)",
    re.IGNORECASE,
)
_ADD_COL_RE = re.compile(
    r"\bALTER\s+TABLE\s+([A-Za-z0-9_.\"`]+)\s+ADD\s+(?:COLUMN\s+)?(?:IF\s+NOT\s+EXISTS\s+)?([A-Za-z0-9_\"`]+)\s+([^;]+)",
    re.IGNORECASE,
)
_CREATE_TABLE_RE = re.compile(
    r"\bCREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([A-Za-z0-9_.\"`]+)",
    re.IGNORECASE,
)
_CREATE_IDX_RE = re.compile(
    r"\bCREATE\s+(?:UNIQUE\s+)?INDEX\s+(CONCURRENTLY\s+)?(?:IF\s+NOT\s+EXISTS\s+)?([A-Za-z0-9_\"`]+)\s+ON\s+([A-Za-z0-9_.\"`]+)",
    re.IGNORECASE,
)
_DROP_IDX_RE = re.compile(
    r"\bDROP\s+INDEX\s+(CONCURRENTLY\s+)?(?:IF\s+EXISTS\s+)?([A-Za-z0-9_.\"`]+)",
    re.IGNORECASE,
)
_RENAME_COL_RE = re.compile(
    r"\bALTER\s+TABLE\s+([A-Za-z0-9_.\"`]+)\s+RENAME\s+(?:COLUMN\s+)?([A-Za-z0-9_\"`]+)\s+TO\s+([A-Za-z0-9_\"`]+)",
    re.IGNORECASE,
)
_RENAME_TBL_RE = re.compile(
    r"\bALTER\s+TABLE\s+([A-Za-z0-9_.\"`]+)\s+RENAME\s+TO\s+([A-Za-z0-9_.\"`]+)",
    re.IGNORECASE,
)
_ALTER_TYPE_RE = re.compile(
    r"\bALTER\s+TABLE\s+([A-Za-z0-9_.\"`]+)\s+(?:ALTER\s+COLUMN\s+[A-Za-z0-9_\"`]+\s+(?:SET\s+DATA\s+)?TYPE|MODIFY\s+COLUMN)",
    re.IGNORECASE,
)
_SET_NOT_NULL_RE = re.compile(
    r"\bALTER\s+TABLE\s+([A-Za-z0-9_.\"`]+)\s+ALTER\s+(?:COLUMN\s+)?[A-Za-z0-9_\"`]+\s+SET\s+NOT\s+NULL",
    re.IGNORECASE,
)
_ADD_CONSTRAINT_RE = re.compile(
    r"\bALTER\s+TABLE\s+([A-Za-z0-9_.\"`]+)\s+ADD\s+CONSTRAINT\s+([A-Za-z0-9_\"`]+)",
    re.IGNORECASE,
)
_LOCK_TABLE_RE = re.compile(r"\bLOCK\s+TABLE\b", re.IGNORECASE)
_UPDATE_RE = re.compile(r"^\s*UPDATE\s+", re.IGNORECASE)
_DELETE_RE = re.compile(r"^\s*DELETE\s+FROM\s+", re.IGNORECASE)

_SEVERITY_WEIGHTS = {"critical": 35, "high": 20, "medium": 10, "info": 0}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_sql_migration",
        "description": "Analyze SQL migration statements for locking DDL, table rewrites, and destructive ops.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "dialect": {"type": "string", "enum": list(_VALID_DIALECTS)},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "plan_expand_contract",
        "description": "Generate a 5-phase zero-downtime expand-contract plan for a schema change.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "operation": {"type": "string", "enum": list(_VALID_OPERATIONS)},
                "table": {"type": "string"},
                "column": {"type": "string"},
                "new_column": {"type": "string"},
                "new_type": {"type": "string"},
                "dialect": {"type": "string", "enum": list(_VALID_DIALECTS)},
            },
            "required": ["operation", "table"],
        },
    },
    {
        "name": "generate_rollback",
        "description": "Synthesize inverse rollback SQL for forward migration statements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "dialect": {"type": "string", "enum": list(_VALID_DIALECTS)},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "score_migration_risk",
        "description": "Score migration risk combining DDL lint, table size, backups, timeouts, and rollback.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "dialect": {"type": "string", "enum": list(_VALID_DIALECTS)},
                "estimated_rows": {"type": "integer"},
                "peak_traffic": {"type": "boolean"},
                "has_backup": {"type": "boolean"},
                "has_rollback": {"type": "boolean"},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "render_migration_runbook",
        "description": "Render a clean Markdown zero-downtime migration runbook with checklists and rollback.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "sql": {"type": "string"},
                "dialect": {"type": "string", "enum": list(_VALID_DIALECTS)},
                "operation": {"type": "string", "enum": list(_VALID_OPERATIONS)},
                "table": {"type": "string"},
                "column": {"type": "string"},
                "new_column": {"type": "string"},
                "estimated_rows": {"type": "integer"},
                "owner": {"type": "string"},
                "has_backup": {"type": "boolean"},
                "peak_traffic": {"type": "boolean"},
            },
            "required": ["title", "sql"],
        },
    },
]


def _strip_comments(sql: str) -> str:
    no_block = _BLOCK_COMMENT_RE.sub(" ", sql)
    return _LINE_COMMENT_RE.sub("", no_block)


def _split_statements(sql: str) -> list[str]:
    cleaned = _strip_comments(sql)
    stmts: list[str] = []
    for chunk in cleaned.split(";"):
        stmt = re.sub(r"\s+", " ", chunk).strip()
        if stmt:
            stmts.append(stmt)
    return stmts


def _risk_level(score: int) -> str:
    if score >= 70:
        return "critical"
    if score >= 40:
        return "high"
    if score >= 15:
        return "medium"
    return "low"


def lint_sql_migration(sql: str, dialect: str = "postgres") -> dict[str, Any]:
    """Lint SQL migration DDL for locks, table rewrites, and destructive actions."""
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("sql must be a non-empty string")
    dia = dialect.strip().lower()
    if dia not in _VALID_DIALECTS:
        raise ValueError(f"dialect must be one of {_VALID_DIALECTS}")

    statements = _split_statements(sql)
    raw_upper = sql.upper()
    has_lock_timeout = "LOCK_TIMEOUT" in raw_upper or "INNODB_LOCK_WAIT_TIMEOUT" in raw_upper
    has_stmt_timeout = "STATEMENT_TIMEOUT" in raw_upper or "MAX_EXECUTION_TIME" in raw_upper
    findings: list[dict[str, Any]] = []

    for idx, stmt in enumerate(statements, start=1):
        upper = stmt.upper()
        if _DROP_TABLE_RE.search(stmt):
            findings.append({
                "statement_index": idx,
                "rule": "drop_table",
                "severity": "critical",
                "detail": "DROP TABLE permanently deletes schema and data and acquires an exclusive lock.",
                "suggestion": "Deprecate reads/writes first, archive a verified snapshot, then drop in a separate release.",
                "statement": stmt,
            })
        if _TRUNCATE_RE.search(stmt):
            findings.append({
                "statement_index": idx,
                "rule": "truncate_table",
                "severity": "critical",
                "detail": "TRUNCATE wipes all rows immediately and blocks concurrent traffic.",
                "suggestion": "Use batched DELETE or swap tables after explicit backup approval.",
                "statement": stmt,
            })
        if _DROP_COL_RE.search(stmt):
            findings.append({
                "statement_index": idx,
                "rule": "drop_column",
                "severity": "high",
                "detail": "Dropping a column breaks older running application instances still reading it.",
                "suggestion": "Follow expand-contract: remove code references first, deploy, then drop in a follow-up migration.",
                "statement": stmt,
            })
        if _RENAME_COL_RE.search(stmt) or _RENAME_TBL_RE.search(stmt):
            findings.append({
                "statement_index": idx,
                "rule": "in_place_rename",
                "severity": "high",
                "detail": "In-place RENAME breaks active queries expecting the previous identifier.",
                "suggestion": "Add the new column/table, dual-write, backfill, cut over reads, then remove the old name.",
                "statement": stmt,
            })
        if _ALTER_TYPE_RE.search(stmt):
            findings.append({
                "statement_index": idx,
                "rule": "alter_column_type",
                "severity": "high",
                "detail": "Changing column type often triggers a full table rewrite under an exclusive lock.",
                "suggestion": "Add a new typed column, dual-write, backfill in batches, and swap in application code.",
                "statement": stmt,
            })
        if _SET_NOT_NULL_RE.search(stmt):
            findings.append({
                "statement_index": idx,
                "rule": "direct_set_not_null",
                "severity": "high",
                "detail": "Direct SET NOT NULL scans the entire table under an ACCESS EXCLUSIVE lock on older Postgres.",
                "suggestion": "Add CHECK (col IS NOT NULL) NOT VALID, run VALIDATE CONSTRAINT, then promote to NOT NULL.",
                "statement": stmt,
            })
        idx_match = _CREATE_IDX_RE.search(stmt)
        if idx_match and dia == "postgres" and not idx_match.group(1):
            findings.append({
                "statement_index": idx,
                "rule": "missing_concurrently_create_index",
                "severity": "high",
                "detail": "CREATE INDEX without CONCURRENTLY blocks writes on the target table in PostgreSQL.",
                "suggestion": "Use CREATE INDEX CONCURRENTLY outside a transaction block.",
                "statement": stmt,
            })
        drop_idx = _DROP_IDX_RE.search(stmt)
        if drop_idx and dia == "postgres" and not drop_idx.group(1):
            findings.append({
                "statement_index": idx,
                "rule": "missing_concurrently_drop_index",
                "severity": "medium",
                "detail": "DROP INDEX without CONCURRENTLY takes an ACCESS EXCLUSIVE lock in PostgreSQL.",
                "suggestion": "Use DROP INDEX CONCURRENTLY IF EXISTS outside a transaction block.",
                "statement": stmt,
            })
        add_col = _ADD_COL_RE.search(stmt)
        if add_col and "NOT NULL" in add_col.group(3).upper() and "DEFAULT" not in add_col.group(3).upper():
            findings.append({
                "statement_index": idx,
                "rule": "add_not_null_without_default",
                "severity": "high",
                "detail": "ADD COLUMN ... NOT NULL without a DEFAULT fails on non-empty tables or locks inserts.",
                "suggestion": "Add column as nullable first, backfill values, then enforce NOT NULL safely.",
                "statement": stmt,
            })
        if _ADD_CONSTRAINT_RE.search(stmt) and dia == "postgres" and "NOT VALID" not in upper:
            if any(k in upper for k in ("FOREIGN KEY", "CHECK")):
                findings.append({
                    "statement_index": idx,
                    "rule": "constraint_missing_not_valid",
                    "severity": "medium",
                    "detail": "Adding CHECK or FOREIGN KEY without NOT VALID scans all rows while holding locks.",
                    "suggestion": "Append NOT VALID, then run ALTER TABLE ... VALIDATE CONSTRAINT in a separate step.",
                    "statement": stmt,
                })
        if _LOCK_TABLE_RE.search(stmt):
            findings.append({
                "statement_index": idx,
                "rule": "explicit_lock_table",
                "severity": "high",
                "detail": "Explicit LOCK TABLE stalls concurrent transactions and increases outage risk.",
                "suggestion": "Avoid explicit table locks; rely on row-level or non-blocking DDL patterns.",
                "statement": stmt,
            })
        if (_UPDATE_RE.match(stmt) or _DELETE_RE.match(stmt)) and "WHERE" not in upper:
            findings.append({
                "statement_index": idx,
                "rule": "unguarded_dml_missing_where",
                "severity": "critical",
                "detail": "Bulk UPDATE/DELETE without WHERE modifies every row and bloats replication/WAL.",
                "suggestion": "Add a scoped WHERE predicate and process updates in bounded batches.",
                "statement": stmt,
            })

    has_ddl = any(k in raw_upper for k in ("ALTER TABLE", "CREATE INDEX", "DROP ", "TRUNCATE "))
    if has_ddl and not has_lock_timeout:
        findings.append({
            "statement_index": 0,
            "rule": "missing_lock_timeout",
            "severity": "medium",
            "detail": "No lock timeout configured before DDL statements.",
            "suggestion": "Set lock_timeout (e.g., SET lock_timeout = '3s';) at session start.",
            "statement": "",
        })
    if has_ddl and not has_stmt_timeout:
        findings.append({
            "statement_index": 0,
            "rule": "missing_statement_timeout",
            "severity": "info",
            "detail": "Consider setting statement_timeout to bound runaway DDL.",
            "suggestion": "Set statement_timeout (e.g., SET statement_timeout = '30s';) for safety.",
            "statement": "",
        })

    score = min(100, sum(_SEVERITY_WEIGHTS.get(f["severity"], 0) for f in findings))
    return {
        "dialect": dia,
        "statement_count": len(statements),
        "has_lock_timeout": has_lock_timeout,
        "has_statement_timeout": has_stmt_timeout,
        "risk_score": score,
        "risk_level": _risk_level(score),
        "findings": findings,
    }


def plan_expand_contract(
    operation: str,
    table: str,
    column: str = "old_col",
    new_column: str = "new_col",
    new_type: str = "BIGINT",
    dialect: str = "postgres",
) -> dict[str, Any]:
    """Build a 5-phase zero-downtime expand-contract plan."""
    op = operation.strip().lower()
    if op not in _VALID_OPERATIONS:
        raise ValueError(f"operation must be one of {_VALID_OPERATIONS}")
    tbl = table.strip()
    if not tbl:
        raise ValueError("table must be a non-empty string")
    dia = dialect.strip().lower()
    conc = "CONCURRENTLY " if dia == "postgres" else ""

    if op == "rename_column":
        phases = [
            {"phase": "1. Expand", "goal": f"Add nullable {new_column} without touching {column}.", "sql": f"ALTER TABLE {tbl} ADD COLUMN {new_column} TEXT;"},
            {"phase": "2. Dual-Write", "goal": f"Deploy app writing both {column} and {new_column}.", "sql": "-- Application release: write both columns in the same transaction."},
            {"phase": "3. Backfill", "goal": f"Copy historical rows into {new_column} in bounded batches.", "sql": f"UPDATE {tbl} SET {new_column} = {column} WHERE {new_column} IS NULL AND id BETWEEN :start AND :end;"},
            {"phase": "4. Verify & Cutover", "goal": f"Verify parity, switch reads to {new_column}, stop writing {column}.", "sql": f"SELECT COUNT(*) FROM {tbl} WHERE {new_column} IS DISTINCT FROM {column};"},
            {"phase": "5. Contract", "goal": f"Drop legacy {column} after bake period.", "sql": f"ALTER TABLE {tbl} DROP COLUMN IF EXISTS {column};"},
        ]
    elif op == "change_type":
        phases = [
            {"phase": "1. Expand", "goal": f"Add {new_column} with target type {new_type}.", "sql": f"ALTER TABLE {tbl} ADD COLUMN {new_column} {new_type};"},
            {"phase": "2. Dual-Write", "goal": "Write converted values to both old and new columns.", "sql": "-- Application release: dual-write old and new column representations."},
            {"phase": "3. Backfill", "goal": f"Backfill {new_column} in throttled batches.", "sql": f"UPDATE {tbl} SET {new_column} = CAST({column} AS {new_type}) WHERE {new_column} IS NULL AND id BETWEEN :start AND :end;"},
            {"phase": "4. Verify & Cutover", "goal": "Compare checksums/counts and move reads to new column.", "sql": f"SELECT COUNT(*) FROM {tbl} WHERE {column} IS NOT NULL AND {new_column} IS NULL;"},
            {"phase": "5. Contract", "goal": f"Remove legacy {column} after rollback window expires.", "sql": f"ALTER TABLE {tbl} DROP COLUMN IF EXISTS {column};"},
        ]
    elif op == "add_not_null":
        phases = [
            {"phase": "1. Expand", "goal": "Ensure column allows NULL or add CHECK NOT VALID.", "sql": f"ALTER TABLE {tbl} ADD CONSTRAINT chk_{tbl}_{column}_nn CHECK ({column} IS NOT NULL) NOT VALID;"},
            {"phase": "2. Dual-Write", "goal": "Deploy validation ensuring new writes always populate value.", "sql": "-- Application release: enforce non-null before persistence."},
            {"phase": "3. Backfill", "goal": "Populate remaining NULL rows in small batches.", "sql": f"UPDATE {tbl} SET {column} = :default_val WHERE {column} IS NULL AND id BETWEEN :start AND :end;"},
            {"phase": "4. Verify & Cutover", "goal": "Validate constraint without blocking writes.", "sql": f"ALTER TABLE {tbl} VALIDATE CONSTRAINT chk_{tbl}_{column}_nn;"},
            {"phase": "5. Contract", "goal": "Promote constraint to column-level NOT NULL and drop temp CHECK.", "sql": f"ALTER TABLE {tbl} ALTER COLUMN {column} SET NOT NULL;"},
        ]
    elif op == "drop_column":
        phases = [
            {"phase": "1. Expand", "goal": f"Mark {column} deprecated and audit all SQL/ORM queries.", "sql": f"-- Inventory readers/writers touching {tbl}.{column}."},
            {"phase": "2. Dual-Write", "goal": "Stop reading the column while keeping writes optional/nullable.", "sql": "-- Deploy app release removing SELECT references."},
            {"phase": "3. Backfill", "goal": "Optional archive export before removal.", "sql": f"-- Export {tbl}.{column} snapshot if required by retention policy."},
            {"phase": "4. Verify & Cutover", "goal": "Drop NOT NULL constraint and stop writing column; bake.", "sql": f"ALTER TABLE {tbl} ALTER COLUMN {column} DROP NOT NULL;"},
            {"phase": "5. Contract", "goal": f"Drop {column} in a dedicated release after snapshot.", "sql": f"ALTER TABLE {tbl} DROP COLUMN IF EXISTS {column};"},
        ]
    elif op == "add_index":
        idx_name = f"idx_{tbl}_{column}"
        phases = [
            {"phase": "1. Expand", "goal": "Verify index selectivity and disk headroom.", "sql": f"-- Check free storage >= 2x estimated size of {idx_name}."},
            {"phase": "2. Dual-Write", "goal": "Build index online without blocking writes.", "sql": f"CREATE INDEX {conc}{idx_name} ON {tbl} ({column});"},
            {"phase": "3. Backfill", "goal": "Confirm index validity (no INVALID state on Postgres).", "sql": f"-- Verify index {idx_name} is marked valid in system catalogs."},
            {"phase": "4. Verify & Cutover", "goal": "Run EXPLAIN on hot queries to verify planner adoption.", "sql": f"EXPLAIN SELECT * FROM {tbl} WHERE {column} = :sample;"},
            {"phase": "5. Contract", "goal": "Remove superseded redundant index after bake window.", "sql": f"-- DROP INDEX {conc}IF EXISTS <redundant_index>;"},
        ]
    else:
        phases = [
            {"phase": "1. Expand", "goal": f"Create target table {new_column} with new normalized schema.", "sql": f"CREATE TABLE IF NOT EXISTS {new_column} (id BIGINT PRIMARY KEY, parent_id BIGINT);"},
            {"phase": "2. Dual-Write", "goal": f"Write updates to both {tbl} and {new_column}.", "sql": "-- Application release: mirror mutations atomically."},
            {"phase": "3. Backfill", "goal": f"Copy historical records from {tbl} into {new_column}.", "sql": f"INSERT INTO {new_column} (id, parent_id) SELECT id, id FROM {tbl} WHERE id BETWEEN :start AND :end;"},
            {"phase": "4. Verify & Cutover", "goal": "Reconcile row counts and shift reads gradually.", "sql": f"SELECT (SELECT COUNT(*) FROM {tbl}) AS old_cnt, (SELECT COUNT(*) FROM {new_column}) AS new_cnt;"},
            {"phase": "5. Contract", "goal": f"Retire legacy columns or table {tbl} after soak period.", "sql": f"-- Archive {tbl} before scheduling removal."},
        ]

    return {
        "operation": op,
        "dialect": dia,
        "table": tbl,
        "phase_count": len(phases),
        "phases": phases,
    }


def generate_rollback(sql: str, dialect: str = "postgres") -> dict[str, Any]:
    """Generate best-effort inverse rollback SQL and flag irreversible statements."""
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("sql must be a non-empty string")
    dia = dialect.strip().lower()
    conc = "CONCURRENTLY " if dia == "postgres" else ""

    statements = _split_statements(sql)
    rollback_lines: list[str] = []
    irreversible: list[str] = []

    for stmt in reversed(statements):
        if m := _CREATE_TABLE_RE.search(stmt):
            rollback_lines.append(f"DROP TABLE IF EXISTS {m.group(1)};")
        elif m := _CREATE_IDX_RE.search(stmt):
            rollback_lines.append(f"DROP INDEX {conc}IF EXISTS {m.group(2)};")
        elif m := _RENAME_COL_RE.search(stmt):
            rollback_lines.append(f"ALTER TABLE {m.group(1)} RENAME COLUMN {m.group(3)} TO {m.group(2)};")
        elif m := _RENAME_TBL_RE.search(stmt):
            rollback_lines.append(f"ALTER TABLE {m.group(2)} RENAME TO {m.group(1)};")
        elif m := _ADD_COL_RE.search(stmt):
            rollback_lines.append(f"ALTER TABLE {m.group(1)} DROP COLUMN IF EXISTS {m.group(2)};")
        elif m := _ADD_CONSTRAINT_RE.search(stmt):
            rollback_lines.append(f"ALTER TABLE {m.group(1)} DROP CONSTRAINT IF EXISTS {m.group(2)};")
        elif _DROP_TABLE_RE.search(stmt) or _DROP_COL_RE.search(stmt) or _TRUNCATE_RE.search(stmt):
            irreversible.append(stmt)
            rollback_lines.append(f"-- MANUAL RESTORE REQUIRED (irreversible): {stmt}")
        else:
            irreversible.append(stmt)
            rollback_lines.append(f"-- REVIEW MANUAL ROLLBACK: {stmt}")

    return {
        "dialect": dia,
        "reversible": len(irreversible) == 0,
        "irreversible_count": len(irreversible),
        "irreversible_statements": irreversible,
        "rollback_sql": "\n".join(rollback_lines) + ("\n" if rollback_lines else ""),
    }


def score_migration_risk(
    sql: str,
    dialect: str = "postgres",
    estimated_rows: int = 10000,
    peak_traffic: bool = False,
    has_backup: bool = True,
    has_rollback: bool | None = None,
) -> dict[str, Any]:
    """Score overall migration risk and return a release gate verdict."""
    lint = lint_sql_migration(sql, dialect=dialect)
    rb = generate_rollback(sql, dialect=dialect)
    rollback_ready = rb["reversible"] if has_rollback is None else bool(has_rollback)

    score = lint["risk_score"]
    factors: list[str] = []
    if estimated_rows >= 10_000_000:
        score += 25
        factors.append("very_large_table_10m_plus")
    elif estimated_rows >= 1_000_000:
        score += 15
        factors.append("large_table_1m_plus")
    elif estimated_rows >= 100_000:
        score += 8
        factors.append("medium_table_100k_plus")

    if peak_traffic:
        score += 15
        factors.append("scheduled_during_peak_traffic")
    if not has_backup:
        score += 20
        factors.append("missing_verified_backup")
    if not rollback_ready:
        score += 15
        factors.append("rollback_incomplete_or_irreversible")

    score = min(100, score)
    level = _risk_level(score)
    gate = "block" if score >= 70 or (not has_backup and not rb["reversible"]) else (
        "review_required" if score >= 30 else "approve"
    )
    return {
        "risk_score": score,
        "risk_level": level,
        "gate_decision": gate,
        "estimated_rows": int(estimated_rows),
        "risk_factors": factors,
        "lint": lint,
        "rollback": rb,
    }


def render_migration_runbook(
    title: str,
    sql: str,
    dialect: str = "postgres",
    operation: str | None = None,
    table: str = "target_table",
    column: str = "old_col",
    new_column: str = "new_col",
    estimated_rows: int = 10000,
    owner: str = "@db-team",
    has_backup: bool = True,
    peak_traffic: bool = False,
) -> dict[str, Any]:
    """Render a Markdown zero-downtime migration runbook."""
    if not isinstance(title, str) or not title.strip():
        raise ValueError("title must be a non-empty string")
    risk = score_migration_risk(
        sql=sql,
        dialect=dialect,
        estimated_rows=estimated_rows,
        peak_traffic=peak_traffic,
        has_backup=has_backup,
    )
    plan = plan_expand_contract(
        operation=operation or "rename_column",
        table=table,
        column=column,
        new_column=new_column,
        dialect=dialect,
    )

    lines: list[str] = [
        f"# Migration Runbook: {title.strip()}",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Dialect | `{dialect}` |",
        f"| Owner | {owner} |",
        f"| Estimated Rows | {estimated_rows:,} |",
        f"| Risk Score | **{risk['risk_score']}/100 ({risk['risk_level']})** |",
        f"| Gate Decision | `{risk['gate_decision']}` |",
        f"| Reversible | {'yes' if risk['rollback']['reversible'] else 'no (manual restore required)'} |",
        "",
        "## Pre-Flight Checklist",
        "- [ ] Verified migration on staging clone with representative row volume.",
        f"- [{'x' if has_backup else ' '}] Confirmed recent snapshot/backup before execution.",
        f"- [{'x' if risk['lint']['has_lock_timeout'] else ' '}] Configured `lock_timeout` prior to DDL.",
        "- [ ] Lock waits, replication lag, and 5xx dashboards opened.",
        "",
        "## DDL Lint Findings",
    ]
    if risk["lint"]["findings"]:
        for item in risk["lint"]["findings"]:
            lines.append(f"- **[{item['severity'].upper()}]** `{item['rule']}` — {item['detail']} ({item['suggestion']})")
    else:
        lines.append("- No locking or destructive findings detected.")

    lines.extend(["", "## Expand-Contract Rollout Plan"])
    for phase in plan["phases"]:
        lines.append(f"### {phase['phase']}")
        lines.append(phase["goal"])
        lines.extend(["```sql", phase["sql"], "```"])

    lines.extend([
        "",
        "## Rollback Script",
        "```sql",
        risk["rollback"]["rollback_sql"].rstrip(),
        "```",
        "",
        "## Abort Triggers",
        "- Lock wait exceeds 5 seconds or connection pool saturation rises above 80%.",
        "- Replication lag exceeds 30 seconds or error ratio climbs above baseline SLO.",
        "",
    ])
    return {
        "markdown": "\n".join(lines),
        "risk_score": risk["risk_score"],
        "risk_level": risk["risk_level"],
        "gate_decision": risk["gate_decision"],
        "reversible": risk["rollback"]["reversible"],
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "lint_sql_migration":
            result = lint_sql_migration(payload["sql"], str(payload.get("dialect", "postgres")))
        elif name == "plan_expand_contract":
            result = plan_expand_contract(
                operation=payload["operation"],
                table=payload["table"],
                column=str(payload.get("column", "old_col")),
                new_column=str(payload.get("new_column", "new_col")),
                new_type=str(payload.get("new_type", "BIGINT")),
                dialect=str(payload.get("dialect", "postgres")),
            )
        elif name == "generate_rollback":
            result = generate_rollback(payload["sql"], str(payload.get("dialect", "postgres")))
        elif name == "score_migration_risk":
            result = score_migration_risk(
                sql=payload["sql"],
                dialect=str(payload.get("dialect", "postgres")),
                estimated_rows=int(payload.get("estimated_rows", 10000)),
                peak_traffic=bool(payload.get("peak_traffic", False)),
                has_backup=bool(payload.get("has_backup", True)),
                has_rollback=payload.get("has_rollback"),
            )
        elif name == "render_migration_runbook":
            result = render_migration_runbook(
                title=payload["title"],
                sql=payload["sql"],
                dialect=str(payload.get("dialect", "postgres")),
                operation=payload.get("operation"),
                table=str(payload.get("table", "target_table")),
                column=str(payload.get("column", "old_col")),
                new_column=str(payload.get("new_column", "new_col")),
                estimated_rows=int(payload.get("estimated_rows", 10000)),
                owner=str(payload.get("owner", "@db-team")),
                has_backup=bool(payload.get("has_backup", True)),
                peak_traffic=bool(payload.get("peak_traffic", False)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Zero-downtime SQL migration skill")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
