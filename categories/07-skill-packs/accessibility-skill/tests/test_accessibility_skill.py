"""Tests for accessibility-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import accessibility_skill as mod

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
    assert manifest["id"] == mod.PLUGIN_ID == "superai-accessibility-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: accessibility-skill" in skill
    assert "WCAG 2.2" in skill and "contrast" in skill.lower()


def test_check_contrast_ratio() -> None:
    bw = mod.check_contrast_ratio("#000000", "#ffffff")
    assert bw["ratio"] == 21.0
    assert bw["aaa_normal"] is True

    low = mod.check_contrast_ratio("#999999", "#aaaaaa")
    assert low["aa_normal"] is False
    assert low["aa_large_or_ui"] is False


def test_build_wcag_checklist_levels() -> None:
    aa = mod.build_wcag_checklist("AA")
    aaa = mod.build_wcag_checklist("AAA")
    assert aaa["total_items"] > aa["total_items"]
    assert len(aa["domain_counts"]) == 6


def test_audit_wcag_compliance() -> None:
    chk = mod.build_wcag_checklist("AA")
    full = [{"id": i["id"], "status": "pass"} for i in chk["items"]]
    res = mod.audit_wcag_compliance(full, level="AA")
    assert res["compliant"] is True
    assert res["overall_score"] == 100

    partial = mod.audit_wcag_compliance([{"id": "KB-01", "status": "pass"}], level="AA")
    assert partial["compliant"] is False
    assert partial["overall_score"] < 30


def test_build_remediation_plan() -> None:
    res = mod.build_remediation_plan([
        {"criterion": "RM-02", "title": "Add pause control", "severity": "minor", "owner": "@ui"},
        {"criterion": "KB-02", "title": "Modal focus trap", "severity": "blocker", "owner": "@fe"},
    ])
    assert res["blocker_count"] == 1
    assert res["plan"][0]["criterion"] == "KB-02"
    assert res["plan"][0]["wave"] == "wave_1_now"


def test_render_a11y_report_envelope() -> None:
    chk = mod.build_wcag_checklist("AA")
    full = [{"id": i["id"], "status": "pass"} for i in chk["items"]]
    out = mod.handle_tool("render_a11y_report", {"product": "Checkout UI", "statuses": full})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_a11y_report"
    assert "# WCAG 2.2 (AA) Accessibility Report: Checkout UI" in out["result"]["markdown"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("check_contrast_ratio", {"fg": "red", "bg": "#fff"})["ok"] is False
    assert mod.handle_tool("build_wcag_checklist", {"level": "A"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "check_contrast_ratio", "--args", json.dumps({"fg": "#000", "bg": "#fff"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["ratio"] == 21.0
