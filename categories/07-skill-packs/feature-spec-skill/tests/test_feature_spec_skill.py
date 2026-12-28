"""Tests for feature-spec-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import feature_spec_skill as mod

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


def _complete_spec() -> str:
    return mod.create_feature_spec(
        title="Saved Filter Views",
        owner="@pm-lead",
        problem="Analysts re-enter identical filter criteria daily.",
        goals=["Save and reload named filter presets."],
        non_goals=["Cross-organization preset sharing."],
        scenarios=[
            {
                "name": "Create preset",
                "given": "an analyst on the orders table",
                "when": "they save the active filters as 'Q4 Late'",
                "then": "the preset appears in the sidebar and survives reload",
            }
        ],
        metrics=["30% weekly active analysts saving >= 1 preset"],
        rollout="Gradual feature-flag rollout 10% -> 100% with instant revert.",
    )["markdown"]


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-feature-spec-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: feature-spec-skill" in skill
    assert "Gherkin" in skill and "Given" in skill


def test_validate_gherkin_good_and_bad() -> None:
    good = mod.validate_gherkin("Scenario: Login\nGiven a valid account\nWhen user signs in\nThen dashboard opens\n")
    assert good["valid"] is True
    assert good["scenario_count"] == 1

    bad = mod.validate_gherkin("Scenario: Broken\nGiven a user\nThen it works correctly\n")
    assert bad["valid"] is False
    rules = {i["rule"] for i in bad["issues"]}
    assert "missing_when" in rules
    assert "vague_assertion" in rules


def test_audit_feature_spec_complete() -> None:
    res = mod.audit_feature_spec(_complete_spec())
    assert res["valid"] is True
    assert res["missing_sections"] == []
    assert res["placeholder_count"] == 0


def test_score_eng_readiness_verdicts() -> None:
    ready = mod.score_eng_readiness(_complete_spec())
    assert ready["verdict"] == "ready_for_build"
    assert ready["grade"] == "A"

    draft = mod.score_eng_readiness("# Idea\nTBD details\n")
    assert draft["verdict"] == "draft"
    assert len(draft["actions"]) >= 2


def test_render_acceptance_matrix_envelope() -> None:
    out = mod.handle_tool(
        "render_acceptance_matrix",
        {"text": "Scenario: Export\nGiven analyst\nWhen click export\nThen CSV downloads\n"},
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_acceptance_matrix"
    assert "| 1 | Export |" in out["result"]["markdown"]


def test_create_feature_spec_defaults_warn() -> None:
    res = mod.create_feature_spec("Minimal Feature")
    assert res["readiness"]["verdict"] != "ready_for_build"


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("create_feature_spec", {"title": ""})["ok"] is False
    assert mod.handle_tool("audit_feature_spec", {"markdown": ""})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "score_eng_readiness", "--args", json.dumps({"markdown": _complete_spec()})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["verdict"] == "ready_for_build"
