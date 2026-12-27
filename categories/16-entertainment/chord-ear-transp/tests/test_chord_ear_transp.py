"""Unit tests for chord-ear-transp plugin."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from src.chord_ear_transp import (
    PLUGIN_ID,
    TOOL_SPEC,
    export_chord_svg,
    handle_tool_call,
    map_fretboard_notes,
    recommend_capo,
    render_chord_box,
)


def test_recommend_capo_finds_easy_open_shapes() -> None:
    res = recommend_capo(["Bb", "Gm", "Eb", "F"])
    assert res["best_capo"] in (1, 3)
    assert res["options"][0]["easy_open_count"] >= 3


def test_map_fretboard_standard_and_dadgad() -> None:
    std = map_fretboard_notes(["C", "E", "G"], tuning="standard", max_fret=5)
    assert std["tuning"] == "standard"
    assert len(std["strings"]) == 6
    assert "E |" in std["ascii_fretboard"]

    dad = map_fretboard_notes(["D", "A"], tuning="dadgad", max_fret=5)
    assert dad["open_strings"] == ["D", "A", "D", "G", "A", "D"]


def test_render_chord_box_open_and_custom() -> None:
    g = render_chord_box("G")
    assert g["base_fret"] == 1
    assert "●" in g["ascii_box"]

    custom = render_chord_box("Bbm", frets=[-1, 1, 3, 3, 2, 1])
    assert custom["frets"] == [-1, 1, 3, 3, 2, 1]


def test_export_chord_svg_zero_cdn() -> None:
    out = export_chord_svg("Am", width=180)
    assert out["zero_cdn"] is True
    assert "<script" not in out["svg"]
    assert "#2563eb" in out["svg"]
    ET.fromstring(out["svg"])


def test_render_barre_chord_high_base_fret() -> None:
    bar = render_chord_box("A_high", frets=[5, 7, 7, 6, 5, 5])
    assert bar["base_fret"] == 5


def test_capo_zero_for_open_progression() -> None:
    res = recommend_capo(["C", "G", "Am", "Em"])
    assert res["best_capo"] == 0
    assert res["options"][0]["easy_open_count"] == 4


def test_export_custom_svg_chord() -> None:
    out = export_chord_svg("D", frets=[-1, -1, 0, 2, 3, 2])
    assert out["base_fret"] == 1
    ET.fromstring(out["svg"])


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-chord-ear-transp"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("render_chord_box", {"chord": "C"})
    assert out["frets"] == [-1, 3, 2, 0, 1, 0]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="Unsupported tuning"):
        map_fretboard_notes(["C"], tuning="banjo")
    with pytest.raises(ValueError, match="not in built-in"):
        render_chord_box("Zmaj13")
    with pytest.raises(ValueError, match="cannot be empty"):
        recommend_capo([])
