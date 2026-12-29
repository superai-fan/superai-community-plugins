"""Unit tests for py-match-audit."""

from __future__ import annotations

import json
import pytest

from src.py_match_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_branches,
    handle_tool_call,
    inspect_match_blocks,
    main,
    render_branch_report,
    score_branch_clarity,
)


CLEAN_SRC = '''
def classify(code):
    match code:
        case 200:
            return "ok"
        case 404:
            return "missing"
        case _:
            return "other"
'''

BAD_SRC = '''
def messy(val, flag):
    if val == 1:
        return "one"
    elif val == 1:
        return "dup"
    elif True:
        return "const"

    match val:
        case 1:
            return "a"
        case 1:
            return "dup_match"
        case _:
            return "fallback"
        case 2:
            return "dead"

def deep(a1, a2, a3, a4):
    if a1:
        if a2:
            if a3:
                if a4:
                    return 1
    return 0
'''


def test_clean_match_passes_all_checks():
    res = audit_branches(CLEAN_SRC, filename="clean.py")
    assert res["passed"] is True
    assert res["finding_count"] == 0
    assert res["match_block_count"] == 1


def test_inspect_match_blocks_reports_metadata():
    info = inspect_match_blocks(CLEAN_SRC, filename="clean.py")
    assert info["match_block_count"] == 1
    blk = info["blocks"][0]
    assert blk["case_count"] == 3
    assert blk["has_wildcard"] is True


def test_audit_catches_duplicates_constant_unreachable_and_nesting():
    res = audit_branches(BAD_SRC, filename="bad.py", max_nesting=3)
    assert res["passed"] is False
    rules = {f["rule"] for f in res["findings"]}
    assert {
        "duplicate_condition",
        "constant_condition",
        "duplicate_match_case",
        "unreachable_case_after_wildcard",
        "deep_branch_nesting",
    }.issubset(rules)


def test_missing_wildcard_flagged():
    src = """
def route(cmd):
    match cmd:
        case "start":
            return 1
        case "stop":
            return 2
"""
    res = audit_branches(src)
    assert any(f["rule"] == "missing_wildcard_case" for f in res["findings"])


def test_score_branch_clarity_ranks_clean_above_bad():
    c = score_branch_clarity(CLEAN_SRC)
    b = score_branch_clarity(BAD_SRC)
    assert c["clarity_score"] == 100.0
    assert c["grade"] == "A"
    assert b["clarity_score"] < c["clarity_score"]


def test_render_branch_report_markdown():
    rep = render_branch_report(BAD_SRC, filename="bad.py")
    md = rep["markdown"]
    assert "# Branch & Match Audit: bad.py" in md
    assert "unreachable_case_after_wildcard" in md


def test_validation_errors():
    with pytest.raises(ValueError, match="Syntax error"):
        audit_branches("match val:\n    case\n")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("score_branch_clarity", {"source": CLEAN_SRC})
    assert res["grade"] == "A"
    assert PLUGIN_ID == "superai-py-match-audit"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "audit_branches",
        "inspect_match_blocks",
        "score_branch_clarity",
        "render_branch_report",
    }
