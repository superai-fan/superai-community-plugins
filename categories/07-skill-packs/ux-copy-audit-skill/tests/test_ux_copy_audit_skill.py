"""Tests for ux-copy-audit-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import ux_copy_audit_skill as mod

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
    assert manifest["id"] == mod.PLUGIN_ID == "superai-ux-copy-audit-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: ux-copy-audit-skill" in skill
    assert "accessibility" in skill.lower() and "CTA" in skill


def test_audit_microcopy_clean_and_issues() -> None:
    clean = mod.audit_microcopy([
        {"id": "btn_save", "kind": "cta", "text": "Save changes", "locale": "en"},
        {"id": "err_email", "kind": "error", "text": "Enter a valid email address and try again.", "locale": "en"},
    ])
    assert clean["overall_score"] == 100
    assert clean["findings"] == []

    bad = mod.audit_microcopy([
        {"id": "err_1", "kind": "error", "text": "Error 500: You failed due to null exception.", "locale": "en"},
        {"id": "btn_1", "kind": "cta", "text": "Click here.", "locale": "en"},
        {"id": "emp_1", "kind": "empty", "text": "No data", "locale": "en"},
    ])
    rules = {f["rule"] for f in bad["findings"]}
    assert "technical_jargon" in rules
    assert "blaming_tone" in rules
    assert "vague_cta" in rules
    assert "empty_state_no_guidance" in rules
    assert "error_lacks_recovery" in rules


def test_audit_microcopy_zh_length_budget() -> None:
    res = mod.audit_microcopy([
        {"id": "zh_btn", "kind": "cta", "text": "立即保存当前全部设置并发布上线版本", "locale": "zh"},
    ])
    assert any(f["rule"] == "exceeds_length_budget" for f in res["findings"])


def test_check_tone_consistency() -> None:
    mixed = mod.check_tone_consistency([
        {"id": "b1", "kind": "cta", "text": "Save Changes", "locale": "en"},
        {"id": "b2", "kind": "cta", "text": "Create project", "locale": "en"},
        {"id": "t1", "kind": "label", "text": "Awesome!", "locale": "en"},
        {"id": "t2", "kind": "label", "text": "WARNING", "locale": "en"},
    ])
    assert mixed["consistent"] is False
    rules = {i["rule"] for i in mixed["issues"]}
    assert "mixed_cta_casing" in rules
    assert "all_caps_shouting" in rules


def test_check_a11y_wording() -> None:
    res = mod.check_a11y_wording([
        {"id": "h1", "kind": "label", "text": "Click the red button on the left."},
        {"id": "l1", "kind": "label", "text": "Learn more"},
        {"id": "d1", "kind": "cta", "text": "Delete"},
    ])
    assert res["accessible"] is False
    rules = {f["rule"] for f in res["findings"]}
    assert "color_only_cue" in rules
    assert "directional_cue" in rules
    assert "generic_link_label" in rules
    assert "ambiguous_destructive_cta" in rules


def test_suggest_rewrites_bilingual() -> None:
    res = mod.suggest_rewrites([
        {"id": "b1", "kind": "cta", "text": "Submit"},
        {"id": "e1", "kind": "empty", "text": "暂无数据"},
    ])
    assert res["suggestion_count"] == 2
    assert res["suggestions"][0]["suggestion_en"]
    assert res["suggestions"][1]["suggestion_zh"]


def test_render_copy_audit_report_envelope() -> None:
    out = mod.handle_tool(
        "render_copy_audit_report",
        {
            "title": "Settings Page Copy Audit",
            "entries": [
                {"id": "b1", "kind": "cta", "text": "Click here"},
                {"id": "e1", "kind": "error", "text": "Something went wrong"},
            ],
        },
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_copy_audit_report"
    assert "# Settings Page Copy Audit" in out["result"]["markdown"]
    assert "## Bilingual Rewrite Suggestions" in out["result"]["markdown"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("audit_microcopy", {"entries": []})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "suggest_rewrites", "--args", json.dumps({"entries": [{"id": "c", "kind": "cta", "text": "Click here"}]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["suggestion_count"] == 1
