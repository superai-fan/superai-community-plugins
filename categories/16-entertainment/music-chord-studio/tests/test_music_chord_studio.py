"""Unit tests for music-chord-studio plugin."""

from __future__ import annotations

import pytest

from src.music_chord_studio import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_scale_mode,
    handle_tool_call,
    parse_chord_symbol,
    score_voice_leading,
    transpose_progression,
)


def test_parse_major_and_extended_chords() -> None:
    cmaj7 = parse_chord_symbol("Cmaj7", octave=4, key="C")
    assert cmaj7["quality"] == "major7"
    assert cmaj7["notes"] == ["C", "E", "G", "B"]
    assert cmaj7["midi_notes"] == [60, 64, 67, 71]
    assert cmaj7["roman_numeral"] == "Imaj7"
    assert cmaj7["function"] == "tonic"

    dom = parse_chord_symbol("G7", key="C")
    assert dom["function"] == "dominant"
    assert dom["roman_numeral"] == "V7"


def test_parse_slash_chord_and_modifiers() -> None:
    slash = parse_chord_symbol("F#m7b5/C", key="G")
    assert slash["root"] == "F#"
    assert slash["bass"] == "C"
    assert slash["is_slash_chord"] is True
    assert slash["quality"] == "half_diminished7"
    assert "ø7" in slash["roman_numeral"]

    alt = parse_chord_symbol("Dbadd9", prefer_flats=True)
    assert alt["notes"] == ["Db", "F", "Ab", "Eb"]
    assert alt["intervals"] == [0, 4, 7, 14]


def test_generate_major_and_dorian_modes() -> None:
    c_maj = generate_scale_mode("C", "major")
    assert c_maj["notes"] == ["C", "D", "E", "F", "G", "A", "B"]
    assert [t["symbol"] for t in c_maj["diatonic_triads"]] == ["C", "Dm", "Em", "F", "G", "Am", "Bdim"]
    assert len(c_maj["suggested_progressions"]) >= 3

    d_dor = generate_scale_mode("D", "dorian")
    assert d_dor["notes"] == ["D", "E", "F", "G", "A", "B", "C"]
    assert d_dor["diatonic_triads"][0]["symbol"] == "Dm"
    assert d_dor["diatonic_triads"][3]["symbol"] == "G"


def test_generate_pentatonic_and_blues_scales() -> None:
    blues = generate_scale_mode("A", "blues")
    assert blues["notes"] == ["A", "C", "D", "D#", "E", "G"]
    assert blues["diatonic_triads"] == []


def test_transpose_by_semitones_and_keys() -> None:
    by_semi = transpose_progression(chords=["C", "Am", "F/C", "G7"], semitones=2)
    assert by_semi["transposed_chords"] == ["D", "Bm", "G/D", "A7"]

    by_key = transpose_progression(chords=["Cmaj7", "Am7", "Dm7", "G7"], from_key="C", to_key="Eb")
    assert by_key["semitones"] == 3
    assert by_key["transposed_chords"] == ["Ebmaj7", "Cm7", "Fm7", "Bb7"]


def test_transpose_chord_sheet_brackets_and_bars() -> None:
    bracket_sheet = "[C]Hello [Am]world [F/A]today [G7]end"
    res = transpose_progression(sheet=bracket_sheet, semitones=5, prefer_flats=True)
    assert res["transposed_sheet"] == "[F]Hello [Dm]world [Bb/D]today [C7]end"

    bar_sheet = "| C | Am | F | G |"
    res2 = transpose_progression(sheet=bar_sheet, semitones=2)
    assert res2["transposed_sheet"] == "| D | Bm | G | A |"


def test_voice_leading_scores_and_abc_export() -> None:
    vl = score_voice_leading(["Cmaj7", "Am7", "Dm7", "G7"], key="C", bpm=110, beats_per_chord=4)
    assert len(vl["voicings"]) == 4
    assert len(vl["transitions"]) == 3
    assert 0 <= vl["metrics"]["smoothness_score"] <= 100
    assert len(vl["event_track"]) >= 16
    assert vl["abc_notation"].startswith("X:1")
    assert "K:C" in vl["abc_notation"]
    assert '"Cmaj7"' in vl["abc_notation"]


def test_handle_tool_call_and_error_cases() -> None:
    assert PLUGIN_ID == "superai-music-chord-studio"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("parse_chord_symbol", {"symbol": "Em7", "key": "G"})
    assert out["roman_numeral"] == "vi7"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Unsupported mode"):
        generate_scale_mode("C", "mars_mode")
    with pytest.raises(ValueError, match="cannot be empty"):
        score_voice_leading([])
