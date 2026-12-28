"""Tests for onboarding-doc-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import onboarding_doc_kit as mod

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
    assert manifest["id"] == mod.PLUGIN_ID == "superai-onboarding-doc-kit"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: onboarding-doc-kit" in skill
    assert "day1" in skill.lower() and "glossary" in skill.lower()


def test_scaffold_onboarding_doc_scores_a() -> None:
    res = mod.scaffold_onboarding_doc("Core API")
    assert res["audit"]["score"] == 100
    assert res["audit"]["grade"] == "A"
    assert res["milestones"]["valid"] is True
    assert "## Glossary / 术语表" in res["markdown"]


def test_audit_onboarding_doc_flags_missing_and_tbd() -> None:
    res = mod.audit_onboarding_doc("# Welcome\nTBD instructions\n```bash\necho hi\n")
    assert res["score"] < 50
    assert "glossary" in res["missing_sections"]
    assert res["placeholder_count"] == 1
    assert res["unbalanced_fences"] is True


def test_validate_milestones() -> None:
    ok = mod.validate_milestones([
        {"stage": "day1", "title": "Setup", "verify": "pytest ok", "owner": "@b", "hours": 2},
        {"stage": "week1", "title": "First PR", "verify": "merged", "owner": "@b", "hours": 5},
        {"stage": "day30", "title": "Review", "verify": "done", "owner": "@b", "hours": 4},
    ])
    assert ok["valid"] is True
    assert ok["missing_stages"] == []
    assert ok["estimated_hours"] == 11.0

    bad = mod.validate_milestones([{"stage": "day2", "title": "", "verify": "", "owner": ""}])
    assert bad["valid"] is False
    assert len(bad["issues"]) == 4


def test_build_glossary_table_dedupes_and_flags_missing() -> None:
    res = mod.build_glossary_table([
        {"term": "SLO", "en": "Service Level Objective", "zh": "服务等级目标"},
        {"term": "slo", "en": "Service Level Objective", "zh": "服务等级目标"},
        {"term": "API", "en": "Application Programming Interface", "zh": ""},
    ])
    assert res["count"] == 2
    assert res["duplicates"] == ["slo"]
    assert res["missing_bilingual"] == ["API"]


def test_render_setup_checklist() -> None:
    res = mod.render_setup_checklist([
        {"tool": "Python", "version": "3.12", "check": "python --version", "expected": "3.12"},
        {"tool": "Git", "version": "2.40"},
    ])
    assert res["count"] == 2
    assert res["missing_check_commands"] == 1
    assert "`python --version`" in res["markdown"]


def test_handle_tool_envelope_and_errors() -> None:
    out = mod.handle_tool("scaffold_onboarding_doc", {"project": "Hub"})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "scaffold_onboarding_doc"
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("audit_onboarding_doc", {"markdown": ""})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "build_glossary_table", "--args", json.dumps({"entries": [{"term": "ADR", "en": "Arch Decision", "zh": "架构决策"}]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["count"] == 1
