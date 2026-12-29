"""Tests for Team On-Call Roster plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import team_oncall_roster as mod


def test_generate_weekly_and_daily_schedules() -> None:
    weekly = mod.generate_oncall_schedule(
        members=["alice", "bob", "carol"],
        start_date="2026-01-05",
        cadence="weekly",
        shift_count=4,
        timezone="Asia/Shanghai",
        handoff_hour=9,
    )
    assert weekly["shift_count"] == 4
    assert weekly["shifts"][0]["primary"] == "alice"
    assert weekly["shifts"][0]["backup"] == "bob"
    assert weekly["shifts"][3]["primary"] == "alice"

    daily = mod.generate_oncall_schedule(
        members=[{"name": "Dev One", "handle": "dev1"}],
        start_date="2026-02-01",
        cadence="daily",
        shift_count=2,
        timezone="+08:00",
    )
    assert daily["shift_count"] == 2
    assert daily["shifts"][0]["backup"] is None


def test_resolve_swaps_and_holiday_overrides_with_fatigue() -> None:
    sched = mod.generate_oncall_schedule(["alice", "bob", "carol"], "2026-01-05", cadence="weekly", shift_count=3)
    res = mod.resolve_swaps_and_overrides(
        sched["shifts"],
        holiday_overrides=[{"date": "2026-01-12", "primary": "alice", "reason": "holiday cover"}],
        swaps=[{"shift_a": 0, "shift_b": 2, "reason": "travel"}],
    )
    assert len(res["audit_log"]) == 2
    assert res["shifts"][1]["primary"] == "alice"
    assert any(w["type"] == "consecutive_primary" for w in res["warnings"])


def test_build_escalation_chain_by_time_and_index() -> None:
    sched = mod.generate_oncall_schedule(["alice", "bob"], "2026-01-05", cadence="weekly", shift_count=2, timezone="UTC")
    by_idx = mod.build_escalation_chain(sched["shifts"], shift_index=0, fallback_contact="lead")
    assert [lvl["level"] for lvl in by_idx["levels"]] == ["L1", "L2", "L3"]
    assert by_idx["levels"][0]["responder"] == "alice"
    assert by_idx["levels"][1]["responder"] == "bob"
    assert by_idx["levels"][2]["responder"] == "lead"

    by_time = mod.build_escalation_chain(sched["shifts"], at_time="2026-01-13T12:00:00Z")
    assert by_time["shift_index"] == 1
    assert by_time["levels"][0]["responder"] == "bob"


def test_export_roster_markdown_and_ics() -> None:
    sched = mod.generate_oncall_schedule(["alice", "bob"], "2026-01-05", cadence="weekly", shift_count=2, timezone="UTC")
    md = mod.export_roster(sched["shifts"], title="Platform On-Call", output_format="markdown")
    assert "# Platform On-Call" in md["content"]
    assert "| 0 |" in md["content"]

    ics = mod.export_roster(sched["shifts"], title="Platform On-Call", output_format="ics")
    assert "BEGIN:VCALENDAR" in ics["content"]
    assert "BEGIN:VEVENT" in ics["content"]
    assert "END:VCALENDAR" in ics["content"]


def test_handle_tool_errors() -> None:
    assert mod.handle_tool("generate_oncall_schedule", {"members": [], "start_date": "2026-01-05"})["ok"] is False
    assert mod.handle_tool("generate_oncall_schedule", {"members": ["a"], "start_date": "bad"})["ok"] is False
    assert mod.handle_tool("build_escalation_chain", {"shifts": [], "shift_index": 0})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-team-oncall-roster"
    assert len(listed["tools"]) == 4

    rc = mod.main([
        "--tool",
        "generate_oncall_schedule",
        "--args",
        json.dumps({"members": ["alice", "bob"], "start_date": "2026-01-05", "shift_count": 2}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["shift_count"] == 2


def test_manifest_fields() -> None:
    data = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert data["id"] == mod.PLUGIN_ID
    assert data["slug"] == "team-oncall-roster"
    assert data["category"] == "身份与通信"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
