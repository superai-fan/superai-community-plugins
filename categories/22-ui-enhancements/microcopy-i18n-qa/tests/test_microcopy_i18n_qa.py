"""Unit tests for superai-microcopy-i18n-qa."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_expansion_risk,
    check_placeholder_parity,
    check_plural_coverage,
    diff_locale_keys,
    handle_tool_call,
)
from src.microcopy_i18n_qa import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-microcopy-i18n-qa"
    assert [t["name"] for t in TOOL_SPEC] == [
        "diff_locale_keys",
        "check_placeholder_parity",
        "audit_expansion_risk",
        "check_plural_coverage",
    ]


def test_diff_locale_keys_missing_orphan_empty_untranslated() -> None:
    base = {"nav": {"home": "Home", "settings": "Settings"}, "cta": {"save": "Save"}, "hint": "Keep it short"}
    targets = {
        "zh": {"nav": {"home": "首页", "settings": "Settings"}, "cta": {"save": "   "}, "legacy": "旧文案"},
    }
    res = diff_locale_keys(base, targets)
    assert res["all_aligned"] is False
    zh = res["locales"]["zh"]
    assert zh["missing_keys"] == ["hint"]
    assert zh["orphan_keys"] == ["legacy"]
    assert zh["empty_values"] == ["cta.save"]
    assert zh["possible_untranslated"] == ["nav.settings"]


def test_check_placeholder_parity() -> None:
    base = {
        "ok": "Hello {name}",
        "bad_var": "Hi {{user}}, you have {count} alerts",
        "bad_tag": "Click <strong>here</strong> to continue",
        "bad_fmt": "Loaded %d items",
    }
    target = {
        "ok": "你好 {name}",
        "bad_var": "你好 {{usr}}，共 {count} 条",
        "bad_tag": "点击这里继续",
        "bad_fmt": "已加载 %s 项",
    }
    res = check_placeholder_parity(base, target)
    assert res["valid"] is False
    assert res["mismatch_count"] == 3
    keys = {m["key"] for m in res["mismatches"]}
    assert keys == {"bad_var", "bad_tag", "bad_fmt"}


def test_check_placeholder_parity_clean() -> None:
    res = check_placeholder_parity(
        {"msg": "Welcome {name}!"},
        {"msg": "欢迎 {name}！"},
    )
    assert res["valid"] is True
    assert res["mismatch_count"] == 0


def test_audit_expansion_risk_german_and_cjk() -> None:
    base = {"btn": "Save", "desc": "Click to apply changes"}
    targets = {
        "de": {"btn": "Einstellungen speichern", "desc": "Klicken Sie hier zum Speichern"},
        "zh": {"btn": "保存", "desc": "点击应用更改"},
    }
    res = audit_expansion_risk(base, targets, threshold_ratio=1.35)
    assert res["has_risk"] is True
    assert any(i["locale"] == "de" and i["key"] == "btn" and i["short_control_risk"] for i in res["flagged_items"])
    assert res["locales"]["zh"]["flagged_count"] == 0


def test_check_plural_coverage_cldr() -> None:
    ru_res = check_plural_coverage("ru-RU", {"files": {"one": "1 файл", "other": "{n} файлов"}})
    assert ru_res["valid"] is False
    assert ru_res["gaps"][0]["missing"] == ["few", "many"]

    zh_res = check_plural_coverage("zh-CN", {"files": {"other": "{n} 个文件"}})
    assert zh_res["valid"] is True

    underscore_res = check_plural_coverage("en", {"msg_one": "1 msg"})
    assert underscore_res["valid"] is False
    assert underscore_res["gaps"][0]["missing"] == ["other"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        diff_locale_keys({"a": "1"}, {})
    with pytest.raises(ValueError, match="non-empty"):
        check_plural_coverage("  ", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("check_plural_coverage", {"locale": "zh", "bundle": {"n": {"other": "{c}"}}})
    assert res["valid"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
