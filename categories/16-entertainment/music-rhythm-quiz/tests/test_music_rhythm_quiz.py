"""Unit tests for music-rhythm-quiz plugin."""

from __future__ import annotations

import pytest

from src.music_rhythm_quiz import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_study_plan,
    generate_music_quiz,
    grade_quiz_answers,
    handle_tool_call,
    lookup_interval_info,
)


def test_generate_quiz_is_deterministic_and_balanced() -> None:
    q1 = generate_music_quiz(count=8, difficulty="intermediate", seed=42)
    q2 = generate_music_quiz(count=8, difficulty="intermediate", seed=42)
    assert q1 == q2
    assert q1["question_count"] == 8
    topics = [q["topic"] for q in q1["questions"]]
    assert set(topics) == {"intervals", "chords", "modes", "key_signatures"}
    assert all(len(q["options"]) == 4 for q in q1["questions"])
    assert all(q["answer"] in q["options"] for q in q1["questions"])


def test_grade_quiz_answers_by_text_and_index() -> None:
    quiz = generate_music_quiz(count=4, seed=7)
    answers = {
        quiz["questions"][0]["id"]: quiz["questions"][0]["answer"],
        quiz["questions"][1]["id"]: quiz["questions"][1]["options"].index(quiz["questions"][1]["answer"]),
        quiz["questions"][2]["id"]: "wrong-choice",
    }
    graded = grade_quiz_answers(quiz, answers)
    assert graded["score"] == 2
    assert graded["total"] == 4
    assert graded["accuracy"] == 0.5
    assert len(graded["details"]) == 4


def test_build_study_plan_prioritizes_weakest_topic() -> None:
    attempts = [
        {"topic": "intervals", "correct": True},
        {"topic": "intervals", "correct": True},
        {"topic": "intervals", "correct": True},
        {"topic": "modes", "correct": False},
        {"topic": "modes", "correct": False},
        {"topic": "chords", "correct": True},
        {"topic": "chords", "correct": False},
    ]
    plan = build_study_plan(attempts, daily_questions=12)
    assert plan["weakest_topic"] == "modes"
    assert plan["allocation"]["modes"] >= plan["allocation"]["intervals"]


def test_lookup_interval_info_perfect_fifth() -> None:
    info = lookup_interval_info(7, root="D")
    assert info["name"] == "perfect 5th"
    assert info["abbr"] == "P5"
    assert info["target_note"] == "A"


def test_generate_beginner_subset_quiz() -> None:
    quiz = generate_music_quiz(count=3, topics=["chords"], difficulty="beginner", seed=1)
    assert all(q["topic"] == "chords" for q in quiz["questions"])
    assert quiz["question_count"] == 3


def test_quiz_different_seeds_differ() -> None:
    a = generate_music_quiz(count=4, seed=10)
    b = generate_music_quiz(count=4, seed=20)
    assert [q["prompt"] for q in a["questions"]] != [q["prompt"] for q in b["questions"]]


def test_grade_perfect_score() -> None:
    quiz = generate_music_quiz(count=5, seed=99)
    ans = {q["id"]: q["answer"] for q in quiz["questions"]}
    res = grade_quiz_answers(quiz, ans)
    assert res["accuracy"] == 1.0


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-music-rhythm-quiz"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("lookup_interval_info", {"semitones": 4, "root": "C"})
    assert out["target_note"] == "E"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="between 1 and 12"):
        lookup_interval_info(15)
    with pytest.raises(ValueError, match="cannot be empty"):
        build_study_plan([])
    with pytest.raises(ValueError, match="subset"):
        generate_music_quiz(topics=["counterpoint"])
