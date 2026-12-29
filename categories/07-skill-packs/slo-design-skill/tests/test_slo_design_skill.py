"""Tests for slo-design-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import slo_design_skill as mod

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


def _good_slo() -> dict:
    return {
        "service": "checkout-api",
        "user_journey": "Customer completes checkout payment",
        "sli_type": "availability",
        "good_events_def": "HTTP 2xx/3xx/4xx responses excluding client aborts",
        "total_events_def": "All valid checkout API calls",
        "target_pct": 99.9,
        "window_days": 30,
        "owner": "@payments-sre",
        "exhaustion_playbook": "Pause feature launches and dedicate next sprint to reliability fixes.",
    }


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-slo-design-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: slo-design-skill" in skill
    assert "burn rate" in skill.lower() and "100%" in skill


def test_compute_error_budget() -> None:
    res = mod.compute_error_budget(99.9, window_days=30, observed_error_pct=0.05)
    assert res["error_budget_pct"] == 0.1
    assert res["budget_minutes"] == 43.2
    assert res["remaining_budget_pct"] == 50.0
    assert res["burn_rate"] == 0.5
    assert res["exhausted"] is False

    blown = mod.compute_error_budget(99.9, window_days=30, observed_error_pct=0.2)
    assert blown["exhausted"] is True
    assert blown["remaining_budget_pct"] == 0.0


def test_build_burn_rate_alerts() -> None:
    res = mod.build_burn_rate_alerts(99.9, window_days=30)
    assert len(res["rules"]) == 4
    fast = res["rules"][0]
    assert fast["action"] == "page"
    assert fast["burn_rate"] == 14.4
    assert fast["error_pct_threshold"] == 1.44


def test_validate_slo_spec_rejects_100_pct() -> None:
    ok = mod.validate_slo_spec(_good_slo())
    assert ok["valid"] is True

    bad = mod.validate_slo_spec({"service": "x", "sli_type": "magic", "target_pct": 100.0, "window_days": 2})
    assert bad["valid"] is False
    rules = {i["rule"] for i in bad["issues"]}
    assert "unrealistic_100_pct_target" in rules
    assert "invalid_sli_type" in rules
    assert "nonstandard_window_days" in rules


def test_score_slo_quality() -> None:
    res = mod.score_slo_quality(_good_slo())
    assert res["score"] == 100
    assert res["grade"] == "A"


def test_render_slo_spec_envelope() -> None:
    out = mod.handle_tool("render_slo_spec", {"slo": _good_slo(), "observed_error_pct": 0.04})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_slo_spec"
    md = out["result"]["markdown"]
    assert "# SLI/SLO Specification: checkout-api" in md
    assert "## Multi-Window Burn-Rate Alerts" in md


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_error_budget", {"target_pct": 100})["ok"] is False
    assert mod.handle_tool("compute_error_budget", {"target_pct": 99.9, "window_days": 0})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_error_budget", "--args", json.dumps({"target_pct": 99.9, "window_days": 30})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["budget_minutes"] == 43.2
