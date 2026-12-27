"""Unit tests for git-bisect-score."""

from __future__ import annotations

import json
import pytest

from src.git_bisect_score import (
    PLUGIN_ID,
    TOOL_SPEC,
    extract_trace_hints,
    handle_tool_call,
    main,
    rank_suspect_commits,
    render_suspect_report,
    suggest_bisect_pivot,
)


TRACE = '''
Traceback (most recent call last):
  File "src/auth/token.py", line 42, in verify_token
    raise KeyError("exp")
'''

COMMITS = [
    {"sha": "c111111111", "title": "docs: fix typo", "files": ["README.md"], "churn": 4},
    {"sha": "c222222222", "title": "refactor: token verify flow", "files": ["src/auth/token.py"], "churn": 140},
    {"sha": "c333333333", "title": "feat: add footer", "files": ["ui/footer.ts"], "churn": 30, "has_tests": True},
    {"sha": "c444444444", "title": "chore: update comments", "files": ["src/utils.py"], "churn": 12, "has_tests": True},
]


def test_extract_trace_hints_parses_files_and_functions():
    hints = extract_trace_hints(TRACE)
    assert "src/auth/token.py" in hints["files"]
    assert "verify_token" in hints["functions"]


def test_rank_suspect_commits_puts_trace_hit_first():
    res = rank_suspect_commits(COMMITS, stack_trace=TRACE, error_keywords=["verify"])
    assert res["top_suspect"] == "c222222222"
    top = res["suspects"][0]
    sigs = {s["signal"] for s in top["signals"]}
    assert "trace_file_hit" in sigs
    assert "missing_tests" in sigs
    assert top["probability_pct"] > 50.0


def test_suggest_bisect_pivot_selects_weighted_midpoint():
    pivot = suggest_bisect_pivot(COMMITS, stack_trace=TRACE)
    assert pivot["pivot_short_sha"] == "c222222222"
    assert pivot["left_probability_pct"] > 0


def test_render_suspect_report_markdown():
    rep = render_suspect_report(COMMITS, stack_trace=TRACE, incident_label="Auth 500 Regression")
    md = rep["markdown"]
    assert "# Auth 500 Regression" in md
    assert "`c222222222`" in md
    assert "Recommended bisect pivot" in md


def test_empty_commits_handled_gracefully():
    assert rank_suspect_commits([])["commit_count"] == 0
    assert suggest_bisect_pivot([])["pivot"] is None


def test_docs_only_commit_scores_lowest():
    res = rank_suspect_commits(COMMITS, stack_trace=TRACE)
    last = res["suspects"][-1]
    assert last["short_sha"] == "c111111111"


def test_validation_errors():
    with pytest.raises(ValueError, match="non-empty 'sha'"):
        rank_suspect_commits([{"title": "no sha"}])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("extract_trace_hints", {"stack_trace": TRACE})
    assert "src/auth/token.py" in res["files"]
    assert PLUGIN_ID == "superai-git-bisect-score"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "extract_trace_hints",
        "rank_suspect_commits",
        "suggest_bisect_pivot",
        "render_suspect_report",
    }
