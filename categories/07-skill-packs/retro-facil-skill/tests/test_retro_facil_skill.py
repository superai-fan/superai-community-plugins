"""Tests for retro-facil-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import retro_facil_skill as mod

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
    assert manifest["id"] == mod.PLUGIN_ID == "superai-retro-facil-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: retro-facil-skill" in skill
    assert "4Ls" in skill and "SMART" in skill


def test_classify_feedback_ssc_and_4ls() -> None:
    ssc = mod.classify_feedback(
        [
            "[start] Run smoke checks",
            "[stop] Skipping PR descriptions",
            "Keep pairing on migrations",
        ],
        fmt="ssc",
    )
    assert ssc["counts"] == {"start": 1, "stop": 1, "continue": 1}

    four = mod.classify_feedback(["[liked] Fast reviews", "Learned cache tuning", "Missing alerts"], fmt="4ls")
    assert four["counts"]["liked"] == 1
    assert four["counts"]["learned"] == 1
    assert four["counts"]["lacked"] == 1


def test_tally_dot_votes_cap_and_ties() -> None:
    res = mod.tally_dot_votes(
        [
            {"voter": "a", "votes": ["CI speed", "Docs", "Flaky tests"]},
            {"voter": "b", "votes": ["CI speed", "Flaky tests", "On-call", "Ignored extra"]},
        ],
        votes_per_person=3,
    )
    assert res["over_budget_voters"] == ["b"]
    assert res["total_votes_counted"] == 6
    assert res["has_tie_at_top"] is True
    assert set(res["tied_top_topics"]) == {"CI speed", "Flaky tests"}


def test_lint_smart_actions() -> None:
    res = mod.lint_smart_actions([
        {"title": "Reduce CI p95 build time", "owner": "@ci-team", "due_date": "2027-01-20", "measure": "p95 < 5m"},
        {"title": "fix", "owner": "", "due_date": "later", "measure": ""},
    ])
    assert res["total"] == 2
    assert res["valid_count"] == 1
    assert res["score"] == 50


def test_compute_retro_health() -> None:
    res = mod.compute_retro_health(
        ["[continue] Great pairing", "[continue] Clear specs", "[stop] Flaky tests"],
        actions=[{"title": "Quarantine flaky suite", "owner": "@qa", "due_date": "2027-01-15", "measure": "0 flakes/week"}],
        fmt="ssc",
    )
    assert res["action_score"] == 100
    assert res["grade"] in ("A", "B")


def test_render_retro_report_envelope() -> None:
    out = mod.handle_tool(
        "render_retro_report",
        {
            "sprint": "Sprint 24",
            "notes": ["[start] Add checklist", "[continue] Daily demo"],
            "ballots": [{"voter": "alice", "votes": ["Checklist"]}],
            "actions": [{"title": "Add PR template", "owner": "@lead", "due_date": "2027-01-18", "measure": "100% PRs use it"}],
        },
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_retro_report"
    assert "# Sprint Retrospective: Sprint 24" in out["result"]["markdown"]
    assert "## Dot-Vote Priority" in out["result"]["markdown"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("classify_feedback", {"notes": [], "format": "bad"})["ok"] is False
    assert mod.handle_tool("render_retro_report", {"sprint": "", "notes": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "classify_feedback", "--args", json.dumps({"notes": ["[start] Pair more"]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["counts"]["start"] == 1
