"""Unit tests for scale-mode-chord plugin."""

from __future__ import annotations

import pytest

from src.scale_mode_chord import (
    PLUGIN_ID,
    TOOL_SPEC,
    get_borrowed_chords,
    get_tritone_substitution,
    handle_tool_call,
    list_secondary_dominants,
    suggest_reharmonization,
)


def test_tritone_sub_g7_is_db7_with_shared_guide_tones() -> None:
    res = get_tritone_substitution("G7", prefer_flats=True)
    assert res["substitute_chord"] == "Db7"
    assert res["shared_guide_tones"] is True
    assert set(res["original_guide_tones"]) == {"B", "F"}
    assert set(res["substitute_guide_tones"]) == {"F", "B"}


def test_list_secondary_dominants_key_of_c() -> None:
    res = list_secondary_dominants("C")
    assert len(res["secondary_dominants"]) == 5
    by_fn = {e["function"]: e for e in res["secondary_dominants"]}
    assert by_fn["V7/ii"]["secondary_dominant"] == "A7"
    assert by_fn["V7/V"]["secondary_dominant"] == "D7"
    assert by_fn["V7/V"]["tritone_sub"] == "Ab7"


def test_borrowed_chords_aeolian_and_all() -> None:
    aeo = get_borrowed_chords("C", source_mode="aeolian")
    chords = [c["chord"] for c in aeo["chords"]]
    assert "Fm7" in chords
    assert "Abmaj7" in chords
    assert "Bb7" in chords

    all_modes = get_borrowed_chords("C", source_mode="all")
    assert all_modes["count"] > aeo["count"]


def test_suggest_reharmonization_for_ii_v_i() -> None:
    res = suggest_reharmonization("C", ["Dm7", "G7", "Cmaj7"])
    g7_alts = res["suggestions"][1]["alternatives"]
    assert any(a["type"] == "tritone_substitution" and a["chord"] == "Db7" for a in g7_alts)
    c_alts = res["suggestions"][2]["alternatives"]
    assert any(a["chord"] == "Am7" for a in c_alts)


def test_reharmonization_suggests_iv_modal_swap() -> None:
    res = suggest_reharmonization("C", ["Cmaj7", "Fmaj7", "G7"])
    f_alts = res["suggestions"][1]["alternatives"]
    assert any(a["type"] == "modal_interchange" and a["chord"] == "Fm7" for a in f_alts)


def test_flat_key_spelling_preserved() -> None:
    sec = list_secondary_dominants("Eb")
    assert sec["key"] == "Eb"
    assert len(sec["secondary_dominants"]) == 5


def test_handle_tool_call_dispatch() -> None:
    assert PLUGIN_ID == "superai-scale-mode-chord"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("get_tritone_substitution", {"chord": "D7"})
    assert out["substitute_chord"] == "Ab7"


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="Invalid chord"):
        get_tritone_substitution("123")
    with pytest.raises(ValueError, match="Unsupported source_mode"):
        get_borrowed_chords("C", source_mode="whole_tone")
    with pytest.raises(ValueError, match="cannot be empty"):
        suggest_reharmonization("C", [])
