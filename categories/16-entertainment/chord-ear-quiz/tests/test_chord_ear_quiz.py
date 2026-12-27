"""Unit tests for chord-ear-quiz."""

import pytest

from src.chord_ear_quiz import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_quiz,
    grade_quiz,
    handle_tool_call,
    identify_cadence,
    identify_chord_inversion,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-chord-ear-quiz"
    assert {t["name"] for t in TOOL_SPEC} == {
        "generate_quiz",
        "grade_quiz",
        "identify_cadence",
        "identify_chord_inversion",
    }


def test_generate_quiz_deterministic_and_hidden_answers() -> None:
    q1 = generate_quiz(count=8, seed=42, include_answers=True)
    q2 = generate_quiz(count=8, seed=42, include_answers=True)
    assert q1 == q2
    assert q1["count"] == 8
    assert all(len(q["options"]) == 4 and q["answer"] in q["options"] for q in q1["questions"])

    hidden = generate_quiz(count=4, seed=42, include_answers=False)
    assert all("answer" not in q for q in hidden["questions"])


def test_grade_quiz_perfect_and_weak_topics() -> None:
    quiz = generate_quiz(count=4, topics=["cadence", "chord_quality"], seed=7, include_answers=True)
    perfect = grade_quiz([q["answer"] for q in quiz["questions"]], count=4, topics=["cadence", "chord_quality"], seed=7)
    assert perfect["percentage"] == 100.0
    assert perfect["weak_topics"] == []

    wrong_cad = [
        "wrong" if q["topic"] == "cadence" else q["answer"]
        for q in quiz["questions"]
    ]
    partial = grade_quiz(wrong_cad, count=4, topics=["cadence", "chord_quality"], seed=7)
    assert partial["score"] == 2
    assert partial["weak_topics"] == ["cadence"]


def test_identify_cadence_types() -> None:
    assert identify_cadence("C", ["G7", "C"])["cadence"] == "authentic"
    assert identify_cadence("C", ["F", "C"])["cadence"] == "plagal"
    assert identify_cadence("C", ["G", "Am"])["cadence"] == "deceptive"
    assert identify_cadence("C", ["Dm", "G"])["cadence"] == "half"
    assert identify_cadence("C", ["Dm7", "G7", "Cmaj7"])["cadence"] == "ii-V-I authentic"


def test_identify_chord_inversion_triad_and_seventh() -> None:
    r0 = identify_chord_inversion("C")
    assert r0["inversion"] == "root_position" and r0["figured_bass"] == "5/3"

    r1 = identify_chord_inversion("C/E")
    assert r1["inversion"] == "first_inversion" and r1["figured_bass"] == "6"

    r2 = identify_chord_inversion("G7", bass="F")
    assert r2["inversion"] == "third_inversion" and r2["figured_bass"] == "4/2"


def test_identify_non_chord_bass() -> None:
    res = identify_chord_inversion("C", bass="F#")
    assert res["inversion"] == "non_chord_bass"


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unknown topic"):
        generate_quiz(topics=["counterpoint_ultra"])
    with pytest.raises(ValueError, match="Expected"):
        grade_quiz(["authentic"], count=4, seed=42)
    with pytest.raises(ValueError, match="at least 2"):
        identify_cadence("C", ["C"])


def test_handle_tool_call_dispatch() -> None:
    out = handle_tool_call("identify_cadence", {"key": "G", "chords": ["D7", "G"]})
    assert out["cadence"] == "authentic"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
