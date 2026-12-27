"""Unit tests for code_review_rubric."""

from __future__ import annotations

import json
import pytest

from src.code_review_rubric import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_rubric_presets,
    format_review_comments,
    handle_tool_call,
    main,
    render_rubric_summary,
    score_pr_rubric,
)

GOOD_SCORES = {
    "correctness": 5,
    "tests": 4.5,
    "readability": 4,
    "security": 5,
    "performance": 4,
    "docs": 4,
}


def test_score_pr_rubric_approve_and_grade() -> None:
    res = score_pr_rubric(GOOD_SCORES, preset="default")
    assert res["verdict"] == "approve"
    assert res["grade"] in {"A", "B"}
    assert res["final_score"] >= 85.0
    assert res["weak_areas"] == []


def test_score_pr_rubric_critical_security_fail() -> None:
    scores = {**GOOD_SCORES, "security": 1}
    res = score_pr_rubric(scores, preset="security")
    assert res["critical_fail"] is True
    assert res["verdict"] == "request_changes"


def test_score_pr_rubric_custom_weights() -> None:
    res = score_pr_rubric({"tests": 5, "docs": 3}, custom_weights={"tests": 3, "docs": 1})
    assert res["preset"] == "custom"
    assert res["final_score"] == 90.0


def test_format_review_comments_sorts_by_severity() -> None:
    res = format_review_comments(
        [
            {"label": "nit", "message": "Rename local var", "location": "a.py:4"},
            {"label": "blocker", "message": "Missing bounds check", "location": "a.py:12", "suggestion": "check len"},
            {"label": "praise", "message": "Clean decomposition"},
        ]
    )
    assert res["blocker_count"] == 1
    assert res["comments"][0]["label"] == "blocker"
    assert res["comments"][-1]["label"] == "praise"
    assert "Suggested: check len" in res["comments"][0]["rendered"]


def test_render_rubric_summary_blocker_overrides_verdict() -> None:
    res = render_rubric_summary(
        GOOD_SCORES,
        comments=[{"label": "blocker", "message": "Add nil guard"}],
        pr_title="feat: parser",
    )
    assert res["verdict"] == "request_changes"
    assert "## Review Rubric Summary: feat: parser" in res["markdown"]
    assert "BLOCKER (must fix)" in res["markdown"]


def test_compare_rubric_presets() -> None:
    res = compare_rubric_presets()
    assert res["preset_count"] == 3
    assert set(res["presets"].keys()) == {"default", "security", "frontend"}


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        score_pr_rubric({})
    with pytest.raises(ValueError, match="Unknown rubric preset"):
        score_pr_rubric(GOOD_SCORES, preset="unknown")
    with pytest.raises(ValueError, match="between 0 and 5"):
        score_pr_rubric({**GOOD_SCORES, "tests": 6})
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-code-review-rubric"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("score_pr_rubric", {"scores": GOOD_SCORES})
    assert out["verdict"] == "approve"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
