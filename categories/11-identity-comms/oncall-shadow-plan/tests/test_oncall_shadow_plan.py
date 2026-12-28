"""Tests for oncall-shadow-plan plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import oncall_shadow_plan as mod


def _shifts() -> list[dict]:
    return [
        {"week": 1, "primary": "alice", "tz_offset": 0},
        {"week": 2, "primary": "bob", "tz_offset": 1},
        {"week": 3, "primary": "carol", "tz_offset": 0},
        {"week": 4, "primary": "alice", "tz_offset": 8},
    ]


def _trainees() -> list[dict]:
    return [
        {
            "name": "sam",
            "tz_offset": 0,
            "target_shadows": 2,
            "completed_milestones": ["alert_triage", "runbook_execution", "handoff_notes", "postmortem_draft", "reverse_shadow"],
        },
        {
            "name": "lee",
            "tz_offset": 1,
            "target_shadows": 2,
            "completed_milestones": ["alert_triage", "runbook_execution"],
            "missed_drills": 1,
        },
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-oncall-shadow-plan"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_build_shadow_schedule_respects_tz_and_diversity() -> None:
    res = mod.build_shadow_schedule(_shifts(), _trainees(), max_shadows_per_mentor=2, max_tz_diff=4)
    assert res["assigned_count"] == 3
    assert res["unfilled_shifts"] == ["W4-alice"]
    pairs = [(a["week"], a["primary"], a["trainee"]) for a in res["assignments"]]
    assert pairs == [(1, "alice", "sam"), (2, "bob", "lee"), (3, "carol", "sam")]


def test_audit_shadow_workload_flags() -> None:
    assignments = [
        {"week": 1, "primary": "alice", "trainee": "sam"},
        {"week": 2, "primary": "alice", "trainee": "sam"},
        {"week": 3, "primary": "alice", "trainee": "sam"},
    ]
    res = mod.audit_shadow_workload(assignments, max_shadows_per_mentor=2, max_consecutive_weeks=2, min_distinct_mentors=2)
    assert res["compliant"] is False
    rules = {f["rule"] for f in res["findings"]}
    assert rules == {"mentor_cap_exceeded", "consecutive_weeks_exceeded", "low_mentor_diversity"}


def test_check_milestone_coverage() -> None:
    cov = mod.check_milestone_coverage(_trainees())
    assert cov["fully_complete_count"] == 1
    by_name = {r["trainee"]: r for r in cov["reports"]}
    assert by_name["sam"]["coverage_pct"] == 100.0
    assert by_name["lee"]["coverage_pct"] == 40.0
    assert "reverse_shadow" in by_name["lee"]["missing"]


def test_evaluate_graduation_readiness() -> None:
    sched = mod.build_shadow_schedule(_shifts(), _trainees())
    ev = mod.evaluate_graduation_readiness(_trainees(), assignments=sched["assignments"])
    by_name = {e["trainee"]: e for e in ev["evaluations"]}
    assert by_name["sam"]["status"] == "ready"
    assert by_name["sam"]["score"] == 100.0
    assert by_name["lee"]["status"] == "needs_ramp"
    assert any("missed_drills" in b for b in by_name["lee"]["blockers"])


def test_render_onboarding_markdown() -> None:
    md = mod.render_onboarding_markdown(_shifts(), _trainees(), title="Q1 Shadow Plan")
    assert "# Q1 Shadow Plan" in md["content"]
    assert "| sam |" in md["content"]
    assert "| W1-alice |" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("build_shadow_schedule", {"primary_shifts": [], "trainees": _trainees()})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "check_milestone_coverage", "--args", json.dumps({"trainees": _trainees()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["fully_complete_count"] == 1
