"""Tests for privacy-dpia-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import privacy_dpia_skill as mod

EXPECTED_MANIFEST_KEYS = {
    "id",
    "slug",
    "name_en",
    "name_zh",
    "version",
    "category",
    "execution_mode",
    "compat",
    "license",
    "intent_tags",
    "summary_en",
    "summary_zh",
    "homepage",
    "zero_trust_verified",
}


def _good_inventory() -> dict:
    return {
        "data_subjects": ["customers"],
        "lawful_basis": "contract",
        "retention_days": 365,
        "processors": ["cloud-db"],
        "fields": [{"name": "email", "classification": "pii"}],
    }


def _full_pii_safeguards() -> dict:
    return {
        "encryption_in_transit": True,
        "encryption_at_rest": True,
        "access_control_rbac": True,
        "data_minimization": True,
        "dsr_deletion_path": True,
        "retention_enforcement": True,
    }


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-privacy-dpia-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: privacy-dpia-skill" in skill
    assert "DPIA" in skill and "lawful basis" in skill.lower()


def test_map_data_inventory_valid_and_flagged() -> None:
    ok = mod.map_data_inventory(_good_inventory())
    assert ok["valid"] is True
    assert ok["highest_sensitivity"] == "pii"

    bad = mod.map_data_inventory({
        "fields": [{"name": "ssn", "classification": "sensitive_pii"}],
        "cross_border_transfer": True,
    })
    assert bad["valid"] is False
    assert "invalid_or_missing_lawful_basis" in bad["issues"]
    assert "cross_border_missing_transfer_mechanism" in bad["issues"]


def test_score_risk_matrix() -> None:
    res = mod.score_risk_matrix([
        {"id": "R-1", "title": "Leak", "likelihood": 4, "impact": 5, "mitigation_reduction": 12},
        {"id": "R-2", "title": "Unbounded export", "likelihood": 4, "impact": 5, "mitigation_reduction": 0},
    ])
    assert res["max_residual_score"] == 20
    assert res["high_or_critical_residual"] == 1
    assert res["items"][0]["residual_level"] == "critical"


def test_verify_safeguards() -> None:
    ok = mod.verify_safeguards("pii", _full_pii_safeguards())
    assert ok["complete"] is True
    assert ok["coverage_pct"] == 100.0

    inc = mod.verify_safeguards("sensitive_pii", _full_pii_safeguards())
    assert inc["complete"] is False
    assert "pseudonymization" in inc["missing"]


def test_evaluate_dpia_gate_verdicts() -> None:
    approved = mod.evaluate_dpia_gate(
        _good_inventory(),
        [{"id": "R-1", "title": "Minor", "likelihood": 2, "impact": 2}],
        _full_pii_safeguards(),
    )
    assert approved["decision"] == "approved"

    blocked = mod.evaluate_dpia_gate(
        {"fields": [{"name": "x", "classification": "pii"}]},
        [{"id": "R-1", "title": "Severe", "likelihood": 5, "impact": 5}],
        {},
    )
    assert blocked["decision"] == "blocked"


def test_render_dpia_signoff_envelope() -> None:
    out = mod.handle_tool(
        "render_dpia_signoff",
        {
            "project": "Customer Insights",
            "inventory": _good_inventory(),
            "risks": [{"id": "R-1", "title": "Log exposure", "likelihood": 2, "impact": 3}],
            "safeguards": _full_pii_safeguards(),
        },
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_dpia_signoff"
    assert "# DPIA Sign-Off Document: Customer Insights" in out["result"]["markdown"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("map_data_inventory", {"inventory": "bad"})["ok"] is False
    assert mod.handle_tool("verify_safeguards", {"highest_sensitivity": "secret", "safeguards": {}})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "score_risk_matrix", "--args", json.dumps({"risks": [{"title": "R", "likelihood": 2, "impact": 2}]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["items"][0]["residual_level"] == "low"
