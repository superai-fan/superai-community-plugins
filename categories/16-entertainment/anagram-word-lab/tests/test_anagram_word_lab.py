"""Unit tests for anagram-word-lab."""

import pytest

from src.anagram_word_lab import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_palindrome,
    check_word_constraints,
    find_anagrams,
    generate_word_puzzle,
    handle_tool_call,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-anagram-word-lab"
    assert {t["name"] for t in TOOL_SPEC} == {
        "check_palindrome",
        "find_anagrams",
        "check_word_constraints",
        "generate_word_puzzle",
    }


def test_check_palindrome_bilingual_and_near_miss() -> None:
    zh = check_palindrome("上海自来水来自海上")
    assert zh["is_palindrome"] is True
    en = check_palindrome("A man, a plan, a canal: Panama!")
    assert en["is_palindrome"] is True
    word = check_palindrome("Fall leaves when leaves fall", mode="word")
    assert word["is_palindrome"] is True
    near = check_palindrome("racecarx")
    assert near["is_palindrome"] is False
    assert near["near_palindrome"]["can_fix_with_one_deletion"] is True
    assert near["near_palindrome"]["remove_char"] == "x"


def test_find_anagrams_comparison_and_grouping() -> None:
    res = find_anagrams("listen", target="silent", candidates=["enlist", "tinsel", "stone", "notes"])
    assert res["comparison"]["is_anagram"] is True
    assert set(res["exact_anagrams"]) == {"enlist", "tinsel"}
    assert "enost" in res["anagram_families"]


def test_find_anagrams_subanagrams_and_diff() -> None:
    res = find_anagrams("planets", target="plants", include_subanagrams=True, min_length=5)
    assert res["comparison"]["is_anagram"] is False
    assert res["comparison"]["missing_from_target"] == ["e"]
    assert "stone" not in res["sub_anagrams"]


def test_check_word_constraints_pangram_and_lipogram() -> None:
    pan = check_word_constraints("The quick brown fox jumps over the lazy dog")
    assert pan["is_pangram"] is True
    assert pan["missing_letters"] == []
    lipo = check_word_constraints("A brisk fox jumps wildly", banned_letters=["e"])
    assert lipo["lipogram_valid"] is True
    iso = check_word_constraints("subdermatoglyphic")
    assert iso["is_isogram"] is True


def test_check_word_constraints_rhymes_and_tautogram() -> None:
    res = check_word_constraints(
        "Peter Piper picked purple peppers",
        rhyme_words=["moon", "noon", "stone", "bone", "cat"],
    )
    assert res["is_tautogram"] is True
    assert ["moon", "noon"] in res["rhyme_groups"].values()
    assert ["stone", "bone"] in res["rhyme_groups"].values()


def test_generate_word_puzzle_deterministic() -> None:
    p1 = generate_word_puzzle(count=4, min_length=5, seed=123, puzzle_type="both")
    p2 = generate_word_puzzle(count=4, min_length=5, seed=123, puzzle_type="both")
    assert p1 == p2
    assert p1["puzzle_count"] == 4
    for item in p1["puzzles"]:
        assert item["scrambled"].lower() != item["answer"].lower()
        assert sorted(item["scrambled"].lower()) == sorted(item["answer"].lower())
        assert "center" in item["letter_wheel"]


def test_dispatch_and_validation_errors() -> None:
    out = handle_tool_call("check_palindrome", {"text": "level"})
    assert out["is_palindrome"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})
    with pytest.raises(ValueError, match="non-empty"):
        check_palindrome("   ")
    with pytest.raises(ValueError, match="No eligible"):
        generate_word_puzzle(words=["hi", "to"], min_length=5)
