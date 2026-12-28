"""Unit tests for music-chord-voic."""

import pytest

from src.music_chord_voic import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_voicings,
    get_guitar_shapes,
    handle_tool_call,
    render_guitar_svg,
    render_piano_svg,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-music-chord-voic"
    assert {t["name"] for t in TOOL_SPEC} == {
        "generate_voicings",
        "get_guitar_shapes",
        "render_piano_svg",
        "render_guitar_svg",
    }


def test_generate_voicings_seventh_chord() -> None:
    res = generate_voicings("Cmaj7", octave=4)
    vs = res["voicings"]
    assert {"close", "spread", "drop2", "shell", "rootless_a", "rootless_b"} <= set(vs.keys())
    assert vs["close"]["notes"] == ["C4", "E4", "G4", "B4"]
    assert vs["close"]["playability"] == "one_hand_easy"
    assert len(vs["shell"]["midi"]) == 3


def test_generate_voicings_triad() -> None:
    res = generate_voicings("Am", octave=3)
    assert res["voicings"]["close"]["notes"] == ["A3", "C4", "E4"]


def test_get_guitar_shapes_open_and_barre() -> None:
    g = get_guitar_shapes("G")
    assert g["source"] == "open_library"
    assert g["frets"] == [3, 2, 0, 0, 0, 3]
    assert g["playable"] is True

    bb = get_guitar_shapes("Bb")
    assert bb["source"] == "e_shape_barre"
    assert bb["playable"] is True


def test_render_piano_svg_zero_cdn() -> None:
    out = render_piano_svg("Dm7", style="drop2", octave=4)
    svg = out["svg"]
    assert svg.startswith("<svg") and 'xmlns="http://www.w3.org/2000/svg"' in svg
    assert "<script" not in svg.lower() and "cdn." not in svg.lower()


def test_render_guitar_svg_zero_cdn() -> None:
    out = render_guitar_svg("C")
    svg = out["svg"]
    assert svg.startswith("<svg") and 'xmlns="http://www.w3.org/2000/svg"' in svg
    assert "X" in svg and "<circle" in svg
    assert "<script" not in svg.lower() and "cdn." not in svg.lower()


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="octave"):
        generate_voicings("C", octave=8)
    with pytest.raises(ValueError, match="Unknown style"):
        render_piano_svg("C", style="mega_cluster")
    with pytest.raises(ValueError, match="Cannot parse"):
        get_guitar_shapes("123")


def test_handle_tool_call_dispatch() -> None:
    out = handle_tool_call("get_guitar_shapes", {"chord": "Em"})
    assert out["frets"] == [0, 2, 2, 0, 0, 0]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
