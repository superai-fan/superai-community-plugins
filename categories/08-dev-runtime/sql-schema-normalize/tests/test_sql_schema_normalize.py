"""Tests for sql-schema-normalize plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sql_schema_normalize as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-sql-schema-normalize"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_audit_normalization_flags_core_antipatterns() -> None:
    ddl = """
    CREATE TABLE raw_orders (
        user_id INT REFERENCES users(id),
        total_amount FLOAT NOT NULL,
        tags TEXT,
        note1 TEXT,
        note2 TEXT,
        note3 TEXT
    );
    CREATE TABLE entity_meta (
        id INT PRIMARY KEY,
        entity_id INT NOT NULL,
        attribute VARCHAR(64) NOT NULL,
        value TEXT
    );
    """
    out = mod.handle_tool("audit_normalization", {"ddl": ddl})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"SN001", "SN002", "SN003", "SN004", "SN005", "SN006", "SN008"}.issubset(codes)
    assert out["result"]["grade"] in ("D", "F")


def test_clean_normalized_schema_gets_grade_a() -> None:
    ddl = """
    CREATE TABLE users (
        id BIGINT PRIMARY KEY,
        email VARCHAR(160) NOT NULL
    );
    CREATE TABLE payments (
        id BIGINT PRIMARY KEY,
        user_id BIGINT NOT NULL REFERENCES users(id),
        amount_cents DECIMAL(12, 2) NOT NULL
    );
    CREATE INDEX idx_payments_user_id ON payments (user_id);
    """
    out = mod.handle_tool("audit_normalization", {"ddl": ddl})
    assert out["ok"] is True
    assert out["result"]["finding_count"] == 0
    assert out["result"]["grade"] == "A"


def test_suggest_fk_indexes_generates_ddl() -> None:
    ddl = """
    CREATE TABLE items (
        id INT PRIMARY KEY,
        order_id INT NOT NULL REFERENCES orders(id),
        sku VARCHAR(32) NOT NULL
    );
    """
    out = mod.handle_tool("suggest_fk_indexes", {"ddl": ddl})
    assert out["ok"] is True
    assert out["result"]["suggestion_count"] == 1
    assert out["result"]["suggestions"][0]["ddl"] == "CREATE INDEX idx_items_order_id ON items (order_id);"


def test_find_antipatterns_filter_and_scores() -> None:
    ddl = "CREATE TABLE t (price DOUBLE NOT NULL);"
    filt = mod.handle_tool("find_antipatterns", {"ddl": ddl, "codes": ["SN005"]})
    assert filt["ok"] is True
    assert filt["result"]["count"] == 1
    assert filt["result"]["findings"][0]["code"] == "SN005"

    scores = mod.handle_tool("score_normal_forms", {"ddl": ddl})
    assert scores["ok"] is True
    assert scores["result"]["tables"][0]["nf1_score"] < 100


def test_wide_table_detection() -> None:
    cols = ", ".join(f"c{i} INT" for i in range(1, 23))
    ddl = f"CREATE TABLE wide_t (id INT PRIMARY KEY, {cols});"
    out = mod.audit_normalization(ddl, wide_threshold=20)
    assert any(f["code"] == "SN007" for f in out["findings"])


def test_explain_rule_and_errors() -> None:
    all_rules = mod.handle_tool("explain_rule", {})
    assert all_rules["ok"] is True
    assert all_rules["result"]["count"] == 8
    assert mod.handle_tool("explain_rule", {"code": "sn002"})["ok"] is True
    assert mod.handle_tool("explain_rule", {"code": "SN999"})["ok"] is False
    assert mod.handle_tool("audit_normalization", {"ddl": "SELECT 1;"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    ddl = "CREATE TABLE ok_t (id INT PRIMARY KEY, name VARCHAR(40));"
    assert mod.main(["--tool", "audit_normalization", "--args", json.dumps({"ddl": ddl})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["grade"] == "A"
