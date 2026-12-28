"""Unit tests for poetry-rhyme-map."""

import pytest

from src.poetry_rhyme_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_rhyme_scheme,
    audit_stanza_structure,
    compare_rhyme_pair,
    count_syllables_and_meter,
    handle_tool_call,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-poetry-rhyme-map"
    assert {t["name"] for t in TOOL_SPEC} == {
        "analyze_rhyme_scheme",
        "count_syllables_and_meter",
        "compare_rhyme_pair",
        "audit_stanza_structure",
    }


def test_analyze_abab_and_aabb_schemes() -> None:
    abab = "The sun is bright\nAcross the bay\nIt warms the night\nAnd brings the day"
    res = analyze_rhyme_scheme(abab)
    assert res["scheme"] == "ABAB"
    assert res["recognized_form"] == "ABAB alternating quatrain"
    assert res["rhyme_density"] == 1.0

    aabb = "We run so fast\nThe storm is past\nThe stars are free\nAbove the sea"
    res2 = analyze_rhyme_scheme(aabb)
    assert res2["scheme"] == "AABB"
    assert "couplets" in res2["recognized_form"]


def test_analyze_limerick_and_sonnet() -> None:
    limerick = (
        "A clever young coder named Kay\n"
        "Wrote scripts through the night and the day\n"
        "With loops clean and neat\n"
        "Her tests were complete\n"
        "And bugs simply vanished away"
    )
    res = analyze_rhyme_scheme(limerick)
    assert res["scheme"] == "AABBA"
    assert res["recognized_form"] == "limerick"

    sonnet = "\n".join([
        "The sky is bright", "The wind is free", "The moon is white", "Across the sea",
        "We walk the bay", "With gentle love", "To greet the day", "From skies above",
        "The stars will shine", "Beside the gold", "A silver line", "So brave and bold",
        "So keep this sweet", "Where hearts may meet",
    ])
    son = analyze_rhyme_scheme(sonnet)
    assert son["scheme"] == "ABABCDCDEFEFGG"
    assert son["recognized_form"] == "Shakespearean sonnet"


def test_count_syllables_haiku_and_meter() -> None:
    haiku = "An old silent pond\nA frog jumps into the pond\nSplash silence again"
    res = count_syllables_and_meter(haiku)
    assert res["line_count"] == 3
    assert res["line_syllables"] == [5, 7, 5]
    assert res["meter_hint"] == "haiku (5-7-5)"


def test_compare_rhyme_pair_classifications() -> None:
    assert compare_rhyme_pair("night", "bright")["relationship"] == "exact_rhyme"
    assert compare_rhyme_pair("cat", "hat")["rhymes"] is True
    assert compare_rhyme_pair("moon", "food")["relationship"] == "assonance"
    assert compare_rhyme_pair("same", "same")["relationship"] == "identical_word"


def test_audit_stanza_structure_balance_and_internal_rhymes() -> None:
    poem = (
        "The cat sat on the mat so bright\n"
        "Beneath the glowing silver night\n\n"
        "The cat sat on the mat so bright\n"
        "Until the morning brings the light"
    )
    res = audit_stanza_structure(poem)
    assert res["balanced_stanzas"] is True
    assert res["consistent_scheme"] is True
    assert len(res["refrains"]) == 1
    assert len(res["internal_rhyme_lines"]) >= 1


def test_analyze_haiku_form_detection() -> None:
    poem = "An old silent pond\nA frog jumps into the pond\nSplash silence again"
    res = analyze_rhyme_scheme(poem)
    assert res["recognized_form"] == "haiku (5-7-5)"


def test_dispatch_and_validation_errors() -> None:
    out = handle_tool_call("compare_rhyme_pair", {"word_a": "love", "word_b": "dove"})
    assert out["rhymes"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
    with pytest.raises(ValueError, match="non-empty"):
        analyze_rhyme_scheme("   \n  ")
    with pytest.raises(ValueError, match="ASCII"):
        compare_rhyme_pair("123", "abc")
