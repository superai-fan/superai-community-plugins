"""Unit tests for haiku-meter-craft plugin."""

from __future__ import annotations

import pytest

from src.haiku_meter_craft import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_rhyme_and_kigo,
    check_poem_form,
    count_syllables,
    handle_tool_call,
    suggest_meter_revisions,
)


def test_count_syllables_english_and_cjk() -> None:
    en = count_syllables("An old silent pond\nWater flows softly")
    assert en["counts"] == [5, 5]

    zh = count_syllables("春风吹又生\n明月松间照清泉\n石上水流声")
    assert zh["counts"] == [5, 7, 5]


def test_check_english_haiku_matches() -> None:
    poem = "An old silent pond\nA frog jumps into the pond\nSplash silence again"
    res = check_poem_form(poem, form="haiku")
    assert res["matches_form"] is True
    assert res["actual_pattern"] == [5, 7, 5]


def test_check_japanese_kana_tanka() -> None:
    tanka = "はるかぜが\nさくらのはなを\nさかせては\nしずかなつきが\nそらにうかぶよ"
    res = check_poem_form(tanka, form="tanka")
    assert res["matches_form"] is True
    assert res["actual_pattern"] == [5, 7, 5, 7, 7]


def test_check_off_meter_haiku_and_suggestions() -> None:
    poem = "Cold snow falls\nThe quiet river freezes softly now\nWhite wind"
    rev = suggest_meter_revisions(poem, form="haiku")
    assert rev["matches_form"] is False
    actions = {s["line_number"]: s["action"] for s in rev["suggestions"]}
    assert actions[1] == "expand"
    assert actions[2] == "trim"
    assert actions[3] == "expand"


def test_analyze_rhyme_scheme_and_kigo() -> None:
    poem = "Bright snow on the pine\nQuiet lantern starts to shine\nSoftly autumn brings the moon\nSilver stillness fills the noon"
    res = analyze_rhyme_and_kigo(poem)
    assert res["rhyme_scheme"] == "AABB"
    assert res["has_kigo"] is True
    assert "winter" in res["detected_kigo"]
    assert "autumn" in res["detected_kigo"]


def test_cjk_kigo_detection() -> None:
    poem = "秋风扫落叶\n孤月照寒霜"
    res = analyze_rhyme_and_kigo(poem)
    assert "autumn" in res["detected_kigo"]
    assert "月" in res["detected_kigo"]["autumn"]


def test_couplet_and_missing_lines_suggestion() -> None:
    res = suggest_meter_revisions("Only one short line", form="haiku")
    assert any(s["action"] == "add_lines" for s in res["suggestions"])

    coup = check_poem_form("The gentle moon glows brightly in the night\nAnd casts a silver glow upon the light", form="couplet")
    assert coup["rhyme_scheme"] == "AA"


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-haiku-meter-craft"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("count_syllables", {"text": "silent water"})
    assert out["total_units"] == 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad", {})
    with pytest.raises(ValueError, match="Unsupported form"):
        check_poem_form("hello world", form="sonnet")
    with pytest.raises(ValueError, match="cannot be empty"):
        count_syllables("   \n  ")
