"""Tests for meeting-agenda-gen plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import meeting_agenda_gen as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-meeting-agenda-gen"
    assert manifest["slug"] == "meeting-agenda-gen"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_build_meeting_agenda_clock_schedule() -> None:
    agenda = mod.build_meeting_agenda(
        title="Release Readiness",
        total_minutes=45,
        start_time="14:00",
        buffer_minutes=5,
        topics=[
            {"title": "Metrics Check", "minutes": 15, "owner": "Alice", "goal": "Verify SLOs", "pre_read": "Dashboard"},
            {"title": "Rollout Plan", "minutes": 25, "owner": "Bob", "goal": "Approve canary", "pre_read": "Plan doc"},
        ],
    )
    assert agenda["topics"][0]["start"] == "14:00"
    assert agenda["topics"][0]["end"] == "14:15"
    assert agenda["topics"][1]["start"] == "14:15"
    assert agenda["topics"][1]["end"] == "14:40"
    assert agenda["buffer_slot"]["start"] == "14:40"
    assert agenda["buffer_slot"]["end"] == "14:45"
    assert agenda["validation"]["valid"] is True
    assert agenda["validation"]["overrun_minutes"] == 0


def test_validate_agenda_invariants_flags_missing_and_overrun() -> None:
    agenda = mod.build_meeting_agenda(
        title="Overloaded Sync",
        total_minutes=30,
        buffer_minutes=5,
        topics=[
            {"title": "Deep Dive", "minutes": 20},
            {"title": "Extras", "minutes": 15, "owner": "Alice", "goal": "Decide"},
        ],
    )
    val = mod.validate_agenda_invariants(agenda)
    codes = {i["code"] for i in val["issues"]}
    assert val["valid"] is False
    assert "agenda_overrun" in codes
    assert "missing_owner" in codes
    assert "missing_goal" in codes
    assert "missing_pre_read" in codes
    assert val["overrun_minutes"] == 10


def test_rebalance_agenda_slots_fits_budget_and_respects_locked() -> None:
    topics = [
        {"title": "Intro", "minutes": 5, "locked": True},
        {"title": "Design", "minutes": 30, "priority": "high"},
        {"title": "Roadmap", "minutes": 25, "priority": "medium"},
        {"title": "Misc", "minutes": 15, "priority": "low"},
    ]
    res = mod.rebalance_agenda_slots(topics, total_minutes=45, buffer_minutes=5, min_slot_minutes=4)
    assert res["fits_budget"] is True
    assert res["allocated_minutes"] == 40
    intro = next(t for t in res["topics"] if t["title"] == "Intro")
    assert intro["minutes"] == 5


def test_rebalance_defers_low_priority_when_infeasible() -> None:
    topics = [
        {"title": "A", "minutes": 10, "priority": "high"},
        {"title": "B", "minutes": 10, "priority": "medium"},
        {"title": "C", "minutes": 10, "priority": "low"},
    ]
    res = mod.rebalance_agenda_slots(topics, total_minutes=18, buffer_minutes=3, min_slot_minutes=6)
    assert res["fits_budget"] is True
    assert len(res["deferred_topics"]) == 1
    assert res["deferred_topics"][0]["title"] == "C"


def test_simulate_meeting_overrun_deterministic() -> None:
    agenda = mod.build_meeting_agenda(
        title="Risky Debate",
        total_minutes=30,
        buffer_minutes=0,
        attendees=[f"p{i}" for i in range(10)],
        topics=[{"title": "Architecture Debate", "minutes": 28, "kind": "debate"}],
    )
    sim1 = mod.simulate_meeting_overrun(agenda, variance_factor=0.25, trials=200, seed=7)
    sim2 = mod.simulate_meeting_overrun(agenda, variance_factor=0.25, trials=200, seed=7)
    assert sim1 == sim2
    assert sim1["overrun_probability"] > 0.5
    assert sim1["risk_level"] in ("medium", "high")
    assert len(sim1["high_risk_topics"]) == 1


def test_export_agenda_markdown_with_stub() -> None:
    agenda = mod.build_meeting_agenda(
        title="Weekly Ops",
        total_minutes=30,
        topics=[{"title": "Incidents", "minutes": 20, "owner": "Carol", "goal": "Review alerts"}],
    )
    md = mod.export_agenda_markdown(agenda, include_followup_stub=True)
    assert "# Weekly Ops" in md["rendered"]
    assert "| 09:00–09:20 (20m) |" in md["rendered"]
    assert "## Decisions" in md["rendered"]
    assert "## Action Items" in md["rendered"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("build_meeting_agenda", {"title": "", "total_minutes": 30, "topics": [{"title": "a"}]})["ok"] is False
    assert mod.handle_tool("build_meeting_agenda", {"title": "t", "total_minutes": 30, "start_time": "25:99", "topics": [{"title": "a"}]})["ok"] is False
    assert mod.handle_tool("rebalance_agenda_slots", {"topics": [], "total_minutes": 30})["ok"] is False
    assert mod.handle_tool("simulate_meeting_overrun", {"agenda": {}, "trials": 2})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "build_meeting_agenda",
        "--args", json.dumps({"title": "Standup", "total_minutes": 15, "buffer_minutes": 2, "topics": [{"title": "Updates", "minutes": 13, "owner": "Alice", "goal": "Sync"}]}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["validation"]["valid"] is True
