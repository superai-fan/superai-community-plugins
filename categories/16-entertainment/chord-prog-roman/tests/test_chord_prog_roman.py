"""Unit tests for chord-prog-roman."""

import pytest

from src.chord_prog_roman import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_progression,
    detect_cadences_and_modulations,
    handle_tool_call,
    harmonize_melody,
    suggest_reharmonization,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-chord-prog-roman"
    assert {t["name"] for t in TOOL_SPEC} == {
        "analyze_progression",
        "detect_cadences_and_modulations",
        "harmonize_melody",
        "suggest_reharmonization",
    }


def test_analyze_progression_explicit_key() -> None:
    res = analyze_progression(["Cmaj7", "Am7", "Dm7", "G7", "Cmaj7"], key="C")
    assert res["key"] == "C"
    assert res["diatonic_ratio"] == 1.0
    assert res["roman_progression"] == ["I7", "vi7", "ii7", "V7", "I7"]
    assert res["analysis"][3]["function"] == "dominant"


def test_analyze_progression_auto_detect_and_secondary_dominant() -> None:
    res = analyze_progression(["C", "A7", "Dm", "G7", "C"])
    assert res["key"] == "C"
    assert res["auto_detected"] is True
    assert res["analysis"][1]["secondary_of"] == "ii"
    assert res["analysis"][1]["roman"] == "V7/ii"


def test_detect_cadences_and_named_patterns() -> None:
    res = detect_cadences_and_modulations(["C", "G", "Am", "F", "Dm", "G7", "C"], key="C")
    cad_types = {c["type"] for c in res["cadences"]}
    assert "authentic" in cad_types
    assert "deceptive" in cad_types
    names = {p["name"] for p in res["named_patterns"]}
    assert "Pop I-V-vi-IV axis" in names
    assert "ii-V-I turnaround" in names


def test_detect_modulation_window() -> None:
    chords = ["C", "F", "G7", "C", "G", "C", "D7", "G"]
    res = detect_cadences_and_modulations(chords, key="C", window_size=4)
    assert len(res["modulations"]) >= 1
    assert res["modulations"][0]["to_key"] == "G"


def test_harmonize_melody_dp_coverage() -> None:
    res = harmonize_melody(["E4", "D4", "C4", "B3", "C4"], key="C", group_size=1, use_sevenths=False)
    assert len(res["progression"]) == 5
    assert res["progression"][0] == "C"
    assert res["progression"][-1] == "C"
    assert all(seg["coverage"] == 1.0 for seg in res["segments"])


def test_suggest_reharmonization_techniques() -> None:
    res = suggest_reharmonization(["C", "F", "G7", "C"], key="C")
    techniques = {s["technique"] for s in res["suggestions"]}
    assert "tritone_substitution" in techniques
    assert "modal_interchange" in techniques
    assert "relative_minor_swap" in techniques
    assert any(s["replacement"] == "Db7" for s in res["suggestions"])


def test_dispatch_and_validation_errors() -> None:
    out = handle_tool_call("analyze_progression", {"chords": ["Am", "F", "C", "G"], "key": "Am"})
    assert out["mode"] == "minor"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="non-empty"):
        analyze_progression([])
    with pytest.raises(ValueError, match="Invalid note"):
        harmonize_melody(["Z4"])
