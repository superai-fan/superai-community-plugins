"""Unit tests for superai-ui-copy-glossary."""

from __future__ import annotations

import json
import pytest

from src import (
    DEFAULT_GLOSSARY,
    PLUGIN_ID,
    TOOL_SPEC,
    audit_button_verbs,
    audit_ui_terminology,
    build_glossary_report_md,
    check_bilingual_consistency,
    handle_tool_call,
)
from src.ui_copy_glossary import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-ui-copy-glossary"
    assert [t["name"] for t in TOOL_SPEC] == [
        "audit_ui_terminology",
        "audit_button_verbs",
        "check_bilingual_consistency",
        "build_glossary_report_md",
    ]


def test_audit_ui_terminology_detects_forbidden_terms() -> None:
    strings = {
        "auth": {"cta": "Log in now", "zh": "请先登陆帐号"},
        "clean": "Open Settings",
    }
    res = audit_ui_terminology(strings)
    assert res["compliant"] is False
    found = {f["found"] for f in res["findings"]}
    assert {"Log in", "登陆", "帐号"} <= found


def test_audit_ui_terminology_clean() -> None:
    res = audit_ui_terminology({"a": "Sign in to Workspace", "b": "登录账号"})
    assert res["compliant"] is True
    assert res["score"] == 100


def test_audit_button_verbs() -> None:
    good = audit_button_verbs(["Save draft", "Delete item", "Cancel"])
    assert good["clean"] is True
    assert good["score"] == 100

    bad = audit_button_verbs(["Save.", "OK", "Save.", "Preferences"])
    rules = {i["rule"] for i in bad["issues"]}
    assert bad["clean"] is False
    assert {"trailing-period", "vague-button", "duplicate-button-label"} <= rules


def test_check_bilingual_consistency() -> None:
    ok = check_bilingual_consistency({"a": "Hello, world"}, {"a": "你好，世界"})
    assert ok["aligned"] is True

    bad = check_bilingual_consistency({"a": "Hello，world", "only_en": "Hi"}, {"a": "你好,世界"})
    assert bad["aligned"] is False
    assert bad["missing_in_zh"] == ["only_en"]
    assert len(bad["punctuation_issues"]) == 2


def test_build_glossary_report_md() -> None:
    res = build_glossary_report_md(title="UI Terms")
    assert res["rule_count"] == len(DEFAULT_GLOSSARY)
    assert "# UI Terms" in res["markdown"]
    assert "**Sign in**" in res["markdown"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        audit_ui_terminology({})
    with pytest.raises(ValueError, match="non-empty"):
        audit_button_verbs([])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("build_glossary_report_md", {})
    assert res["rule_count"] == len(DEFAULT_GLOSSARY)
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
