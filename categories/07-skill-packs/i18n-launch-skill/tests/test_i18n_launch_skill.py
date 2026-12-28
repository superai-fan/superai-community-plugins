"""Tests for i18n-launch-skill."""

from __future__ import annotations

import json
import pathlib

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_manifest_and_skill_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-i18n-launch-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: i18n-launch-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_locale_formats() -> None:
    good = handle_tool("audit_locale_formats", {
        "locale_aware_dates": True,
        "locale_aware_numbers": True,
        "locale_aware_currency": True,
        "uses_icu_plurals": True,
        "no_string_concat": True,
        "utf8_end_to_end": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_locale_formats", {"locale_aware_currency": False, "uses_icu_plurals": False, "utf8_end_to_end": False})
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 3


def test_audit_ui_expansion_rtl() -> None:
    bad = handle_tool("audit_ui_expansion_rtl", {
        "target_locales": ["en-US", "ar", "ja-JP"],
        "logical_css_props": False,
        "bidi_isolation": False,
        "cjk_font_fallback": False,
        "expansion_buffer_pct": 10,
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert bad["result"]["needs_rtl"] is True and bad["result"]["needs_cjk"] is True
    assert len(bad["result"]["blockers"]) == 3

    good = handle_tool("audit_ui_expansion_rtl", {
        "target_locales": ["de-DE", "ar", "zh-CN"],
        "logical_css_props": True,
        "bidi_isolation": True,
        "cjk_font_fallback": True,
        "expansion_buffer_pct": 35,
        "mirrors_directional_icons": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"


def test_compute_string_expansion() -> None:
    res = handle_tool("compute_string_expansion", {
        "source_text": "Download report now!",
        "max_container_chars": 24,
        "target_locales": ["de-DE", "zh-CN", "ja-JP"],
    })
    assert res["ok"] is True
    assert "de-DE" in res["result"]["overflow_locales"]
    assert "zh-CN" not in res["result"]["overflow_locales"]


def test_audit_legal_and_qa_matrix() -> None:
    good = handle_tool("audit_legal_and_qa_matrix", {
        "pseudo_l10n_passed": True,
        "locales": [{"code": "ja-JP", "translation_coverage_pct": 100.0, "legal_localized": True, "screenshot_qa": True, "native_review": True}],
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_legal_and_qa_matrix", {
        "pseudo_l10n_passed": False,
        "locales": [{"code": "de-DE", "translation_coverage_pct": 92.0, "legal_localized": False}],
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_render_i18n_review() -> None:
    rep = handle_tool("render_i18n_review", {
        "product_name": "SuperCloud",
        "formats": {"locale_aware_dates": True, "locale_aware_numbers": True, "locale_aware_currency": True, "uses_icu_plurals": True, "no_string_concat": True},
        "layout": {"target_locales": ["ar", "zh-CN"], "logical_css_props": True, "bidi_isolation": True, "cjk_font_fallback": True, "expansion_buffer_pct": 35, "mirrors_directional_icons": True},
        "qa_matrix": {"pseudo_l10n_passed": True, "locales": [{"code": "ar", "translation_coverage_pct": 100, "legal_localized": True, "screenshot_qa": True, "native_review": True}]},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("compute_string_expansion", {"source_text": "", "max_container_chars": 10})["ok"] is False
    assert handle_tool("audit_ui_expansion_rtl", {"target_locales": []})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    args = json.dumps({"source_text": "Hello", "max_container_chars": 10, "target_locales": ["zh-CN"]})
    assert main(["--tool", "compute_string_expansion", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["status"] == "READY"
    assert main(["--tool", "compute_string_expansion", "--args", "{bad"]) == 2
