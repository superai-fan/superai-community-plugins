"""Unit tests for music-arpeggio."""

import pytest

from src.music_arpeggio import (
    PLUGIN_ID,
    TOOL_SPEC,
    expand_chord_arpeggio,
    export_progression_abc,
    handle_tool_call,
    list_patterns,
    voice_lead_progression,
)


def test_plugin_metadata_and_patterns() -> None:
    assert PLUGIN_ID == "superai-music-arpeggio"
    assert {t["name"] for t in TOOL_SPEC} == {
        "list_patterns",
        "expand_chord_arpeggio",
        "voice_lead_progression",
        "export_progression_abc",
    }
    pats = list_patterns()
    assert pats["pattern_count"] >= 6
    assert any(p["name"] == "alberti" for p in pats["patterns"])


def test_expand_chord_arpeggio_cmaj7_up() -> None:
    res = expand_chord_arpeggio("Cmaj7", pattern="up", octave=4, bpm=120)
    assert res["voiced_notes"] == ["C4", "E4", "G4", "B4"]
    assert res["voiced_midi"] == [60, 64, 67, 71]
    assert res["event_count"] == 4
    assert res["total_duration_ms"] == 1000.0


def test_expand_chord_arpeggio_inversions_and_alberti() -> None:
    res = expand_chord_arpeggio("C", pattern="alberti", octave=4, inversion=1, bpm=120)
    assert res["voiced_notes"] == ["E4", "G4", "C5"]
    assert res["events"][0]["midi"] == 64
    assert res["events"][1]["midi"] == 72


def test_voice_lead_progression_reduces_movement() -> None:
    chords = ["C", "Am", "F", "G", "C"]
    vl = voice_lead_progression(chords, octave=4)
    assert vl["chord_count"] == 5
    # C -> Am only moves G to A (2 semitones)!
    assert vl["voicings"][1]["step_semitones"] <= 3
    assert vl["avg_step_distance"] <= 4.0


def test_export_progression_abc_format() -> None:
    res = export_progression_abc(["C", "G", "Am", "F"], pattern="alberti", bpm=110, title="Pop Arp")
    abc = res["abc"]
    assert abc.startswith("X:1")
    assert "T:Pop Arp" in abc
    assert "Q:1/4=110" in abc
    assert '"C"' in abc and '"F"' in abc
    assert res["event_count"] == 16


def test_export_waltz_meter() -> None:
    res = export_progression_abc(["Am", "Dm", "E7"], pattern="waltz", bpm=96)
    assert "M:3/4" in res["abc"]
    assert res["event_count"] == 18


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unknown pattern"):
        expand_chord_arpeggio("C", pattern="zigzag_ultra")
    with pytest.raises(ValueError, match="bpm"):
        expand_chord_arpeggio("C", bpm=999)
    with pytest.raises(ValueError, match="non-empty"):
        voice_lead_progression([])


def test_handle_tool_call_dispatch() -> None:
    out = handle_tool_call("expand_chord_arpeggio", {"chord": "Dm7", "pattern": "down"})
    assert out["event_count"] == 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})
