"""Tests for ssdlc-gate-audit plugin."""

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
    assert m["id"] == PLUGIN_ID == "superai-ssdlc-gate-audit"
    assert m["execution_mode"] == "local_bridge"
    assert m["category"] == "安全与权限"
    assert m["compat"] == ["superai", "mcp", "dsh"]
    assert m["license"] == "MIT"
    assert m["homepage"] == "https://superai.fan/plugins/ssdlc-gate-audit"
    assert m["zero_trust_verified"] is True
    tags = m["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_list_practices():
    res = handle_tool("list_practices", {"stage": "build"})
    assert res["ok"] is True
    assert res["result"]["count"] == 3


def test_score_ssdlc_maturity_full_and_partial():
    all_ids = [p["id"] for p in handle_tool("list_practices", {})["result"]["practices"]]
    full = handle_tool("score_ssdlc_maturity", {"team": "sec-core", "levels": {pid: 3 for pid in all_ids}})
    assert full["result"]["overall_level"] == 3.0
    assert full["result"]["maturity_pct"] == 100.0

    part = handle_tool("score_ssdlc_maturity", {"levels": {"BLD-1": 2, "TST-1": 3}})
    assert part["result"]["overall_level"] < 1.0


def test_evaluate_release_gate_go_waiver_and_nogo():
    checks = {"peer_review": True, "sast_clean": True, "sca_clean": True, "sbom_attached": True, "signed_artifact": True, "rollback_tested": True}
    go = handle_tool("evaluate_release_gate", {"tier": "production", "checks": checks})
    assert go["result"]["verdict"] == "go"

    waived_checks = dict(checks, rollback_tested=False)
    waived = handle_tool(
        "evaluate_release_gate",
        {"tier": "production", "checks": waived_checks, "waivers": [{"check": "rollback_tested", "approver": "vp-eng", "reason": "Hotfix rollback verified manually."}]},
    )
    assert waived["result"]["verdict"] == "go"
    assert waived["result"]["waived"] == ["rollback_tested"]

    nogo = handle_tool("evaluate_release_gate", {"tier": "regulated", "checks": checks})
    assert nogo["result"]["verdict"] == "no_go"


def test_compare_teams():
    res = handle_tool("compare_teams", {"teams": [{"team": "alpha", "levels": {"BLD-1": 3}}, {"team": "beta", "levels": {}}]})
    assert res["ok"] is True
    assert res["result"]["ranking"][0]["team"] == "alpha"


def test_plan_maturity_upgrade():
    res = handle_tool("plan_maturity_upgrade", {"levels": {"DES-1": 2, "DES-2": 2}, "target_level": 2})
    assert res["ok"] is True
    assert res["result"]["step_count"] == 13


def test_invalid_waiver_does_not_bypass_gate():
    checks = {"peer_review": True, "sast_clean": True, "sca_clean": False}
    res = handle_tool("evaluate_release_gate", {"tier": "staging", "checks": checks, "waivers": [{"check": "sca_clean", "approver": "", "reason": "ok"}]})
    assert res["result"]["verdict"] == "no_go"


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("list_practices", {"stage": "invalid"})["ok"] is False
    assert handle_tool("compare_teams", {"teams": []})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    assert main(["--tool", "list_practices", "--args", "{bad"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    assert main(["--tool", "list_practices", "--args", '{"stage":"deploy"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["count"] == 3
