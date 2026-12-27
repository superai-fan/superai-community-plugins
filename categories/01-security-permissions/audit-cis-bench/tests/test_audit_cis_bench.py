"""Tests for audit-cis-bench plugin."""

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
    assert m["id"] == PLUGIN_ID == "superai-audit-cis-bench"
    assert m["execution_mode"] == "local_bridge"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/audit-cis-bench"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_list_controls_filtering():
    res = handle_tool("list_controls", {"profile": "container", "max_level": 1})
    assert res["ok"] is True
    assert res["result"]["count"] == 4
    assert all(c["level"] == 1 and c["profile"] == "container" for c in res["result"]["controls"])


def test_score_config_full_pass_and_custom_control():
    cfg = {
        "privileged": False,
        "run_as_non_root": True,
        "read_only_root_fs": True,
        "allow_privilege_escalation": False,
        "drop_all_capabilities": True,
        "seccomp_profile_runtime_default": True,
        "custom_tls": "1.3",
    }
    res = handle_tool(
        "score_config",
        {
            "profile": "container",
            "config": cfg,
            "custom_controls": [{"id": "C-1", "key": "custom_tls", "op": "in", "expected": ["1.2", "1.3"], "severity": "high"}],
        },
    )
    assert res["ok"] is True
    assert res["result"]["score"] == 100.0
    assert res["result"]["grade"] == "A"
    assert res["result"]["passed"] == 7


def test_score_config_failures_and_missing():
    res = handle_tool(
        "score_config",
        {"profile": "database", "config": {"tls_required": False, "backup_retention_days": 7}, "strict_missing": False},
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["score"] == 0.0
    assert data["failed"] == 2
    assert data["missing"] == 4


def test_diff_hardening_drift_detects_regression_and_improvement():
    base = {
        "mfa_enforced_admins": True,
        "public_storage_blocked": False,
        "audit_trail_multi_region": True,
        "key_rotation_days": 60,
        "kms_key_rotation": True,
        "tls_min_version": "1.2",
    }
    curr = dict(base, mfa_enforced_admins=False, public_storage_blocked=True)
    res = handle_tool("diff_hardening_drift", {"profile": "cloud", "baseline_config": base, "current_config": curr})
    assert res["ok"] is True
    d = res["result"]
    assert d["drift_status"] == "regressed"
    assert d["regression_count"] == 1
    assert d["improvement_count"] == 1
    assert d["regressions"][0]["id"] == "CLD-1.1"


def test_plan_remediation_buckets():
    res = handle_tool(
        "plan_remediation",
        {"profile": "database", "config": {"tls_required": True, "public_network_access": False, "backup_retention_days": 14, "idle_session_timeout_min": 20}},
    )
    assert res["ok"] is True
    phases = res["result"]["phases"]
    assert len(phases["structural_changes"]) == 1
    assert phases["structural_changes"][0]["id"] == "DB-1.4"
    assert res["result"]["total_actions"] == 2


def test_evaluate_fleet_aggregation():
    res = handle_tool(
        "evaluate_fleet",
        {
            "max_level": 1,
            "assets": [
                {"name": "app-1", "profile": "container", "config": {"privileged": False, "run_as_non_root": True, "read_only_root_fs": True, "allow_privilege_escalation": False}},
                {"name": "app-2", "profile": "container", "config": {"privileged": True, "run_as_non_root": False}},
            ],
        },
    )
    assert res["ok"] is True
    d = res["result"]
    assert d["asset_count"] == 2
    assert d["max_score"] == 100.0
    assert d["min_score"] == 0.0
    assert d["top_failing_controls"][0]["affected_assets"] == 1


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("score_config", {"profile": "invalid", "config": {}})["ok"] is False
    assert handle_tool("evaluate_fleet", {"assets": []})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "list_controls", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "list_controls", "--args", '{"profile":"linux","max_level":1}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["count"] == 4
