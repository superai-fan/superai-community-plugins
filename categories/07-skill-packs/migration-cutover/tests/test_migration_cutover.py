"""Tests for migration-cutover plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import migration_cutover as mod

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
    assert manifest["id"] == mod.PLUGIN_ID == "superai-migration-cutover"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: migration-cutover" in skill
    assert "blue_green" in skill and "reconciliation" in skill.lower()


def test_build_cutover_plan_strategies() -> None:
    for strat in ("blue_green", "dual_write", "maintenance_window"):
        plan = mod.build_cutover_plan("Orders Move", strategy=strat, window_minutes=60)
        assert plan["rollback_trigger_minute"] == 39
        assert len(plan["steps"]) == 5
        assert len(plan["comms_milestones"]) == 4


def test_check_reconciliation_gate() -> None:
    ok = mod.check_reconciliation_gate(10000, 10000, "aabbcc", "aabbcc")
    assert ok["passed"] is True
    assert ok["status"] == "pass"

    bad_rows = mod.check_reconciliation_gate(10000, 9950)
    assert bad_rows["passed"] is False
    assert bad_rows["row_delta"] == -50

    bad_ck = mod.check_reconciliation_gate(1000, 1000, "aaa", "bbb")
    assert bad_ck["passed"] is False
    assert bad_ck["checksum_match"] is False


def test_audit_freeze_checklist() -> None:
    full = {k: True for k in ("code_freeze_active", "backup_verified", "rollback_tested", "comms_sent", "bridge_staffed", "dashboards_open")}
    ok = mod.audit_freeze_checklist(full)
    assert ok["ready"] is True
    assert ok["score"] == 100

    inc = mod.audit_freeze_checklist({"code_freeze_active": True})
    assert inc["ready"] is False
    assert len(inc["missing"]) == 5


def test_evaluate_cutover_timers() -> None:
    go = mod.evaluate_cutover_timers(20, 60, reconciliation_passed=True)
    assert go["action"] == "proceed"

    rb = mod.evaluate_cutover_timers(45, 60, rollback_trigger_minute=40, reconciliation_passed=False)
    assert rb["action"] == "trigger_rollback"


def test_render_cutover_playbook_envelope() -> None:
    out = mod.handle_tool(
        "render_cutover_playbook",
        {
            "name": "Billing Cluster Move",
            "strategy": "dual_write",
            "window_minutes": 90,
            "freeze_checks": {"code_freeze_active": True, "backup_verified": True},
            "reconciliation": {"source_rows": 5000, "target_rows": 5000, "source_checksum": "ff00", "target_checksum": "ff00"},
        },
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_cutover_playbook"
    assert "# Migration Cutover Playbook: Billing Cluster Move" in out["result"]["markdown"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("build_cutover_plan", {"name": ""})["ok"] is False
    assert mod.handle_tool("build_cutover_plan", {"name": "x", "strategy": "yolo"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "check_reconciliation_gate", "--args", json.dumps({"source_rows": 50, "target_rows": 50})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["status"] == "pass"
