"""Tests for i18n-plural-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import i18n_plural_lint as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-i18n-plural-lint"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_icu_nested_plural_and_select() -> None:
    msg = "{gender, select, female {{count, plural, =0 {She has no files} one {She has # file} other {She has # files}}} other {{count, plural, other {They have # files}}}}"
    res = mod.parse_icu_message(msg)
    assert res["valid"] is True
    assert res["placeholders"] == ["count", "gender"]
    assert len(res["blocks"]) == 3


def test_validate_icu_missing_other_and_cldr_categories() -> None:
    bad = "{count, plural, one {# item}}"
    res = mod.validate_icu_message(bad, locale="en")
    assert res["valid"] is False
    assert any(i["code"] == "MISSING_OTHER_BRANCH" for i in res["issues"])

    ru = "{count, plural, one {# файл} other {# файлов}}"
    ru_res = mod.validate_icu_message(ru, locale="ru")
    assert ru_res["valid"] is True
    assert any(i["code"] == "MISSING_CLDR_CATEGORY" for i in ru_res["issues"])

    zh_extra = "{count, plural, one {# 个} other {# 个}}"
    zh_res = mod.validate_icu_message(zh_extra, locale="zh")
    assert any(i["code"] == "UNUSED_PLURAL_CATEGORY" for i in zh_res["issues"])


def test_compare_locale_catalog_mismatches() -> None:
    src = {
        "welcome": "Hello {name}",
        "items": "{count, plural, one {# item} other {# items}}",
        "only_en": "Save",
    }
    tgt = {
        "welcome": "你好 {user}",
        "items": "{count, plural, other {# 个项目}}",
        "extra_zh": "取消",
    }
    diff = mod.compare_locale_catalog(src, tgt, source_locale="en", target_locale="zh")
    assert diff["in_sync"] is False
    assert diff["missing_keys"] == ["only_en"]
    assert diff["extra_keys"] == ["extra_zh"]
    assert diff["placeholder_mismatches"][0]["key"] == "welcome"


def test_render_icu_preview_exact_and_plural() -> None:
    msg = "{count, plural, =0 {No messages} one {# message from {sender}} other {# messages from {sender}}}"
    assert mod.render_icu_preview(msg, {"count": 0, "sender": "Alice"})["rendered"] == "No messages"
    assert mod.render_icu_preview(msg, {"count": 1, "sender": "Alice"})["rendered"] == "1 message from Alice"
    assert mod.render_icu_preview(msg, {"count": 5, "sender": "Bob"})["rendered"] == "5 messages from Bob"


def test_audit_expansion_risk() -> None:
    cat = {"btn_save": "Save", "long_banner": "Please confirm your account settings"}
    res = mod.audit_expansion_risk(cat, target_locale="de", max_chars=40)
    assert res["expansion_factor"] == 1.35
    assert res["at_risk_count"] == 1


def test_syntax_error_unbalanced_braces() -> None:
    assert mod.parse_icu_message("Hello {name")["valid"] is False
    assert mod.parse_icu_message("Hello }")["valid"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("render_icu_preview", {"message": "{broken"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"message": "{count, plural, one {# day} other {# days}}", "values": {"count": 2}})
    assert mod.main(["--tool", "render_icu_preview", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["rendered"] == "2 days"
