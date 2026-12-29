"""Tests for superai-sql-rls-auditor."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parents[1]
EXPECTED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_contract() -> None:
    data = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(data.keys()) == EXPECTED_MANIFEST_KEYS
    assert data["id"] == PLUGIN_ID == "superai-sql-rls-auditor"
    assert data["slug"] == "sql-rls-auditor"
    assert data["category"] == "开发与运行时"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.lower() for t in tags})
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(data["summary_en"]) <= 280
    assert 8 <= len(data["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 5


def test_audit_rls_policies_detects_all_rules() -> None:
    sql = (
        "CREATE TABLE unguarded (id BIGINT, tenant_id BIGINT);\n"
        "CREATE TABLE empty_pol (id BIGINT, org_id BIGINT);\n"
        "ALTER TABLE empty_pol ENABLE ROW LEVEL SECURITY;\n"
        "CREATE TABLE leaky (id BIGINT, tenant_id BIGINT);\n"
        "ALTER TABLE leaky ENABLE ROW LEVEL SECURITY;\n"
        "CREATE POLICY p_open ON leaky FOR ALL TO PUBLIC USING (true);\n"
        "CREATE POLICY p_no_tenant ON leaky FOR SELECT TO app_user USING (status = 'active');\n"
    )
    res = handle_tool("audit_rls_policies", {"sql": sql})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    rules = set(res["result"]["by_rule"].keys())
    assert {"RLS001", "RLS002", "RLS003", "RLS004", "RLS005", "RLS006", "RLS007"}.issubset(rules)


def test_audit_rls_policies_hardened_scores_100() -> None:
    sql = (
        "CREATE TABLE docs (id BIGINT, tenant_id BIGINT, body TEXT);\n"
        "ALTER TABLE docs ENABLE ROW LEVEL SECURITY;\n"
        "ALTER TABLE docs FORCE ROW LEVEL SECURITY;\n"
        "CREATE POLICY docs_iso ON docs FOR ALL TO app_user "
        "USING (tenant_id = current_setting('app.tenant_id', true)::bigint) "
        "WITH CHECK (tenant_id = current_setting('app.tenant_id', true)::bigint);\n"
    )
    res = handle_tool("audit_rls_policies", {"sql": sql})
    assert res["ok"] is True
    assert res["result"]["finding_count"] == 0
    assert res["result"]["score"] == 100


def test_extract_rls_inventory() -> None:
    sql = (
        "CREATE TABLE items (id BIGINT, tenant_id BIGINT);\n"
        "ALTER TABLE items ENABLE ROW LEVEL SECURITY;\n"
        "CREATE POLICY items_sel ON items FOR SELECT TO app_user USING (tenant_id = 1);\n"
    )
    res = handle_tool("extract_rls_inventory", {"sql": sql})
    assert res["ok"] is True
    assert res["result"]["table_count"] == 1
    assert res["result"]["policy_count"] == 1
    assert res["result"]["tables"][0]["rls_enabled"] is True


def test_check_role_coverage() -> None:
    sql = (
        "CREATE TABLE notes (id BIGINT, tenant_id BIGINT);\n"
        "CREATE POLICY p_sel ON notes FOR SELECT TO app_user USING (tenant_id = 1);\n"
    )
    res = handle_tool("check_role_coverage", {"sql": sql})
    assert res["ok"] is True
    row = res["result"]["tables"][0]
    assert row["fully_covered"] is False
    assert row["covered_commands"] == ["SELECT"]
    assert row["missing_commands"] == ["INSERT", "UPDATE", "DELETE"]


def test_generate_hardened_policies() -> None:
    sql = "CREATE TABLE billing (id BIGINT, org_id BIGINT);\n"
    res = handle_tool("generate_hardened_policies", {"sql": sql, "app_role": "svc_app"})
    assert res["ok"] is True
    out_sql = res["result"]["hardened_sql"]
    assert "FORCE ROW LEVEL SECURITY" in out_sql
    assert "TO svc_app" in out_sql
    assert "org_id = current_setting" in out_sql


def test_summarize_tenant_risk_ranking() -> None:
    sql = (
        "CREATE TABLE safe_t (id BIGINT, tenant_id BIGINT);\n"
        "ALTER TABLE safe_t ENABLE ROW LEVEL SECURITY;\n"
        "ALTER TABLE safe_t FORCE ROW LEVEL SECURITY;\n"
        "CREATE POLICY p_safe ON safe_t FOR ALL TO app_user USING (tenant_id = 1) WITH CHECK (tenant_id = 1);\n"
        "CREATE TABLE bad_t (id BIGINT, tenant_id BIGINT);\n"
        "CREATE POLICY p_bad ON bad_t FOR ALL TO PUBLIC USING (true);\n"
    )
    res = handle_tool("summarize_tenant_risk", {"sql": sql})
    assert res["ok"] is True
    assert res["result"]["tables"][0]["table"] == "bad_t"
    assert res["result"]["tables"][-1]["table"] == "safe_t"
    assert res["result"]["tables"][-1]["risk_tier"] == "low"


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("audit_rls_policies", {"sql": 123})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"sql": "CREATE TABLE docs (id BIGINT, tenant_id BIGINT);"})
    assert main(["--tool", "generate_hardened_policies", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert "ENABLE ROW LEVEL SECURITY" in invoked["result"]["hardened_sql"]
    assert main(["--tool", "audit_rls_policies", "--args", "{bad"]) == 1
