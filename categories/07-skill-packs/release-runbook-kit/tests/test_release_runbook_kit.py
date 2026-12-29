"""Tests for release-runbook-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import release_runbook_kit as mod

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


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-release-runbook-kit"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: release-runbook-kit" in skill
    assert "Canary" in skill and "SLO" in skill


def test_compute_blast_radius_levels() -> None:
    low = mod.compute_blast_radius(tier="tier3", change_type="config_change", traffic_pct=10, feature_flag_enabled=True)
    assert low["blast_radius_level"] == "contained"

    crit = mod.compute_blast_radius(
        tier="tier0",
        change_type="schema_migration",
        traffic_pct=100,
        regions=3,
        dependents=8,
        has_db_migration=True,
        feature_flag_enabled=False,
        rollback_minutes=20,
    )
    assert crit["blast_radius_level"] == "critical"
    assert crit["recommended_canary_ramp"][0] == "shadow"


def test_build_checklists_includes_tier_and_db_items() -> None:
    res = mod.build_checklists(
        service="billing-api",
        tier="tier0",
        change_type="schema_migration",
        has_db_migration=True,
        feature_flag_enabled=True,
        rollback_tested=True,
    )
    pre_texts = " ".join(i["item"] for i in res["pre_flight"])
    assert "DB snapshot" in pre_texts
    assert "on-call SRE" in pre_texts
    assert any(i["done"] is True for i in res["pre_flight"])


def test_verify_slo_gates_promote_hold_and_rollback() -> None:
    prom = mod.verify_slo_gates(
        {"error_rate_pct": 0.1, "p95_latency_ms": 150, "p99_latency_ms": 300, "bake_minutes": 20},
        {"max_error_rate_pct": 0.5, "max_p95_ms": 250, "min_bake_minutes": 15},
    )
    assert prom["decision"] == "promote"
    assert prom["all_passed"] is True

    hold = mod.verify_slo_gates(
        {"error_rate_pct": 0.1, "bake_minutes": 5},
        {"min_bake_minutes": 15},
    )
    assert hold["decision"] == "hold"

    rb = mod.verify_slo_gates(
        {"error_rate_pct": 1.2, "p95_latency_ms": 150, "bake_minutes": 20},
        {"max_error_rate_pct": 0.5},
    )
    assert rb["decision"] == "rollback"


def test_audit_signoffs_missing_and_self_approval() -> None:
    res = mod.audit_signoffs(
        signoffs=[
            {"role": "release_owner", "approver": "@alice", "status": "approved"},
            {"role": "oncall_sre", "approver": "@bob", "status": "approved"},
            {"role": "qa_verifier", "approver": "@alice", "status": "approved"},
            {"role": "security_reviewer", "approver": "@sec", "status": "pending"},
        ],
        tier="tier1",
        requester="@alice",
        has_db_migration=True,
    )
    assert res["ready"] is False
    assert len(res["self_approvals"]) == 2
    assert "dba" in res["missing_roles"]
    assert "security_reviewer" in res["missing_roles"]


def test_audit_signoffs_complete_ready() -> None:
    res = mod.audit_signoffs(
        signoffs=[
            {"role": "release_owner", "approver": "@rel", "status": "approved"},
            {"role": "oncall_sre", "approver": "@sre", "status": "approved"},
            {"role": "qa_verifier", "approver": "@qa", "status": "approved"},
        ],
        tier="tier2",
        requester="@dev",
    )
    assert res["ready"] is True
    assert res["missing_roles"] == []


def test_render_release_runbook_envelope() -> None:
    out = mod.handle_tool(
        "render_release_runbook",
        {
            "service": "checkout-api",
            "version": "2.4.0",
            "tier": "tier2",
            "requester": "@dev",
            "signoffs": [
                {"role": "release_owner", "approver": "@rel", "status": "approved"},
                {"role": "oncall_sre", "approver": "@sre", "status": "approved"},
                {"role": "qa_verifier", "approver": "@qa", "status": "approved"},
            ],
            "metrics": {"error_rate_pct": 0.05, "p95_latency_ms": 120, "bake_minutes": 20},
        },
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_release_runbook"
    assert out["result"]["ready_to_release"] is True
    assert "# Release Runbook: checkout-api `2.4.0`" in out["result"]["markdown"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("build_checklists", {"service": ""})["ok"] is False
    assert mod.handle_tool("compute_blast_radius", {"tier": "tier9"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_blast_radius", "--args", json.dumps({"tier": "tier1", "regions": 2})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["tier"] == "tier1"
