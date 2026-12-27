"""Tests for chaos-drill-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chaos_drill_skill as mod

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
    assert manifest["id"] == mod.PLUGIN_ID == "superai-chaos-drill-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: chaos-drill-skill" in skill
    assert "steady-state" in skill.lower() and "abort" in skill.lower()


def test_list_fault_scenarios_caps_by_env() -> None:
    staging = mod.list_fault_scenarios("staging")
    prod = mod.list_fault_scenarios("prod_limited")
    assert staging["count"] >= 6
    assert staging["max_blast_radius_pct"] > prod["max_blast_radius_pct"]


def test_create_gameday_plan_approved() -> None:
    res = mod.create_gameday_plan(
        title="Checkout latency drill",
        scenario="latency_injection",
        target_service="checkout-api",
        environment="staging",
        blast_radius_pct=10,
    )
    assert res["safety"]["approved"] is True
    assert res["plan"]["scenario"] == "latency_injection"


def test_validate_safety_gates_blocks_unsafe_plan() -> None:
    bad = mod.validate_safety_gates({
        "environment": "prod_limited",
        "blast_radius_pct": 25,
        "duration_minutes": 90,
        "peak_traffic": True,
        "staging_verified": False,
    })
    assert bad["approved"] is False
    assert "missing_steady_state_hypothesis" in bad["blockers"]
    assert "scheduled_during_peak_traffic" in bad["blockers"]
    assert "not_verified_in_staging" in bad["blockers"]
    assert any(b.startswith("blast_radius_out_of_bounds") for b in bad["blockers"])


def test_score_drill_result_verdicts() -> None:
    good = mod.score_drill_result(steady_state_held=True, detect_minutes=2, recover_minutes=3, abort_worked=True, surprises_found=0)
    assert good["score"] == 100
    assert good["verdict"] == "resilient"

    bad = mod.score_drill_result(steady_state_held=False, detect_minutes=20, recover_minutes=30, abort_worked=False, surprises_found=3)
    assert bad["verdict"] == "needs_remediation"
    assert len(bad["notes"]) >= 3


def test_render_gameday_sheet_envelope() -> None:
    created = mod.create_gameday_plan("DNS delay test", "dns_delay", "edge-proxy", environment="canary", blast_radius_pct=5)
    out = mod.handle_tool(
        "render_gameday_sheet",
        {
            "plan": created["plan"],
            "result": {"steady_state_held": True, "detect_minutes": 2, "recover_minutes": 4},
        },
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_gameday_sheet"
    assert "# Chaos Game-Day Sheet: DNS delay test" in out["result"]["markdown"]
    assert "## Post-Drill Scorecard" in out["result"]["markdown"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("list_fault_scenarios", {"environment": "moon"})["ok"] is False
    assert mod.handle_tool("create_gameday_plan", {"title": "x", "scenario": "bogus", "target_service": "s"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "score_drill_result", "--args", json.dumps({"steady_state_held": True})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["verdict"] == "resilient"
