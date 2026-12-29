"""Unit tests for superai-ux-copy-read-qa."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_ui_strings,
    check_casing_consistency,
    compute_readability_grade,
    handle_tool_call,
    suggest_plain_language,
)
from src.ux_copy_read_qa import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-ux-copy-read-qa"
    assert [t["name"] for t in TOOL_SPEC] == [
        "audit_ui_strings",
        "check_casing_consistency",
        "compute_readability_grade",
        "suggest_plain_language",
    ]


def test_audit_ui_strings_clean() -> None:
    items = [
        {"id": "b1", "text": "Save draft", "kind": "button"},
        {"id": "b2", "text": "Delete draft", "kind": "button"},
        {"id": "h1", "text": "Your changes stay local until you publish.", "kind": "body"},
    ]
    res = audit_ui_strings(items)
    assert res["healthy"] is True
    assert res["score"] == 100


def test_audit_ui_strings_flags_issues() -> None:
    items = [
        {"id": "b1", "text": "Click here", "kind": "button"},
        {"id": "b2", "text": "Save Item", "kind": "button"},
        {"id": "b3", "text": "Create item", "kind": "button"},
        {"id": "t1", "text": "The file was deleted!! Please utilize undo.", "kind": "body"},
    ]
    res = audit_ui_strings(items)
    rules = {i["rule"] for i in res["issues"]}
    assert res["healthy"] is False
    assert {"ambiguous-button", "passive-voice", "jargon-detected", "exclamation-overuse", "inconsistent-casing"} <= rules


def test_check_casing_consistency() -> None:
    ok = check_casing_consistency(["Save draft", "Publish post", "Archive note"])
    assert ok["consistent"] is True
    assert ok["dominant_style"] == "sentence_case"

    mixed = check_casing_consistency(["Save draft", "Publish Post", "DELETE ALL"])
    assert mixed["consistent"] is False
    assert len(mixed["outliers"]) >= 1


def test_compute_readability_grade_en_and_cjk() -> None:
    en = compute_readability_grade("Save your work often. Short tips help users act fast.")
    assert en["flesch_reading_ease"] is not None
    assert en["clear_for_ui"] is True

    zh = compute_readability_grade("请及时保存更改。简短提示更易阅读。")
    assert zh["cjk_char_count"] > 0
    assert zh["clear_for_ui"] is True


def test_suggest_plain_language() -> None:
    res = suggest_plain_language("Utilize this menu to authenticate prior to commencing.")
    assert res["replacement_count"] >= 3
    assert "Use" in res["suggested"]
    assert "sign in" in res["suggested"]
    assert "before" in res["suggested"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        audit_ui_strings([])
    with pytest.raises(ValueError, match="non-empty"):
        check_casing_consistency([])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("suggest_plain_language", {"text": "Terminate task"})
    assert res["suggested"] == "Stop task"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
