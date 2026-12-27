"""Unit tests for midi-scale-quant plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_groove_stats,
    cleanup_polyphony,
    handle_tool_call,
    quantize_note_events,
    snap_notes_to_scale,
)

SAMPLE_NOTES = [
    {"pitch": 60, "start_beat": 0.03, "duration_beat": 0.45, "velocity": 100},
    {"pitch": 61, "start_beat": 0.48, "duration_beat": 0.45, "velocity": 90},
    {"pitch": 64, "start_beat": 1.02, "duration_beat": 0.50, "velocity": 95},
    {"pitch": 67, "start_beat": 1.53, "duration_beat": 0.50, "velocity": 85},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-midi-scale-quant"
    assert {t["name"] for t in TOOL_SPEC} == {
        "quantize_note_events",
        "snap_notes_to_scale",
        "cleanup_polyphony",
        "analyze_groove_stats",
    }


def test_quantize_straight_grid_and_strength() -> None:
    full = quantize_note_events(SAMPLE_NOTES, grid="1/8", strength_pct=100.0)
    assert full["notes"][0]["start_beat"] == 0.0
    assert full["notes"][1]["start_beat"] == 0.5
    assert full["notes"][2]["start_beat"] == 1.0
    assert full["notes"][3]["start_beat"] == 1.5

    half = quantize_note_events(SAMPLE_NOTES, grid="1/8", strength_pct=50.0)
    assert abs(half["notes"][0]["start_beat"] - 0.015) < 1e-4


def test_quantize_swing_and_deterministic_humanize() -> None:
    swung = quantize_note_events(SAMPLE_NOTES, grid="1/8", swing_pct=60.0)
    # 10% of 0.5 step = +0.1 beat delay on odd grid subdivisions (0.5 -> 0.6)
    assert abs(swung["notes"][1]["start_beat"] - 0.6) < 1e-4
    assert swung["notes"][0]["start_beat"] == 0.0

    h1 = quantize_note_events(SAMPLE_NOTES, grid="1/8", humanize_beat=0.02, humanize_velocity=5, seed=99)
    h2 = quantize_note_events(SAMPLE_NOTES, grid="1/8", humanize_beat=0.02, humanize_velocity=5, seed=99)
    assert h1["notes"] == h2["notes"]


def test_snap_notes_to_scale_major_and_minor() -> None:
    res = snap_notes_to_scale(SAMPLE_NOTES, root="C", scale="major", direction="nearest")
    assert res["snapped_count"] == 1
    assert res["notes"][1]["pitch"] in (60, 62)

    up_res = snap_notes_to_scale([{"pitch": 61, "start_beat": 0.0}], root="C", scale="major", direction="up")
    assert up_res["notes"][0]["pitch"] == 62
    assert up_res["notes"][0]["note_name"] == "D4"


def test_cleanup_polyphony_dedup_overlap_and_voice_cap() -> None:
    messy = [
        {"pitch": 60, "start_beat": 0.0, "duration_beat": 2.0, "velocity": 90},
        {"pitch": 60, "start_beat": 0.01, "duration_beat": 1.0, "velocity": 70},
        {"pitch": 60, "start_beat": 1.0, "duration_beat": 0.5, "velocity": 85},
        {"pitch": 64, "start_beat": 1.0, "duration_beat": 0.5, "velocity": 85},
        {"pitch": 67, "start_beat": 1.0, "duration_beat": 0.5, "velocity": 85},
    ]
    cleaned = cleanup_polyphony(messy, dedup_beat_tol=0.02, max_polyphony=2)
    assert cleaned["duplicates_removed"] == 1
    assert cleaned["overlaps_trimmed"] == 1
    assert cleaned["voices_dropped"] == 1
    first = next(n for n in cleaned["notes"] if n["start_beat"] == 0.0)
    assert first["duration_beat"] == 1.0


def test_analyze_groove_stats_before_and_after_quantize() -> None:
    before = analyze_groove_stats(SAMPLE_NOTES, grid="1/8", bpm=120.0, root="C", scale="major")
    after_notes = quantize_note_events(SAMPLE_NOTES, grid="1/8")["notes"]
    after = analyze_groove_stats(after_notes, grid="1/8", bpm=120.0, root="C", scale="major")
    assert before["avg_grid_error_ms"] > 10.0
    assert after["avg_grid_error_ms"] == 0.0
    assert before["out_of_scale_count"] == 1
    assert before["pitch_low"] == "C4"


def test_triplet_grid_quantization() -> None:
    triplet = [{"pitch": 60, "start_beat": 0.35, "duration_beat": 0.3, "velocity": 90}]
    res = quantize_note_events(triplet, grid="1/8t", quantize_duration=True)
    assert abs(res["notes"][0]["start_beat"] - (1.0 / 3.0)) < 1e-3


def test_handle_tool_call_and_error_cases() -> None:
    out = handle_tool_call("snap_notes_to_scale", {"notes": SAMPLE_NOTES, "root": "Bb", "scale": "pentatonic_minor"})
    assert out["note_count"] == 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Unsupported grid"):
        quantize_note_events(SAMPLE_NOTES, grid="1/64")
    with pytest.raises(ValueError, match="MIDI pitch"):
        snap_notes_to_scale([{"pitch": 200, "start_beat": 0.0}])
