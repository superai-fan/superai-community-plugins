"""Unit tests for music-circle-5th."""

import pytest

from src.music_circle_5th import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_key_distance,
    find_modulation_path,
    handle_tool_call,
    inspect_key,
    render_circle_svg,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-music-circle-5th"
    assert {t["name"] for t in TOOL_SPEC} == {
        "inspect_key",
        "compute_key_distance",
        "find_modulation_path",
        "render_circle_svg",
    }


def test_inspect_key_major_and_minor() -> None:
    g_maj = inspect_key("G")
    assert g_maj["signature_count"] == 1
    assert g_maj["signature_type"] == "sharps"
    assert g_maj["accidentals"] == ["F#"]
    assert g_maj["relative_key"] == "Em"
    assert g_maj["parallel_key"] == "Gm"
    assert g_maj["neighbors"]["clockwise_dominant"] == "D"

    f_maj = inspect_key("F")
    assert f_maj["signature_type"] == "flats"
    assert f_maj["accidentals"] == ["Bb"]


def test_inspect_key_c_major_no_accidentals() -> None:
    c = inspect_key("C")
    assert c["signature_count"] == 0
    assert c["signature_type"] == "none"
    assert c["accidentals"] == []
    assert c["diatonic_triads"] == ["C", "Dm", "Em", "F", "G", "Am", "Bdim"]


def test_compute_key_distance_relationships() -> None:
    rel = compute_key_distance("C", "Am")
    assert rel["relationship"] == "relative"
    assert rel["circle_distance"] == 0
    assert rel["shared_note_count"] == 7

    adj = compute_key_distance("C", "G")
    assert adj["relationship"] == "closely_related"
    assert adj["circle_distance"] == 1
    assert adj["shared_note_count"] == 6
    assert len(adj["pivot_chords"]) == 4

    tri = compute_key_distance("C", "F#")
    assert tri["circle_distance"] == 6
    assert tri["relationship"] == "tritone_distant"


def test_find_modulation_path_pivot_and_wheel() -> None:
    res = find_modulation_path("C", "D")
    assert res["circle_distance"] == 2
    assert res["wheel_path"] == ["C", "G", "D"]
    assert res["pivot_chord_count"] >= 2
    strats = {s["strategy"] for s in res["strategies"]}
    assert "common_pivot_chord" in strats
    assert "secondary_dominant_prep" in strats


def test_render_circle_svg_zero_cdn() -> None:
    out = render_circle_svg(highlight_from="C", highlight_to="G", title="Fifths")
    svg = out["svg"]
    assert svg.startswith("<svg") and 'xmlns="http://www.w3.org/2000/svg"' in svg
    assert "<script" not in svg.lower() and "cdn." not in svg.lower()
    assert "F#" in svg and "Bb" in svg


def test_parallel_key_distance() -> None:
    res = compute_key_distance("C", "Cm")
    assert res["relationship"] == "parallel"


def test_dispatch_and_validation_errors() -> None:
    out = handle_tool_call("inspect_key", {"key": "D"})
    assert out["signature_count"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Invalid key"):
        inspect_key("Hmaj")
