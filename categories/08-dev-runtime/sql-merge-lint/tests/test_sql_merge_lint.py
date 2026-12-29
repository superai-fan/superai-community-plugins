"""Tests for sql-merge-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sql_merge_lint as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-sql-merge-lint"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_lint_upsert_flags_non_unique_nullable_self_and_additive() -> None:
    sql = (
        "INSERT INTO inventory (sku, qty, label) VALUES ('x', 1, 'a') "
        "ON CONFLICT (sku) DO UPDATE SET qty = inventory.qty + EXCLUDED.qty, label = inventory.label;"
    )
    out = mod.handle_tool("lint_upsert", {"sql": sql, "unique_keys": ["id"], "nullable_cols": ["sku"]})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"MG001", "MG002", "MG003", "MG004", "MG005", "MG006"}.issubset(codes)


def test_suggest_safe_upsert_passes_own_lint() -> None:
    gen = mod.handle_tool("suggest_safe_upsert", {"table": "users", "key_cols": ["id"], "update_cols": ["name", "email"]})
    assert gen["ok"] is True
    linted = mod.lint_upsert(gen["result"]["sql"], unique_keys=["id"], nullable_cols=[])
    assert linted["score"] == 100
    assert linted["grade"] == "A"


def test_parse_merge_and_duplicate_key() -> None:
    merge_sql = "MERGE INTO accounts AS a USING staging AS s ON a.id = s.id WHEN MATCHED THEN UPDATE SET name = s.name;"
    m_out = mod.handle_tool("parse_upsert", {"sql": merge_sql})
    assert m_out["ok"] is True
    assert m_out["result"]["kind"] == "merge"
    assert m_out["result"]["conflict_keys"] == ["id"]

    dup_sql = "INSERT INTO counts (k, v) VALUES ('a', 1) ON DUPLICATE KEY UPDATE v = v + 1;"
    d_out = mod.handle_tool("check_idempotency", {"sql": dup_sql})
    assert d_out["ok"] is True
    assert d_out["result"]["idempotent"] is False


def test_on_conflict_missing_target_cols() -> None:
    sql = "INSERT INTO logs (id, msg) VALUES (1, 'hi') ON CONFLICT DO NOTHING;"
    out = mod.handle_tool("lint_upsert", {"sql": sql})
    assert out["ok"] is True
    assert any(f["code"] == "MG007" for f in out["result"]["findings"])


def test_explain_rule_and_errors() -> None:
    assert mod.handle_tool("explain_rule", {})["result"]["count"] == 7
    assert mod.handle_tool("explain_rule", {"code": "mg004"})["ok"] is True
    assert mod.handle_tool("explain_rule", {"code": "MG999"})["ok"] is False
    assert mod.handle_tool("parse_upsert", {"sql": "SELECT 1;"})["ok"] is False
    assert mod.handle_tool("suggest_safe_upsert", {"table": "t", "key_cols": [], "update_cols": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"table": "items", "key_cols": ["id"], "update_cols": ["title"]})
    assert mod.main(["--tool", "suggest_safe_upsert", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert "IS DISTINCT FROM" in ran["result"]["sql"]


def test_clean_on_conflict_do_nothing_is_idempotent() -> None:
    sql = "INSERT INTO events (event_id) VALUES ('e1') ON CONFLICT (event_id) DO NOTHING;"
    out = mod.check_idempotency(sql, unique_keys=["event_id"], nullable_cols=[])
    assert out["idempotent"] is True
