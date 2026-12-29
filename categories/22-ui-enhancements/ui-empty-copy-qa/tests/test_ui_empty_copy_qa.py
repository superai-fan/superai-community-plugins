import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_copy_deck,
    check_cta_clarity,
    check_tone_safety,
    handle_tool_call,
    render_copy_card_html,
)
from src.ui_empty_copy_qa import main

GOOD_ENTRY = {
    "id": "search-empty",
    "kind": "empty",
    "title_en": "No matching items",
    "title_zh": "未找到匹配项目",
    "body_en": "No results matched '{query}'. Try clearing filters.",
    "body_zh": "没有与“{query}”匹配的结果，请尝试清除筛选条件。",
    "cta_en": "Reset filters",
    "cta_zh": "重置筛选",
}


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-ui-empty-copy-qa"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_copy_deck",
        "check_cta_clarity",
        "check_tone_safety",
        "render_copy_card_html",
    }


def test_audit_copy_deck_clean():
    res = audit_copy_deck([GOOD_ENTRY])
    assert res["summary"]["passed"] is True
    assert res["summary"]["errors"] == 0
    assert res["summary"]["warnings"] == 0
    assert res["summary"]["score"] == 100.0


def test_audit_copy_deck_catches_issues():
    bad = {
        "id": "bad-404",
        "title_en": "You failed to load {page}",
        "title_zh": "",
        "body_en": "Fatal exception happened, lorem ipsum text.",
        "body_zh": "未知系统崩溃",
        "cta_en": "OK",
        "cta_zh": "",
    }
    res = audit_copy_deck([bad])
    rules = {i["rule"] for i in res["issues"]}
    assert "missing-title_zh" in rules
    assert "cta-vague-en" in rules
    assert "cta-bilingual-mismatch" in rules
    assert "blame-en" in rules
    assert "jargon-en" in rules
    assert "placeholder-leak" in rules
    assert "jargon-zh" in rules
    assert "variable-token-mismatch" in rules
    assert res["summary"]["passed"] is False


def test_check_cta_clarity():
    assert check_cta_clarity("Create project", "创建项目")["clear"] is True
    bad = check_cta_clarity("OK", "确定")
    assert bad["clear"] is False
    assert len(bad["issues"]) == 2


def test_check_tone_safety():
    assert check_tone_safety("Please try again in a moment.")["safe"] is True
    bad = check_tone_safety("Null pointer in traceback")
    assert bad["safe"] is False


def test_render_copy_card_html_zero_cdn():
    res = render_copy_card_html(GOOD_ENTRY)
    assert res["passed"] is True
    assert "No matching items" in res["html"]
    assert "未找到匹配项目" in res["html"]
    assert "https://" not in res["html"]
    assert "<script" not in res["html"].lower()


def test_handle_tool_call_and_errors():
    out = handle_tool_call("check_tone_safety", {"text": "All good"})
    assert out["safe"] is True

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    with pytest.raises(ValueError, match="must be a list"):
        audit_copy_deck("bad")  # type: ignore[arg-type]


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "audit_copy_deck",
        "--args",
        json.dumps({"entries": [GOOD_ENTRY]}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["summary"]["passed"] is True
