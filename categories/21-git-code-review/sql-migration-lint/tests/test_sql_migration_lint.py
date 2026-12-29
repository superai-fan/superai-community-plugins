"""Unit tests for sql_migration_lint."""

from __future__ import annotations

import json
import pytest

from src.sql_migration_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_migration_pair,
    classify_lock_level,
    handle_tool_call,
    lint_sql_migration,
    main,
    render_migration_report,
)

SAFE_UP = """
-- Create new table safely
CREATE TABLE sessions (
    id BIGINT PRIMARY KEY,
    token TEXT NOT NULL
);
CREATE INDEX CONCURRENTLY idx_sessions_token ON sessions (token);
"""

SAFE_DOWN = "DROP TABLE IF EXISTS sessions;"


def test_lint_sql_migration_safe_zero_downtime() -> None:
    res = lint_sql_migration(SAFE_UP)
    assert res["safe_for_zero_downtime"] is True
    assert res["risk_level"] == "low"
    assert res["worst_lock"] == "SHARE_UPDATE_EXCLUSIVE"


def test_lint_sql_migration_flags_blocking_and_destructive() -> None:
    sql = """
    ALTER TABLE users ADD COLUMN role TEXT NOT NULL;
    CREATE INDEX idx_users_role ON users (role);
    DROP COLUMN legacy_flag;
    DELETE FROM audit_log;
    """
    res = lint_sql_migration(sql)
    assert res["risk_level"] == "high"
    rules = {f["rule"] for f in res["findings"]}
    assert "not_null_without_default" in rules
    assert "blocking_create_index" in rules
    assert "drop_column" in rules
    assert "unbounded_delete" in rules
    assert "missing_lock_timeout" in rules


def test_lock_timeout_clears_timeout_warning() -> None:
    sql = "SET lock_timeout = '2s';\nALTER TABLE orders ADD COLUMN note TEXT DEFAULT '';\n"
    res = lint_sql_migration(sql)
    rules = {f["rule"] for f in res["findings"]}
    assert "missing_lock_timeout" not in rules


def test_classify_lock_level() -> None:
    res = classify_lock_level("CREATE INDEX i1 ON t (a); ALTER TABLE t ADD COLUMN b INT;")
    assert res["worst_lock"] == "ACCESS_EXCLUSIVE"
    assert res["statements"][0]["lock"] == "SHARE"


def test_audit_migration_pair_requires_down() -> None:
    missing = audit_migration_pair(SAFE_UP, down_sql="")
    assert missing["ready"] is False
    assert missing["has_down_migration"] is False

    paired = audit_migration_pair(SAFE_UP, down_sql=SAFE_DOWN)
    assert paired["ready"] is True


def test_render_migration_report_pass_and_blocked() -> None:
    ok = render_migration_report(SAFE_UP, SAFE_DOWN, "001_sessions.sql")
    assert ok["ready"] is True
    assert "PASS" in ok["markdown"]

    bad = render_migration_report("DROP TABLE users;", "", "002_drop.sql")
    assert bad["ready"] is False
    assert "BLOCKED" in bad["markdown"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        lint_sql_migration("   ")
    with pytest.raises(ValueError):
        classify_lock_level("")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-sql-migration-lint"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("lint_sql_migration", {"sql": SAFE_UP})
    assert out["safe_for_zero_downtime"] is True

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
