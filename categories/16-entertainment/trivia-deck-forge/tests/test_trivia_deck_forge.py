"""Unit tests for trivia-deck-forge plugin."""

from __future__ import annotations

import pytest

from src.trivia_deck_forge import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_trivia_deck,
    export_quiz_html,
    handle_tool_call,
    schedule_leitner_box,
    schedule_sm2_review,
)


def _sample_deck() -> list[dict]:
    return [
        {"id": "q1", "question": "Capital of Japan?", "options": ["Tokyo", "Seoul", "Osaka", "Kyoto"], "answer_index": 0, "tags": ["geo"]},
        {"id": "q2", "question": "Red Planet?", "options": ["Venus", "Mars", "Jupiter", "Saturn"], "answer_index": 1, "tags": ["space"]},
        {"id": "q3", "type": "cloze", "question": "Water freezes at ___ Celsius.", "answer": "0", "tags": ["science"]},
        {"id": "q4", "type": "qa", "question": "Who wrote Hamlet?", "answer": "Shakespeare", "tags": ["lit"]},
    ]


def test_audit_clean_deck_passes() -> None:
    res = audit_trivia_deck(_sample_deck())
    assert res["valid"] is True
    assert res["card_count"] == 4
    assert res["error_count"] == 0
    assert res["type_counts"]["mcq"] == 2
    assert res["type_counts"]["cloze"] == 1
    assert res["type_counts"]["qa"] == 1


def test_audit_detects_duplicates_bad_index_and_position_bias() -> None:
    bad = [
        {"id": "a", "question": "Q one?", "options": ["Right", "Wrong"], "answer_index": 0},
        {"id": "a", "question": "Q one!", "options": ["Yes", "Yes"], "answer_index": 0},
        {"id": "b", "question": "Q two?", "options": ["A", "B"], "answer_index": 5},
        {"id": "c", "question": "Q three?", "options": ["This is a very long correct answer text", "Short", "Tiny"], "answer_index": 0},
        {"id": "d", "question": "Q four?", "options": ["X", "Y"], "answer_index": 0},
        {"id": "e", "question": "Q five?", "options": ["X", "Y"], "answer_index": 0},
    ]
    res = audit_trivia_deck(bad)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "duplicate_id" in codes
    assert "duplicate_stem" in codes
    assert "duplicate_option" in codes
    assert "invalid_answer_index" in codes
    assert "length_cue_bias" in codes
    assert "answer_position_bias" in codes


def test_sm2_progression_and_lapse() -> None:
    s1 = schedule_sm2_review(quality=5, repetitions=0, interval_days=0, ease_factor=2.5, review_date="2026-06-01")
    assert s1["interval_days"] == 1
    assert s1["repetitions"] == 1
    assert s1["next_due_date"] == "2026-06-02"

    s2 = schedule_sm2_review(quality=4, repetitions=1, interval_days=1, ease_factor=s1["ease_factor"], review_date="2026-06-02")
    assert s2["interval_days"] == 6
    assert s2["repetitions"] == 2

    s3 = schedule_sm2_review(quality=5, repetitions=2, interval_days=6, ease_factor=2.5, review_date="2026-06-08")
    assert s3["interval_days"] == 15
    assert s3["ease_factor"] == 2.6

    lapse = schedule_sm2_review(quality=1, repetitions=4, interval_days=30, ease_factor=2.5, review_date="2026-06-08")
    assert lapse["lapsed"] is True
    assert lapse["repetitions"] == 0
    assert lapse["interval_days"] == 1


def test_sm2_ease_factor_floor() -> None:
    res = schedule_sm2_review(quality=0, repetitions=1, interval_days=1, ease_factor=1.35)
    assert res["ease_factor"] == 1.3


def test_leitner_box_advance_and_reset() -> None:
    adv = schedule_leitner_box(box=2, correct=True, review_date="2026-05-01")
    assert adv["next_box"] == 3
    assert adv["interval_days"] == 4
    assert adv["next_due_date"] == "2026-05-05"

    rst = schedule_leitner_box(box=4, correct=False, review_date="2026-05-01")
    assert rst["next_box"] == 1
    assert rst["interval_days"] == 1


def test_export_quiz_html_zero_cdn_and_escaped() -> None:
    deck = _sample_deck()
    deck[0]["question"] = "Is 1 < 2 & 3 > 2?"
    out = export_quiz_html(deck, title="Demo <Quiz>", include_answers=True, shuffle_seed=12)
    assert out["zero_cdn"] is True
    assert "Demo &lt;Quiz&gt;" in out["html"]
    assert "1 &lt; 2 &amp; 3 &gt; 2?" in out["html"]
    assert "Answer Key" in out["html"]
    assert "cdn." not in out["html"]


def test_export_quiz_html_without_answers() -> None:
    out = export_quiz_html(_sample_deck(), include_answers=False)
    assert "Answer Key" not in out["html"]
    assert out["question_count"] == 4


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-trivia-deck-forge"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("audit_trivia_deck", {"cards": _sample_deck()})
    assert out["valid"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})
    with pytest.raises(ValueError, match="between 0 and 5"):
        schedule_sm2_review(quality=7)
    with pytest.raises(ValueError, match="cannot be empty"):
        audit_trivia_deck([])
