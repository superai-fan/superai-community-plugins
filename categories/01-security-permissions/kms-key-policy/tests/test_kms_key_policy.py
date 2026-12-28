"""Tests for kms-key-policy plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract():
    m = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(m.keys()) == EXPECTED_KEYS
    assert m["id"] == PLUGIN_ID == "superai-kms-key-policy"
    assert m["execution_mode"] == "local_bridge"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/kms-key-policy"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_audit_key_policy_catches_wildcard_and_cross_account():
    pol = {
        "Statement": [
            {"Sid": "Wild", "Effect": "Allow", "Principal": "*", "Action": "kms:*"},
            {"Sid": "Ext", "Effect": "Allow", "Principal": {"account": "999988887777"}, "Action": ["kms:ScheduleKeyDeletion"]},
        ]
    }
    res = handle_tool("audit_key_policy", {"policy": pol, "owner_account": "111122223333", "rotation_enabled": False})
    assert res["ok"] is True
    d = res["result"]
    assert d["compliant"] is False
    codes = {f["code"] for f in d["findings"]}
    assert {"WILDCARD_PRINCIPAL", "WILDCARD_ACTION", "CROSS_ACCOUNT_DESTRUCTIVE", "ROTATION_DISABLED"} <= codes


def test_audit_key_policy_clean():
    pol = {
        "Statement": [
            {
                "Sid": "Scoped",
                "Effect": "Allow",
                "Principal": {"account": "111122223333"},
                "Action": ["kms:Decrypt"],
                "Condition": {"StringEquals": {"kms:EncryptionContext:app": "api"}},
            }
        ]
    }
    res = handle_tool("audit_key_policy", {"policy": pol, "owner_account": "111122223333", "rotation_enabled": True})
    assert res["result"]["compliant"] is True
    assert res["result"]["score"] == 100


def test_audit_kms_grants():
    grants = [
        {"grant_id": "g1", "grantee_principal": "999988887777", "operations": ["Decrypt", "CreateGrant"], "age_days": 120}
    ]
    res = handle_tool("audit_kms_grants", {"grants": grants, "owner_account": "111122223333"})
    assert res["ok"] is True
    assert res["result"]["compliant"] is False
    codes = {f["code"] for f in res["result"]["findings"]}
    assert {"CROSS_ACCOUNT_GRANT", "DELEGATED_CREATE_GRANT", "GRANT_NO_ENC_CONTEXT", "STALE_GRANT"} <= codes


def test_check_lockout_risk():
    empty = handle_tool("check_lockout_risk", {"policy": {"Statement": []}})
    assert empty["result"]["lockout_risk"] == "high"
    assert empty["result"]["has_recovery_path"] is False

    ok = handle_tool(
        "check_lockout_risk",
        {
            "policy": {"Statement": [{"Effect": "Allow", "Principal": {"role": "break-glass-admin"}, "Action": ["kms:PutKeyPolicy"]}]},
            "break_glass_roles": ["break-glass-admin"],
        },
    )
    assert ok["result"]["lockout_risk"] == "low"
    assert ok["result"]["break_glass_covered"] is True


def test_suggest_hardened_policy():
    pol = {"Statement": [{"Sid": "S1", "Effect": "Allow", "Principal": "*", "Action": "kms:*"}]}
    res = handle_tool("suggest_hardened_policy", {"policy": pol, "owner_account": "111122223333"})
    assert res["ok"] is True
    assert res["result"]["change_count"] == 3
    stmt = res["result"]["hardened_policy"]["Statement"][0]
    assert stmt["Principal"] == {"account": "111122223333"}


def test_evaluate_key_fleet():
    res = handle_tool(
        "evaluate_key_fleet",
        {
            "owner_account": "111122223333",
            "keys": [
                {"key_id": "k-bad", "policy": {"Statement": [{"Effect": "Allow", "Principal": "*", "Action": "kms:*"}]}},
                {"key_id": "k-ok", "policy": {"Statement": [{"Effect": "Allow", "Principal": {"account": "111122223333"}, "Action": "kms:DescribeKey"}]}},
            ],
        },
    )
    assert res["ok"] is True
    assert res["result"]["key_count"] == 2
    assert res["result"]["compliant_count"] == 1


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("audit_key_policy", {"policy": "bad"})["ok"] is False
    assert handle_tool("evaluate_key_fleet", {"keys": []})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "check_lockout_risk", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "check_lockout_risk", "--args", '{"policy":{"Statement":[]}}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["lockout_risk"] == "high"
