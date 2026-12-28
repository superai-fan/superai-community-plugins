"""Unit tests for glossary-term-lint plugin."""

from __future__ import annotations

import json

import pytest

from src.glossary_term_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_terminology,
    build_glossary_index,
    check_acronym_expansion,
    handle_tool_call,
    main,
    suggest_preferred_replacements,
)

GLOSSARY = [
    {"en": "denylist", "zh": "拒绝列表", "deprecated": ["blacklist", "黑名单"], "domain": "security", "definition": "Blocked entries."},
    {"en": "TypeScript", "zh": "TypeScript", "deprecated": [], "domain": "dev", "definition": "Typed JavaScript."},
    {"en": "workspace", "zh": "工作区", "deprecated": ["工作空间"], "domain": "ui", "definition": "Project folder."},
]


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-glossary-term-lint"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_terminology",
        "check_acronym_expansion",
        "suggest_preferred_replacements",
        "build_glossary_index",
    }


def test_audit_terminology_clean_document() -> None:
    text = "Configure the denylist in your TypeScript workspace.\n在工作区中维护拒绝列表。"
    res = audit_terminology(text, GLOSSARY)
    assert res["consistent"] is True
    assert res["score"] == 100
    assert res["finding_count"] == 0


def test_audit_terminology_flags_deprecated_and_casing() -> None:
    text = "Add to blacklist and denylist using typescript.\n请在工作空间里配置黑名单。"
    res = audit_terminology(text, GLOSSARY)
    assert res["consistent"] is False
    assert res["deprecated_count"] == 3
    assert res["casing_count"] == 1
    assert len(res["inconsistent_groups"]) == 1


def test_audit_terminology_skips_code_fences() -> None:
    text = "```text\nblacklist typescript\n```\nUse denylist."
    res = audit_terminology(text, GLOSSARY)
    assert res["deprecated_count"] == 0
    assert res["casing_count"] == 0


def test_check_acronym_expansion() -> None:
    text = "Define the Service Level Agreement (SLA) early. Keep MTTR low and use API."
    res = check_acronym_expansion(text, known_expansions={"MTTR": "Mean Time To Recovery"})
    assert res["valid"] is False
    assert "SLA" in res["expanded"]
    unexp = [u["acronym"] for u in res["unexpanded"]]
    assert unexp == ["MTTR"]
    assert res["unexpanded"][0]["suggested_expansion"] == "Mean Time To Recovery"


def test_suggest_preferred_replacements() -> None:
    text = "Legacy blacklist check.\n打开工作空间设置。\n```py\nblacklist = []\n```"
    res = suggest_preferred_replacements(text, GLOSSARY)
    assert res["total_replacements"] == 2
    assert "Legacy denylist check." in res["normalized_text"]
    assert "打开工作区设置。" in res["normalized_text"]
    assert "blacklist = []" in res["normalized_text"]


def test_build_glossary_index_and_validation() -> None:
    bad_glossary = GLOSSARY + [
        {"en": "denylist", "zh": "重复", "deprecated": ["denylist"]},
        {"en": "orphan", "zh": ""},
    ]
    res = build_glossary_index(bad_glossary)
    assert res["valid"] is False
    assert res["issue_count"] == 3
    assert "| **denylist** | 拒绝列表 |" in res["markdown"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("build_glossary_index", {"glossary": GLOSSARY})
    assert out["entry_count"] == 3
