"""Tests for test-strategy-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import test_strategy_kit as mod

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
    assert manifest["id"] == mod.PLUGIN_ID == "superai-test-strategy-kit"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: test-strategy-kit" in skill
    assert "pyramid" in skill.lower() and "contract" in skill.lower()


def test_evaluate_test_pyramid_healthy_and_inverted() -> None:
    ok = mod.evaluate_test_pyramid({"unit": 130, "integration": 40, "contract": 20, "e2e": 10})
    assert ok["shape"] == "healthy_pyramid"
    assert ok["balance_score"] == 100

    inv = mod.evaluate_test_pyramid({"unit": 5, "integration": 10, "contract": 0, "e2e": 40})
    assert inv["shape"] == "inverted_ice_cream_cone"


def test_build_risk_matrix() -> None:
    res = mod.build_risk_matrix([
        {"name": "payments", "impact": "critical", "likelihood": "high", "change_frequency": "high"},
        {"name": "about-page", "impact": "low", "likelihood": "low", "change_frequency": "low"},
    ])
    assert res["matrix"][0]["name"] == "payments"
    assert res["matrix"][0]["risk_tier"] == "critical"
    assert "load" in res["matrix"][0]["recommended_layers"]


def test_evaluate_qa_gates() -> None:
    go = mod.evaluate_qa_gates({"unit_coverage_pct": 88, "patch_coverage_pct": 92, "flake_rate_pct": 0.4, "open_sev1_bugs": 0})
    assert go["decision"] == "go"

    cond = mod.evaluate_qa_gates({"unit_coverage_pct": 70, "flake_rate_pct": 1.0, "open_sev1_bugs": 0})
    assert cond["decision"] == "conditional_go"

    nogo = mod.evaluate_qa_gates({"open_sev1_bugs": 1, "e2e_smoke_passed": False})
    assert nogo["decision"] == "no_go"


def test_plan_test_mix() -> None:
    res = mod.plan_test_mix(100, risk_tier="high")
    assert sum(res["allocation"].values()) == 100
    assert res["allocation"]["unit"] == 55


def test_render_test_plan_envelope() -> None:
    out = mod.handle_tool(
        "render_test_plan",
        {
            "release": "v3.2.0",
            "counts": {"unit": 130, "integration": 40, "contract": 20, "e2e": 10},
            "components": [{"name": "checkout", "impact": "critical", "likelihood": "medium"}],
            "metrics": {"unit_coverage_pct": 85, "patch_coverage_pct": 90, "flake_rate_pct": 0.5, "open_sev1_bugs": 0},
        },
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_test_plan"
    assert "# QA Test Strategy Plan: `v3.2.0`" in out["result"]["markdown"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("evaluate_test_pyramid", {"counts": {}})["ok"] is False
    assert mod.handle_tool("plan_test_mix", {"total_tests": 2})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "plan_test_mix", "--args", json.dumps({"total_tests": 50, "risk_tier": "medium"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert sum(ran["result"]["allocation"].values()) == 50
