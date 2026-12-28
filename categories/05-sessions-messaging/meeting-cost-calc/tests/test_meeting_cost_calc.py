"""Tests for meeting-cost-calc plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import meeting_cost_calc as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-meeting-cost-calc"
    assert manifest["slug"] == "meeting-cost-calc"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_calc_meeting_cost_blended_and_prep() -> None:
    res = mod.calc_meeting_cost(
        duration_minutes=60,
        attendee_count=5,
        hourly_rate=100.0,
        cadence="weekly",
        prep_minutes_per_person=12,
        decisions_expected=2,
    )
    assert res["live_cost"] == 500.0
    assert res["prep_cost"] == 100.0
    assert res["session_cost"] == 600.0
    assert res["annual_cost"] == 31200.0
    assert res["cost_per_decision"] == 300.0


def test_calc_meeting_cost_tiered_attendees() -> None:
    res = mod.calc_meeting_cost(
        duration_minutes=30,
        attendees=[{"tier": "exec"}, {"tier": "lead"}, {"hourly_rate": 100}],
        prep_minutes_per_person=0,
    )
    assert res["attendee_count"] == 3
    assert res["session_cost"] == 230.0


def test_evaluate_async_replacement_status_vs_live() -> None:
    async_m = mod.evaluate_async_replacement(
        duration_minutes=60,
        title="Weekly Status",
        attendee_count=10,
        hourly_rate=90,
        cadence="weekly",
        meeting_type="status_update",
        decisions_expected=0,
        has_agenda=False,
    )
    assert async_m["recommendation"] == "convert_to_async"
    assert async_m["estimated_annual_savings"] > 0

    live_m = mod.evaluate_async_replacement(
        duration_minutes=30,
        title="Architecture Decision",
        attendee_count=4,
        hourly_rate=100,
        cadence="biweekly",
        meeting_type="workshop",
        decisions_expected=3,
        has_agenda=True,
    )
    assert live_m["recommendation"] == "keep_live"
    assert live_m["estimated_annual_savings"] == 0.0


def test_audit_calendar_portfolio() -> None:
    portfolio = mod.audit_calendar_portfolio([
        {"title": "All-Hands Status", "duration_minutes": 60, "attendee_count": 12, "hourly_rate": 80, "cadence": "weekly", "meeting_type": "status_update", "decisions_expected": 0},
        {"title": "Design Pairing", "duration_minutes": 30, "attendee_count": 3, "hourly_rate": 100, "cadence": "weekly", "meeting_type": "workshop", "decisions_expected": 2},
    ])
    assert portfolio["meeting_count"] == 2
    assert portfolio["meetings"][0]["title"] == "All-Hands Status"
    assert portfolio["total_estimated_savings"] > 0


def test_simulate_meeting_savings() -> None:
    sim = mod.simulate_meeting_savings(
        {"duration_minutes": 60, "attendee_count": 8, "hourly_rate": 100, "cadence": "weekly", "prep_minutes_per_person": 0},
        {"duration_minutes": 30, "attendee_count": 4, "hourly_rate": 100, "cadence": "weekly", "prep_minutes_per_person": 0},
    )
    assert sim["savings_pct"] == 75.0
    assert sim["annual_savings"] == 31200.0


def test_render_cost_report_markdown_and_json() -> None:
    portfolio = mod.audit_calendar_portfolio([
        {"title": "Ops Sync", "duration_minutes": 45, "attendee_count": 8, "hourly_rate": 90, "cadence": "weekly", "meeting_type": "status_update", "decisions_expected": 0},
    ])
    md = mod.render_cost_report(portfolio, fmt="markdown", title="Calendar Audit")
    assert "# Calendar Audit" in md["rendered"]
    assert "| Ops Sync |" in md["rendered"]

    js = mod.render_cost_report(portfolio, fmt="json")
    assert json.loads(js["rendered"])["meeting_count"] == 1


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("calc_meeting_cost", {"duration_minutes": 0, "attendee_count": 4})["ok"] is False
    assert mod.handle_tool("calc_meeting_cost", {"duration_minutes": 30})["ok"] is False
    assert mod.handle_tool("calc_meeting_cost", {"duration_minutes": 30, "attendee_count": 4, "cadence": "yearly"})["ok"] is False
    assert mod.handle_tool("render_cost_report", {"payload": {}, "fmt": "pdf"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "calc_meeting_cost",
        "--args", json.dumps({"duration_minutes": 60, "attendee_count": 4, "hourly_rate": 100, "prep_minutes_per_person": 0}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["session_cost"] == 400.0
