"""Unit tests for rhythm-beat-grid plugin."""

from __future__ import annotations

import pytest

from src.rhythm_beat_grid import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_polyrhythm_grid,
    compile_beat_events,
    generate_euclidean_rhythm,
    handle_tool_call,
    list_world_presets,
)


def test_classic_tresillo_and_cinquillo() -> None:
    tresillo = generate_euclidean_rhythm(3, 8)
    assert tresillo["pattern"] == "x..x..x."
    assert tresillo["inter_onset_intervals"] == [3, 3, 2]

    cinquillo = generate_euclidean_rhythm(5, 8)
    assert cinquillo["pattern"] == "x.xx.xx."
    assert sum(cinquillo["bits"]) == 5


def test_rotation_and_edge_cases() -> None:
    rot = generate_euclidean_rhythm(3, 8, rotation=2)
    assert rot["pulses"] == 3
    assert len(rot["bits"]) == 8
    assert sum(rot["bits"]) == 3

    zero = generate_euclidean_rhythm(0, 8)
    assert zero["pattern"] == "........"
    assert zero["inter_onset_intervals"] == []

    full = generate_euclidean_rhythm(4, 4)
    assert full["pattern"] == "xxxx"
    assert full["syncopation"] == 0.0


def test_polyrhythm_grid_lcm_alignment() -> None:
    grid = build_polyrhythm_grid(
        tracks=[
            {"name": "kick", "pulses": 3, "steps": 8},
            {"name": "hat", "pulses": 5, "steps": 6},
        ]
    )
    assert grid["lcm_steps"] == 24
    assert grid["total_steps"] == 24
    assert grid["track_count"] == 2
    assert "kick" in grid["ascii_grid"]
    assert "hat" in grid["ascii_grid"]


def test_polyrhythm_custom_pattern_track() -> None:
    grid = build_polyrhythm_grid(
        tracks=[{"name": "snare", "pattern": "....x.......x..."}],
        cycles=2,
    )
    assert grid["total_steps"] == 32
    assert grid["tracks"][0]["hit_count"] == 4


def test_compile_beat_events_with_swing_and_abc() -> None:
    res = compile_beat_events(
        tracks=[
            {"name": "kick", "pulses": 4, "steps": 16},
            {"name": "hat", "pulses": 8, "steps": 16, "rotation": 1},
        ],
        bpm=120,
        swing=0.2,
    )
    assert res["event_count"] == 12
    assert res["duration_seconds"] == 2.0
    assert res["abc_notation"].startswith("X:1")
    odd_events = [e for e in res["events"] if e["step"] % 2 == 1]
    assert len(odd_events) >= 1
    assert odd_events[0]["beat"] > odd_events[0]["step"] * 0.25


def test_list_world_presets_and_filter() -> None:
    all_p = list_world_presets()
    assert all_p["preset_count"] >= 6
    eight = list_world_presets(steps=8)
    assert eight["preset_count"] >= 2
    assert all(p["steps"] == 8 for p in eight["presets"])


def test_handle_tool_call_dispatch() -> None:
    assert PLUGIN_ID == "superai-rhythm-beat-grid"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("generate_euclidean_rhythm", {"pulses": 5, "steps": 16})
    assert out["pulses"] == 5
    assert out["steps"] == 16


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="pulses"):
        generate_euclidean_rhythm(9, 8)
    with pytest.raises(ValueError, match="bpm"):
        compile_beat_events([{"name": "kick", "pulses": 1, "steps": 4}], bpm=0)
    with pytest.raises(ValueError, match="swing"):
        compile_beat_events([{"name": "kick", "pulses": 1, "steps": 4}], swing=0.9)
