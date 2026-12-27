"""Unit tests for chord-scale-map."""

import pytest

from src.chord_scale_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_avoid_notes,
    build_scale,
    find_shared_scales,
    handle_tool_call,
    match_scales_for_chord,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-chord-scale-map"
    assert {t["name"] for t in TOOL_SPEC} == {
        "match_scales_for_chord",
        "build_scale",
        "find_shared_scales",
        "analyze_avoid_notes",
    }


def test_match_scales_for_cmaj7_and_dm7() -> None:
    cmaj7 = match_scales_for_chord("Cmaj7")
    modes = {s["mode"] for s in cmaj7["scales"]}
    assert "lydian" in modes
    assert "ionian" in modes
    by_mode = {s["mode"]: s for s in cmaj7["scales"]}
    assert "F" in by_mode["ionian"]["avoid_notes"]
    assert by_mode["lydian"]["avoid_notes"] == []

    dm7 = match_scales_for_chord("Dm7")
    d_modes = {s["mode"] for s in dm7["scales"]}
    assert "dorian" in d_modes


def test_match_scales_for_altered_dominant() -> None:
    res = match_scales_for_chord("G7alt")
    assert any(s["mode"] == "altered" for s in res["scales"])


def test_build_scale_d_dorian_and_diatonic_triads() -> None:
    res = build_scale("D", "dorian")
    assert res["notes"] == ["D", "E", "F", "G", "A", "B", "C"]
    chords = [d["chord"] for d in res["diatonic_triads"]]
    assert chords == ["Dm", "Em", "F", "G", "Am", "Bdim", "C"]


def test_find_shared_scales_ii_v_i() -> None:
    res = find_shared_scales(["Dm7", "G7", "Cmaj7"])
    names = {s["scale"] for s in res["shared_scales"]}
    assert "C ionian" in names
    assert "A aeolian" in names


def test_analyze_avoid_notes_cmaj7() -> None:
    res = analyze_avoid_notes("Cmaj7", ["C", "D", "E", "F", "G", "A", "B"])
    assert set(res["chord_tones"]) == {"C", "E", "G", "B"}
    assert "F" in res["avoid_notes"]
    assert "D" in res["available_tensions"]


def test_flat_spelling_for_flat_roots() -> None:
    res = build_scale("Bb", "mixolydian", prefer_flats=True)
    assert res["notes"] == ["Bb", "C", "D", "Eb", "F", "G", "Ab"]


def test_dispatch_and_validation_errors() -> None:
    out = handle_tool_call("build_scale", {"root": "C", "scale": "major_pentatonic"})
    assert out["notes"] == ["C", "D", "E", "G", "A"]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="Unknown scale"):
        build_scale("C", "hyper_super_mode")
    with pytest.raises(ValueError, match="non-empty"):
        find_shared_scales([])
