"""Tests for incident-sim-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import incident_sim_skill as mod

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
    assert manifest["id"] == mod.PLUGIN_ID == "superai-incident-sim-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: incident-sim-skill" in skill
    assert "war-room" in skill.lower() and "decision log" in skill.lower()


def test_build_and_inject_twist() -> None:
    sc = mod.build_tabletop_scenario("db_failover", severity="SEV1")
    assert sc["twist_count"] == 4
    upd = mod.inject_twist(sc, minute=15, event="Read replica runs out of disk")
    assert upd["twist_count"] == 5
    minutes = [t["minute"] for t in upd["twists"]]
    assert minutes == sorted(minutes)


def test_track_decision_log() -> None:
    res = mod.track_decision_log([
        {"minute": 12, "decision": "Enable read-only mode", "owner": "@ic", "rationale": "Protect write consistency"},
        {"minute": 5, "decision": "Open bridge", "owner": "", "rationale": ""},
    ])
    assert res["total_decisions"] == 2
    assert res["valid_decisions"] == 1
    assert res["decisions"][0]["minute"] == 5
    assert res["hygiene_score"] == 50


def test_score_warroom_drill_verdicts() -> None:
    good = mod.score_warroom_drill(
        triage_minutes=3,
        escalation_minutes=6,
        first_comms_minutes=10,
        roles_filled=["ic", "comms", "scribe"],
        decisions=[{"minute": 4, "decision": "Rollback", "owner": "@ic", "rationale": "Spike after deploy"}],
    )
    assert good["score"] == 100
    assert good["verdict"] == "drill_ready"

    weak = mod.score_warroom_drill(triage_minutes=20, escalation_minutes=30, first_comms_minutes=45, roles_filled=[])
    assert weak["verdict"] == "gap_detected"
    assert len(weak["missing_roles"]) == 3


def test_render_debrief_scorecard_envelope() -> None:
    sc = mod.build_tabletop_scenario("traffic_surge", severity="SEV1")
    out = mod.handle_tool(
        "render_debrief_scorecard",
        {
            "scenario": sc,
            "performance": {
                "triage_minutes": 4,
                "escalation_minutes": 8,
                "first_comms_minutes": 12,
                "roles_filled": ["ic", "comms", "scribe"],
                "decisions": [{"minute": 5, "decision": "Enable rate limit", "owner": "@ic", "rationale": "Protect core"}],
            },
            "follow_ups": ["Tune autoscaler warmup probe"],
        },
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_debrief_scorecard"
    assert "# Tabletop Drill Debrief: Sudden 5x Traffic Surge" in out["result"]["markdown"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("build_tabletop_scenario", {"archetype": "meteor"})["ok"] is False
    assert mod.handle_tool("inject_twist", {"scenario": {}, "minute": 5, "event": ""})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "build_tabletop_scenario", "--args", json.dumps({"archetype": "auth_outage"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["archetype"] == "auth_outage"


def test_all_five_archetypes_valid() -> None:
    for arch in ("db_failover", "traffic_surge", "auth_outage", "bad_config_rollout", "third_party_timeout"):
        sc = mod.build_tabletop_scenario(arch)
        assert sc["twist_count"] >= 4
