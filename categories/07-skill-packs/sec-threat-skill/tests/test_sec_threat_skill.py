"""Tests for sec-threat-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sec_threat_skill as mod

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


def _all_passing_controls(exposure: str = "public", sens: str = "high") -> list[dict[str, str]]:
    checklist = mod.build_review_checklist(exposure=exposure, data_sensitivity=sens)
    return [{"id": c["id"], "status": "pass"} for c in checklist["controls"]]


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-sec-threat-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: sec-threat-skill" in skill
    assert "OWASP" in skill and "zero-trust" in skill.lower()


def test_build_review_checklist_scales_by_profile() -> None:
    internal = mod.build_review_checklist(exposure="internal", data_sensitivity="low")
    public_high = mod.build_review_checklist(exposure="public", data_sensitivity="high")
    assert public_high["total_controls"] > internal["total_controls"]
    assert len(public_high["domain_counts"]) == 6


def test_score_control_coverage_full_and_partial() -> None:
    full = mod.score_control_coverage(_all_passing_controls(), exposure="public", data_sensitivity="high")
    assert full["overall_score"] == 100
    assert full["grade"] == "A"
    assert full["missing_critical"] == []

    partial = mod.score_control_coverage(
        [{"id": "AUTHN-01", "status": "pass"}, {"id": "AUTHZ-01", "status": "partial"}],
        exposure="internal",
        data_sensitivity="low",
    )
    assert partial["overall_score"] < 50
    assert "AUTHZ-01" in partial["missing_critical"]


def test_audit_design_gaps_detects_risks() -> None:
    res = mod.audit_design_gaps(
        "Public service using plaintext http with md5 hashing and logs raw tokens without rate limit.",
        exposure="public",
        data_sensitivity="high",
    )
    rules = {g["rule"] for g in res["gaps"]}
    assert "plaintext_transport" in rules
    assert "weak_hash_algorithm" in rules
    assert "sensitive_data_in_logs" in rules
    assert "unverified_encryption_at_rest" in rules
    assert res["critical_count"] >= 1


def test_evaluate_signoff_gate_approved_and_blocked() -> None:
    approved = mod.evaluate_signoff_gate(
        controls=_all_passing_controls("public", "high"),
        description="TLS 1.3 API with AEAD encryption at rest and strict rate limit.",
        exposure="public",
        data_sensitivity="high",
    )
    assert approved["decision"] == "approved"

    blocked = mod.evaluate_signoff_gate(
        controls=[{"id": "AUTHN-01", "status": "missing"}],
        description="Public endpoint with no auth and plaintext http.",
        exposure="public",
        data_sensitivity="high",
    )
    assert blocked["decision"] == "blocked"


def test_evaluate_signoff_gate_conditional_with_valid_exception() -> None:
    controls = _all_passing_controls("internal", "moderate")
    for c in controls:
        if c["id"] == "AUTHZ-01":
            c["status"] = "partial"
    res = mod.evaluate_signoff_gate(
        controls=controls,
        exceptions=[{"id": "AUTHZ-01", "owner": "@lead", "expires_on": "2027-03-01"}],
        exposure="internal",
        data_sensitivity="moderate",
    )
    assert res["decision"] == "conditional_approval"
    assert len(res["valid_exceptions"]) == 1


def test_render_signoff_memo_envelope() -> None:
    out = mod.handle_tool(
        "render_signoff_memo",
        {
            "system_name": "Payments Gateway",
            "controls": _all_passing_controls("public", "high"),
            "description": "TLS 1.3 with AEAD encryption at rest and edge rate limit.",
            "exposure": "public",
            "data_sensitivity": "high",
            "date": "2026-12-20",
        },
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_signoff_memo"
    assert "# Security Review Sign-Off Memo: Payments Gateway" in out["result"]["markdown"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("build_review_checklist", {"exposure": "mars"})["ok"] is False
    assert mod.handle_tool("audit_design_gaps", {"description": ""})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "build_review_checklist", "--args", json.dumps({"exposure": "partner"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["exposure"] == "partner"
