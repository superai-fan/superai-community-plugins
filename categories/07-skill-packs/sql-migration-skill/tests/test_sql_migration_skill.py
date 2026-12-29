"""Tests for sql-migration-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sql_migration_skill as mod

EXPECTED_MANIFEST_KEYS = {
    "id",
    "slug",
    "name_en",
    "name_zh",
    "version",
    "category",
    "execution_mode",
    "compat",
    "license",
    "intent_tags",
    "summary_en",
    "summary_zh",
    "homepage",
    "zero_trust_verified",
}


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-sql-migration-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: sql-migration-skill" in skill
    assert "Expand" in skill and "CONCURRENTLY" in skill


def test_lint_sql_safe_concurrent_index() -> None:
    sql = (
        "SET lock_timeout = '3s';\n"
        "SET statement_timeout = '30s';\n"
        "CREATE INDEX CONCURRENTLY idx_orders_user ON orders (user_id);\n"
    )
    res = mod.lint_sql_migration(sql, dialect="postgres")
    assert res["findings"] == []
    assert res["risk_level"] == "low"
    assert res["has_lock_timeout"] is True


def test_lint_sql_flags_locking_and_destructive_ddl() -> None:
    sql = (
        "CREATE INDEX idx_orders_email ON orders (email);\n"
        "ALTER TABLE orders DROP COLUMN legacy_flag;\n"
        "ALTER TABLE orders ADD COLUMN tenant_id BIGINT NOT NULL;\n"
        "UPDATE orders SET status = 'archived';\n"
    )
    res = mod.lint_sql_migration(sql, dialect="postgres")
    rules = {f["rule"] for f in res["findings"]}
    assert "missing_concurrently_create_index" in rules
    assert "drop_column" in rules
    assert "add_not_null_without_default" in rules
    assert "unguarded_dml_missing_where" in rules
    assert "missing_lock_timeout" in rules
    assert res["risk_level"] == "critical"


def test_plan_expand_contract_phases() -> None:
    plan = mod.plan_expand_contract("rename_column", "orders", column="old_id", new_column="external_id")
    assert plan["phase_count"] == 5
    assert "ADD COLUMN external_id" in plan["phases"][0]["sql"]
    assert "DROP COLUMN IF EXISTS old_id" in plan["phases"][4]["sql"]

    idx_plan = mod.plan_expand_contract("add_index", "users", column="email", dialect="postgres")
    assert "CONCURRENTLY" in idx_plan["phases"][1]["sql"]


def test_generate_rollback_reversible_and_irreversible() -> None:
    rev = mod.generate_rollback(
        "CREATE TABLE audit_items (id BIGINT PRIMARY KEY);\n"
        "CREATE INDEX CONCURRENTLY idx_audit_id ON audit_items (id);\n"
        "ALTER TABLE users ADD COLUMN phone TEXT;\n",
        dialect="postgres",
    )
    assert rev["reversible"] is True
    assert "DROP COLUMN IF EXISTS phone;" in rev["rollback_sql"]
    assert "DROP INDEX CONCURRENTLY IF EXISTS idx_audit_id;" in rev["rollback_sql"]
    assert "DROP TABLE IF EXISTS audit_items;" in rev["rollback_sql"]

    irrev = mod.generate_rollback("ALTER TABLE users DROP COLUMN legacy;")
    assert irrev["reversible"] is False
    assert irrev["irreversible_count"] == 1
    assert "MANUAL RESTORE REQUIRED" in irrev["rollback_sql"]


def test_score_migration_risk_gate_decisions() -> None:
    safe = mod.score_migration_risk(
        "SET lock_timeout = '2s';\nSET statement_timeout = '20s';\nALTER TABLE notes ADD COLUMN tag TEXT;",
        estimated_rows=5000,
        peak_traffic=False,
        has_backup=True,
    )
    assert safe["gate_decision"] == "approve"

    blocked = mod.score_migration_risk(
        "DROP TABLE temp_orders;",
        estimated_rows=20_000_000,
        peak_traffic=True,
        has_backup=False,
    )
    assert blocked["gate_decision"] == "block"
    assert "missing_verified_backup" in blocked["risk_factors"]


def test_render_migration_runbook_envelope() -> None:
    out = mod.handle_tool(
        "render_migration_runbook",
        {
            "title": "Add external_id to orders",
            "sql": "SET lock_timeout = '3s';\nALTER TABLE orders ADD COLUMN external_id TEXT;",
            "operation": "rename_column",
            "table": "orders",
            "column": "legacy_id",
            "new_column": "external_id",
            "estimated_rows": 500000,
        },
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_migration_runbook"
    md = out["result"]["markdown"]
    assert "# Migration Runbook: Add external_id to orders" in md
    assert "## Expand-Contract Rollout Plan" in md
    assert "## Rollback Script" in md


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("lint_sql_migration", {"sql": ""})["ok"] is False
    assert mod.handle_tool("plan_expand_contract", {"operation": "magic", "table": "t"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "lint_sql_migration", "--args", json.dumps({"sql": "TRUNCATE orders;"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["findings"][0]["rule"] == "truncate_table"
