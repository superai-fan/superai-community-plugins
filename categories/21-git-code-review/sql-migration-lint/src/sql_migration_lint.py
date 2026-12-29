"""Database Migration Safety & Lock-Risk Linter (sql-migration-lint).

Pure Python 3.12 stdlib implementation providing:
- SQL comment stripping and statement splitting
- Destructive DDL and blocking lock-risk static linter
- Worst-case table lock-level estimator
- Up/down migration pair verifier and zero-downtime Markdown report builder
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-sql-migration-lint"

_LOCK_RANK = {
    "NONE": 0,
    "SHARE_UPDATE_EXCLUSIVE": 1,
    "SHARE": 2,
    "ACCESS_EXCLUSIVE": 3,
}


def _strip_sql_comments(sql: str) -> str:
    no_block = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    lines = [re.sub(r"--.*$", "", ln) for ln in no_block.replace("\r\n", "\n").split("\n")]
    return "\n".join(lines)


def _split_statements(sql: str) -> list[str]:
    cleaned = _strip_sql_comments(sql)
    return [stmt.strip() for stmt in cleaned.split(";") if stmt.strip()]


def lint_sql_migration(
    sql: str,
    require_lock_timeout: bool = True,
) -> dict[str, Any]:
    """Audit a SQL DDL migration string for destructive changes and lock risks."""
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("'sql' must be a non-empty SQL migration string.")

    stmts = _split_statements(sql)
    findings: list[dict[str, str]] = []
    has_lock_timeout = bool(re.search(r"(?i)\bSET\s+(?:LOCAL\s+)?lock_timeout\b", _strip_sql_comments(sql)))

    for idx, stmt in enumerate(stmts, start=1):
        upper = re.sub(r"\s+", " ", stmt).upper()
        if re.search(r"\bDROP\s+TABLE\b", upper):
            findings.append(
                {
                    "statement": str(idx),
                    "rule": "drop_table",
                    "severity": "error",
                    "detail": "DROP TABLE causes irreversible data loss; deprecate and remove in a later release.",
                }
            )
        if re.search(r"\bDROP\s+COLUMN\b", upper):
            findings.append(
                {
                    "statement": str(idx),
                    "rule": "drop_column",
                    "severity": "error",
                    "detail": "DROP COLUMN breaks running app instances; stop reading/writing first.",
                }
            )
        if re.search(r"\bTRUNCATE\s+(?:TABLE\s+)?\w+", upper):
            findings.append(
                {
                    "statement": str(idx),
                    "rule": "truncate_table",
                    "severity": "error",
                    "detail": "TRUNCATE wipes table data under an exclusive lock.",
                }
            )
        if re.search(r"\bCREATE\s+(?:UNIQUE\s+)?INDEX\b", upper) and "CONCURRENTLY" not in upper:
            findings.append(
                {
                    "statement": str(idx),
                    "rule": "blocking_create_index",
                    "severity": "warning",
                    "detail": "CREATE INDEX without CONCURRENTLY blocks writes on the target table.",
                }
            )
        if re.search(r"\bADD\s+(?:COLUMN\s+)?\S+.*\bNOT\s+NULL\b", upper) and "DEFAULT" not in upper:
            findings.append(
                {
                    "statement": str(idx),
                    "rule": "not_null_without_default",
                    "severity": "error",
                    "detail": "Adding a NOT NULL column without DEFAULT fails on populated tables or forces rewrite.",
                }
            )
        if re.search(r"\bALTER\s+COLUMN\s+\S+\s+(?:SET\s+DATA\s+)?TYPE\b", upper):
            findings.append(
                {
                    "statement": str(idx),
                    "rule": "alter_column_type",
                    "severity": "warning",
                    "detail": "ALTER COLUMN TYPE may rewrite the table under ACCESS EXCLUSIVE lock.",
                }
            )
        if re.search(r"\bRENAME\s+(?:COLUMN|TABLE|TO)\b", upper):
            findings.append(
                {
                    "statement": str(idx),
                    "rule": "rename_object",
                    "severity": "warning",
                    "detail": "Renaming table/column breaks older deployed app replicas.",
                }
            )
        if re.search(r"\bUPDATE\s+\w+\s+SET\b", upper) and "WHERE" not in upper:
            findings.append(
                {
                    "statement": str(idx),
                    "rule": "unbounded_update",
                    "severity": "warning",
                    "detail": "UPDATE without WHERE locks and rewrites every row.",
                }
            )
        if re.search(r"\bDELETE\s+FROM\s+\w+", upper) and "WHERE" not in upper:
            findings.append(
                {
                    "statement": str(idx),
                    "rule": "unbounded_delete",
                    "severity": "error",
                    "detail": "DELETE without WHERE removes all rows in the table.",
                }
            )

    lock_info = classify_lock_level(sql)
    if require_lock_timeout and lock_info["worst_lock"] == "ACCESS_EXCLUSIVE" and not has_lock_timeout:
        findings.append(
            {
                "statement": "global",
                "rule": "missing_lock_timeout",
                "severity": "warning",
                "detail": "Migration acquires ACCESS_EXCLUSIVE lock without setting lock_timeout.",
            }
        )

    err_count = sum(1 for f in findings if f["severity"] == "error")
    warn_count = sum(1 for f in findings if f["severity"] == "warning")
    risk = "high" if err_count > 0 else ("medium" if warn_count > 0 else "low")
    return {
        "statement_count": len(stmts),
        "worst_lock": lock_info["worst_lock"],
        "risk_level": risk,
        "safe_for_zero_downtime": err_count == 0 and warn_count == 0,
        "error_count": err_count,
        "warning_count": warn_count,
        "findings": findings,
    }


def classify_lock_level(sql: str) -> dict[str, Any]:
    """Estimate lock level for each statement and the worst-case lock overall."""
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("'sql' must be a non-empty SQL string.")

    stmts = _split_statements(sql)
    entries: list[dict[str, str]] = []
    worst = "NONE"

    for idx, stmt in enumerate(stmts, start=1):
        upper = re.sub(r"\s+", " ", stmt).upper()
        if re.search(r"\b(?:DROP\s+TABLE|TRUNCATE|ALTER\s+TABLE|RENAME)\b", upper):
            lock = "ACCESS_EXCLUSIVE"
        elif re.search(r"\bCREATE\s+(?:UNIQUE\s+)?INDEX\b", upper):
            lock = "SHARE_UPDATE_EXCLUSIVE" if "CONCURRENTLY" in upper else "SHARE"
        elif re.search(r"\bCREATE\s+TABLE\b", upper):
            lock = "NONE"
        else:
            lock = "NONE"
        if _LOCK_RANK[lock] > _LOCK_RANK[worst]:
            worst = lock
        entries.append({"statement": str(idx), "lock": lock, "preview": upper[:60]})

    return {
        "statement_count": len(entries),
        "worst_lock": worst,
        "statements": entries,
    }


def audit_migration_pair(up_sql: str, down_sql: str = "") -> dict[str, Any]:
    """Verify an up-migration is accompanied by a non-empty down-migration rollback."""
    up_lint = lint_sql_migration(up_sql)
    down_stmts = _split_statements(down_sql) if isinstance(down_sql, str) and down_sql.strip() else []
    has_down = len(down_stmts) > 0
    issues: list[str] = []
    if not has_down:
        issues.append("Missing non-empty down-migration rollback script.")
    if up_lint["error_count"] > 0:
        issues.append(f"Up-migration contains {up_lint['error_count']} high-risk finding(s).")

    return {
        "has_down_migration": has_down,
        "down_statement_count": len(down_stmts),
        "up_risk_level": up_lint["risk_level"],
        "ready": has_down and up_lint["error_count"] == 0,
        "issues": issues,
        "up_audit": up_lint,
    }


def render_migration_report(
    up_sql: str,
    down_sql: str = "",
    migration_name: str = "migration.sql",
) -> dict[str, Any]:
    """Render a Markdown migration safety gate report."""
    pair = audit_migration_pair(up_sql, down_sql=down_sql)
    up = pair["up_audit"]
    status = "PASS" if pair["ready"] else "BLOCKED"

    lines = [
        f"## SQL Migration Audit: `{migration_name}` — `{status}`",
        "",
        f"- **Risk Level**: `{up['risk_level']}` | **Worst Lock**: `{up['worst_lock']}`",
        f"- **Has Down Migration**: `{pair['has_down_migration']}` | **Statements**: {up['statement_count']}",
        f"- **Errors**: {up['error_count']} | **Warnings**: {up['warning_count']}",
    ]
    if up["findings"]:
        lines.extend(["", "### Findings"])
        for f in up["findings"]:
            lines.append(f"- [{f['severity'].upper()}] stmt {f['statement']} (`{f['rule']}`): {f['detail']}")
    if not pair["has_down_migration"]:
        lines.extend(["", "- **Rollback Gap**: Provide a tested down-migration script."])

    return {
        "ready": pair["ready"],
        "pair": pair,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_sql_migration",
        "description": "Scan SQL DDL migration scripts for destructive ops, blocking locks, and unsafe defaults.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "require_lock_timeout": {"type": "boolean", "default": True},
            },
            "required": ["sql"],
        },
    },
    {
        "name": "classify_lock_level",
        "description": "Estimate worst-case table lock level for each statement in a SQL migration.",
        "inputSchema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
    {
        "name": "audit_migration_pair",
        "description": "Verify an up-migration is paired with a valid down-migration rollback script.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "up_sql": {"type": "string"},
                "down_sql": {"type": "string", "default": ""},
            },
            "required": ["up_sql"],
        },
    },
    {
        "name": "render_migration_report",
        "description": "Render a Markdown SQL migration safety gate report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "up_sql": {"type": "string"},
                "down_sql": {"type": "string", "default": ""},
                "migration_name": {"type": "string", "default": "migration.sql"},
            },
            "required": ["up_sql"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "lint_sql_migration":
        return lint_sql_migration(
            sql=args["sql"],
            require_lock_timeout=bool(args.get("require_lock_timeout", True)),
        )
    if name == "classify_lock_level":
        return classify_lock_level(sql=args["sql"])
    if name == "audit_migration_pair":
        return audit_migration_pair(up_sql=args["up_sql"], down_sql=str(args.get("down_sql", "")))
    if name == "render_migration_report":
        return render_migration_report(
            up_sql=args["up_sql"],
            down_sql=str(args.get("down_sql", "")),
            migration_name=str(args.get("migration_name", "migration.sql")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Database Migration Safety & Lock-Risk Linter MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
