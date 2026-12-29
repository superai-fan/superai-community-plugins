"""Unit tests for quiz-irt-scorer plugin."""

from __future__ import annotations

import pytest

from src.quiz_irt_scorer import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_exam_matrix,
    audit_mcq_distractors,
    compute_cronbach_alpha,
    handle_tool_call,
    render_quiz_qa_markdown,
)


def _sample_matrix() -> list[list[int]]:
    # 8 learners x 5 items: strong learners solve more consistently.
    return [
        [1, 1, 1, 1, 1],
        [1, 1, 1, 1, 0],
        [1, 1, 1, 0, 1],
        [1, 1, 0, 1, 0],
        [1, 0, 1, 0, 0],
        [0, 1, 0, 0, 0],
        [0, 0, 0, 0, 0],
        [0, 0, 0, 0, 0],
    ]


def test_compute_cronbach_alpha_high_reliability() -> None:
    res = compute_cronbach_alpha(_sample_matrix())
    assert res["cronbach_alpha"] >= 0.70
    assert res["reliability_band"] in ("acceptable", "good", "excellent")


def test_analyze_exam_matrix_computes_p_d_and_rpbis() -> None:
    res = analyze_exam_matrix(_sample_matrix(), item_ids=["I1", "I2", "I3", "I4", "I5"])
    assert res["item_count"] == 5
    assert res["learner_count"] == 8
    first = res["items"][0]
    assert first["item_id"] == "I1"
    assert first["difficulty_p"] == 0.625
    assert first["discrimination_d"] > 0.5
    assert first["point_biserial_r"] > 0.5


def test_analyze_flags_too_easy_and_negative_discrimination() -> None:
    bad = [
        [1, 0, 1, 1],
        [1, 0, 1, 1],
        [1, 1, 0, 0],
        [1, 1, 0, 0],
    ]
    res = analyze_exam_matrix(bad)
    by_id = {it["item_id"]: it for it in res["items"]}
    assert "too_easy" in by_id["Q1"]["flags"]
    assert "negative_discrimination" in by_id["Q2"]["flags"]


def test_audit_mcq_distractors_flags_weak_option() -> None:
    responses = ["A", "A", "A", "A", "B", "B", "B", "C", "C", "C"]
    res = audit_mcq_distractors(
        responses=responses,
        correct_option="A",
        options=["A", "B", "C", "D"],
        total_scores=[9, 8, 9, 7, 5, 6, 4, 3, 4, 2],
    )
    assert res["p_value"] == 0.4
    assert res["weak_distractors"] == ["D"]
    opt_a = next(o for o in res["options"] if o["option"] == "A")
    assert opt_a["mean_total_score"] == 8.25


def test_render_quiz_qa_markdown() -> None:
    md = render_quiz_qa_markdown(_sample_matrix(), title="Midterm QA")
    assert "# Midterm QA" in md["markdown"]
    assert "Cronbach's alpha" in md["markdown"]
    assert "| Q1 |" in md["markdown"]


def test_zero_variance_matrix_alpha_is_zero() -> None:
    res = compute_cronbach_alpha([[1, 1], [1, 1], [1, 1]])
    assert res["cronbach_alpha"] == 0.0
    assert res["reliability_band"] == "poor"


def test_handle_tool_call_dispatch() -> None:
    assert PLUGIN_ID == "superai-quiz-irt-scorer"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("compute_cronbach_alpha", {"matrix": _sample_matrix()})
    assert out["item_count"] == 5


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="At least 2 learner"):
        compute_cronbach_alpha([[1, 0]])
    with pytest.raises(ValueError, match="correct_option"):
        audit_mcq_distractors(["A"], "Z", ["A", "B"])
