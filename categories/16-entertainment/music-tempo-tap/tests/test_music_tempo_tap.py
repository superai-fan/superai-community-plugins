"""Unit tests for music-tempo-tap."""

import pytest

from src.music_tempo_tap import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_tap_tempo,
    build_polyrhythm_grid,
    handle_tool_call,
    tempo_delay_table,
    tempo_ratio_calc,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-music-tempo-tap"
    assert {t["name"] for t in TOOL_SPEC} == {
        "tempo_delay_table",
        "analyze_tap_tempo",
        "build_polyrhythm_grid",
        "tempo_ratio_calc",
    }


def test_tempo_delay_table_120_bpm() -> None:
    res = tempo_delay_table(120, beats_per_bar=4)
    assert res["bar_duration_ms"] == 2000.0
    assert res["marking"] == "Moderato"
    by_note = {d["note"]: d for d in res["divisions"]}
    assert by_note["1/4"]["straight_ms"] == 500.0
    assert by_note["1/4"]["dotted_ms"] == 750.0
    assert by_note["1/4"]["triplet_ms"] == 333.33
    assert by_note["1/4"]["straight_hz"] == 2.0


def test_analyze_tap_tempo_steady_and_outlier_trim() -> None:
    res = analyze_tap_tempo([0.0, 0.5, 1.0, 1.5, 2.0], unit="seconds")
    assert res["mean_bpm"] == 120.0
    assert res["stability"] == "locked"
    assert res["jitter_cv"] == 0.0

    noisy = analyze_tap_tempo([0, 500, 1000, 2200, 2700, 3200], unit="ms")
    assert noisy["outliers_dropped"] == 1
    assert noisy["trimmed_bpm"] == 120.0


def test_build_polyrhythm_grid_3_2_and_4_3() -> None:
    g32 = build_polyrhythm_grid(3, 2, bpm=120, cycles=1)
    assert g32["steps_per_cycle"] == 6
    assert g32["coincidence_steps"] == [0]
    assert sum(g32["track_a"]) == 3
    assert sum(g32["track_b"]) == 2
    assert "X" in g32["ascii"] and "O" in g32["ascii"]

    g43 = build_polyrhythm_grid(4, 3, bpm=120, cycles=2)
    assert g43["total_steps"] == 24
    assert g43["coincidence_steps"] == [0, 12]


def test_tempo_ratio_calc_modulations_and_pitch_shift() -> None:
    res = tempo_ratio_calc(120, dst_bpm=240)
    assert res["modulations"]["half_time"] == 60.0
    assert res["modulations"]["triplet_accel_3_2"] == 180.0
    assert res["comparison"]["speed_ratio"] == 2.0
    assert res["comparison"]["duration_stretch_factor"] == 0.5
    assert res["comparison"]["varispeed_pitch_semitones"] == 12.0


def test_tempo_ratio_calc_without_dst() -> None:
    res = tempo_ratio_calc(90)
    assert "comparison" not in res
    assert res["marking"] == "Andante"


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="bpm"):
        tempo_delay_table(500)
    with pytest.raises(ValueError, match="strictly increasing"):
        analyze_tap_tempo([0.0, 1.0, 0.8])
    with pytest.raises(ValueError, match="pulse_a"):
        build_polyrhythm_grid(1, 3)


def test_handle_tool_call_dispatch() -> None:
    out = handle_tool_call("tempo_delay_table", {"bpm": 60})
    assert out["bar_duration_ms"] == 4000.0
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
