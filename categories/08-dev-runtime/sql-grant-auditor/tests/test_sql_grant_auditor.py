"""Tests for superai-sql-grant-auditor."""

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
    assert data["id"] == PLUGIN_ID == "superai-sql-grant-auditor"
    assert data["slug"] == "sql-grant-auditor"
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


def test_audit_sql_grants_detects_all_rules() -> None:
    sql = (
        "-- Comment should be stripped\n"
        "CREATE ROLE ops_bot SUPERUSER BYPASSRLS;\n"
        "GRANT ALL PRIVILEGES ON orders.* TO PUBLIC WITH GRANT OPTION;\n"
        "GRANT SELECT, DELETE ON billing.invoices TO app_reader;\n"
        "GRANT SELECT ON billing.invoices TO app_reader;\n"
        "REVOKE INSERT ON billing.invoices FROM app_reader;\n"
        "GRANT role_a TO role_b;\n"
        "GRANT role_b TO role_a;\n"
    )
    res = handle_tool("audit_sql_grants", {"sql": sql})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    rules = set(res["result"]["by_rule"].keys())
    assert {"SG001", "SG002", "SG003", "SG004", "SG005", "SG006", "SG007"}.issubset(rules)
    assert res["result"]["score"] == 0


def test_audit_sql_grants_clean_least_privilege() -> None:
    sql = (
        "CREATE ROLE svc_reader;\n"
        "GRANT SELECT ON analytics.daily_metrics TO svc_reader;\n"
    )
    res = handle_tool("audit_sql_grants", {"sql": sql})
    assert res["ok"] is True
    assert res["result"]["finding_count"] == 0
    assert res["result"]["score"] == 100


def test_detect_role_cycles_and_revoke_breaks_cycle() -> None:
    cyclic = "GRANT r1 TO r2; GRANT r2 TO r3; GRANT r3 TO r1;"
    r1 = handle_tool("detect_role_cycles", {"sql": cyclic})
    assert r1["ok"] is True
    assert r1["result"]["cycle_count"] == 1

    fixed = cyclic + " REVOKE r3 FROM r1;"
    r2 = handle_tool("detect_role_cycles", {"sql": fixed})
    assert r2["ok"] is True
    assert r2["result"]["cycle_count"] == 0


def test_build_privilege_matrix_tracks_revokes() -> None:
    sql = (
        "GRANT SELECT, INSERT, UPDATE ON crm.accounts TO sales_app;\n"
        "REVOKE INSERT ON crm.accounts FROM sales_app;\n"
        "REVOKE DELETE ON crm.accounts FROM sales_app;\n"
    )
    res = handle_tool("build_privilege_matrix", {"sql": sql})
    assert res["ok"] is True
    assert res["result"]["roles"]["sales_app"]["crm.accounts"] == ["SELECT", "UPDATE"]
    assert len(res["result"]["orphan_revokes"]) == 1
    assert res["result"]["orphan_revokes"][0]["privilege"] == "DELETE"


def test_generate_least_priv_diff() -> None:
    sql = (
        "CREATE ROLE legacy_adm SUPERUSER;\n"
        "GRANT ALL PRIVILEGES ON *.* TO PUBLIC WITH GRANT OPTION;\n"
    )
    res = handle_tool("generate_least_priv_diff", {"sql": sql})
    assert res["ok"] is True
    assert res["result"]["action_count"] >= 3
    rem_sql = res["result"]["remediation_sql"]
    assert "NOSUPERUSER" in rem_sql
    assert "FROM PUBLIC" in rem_sql
    assert "REVOKE GRANT OPTION" in rem_sql


def test_summarize_role_risk_ranking() -> None:
    sql = (
        "GRANT SELECT ON app.items TO viewer_role;\n"
        "GRANT ALL PRIVILEGES ON *.* TO PUBLIC WITH GRANT OPTION;\n"
        "GRANT DELETE, TRUNCATE ON app.items TO report_readonly;\n"
    )
    res = handle_tool("summarize_role_risk", {"sql": sql})
    assert res["ok"] is True
    roles = res["result"]["roles"]
    assert roles[0]["role"] in {"public", "report_readonly"}
    assert roles[-1]["role"] == "viewer_role"
    assert roles[-1]["risk_tier"] == "low"


def test_error_handling() -> None:
    assert handle_tool("bad_tool", {})["ok"] is False
    assert handle_tool("audit_sql_grants", {})["ok"] is False
    assert handle_tool("audit_sql_grants", {"sql": 123})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"sql": "GRANT SELECT ON app.logs TO log_reader;"})
    assert main(["--tool", "audit_sql_grants", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["score"] == 100
    assert main(["--tool", "audit_sql_grants", "--args", "{oops"]) == 1
