"""Tests for oncall-handoff-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import oncall_handoff_kit as mod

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


def _quiet_shift() -> dict:
    return {
        "team": "platform-sre",
        "outgoing": "@alice",
        "incoming": "@bob",
        "window": "2026-12-20T00:00Z..2026-12-20T12:00Z",
        "active_alerts": [],
        "degraded_components": [],
        "pending_rollouts": [],
        "noisy_monitors": [],
        "follow_ups": [{"title": "Update runbook link", "owner": "@carol"}],
    }


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-oncall-handoff-kit"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: oncall-handoff-kit" in skill
    assert "handoff" in skill.lower() and "green" in skill


def test_validate_handoff_complete_and_incomplete() -> None:
    ok = mod.validate_handoff(_quiet_shift())
    assert ok["valid"] is True
    assert ok["completeness_score"] == 100

    bad = mod.validate_handoff({
        "team": "core",
        "outgoing": "@alice",
        "incoming": "@alice",
        "active_alerts": [{"name": "DB high CPU", "severity": "SEV1"}],
    })
    assert bad["valid"] is False
    assert bad["unowned_count"] == 1
    rules = {i["rule"] for i in bad["issues"]}
    assert "missing_window" in rules
    assert "same_outgoing_and_incoming" in rules
    assert "missing_owner" in rules
    assert "missing_next_step" in rules


def test_compute_shift_risk_levels() -> None:
    green = mod.compute_shift_risk(_quiet_shift())
    assert green["risk_level"] == "green"

    red_shift = _quiet_shift()
    red_shift["active_alerts"] = [{"name": "Checkout outage", "severity": "SEV0", "owner": "@alice", "next_step": "Rollback"}]
    red_shift["degraded_components"] = [{"service": "checkout", "status": "outage", "owner": "@alice", "next_step": "Failover"}]
    red_shift["pending_rollouts"] = [{"name": "edge-v3", "owner": "@bob", "next_step": "Hold"}]
    red = mod.compute_shift_risk(red_shift)
    assert red["risk_level"] == "red"
    assert red["risk_score"] >= 75


def test_triage_noisy_monitors_ranking() -> None:
    res = mod.triage_noisy_monitors(
        [
            {"name": "DiskWarn-Batch", "fires_count": 14, "actionable": False, "owner": "@infra"},
            {"name": "Latency-Check", "fires_count": 2, "actionable": True, "owner": "@api"},
            {"name": "Flap-Webhook", "fires_count": 9, "actionable": True, "ack_rate": 0.2, "ticket_id": "OPS-1"},
        ],
        noise_threshold=5,
    )
    assert res["total_pages"] == 25
    assert res["high_priority_count"] == 2
    assert res["untracked_count"] == 1
    assert res["candidates"][0]["name"] == "DiskWarn-Batch"
    assert res["candidates"][0]["recommendation"] == "tune_or_remove"


def test_build_readiness_checklist_scales_with_risk() -> None:
    quiet = mod.build_readiness_checklist(_quiet_shift())
    hot_shift = _quiet_shift()
    hot_shift["active_alerts"] = [{"name": "5xx spike", "severity": "SEV0", "owner": "@alice", "next_step": "Investigate"}]
    hot_shift["pending_rollouts"] = [{"name": "v2", "owner": "@bob", "next_step": "Pause"}]
    hot = mod.build_readiness_checklist(hot_shift)
    assert hot["checklist_count"] > quiet["checklist_count"]
    assert any("synchronous live handoff" in i["item"].lower() for i in hot["checklist"])


def test_render_handoff_brief_envelope() -> None:
    shift = _quiet_shift()
    shift["active_alerts"] = [{"name": "Cache hit drop", "severity": "SEV2", "owner": "@alice", "next_step": "Verify TTL"}]
    shift["noisy_monitors"] = [{"name": "StagingCPU", "fires_count": 12, "actionable": False}]
    out = mod.handle_tool("render_handoff_brief", {"shift": shift})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_handoff_brief"
    md = out["result"]["markdown"]
    assert "# SRE Shift Handoff: platform-sre" in md
    assert "## Noisy Monitors Triage" in md
    assert "## Transition Readiness Checklist" in md


def test_handle_tool_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("validate_handoff", {"shift": "bad"})["ok"] is False
    assert mod.handle_tool("triage_noisy_monitors", {"monitors": "bad"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_shift_risk", "--args", json.dumps({"shift": _quiet_shift()})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["risk_level"] == "green"
