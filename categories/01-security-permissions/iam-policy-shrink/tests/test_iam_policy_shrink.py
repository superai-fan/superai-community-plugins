"""Tests for iam-policy-shrink plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import iam_policy_shrink as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-iam-policy-shrink"
    assert manifest["slug"] == "iam-policy-shrink"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_flag_escalation_actions() -> None:
    pol = {
        "Version": "2012-10-17",
        "Statement": [
            {"Sid": "Esc", "Effect": "Allow", "Action": ["iam:*", "s3:*"], "Resource": ["*"]},
            {"Sid": "Neg", "Effect": "Allow", "NotAction": ["logs:*"], "Resource": ["*"]},
        ],
    }
    res = mod.flag_escalation_actions(pol)
    assert res["verdict"] == "block"
    assert res["wildcard_action_count"] == 2
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"IAM-WILDCARD-ACTION", "IAM-ESCALATION-VIA-WILDCARD", "IAM-NOTACTION"} <= ids


def test_shrink_iam_policy_preserves_deny() -> None:
    pol = {
        "Version": "2012-10-17",
        "Statement": [
            {"Sid": "Wide", "Effect": "Allow", "Action": ["s3:*"], "Resource": ["*"]},
            {"Sid": "NoDel", "Effect": "Deny", "Action": ["s3:DeleteBucket"], "Resource": ["*"]},
        ],
    }
    events = [
        {"action": "s3:GetObject", "resource": "arn:example:s3:::docs/a.txt"},
        {"action": "s3:PutObject", "resource": "arn:example:s3:::docs/a.txt"},
        {"action": "ec2:RunInstances", "resource": "arn:example:ec2:::instance/1"},
    ]
    res = mod.shrink_iam_policy(pol, events, keep_deny=True)
    stmts = res["shrunk_policy"]["Statement"]
    assert any(s["Effect"] == "Deny" for s in stmts)
    allow_stmt = next(s for s in stmts if s["Effect"] == "Allow")
    assert allow_stmt["Action"] == ["s3:GetObject", "s3:PutObject"]
    assert allow_stmt["Resource"] == ["arn:example:s3:::docs/a.txt"]
    assert len(res["dropped_ungranted_events"]) == 1
    assert res["metrics"]["risk_reduction_pct"] > 0


def test_diff_granted_vs_used() -> None:
    pol = {
        "Statement": [
            {"Effect": "Allow", "Action": ["s3:GetObject", "s3:DeleteObject"], "Resource": ["arn:example:s3:::b/k"]},
            {"Effect": "Allow", "Action": ["logs:*"], "Resource": ["*"]},
        ]
    }
    diff = mod.diff_granted_vs_used(pol, [{"action": "s3:GetObject", "resource": "arn:example:s3:::b/k"}])
    assert len(diff["unused_exact_grants"]) == 1
    assert diff["unused_exact_grants"][0]["action"] == "s3:DeleteObject"
    assert len(diff["wildcard_grants_to_narrow"]) == 1


def test_merge_allow_statements() -> None:
    pol = {
        "Version": "2012-10-17",
        "Statement": [
            {"Effect": "Allow", "Action": ["s3:GetObject"], "Resource": ["arn:example:s3:::b/*"]},
            {"Effect": "Allow", "Action": ["s3:PutObject"], "Resource": ["arn:example:s3:::b/*"]},
            {"Effect": "Deny", "Action": ["s3:DeleteBucket"], "Resource": ["*"]},
        ],
    }
    merged = mod.merge_allow_statements(pol)
    assert merged["original_statement_count"] == 3
    assert merged["merged_statement_count"] == 2
    assert merged["policy"]["Statement"][0]["Action"] == ["s3:GetObject", "s3:PutObject"]


def test_score_policy_reduction() -> None:
    orig = {"Statement": [{"Effect": "Allow", "Action": ["*"], "Resource": ["*"]}]}
    shrunk = {"Statement": [{"Effect": "Allow", "Action": ["s3:GetObject"], "Resource": ["arn:example:s3:::b/k"]}]}
    out = mod.handle_tool("score_policy_reduction", {"original": orig, "shrunk": shrunk})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["shrunk_verdict"] == "pass"
    assert out["result"]["wildcards_removed"] == 1


def test_clean_policy_passes() -> None:
    pol = {"Statement": [{"Effect": "Allow", "Action": ["s3:GetObject"], "Resource": ["arn:example:s3:::docs/readme.md"]}]}
    assert mod.flag_escalation_actions(pol)["verdict"] == "pass"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("flag_escalation_actions", {"policy": "bad"})["ok"] is False
    assert mod.handle_tool("shrink_iam_policy", {"policy": {}, "usage_events": "bad"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    p_args = json.dumps({"policy": {"Statement": [{"Effect": "Allow", "Action": ["s3:GetObject"], "Resource": ["arn:example:s3:::a"]}]}})
    assert mod.main(["--tool", "flag_escalation_actions", "--args", p_args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["verdict"] == "pass"
    assert mod.main(["--tool", "flag_escalation_actions", "--args", "{bad"]) == 2
