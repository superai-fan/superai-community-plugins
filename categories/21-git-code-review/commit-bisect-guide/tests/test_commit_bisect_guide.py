"""Unit tests for commit_bisect_guide."""

from __future__ import annotations

import json
import pytest

from src.commit_bisect_guide import (
    PLUGIN_ID,
    TOOL_SPEC,
    advance_bisect_session,
    create_bisect_session,
    handle_tool_call,
    main,
    plan_bisect_strategy,
    rank_suspect_commits,
)

LINEAR_HISTORY = [
    {"sha": "c0", "parents": [], "subject": "init", "files": ["app.py"]},
    {"sha": "c1", "parents": ["c0"], "subject": "docs: add readme", "files": ["README.md"], "lines_changed": 15},
    {"sha": "c2", "parents": ["c1"], "subject": "refactor auth token validator", "files": ["src/auth/token.py"], "lines_changed": 120},
    {"sha": "c3", "parents": ["c2"], "subject": "style: format ui", "files": ["src/ui/panel.py"], "lines_changed": 25},
    {"sha": "c4", "parents": ["c3"], "subject": "build: bump dep", "files": ["pyproject.toml"], "lines_changed": 4, "testable": False},
    {"sha": "c5", "parents": ["c4"], "subject": "test: adjust fixture", "files": ["tests/test_ui.py"], "lines_changed": 30},
    {"sha": "c6", "parents": ["c5"], "subject": "fix: typo in log", "files": ["src/log.py"], "lines_changed": 2},
]


def test_rank_suspect_commits_with_stack_trace() -> None:
    res = rank_suspect_commits(
        commits=LINEAR_HISTORY,
        stack_trace='Traceback:\n  File "src/auth/token.py", line 88, in verify\nTokenExpiredError',
        error_keywords=["token"],
        failing_tests=["test_auth_token_refresh"],
        good="c0",
        bad="c6",
    )
    assert res["top_suspect"] == "c2"
    assert res["suspects"][0]["confidence"] == 1.0
    assert res["suspects"][0]["evidence"]


def test_plan_bisect_strategy_skip_aware() -> None:
    plan = plan_bisect_strategy(
        commits=LINEAR_HISTORY,
        good="c0",
        bad="c6",
        skip_shas=["c3"],
        seconds_per_test=20.0,
    )
    assert plan["total_commits_in_range"] == 6
    assert plan["testable_commits"] == 4
    assert "c3" in plan["skipped_or_untestable"]
    assert "c4" in plan["skipped_or_untestable"]
    assert plan["recommended_first_commit"] not in {"c3", "c4"}
    assert plan["worst_case_steps"] == 2
    assert "git bisect start" in plan["suggested_commands"]


def test_first_parent_dag_bisect_plan() -> None:
    dag = [
        {"sha": "m0", "parents": [], "subject": "base"},
        {"sha": "f1", "parents": ["m0"], "subject": "branch work 1"},
        {"sha": "f2", "parents": ["f1"], "subject": "branch work 2"},
        {"sha": "m1", "parents": ["m0", "f2"], "subject": "merge feature"},
        {"sha": "m2", "parents": ["m1"], "subject": "follow up"},
    ]
    full_plan = plan_bisect_strategy(dag, good="m0", bad="m2", first_parent_only=False)
    fp_plan = plan_bisect_strategy(dag, good="m0", bad="m2", first_parent_only=True)
    assert full_plan["total_commits_in_range"] == 4
    assert fp_plan["total_commits_in_range"] == 2
    assert fp_plan["candidates"] == ["m1", "m2"]


def test_interactive_bisect_finds_culprit() -> None:
    session = create_bisect_session(LINEAR_HISTORY, good="c0", bad="c6")
    assert session["status"] == "active"
    assert session["current"] is not None

    culprit_target = "c2"
    order = {sha: i for i, sha in enumerate(session["candidates"])}
    steps = 0
    while session["status"] == "active":
        pick = session["current"]
        verdict = "bad" if order[pick] >= order[culprit_target] else "good"
        session = advance_bisect_session(session, verdict=verdict)
        steps += 1
        assert steps <= 5

    assert session["status"] == "found"
    assert session["culprit"] == culprit_target


def test_bisect_skip_all_becomes_ambiguous() -> None:
    small = [
        {"sha": "a0", "parents": []},
        {"sha": "a1", "parents": ["a0"]},
        {"sha": "a2", "parents": ["a1"]},
    ]
    session = create_bisect_session(small, good="a0", bad="a2")
    s1 = advance_bisect_session(session, verdict="skip")
    assert s1["status"] == "active"
    s2 = advance_bisect_session(s1, verdict="skip")
    assert s2["status"] == "ambiguous"
    assert s2["current"] is None


def test_bisect_reset_action() -> None:
    session = create_bisect_session(LINEAR_HISTORY, good="c0", bad="c6")
    reset = advance_bisect_session(session, verdict="reset")
    assert reset["status"] == "reset"
    assert reset["current"] is None


def test_invalid_dag_and_verdicts() -> None:
    with pytest.raises(ValueError, match="not an ancestor"):
        plan_bisect_strategy(LINEAR_HISTORY, good="c5", bad="c2")
    with pytest.raises(ValueError, match="distinct"):
        plan_bisect_strategy(LINEAR_HISTORY, good="c2", bad="c2")
    session = create_bisect_session(LINEAR_HISTORY, good="c0", bad="c6")
    with pytest.raises(ValueError, match="Unsupported verdict"):
        advance_bisect_session(session, verdict="maybe")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-commit-bisect-guide"
    assert len(TOOL_SPEC) == 4

    out = handle_tool_call(
        "plan_bisect_strategy",
        {"commits": LINEAR_HISTORY, "good": "c0", "bad": "c6"},
    )
    assert out["total_commits_in_range"] == 6

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
