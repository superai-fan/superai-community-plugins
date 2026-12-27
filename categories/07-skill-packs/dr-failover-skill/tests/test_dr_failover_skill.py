"""Tests for dr-failover-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dr_failover_skill as mod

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


def _good_plan() -> dict:
    return {
        "owner": "@sre-dr",
        "rto_minutes": 30,
        "rpo_minutes": 15,
        "dns_ttl_seconds": 30,
        "split_brain_guard": True,
        "multi_region": True,
        "failback_documented": True,
        "backup_interval_minutes": 10,
        "last_restore_test_days_ago": 20,
        "cross_region_backup": True,
        "encrypted_backup": True,
        "immutable_backup": True,
    }


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-dr-failover-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: dr-failover-skill" in skill
    assert "RTO" in skill and "split-brain" in skill.lower()


def test_check_rto_rpo() -> None:
    ok = mod.check_rto_rpo(30, 22, 15, 10)
    assert ok["all_met"] is True
    assert ok["rto_margin_minutes"] == 8.0

    miss = mod.check_rto_rpo(30, 45, 15, 20)
    assert miss["all_met"] is False


def test_audit_backup_cadence() -> None:
    ok = mod.audit_backup_cadence(15, 10, last_restore_test_days_ago=30, cross_region=True, encrypted=True, immutable=True)
    assert ok["healthy"] is True
    assert ok["score"] == 100

    bad = mod.audit_backup_cadence(15, 60)
    assert bad["healthy"] is False
    assert "backup_interval_exceeds_rpo:60.0>15.0" in bad["issues"]


def test_audit_dr_plan() -> None:
    ok = mod.audit_dr_plan(_good_plan())
    assert ok["score"] == 100
    assert ok["error_count"] == 0

    bad = mod.audit_dr_plan({"dns_ttl_seconds": 300})
    assert bad["error_count"] >= 4


def test_score_dr_drill_verdicts() -> None:
    ready = mod.score_dr_drill(_good_plan(), actual_rto_minutes=20, actual_rpo_minutes=10, failback_verified=True)
    assert ready["verdict"] == "dr_ready"
    assert ready["score"] == 100

    gap = mod.score_dr_drill({}, actual_rto_minutes=90, actual_rpo_minutes=60, failback_verified=False)
    assert gap["verdict"] == "critical_gap"


def test_render_dr_runbook_envelope() -> None:
    out = mod.handle_tool(
        "render_dr_runbook",
        {"service": "payments-core", "plan": _good_plan(), "actual_rto_minutes": 25, "actual_rpo_minutes": 10, "failback_verified": True},
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_dr_runbook"
    assert "# DR Failover Runbook: `payments-core`" in out["result"]["markdown"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("check_rto_rpo", {"target_rto_minutes": 0, "actual_rto_minutes": 1, "target_rpo_minutes": 5, "actual_rpo_minutes": 1})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "check_rto_rpo", "--args", json.dumps({"target_rto_minutes": 30, "actual_rto_minutes": 20, "target_rpo_minutes": 15, "actual_rpo_minutes": 10})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["all_met"] is True
