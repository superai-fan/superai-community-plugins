"""Tests for plugin-onboard-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_onboard_lint as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

GOOD_SUB = {
    "slug": "catalog-diff-qa",
    "category": "插件市场与管理",
    "execution_mode": "local_bridge",
    "intent_tags": ["registry", "catalog", "manifest", "diff", "注册表", "清单"],
    "summary_en": "Offline marketplace registry diff checker.",
    "manifest_valid": True,
    "mit_license": True,
    "readme_bilingual": True,
    "test_count": 8,
    "effective_loc": 290,
    "red_findings": 0,
    "zero_network": True,
}


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-plugin-onboard-lint"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_check_slug_conventions() -> None:
    assert mod.check_slug_conventions("valid-plugin-id", existing_slugs=["other-one"])["valid"] is True
    assert mod.check_slug_conventions("superai-dup", existing_slugs=["superai-dup"])["valid"] is False
    assert mod.check_slug_conventions("Bad_Slug")["valid"] is False
    assert mod.check_slug_conventions("test")["valid"] is False


def test_check_category_fit() -> None:
    ok = mod.check_category_fit("插件市场与管理", ["registry", "catalog", "manifest", "市场"])
    assert ok["good_fit"] is True

    bad = mod.check_category_fit("视觉与多模态", ["rbac", "firewall", "security", "iam", "安全"])
    assert bad["good_fit"] is False
    assert bad["best_match_category"] == "安全与权限"


def test_run_preflight_checklist_and_note() -> None:
    fast = mod.run_preflight_checklist(GOOD_SUB, existing_slugs=["existing-one"])
    assert fast["disposition"] == "fast_track"
    assert fast["blockers"] == []

    note = mod.generate_reviewer_note(GOOD_SUB)
    assert "**`fast_track`**" in note["markdown"]

    bad_sub = dict(GOOD_SUB, slug="bad", red_findings=1, test_count=2)
    blocked = mod.run_preflight_checklist(bad_sub)
    assert blocked["disposition"] == "return_to_author"
    assert "zero_red" in blocked["blockers"]
    assert "tests_ge_8" in blocked["blockers"]


def test_batch_preflight_screen_catches_dup_slug() -> None:
    dup = dict(GOOD_SUB)
    res = mod.batch_preflight_screen([GOOD_SUB, dup])
    assert res["total"] == 2
    assert res["summary"]["fast_track"] == 1
    assert res["summary"]["return_to_author"] == 1


def test_skill_mode_requires_skill_md() -> None:
    sub = dict(GOOD_SUB, execution_mode="skill_md", has_skill_md=False)
    res = mod.run_preflight_checklist(sub)
    assert "skill_md_if_required" in res["blockers"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("check_slug_conventions", {"slug": "good-tool"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "check_slug_conventions"

    assert mod.handle_tool("run_preflight_checklist", {"submission": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "check_slug_conventions", "--args", json.dumps({"slug": "clean-tool"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["valid"] is True

    assert mod.main(["--tool", "check_slug_conventions", "--args", "{bad"]) == 2
