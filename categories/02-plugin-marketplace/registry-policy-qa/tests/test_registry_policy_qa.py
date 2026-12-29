"""Tests for registry-policy-qa plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import registry_policy_qa as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

GOOD_PLUGIN = {
    "id": "superai-good",
    "category": "插件市场与管理",
    "license": "MIT",
    "execution_mode": "local_bridge",
    "effective_loc": 300,
    "test_count": 8,
    "bilingual_docs": True,
    "red_findings": 0,
}

BAD_PLUGIN = {
    "id": "superai-legacy",
    "category": "插件市场与管理",
    "license": "GPL-3.0",
    "execution_mode": "local_bridge",
    "effective_loc": 180,
    "test_count": 4,
    "bilingual_docs": False,
    "red_findings": 0,
}


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-registry-policy-qa"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_evaluate_plugin_policy_and_waiver() -> None:
    assert mod.evaluate_plugin_policy(GOOD_PLUGIN)["verdict"] == "pass"
    fail = mod.evaluate_plugin_policy(BAD_PLUGIN)
    assert fail["verdict"] == "fail"
    assert len(fail["violations"]) == 4

    waivers = [
        {"plugin_id": "superai-legacy", "rule": "min_loc", "expires_at": "2027-02-01", "approver": "lead", "reason": "legacy"},
    ]
    partial = mod.evaluate_plugin_policy(BAD_PLUGIN, waivers=waivers, as_of_date="2026-12-26")
    assert len(partial["waived"]) == 1
    assert len(partial["violations"]) == 3


def test_validate_policy_waivers() -> None:
    bad_waivers = [
        {"plugin_id": "*", "rule": "min_loc", "expires_at": "2027-01-01", "approver": "x", "reason": "r"},
        {"plugin_id": "p", "rule": "min_loc", "expires_at": "2026-01-01"},
    ]
    res = mod.validate_policy_waivers(bad_waivers, as_of_date="2026-12-26")
    assert res["valid"] is False
    kinds = {i["kind"] for i in res["issues"]}
    assert {"wildcard_waiver", "expired", "missing_approver", "missing_reason"} <= kinds


def test_evaluate_category_caps() -> None:
    cat = [{"id": f"p{i}", "category": "CatA"} for i in range(4)]
    assert mod.evaluate_category_caps(cat, default_cap=5)["compliant"] is True
    bad = mod.evaluate_category_caps(cat, default_cap=2)
    assert bad["compliant"] is False
    assert bad["exceeded"][0]["excess"] == 2


def test_batch_enforce_and_report() -> None:
    batch = mod.batch_enforce_policy([GOOD_PLUGIN, BAD_PLUGIN])
    assert batch["summary"]["pass"] == 1
    assert batch["summary"]["fail"] == 1

    rep = mod.render_governance_report([GOOD_PLUGIN, BAD_PLUGIN], title="Wave 15 Gate")
    assert rep["passed"] is False
    assert "# Wave 15 Gate" in rep["markdown"]
    assert "`superai-legacy`" in rep["markdown"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("evaluate_plugin_policy", {"plugin": GOOD_PLUGIN})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "evaluate_plugin_policy"

    assert mod.handle_tool("validate_policy_waivers", {"waivers": [], "as_of_date": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "evaluate_plugin_policy", "--args", json.dumps({"plugin": GOOD_PLUGIN})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["verdict"] == "pass"

    assert mod.main(["--tool", "evaluate_plugin_policy", "--args", "{bad"]) == 2


def test_waived_verdict_when_all_violations_waived() -> None:
    tiny = dict(GOOD_PLUGIN, effective_loc=150)
    waivers = [{"plugin_id": "superai-good", "rule": "min_loc", "expires_at": "2027-06-01", "approver": "ops", "reason": "compact"}]
    assert mod.evaluate_plugin_policy(tiny, waivers=waivers, as_of_date="2026-12-26")["verdict"] == "waived"
