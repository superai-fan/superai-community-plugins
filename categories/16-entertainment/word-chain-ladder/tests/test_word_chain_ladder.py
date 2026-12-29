"""Unit tests for word-chain-ladder plugin."""

from __future__ import annotations

import pytest

from src.word_chain_ladder import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_word_properties,
    find_anagrams,
    generate_daily_pack,
    handle_tool_call,
    solve_word_ladder,
)


def test_solve_classic_cold_to_warm_ladder() -> None:
    res = solve_word_ladder("COLD", "WARM")
    assert res["solvable"] is True
    assert res["length"] == 4
    assert res["path"][0] == "COLD"
    assert res["path"][-1] == "WARM"
    for a, b in zip(res["path"], res["path"][1:]):
        assert sum(x != y for x, y in zip(a, b)) == 1


def test_solve_ladder_unsolvable_and_same_word() -> None:
    same = solve_word_ladder("CAT", "CAT")
    assert same["solvable"] is True
    assert same["length"] == 0

    unsolvable = solve_word_ladder("CAT", "DOG", word_list=["CAT", "DOG", "SUN"])
    assert unsolvable["solvable"] is False
    assert unsolvable["path"] == []


def test_find_single_and_two_word_anagrams() -> None:
    res = find_anagrams("LISTEN")
    assert "SILENT" in res["single_anagrams"]
    assert "ENLIST" in res["single_anagrams"]

    pairs = find_anagrams("STAR TIME", include_pairs=True, max_pairs=50)
    assert any(sorted(p) == ["STAR", "TIME"] for p in pairs["two_word_anagrams"])


def test_check_pangram_and_perfect_pangram() -> None:
    pan = check_word_properties("The quick brown fox jumps over the lazy dog!")
    assert pan["is_pangram"] is True
    assert pan["is_perfect_pangram"] is False
    assert pan["missing_alphabet_letters"] == []

    perfect = check_word_properties("Cwm fjord bank glyphs vext quiz")
    assert perfect["is_perfect_pangram"] is True
    assert perfect["is_isogram"] is True


def test_check_palindrome_and_isogram() -> None:
    pal = check_word_properties("A man, a plan, a canal: Panama")
    assert pal["is_palindrome"] is True
    assert pal["is_isogram"] is False

    iso = check_word_properties("planet")
    assert iso["is_isogram"] is True
    assert iso["is_palindrome"] is False


def test_generate_daily_pack_is_deterministic() -> None:
    p1 = generate_daily_pack(seed=20260704)
    p2 = generate_daily_pack(seed=20260704)
    assert p1 == p2
    assert p1["ladder_puzzle"]["available"] is True
    assert p1["anagram_puzzle"]["available"] is True


def test_custom_word_list_ladder() -> None:
    res = solve_word_ladder("HIT", "COG", word_list=["HOT", "DOT", "DOG", "LOT", "LOG"])
    assert res["solvable"] is True
    assert res["length"] == 4


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-word-chain-ladder"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("solve_word_ladder", {"start": "CAT", "goal": "DOG"})
    assert out["solvable"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="equal length"):
        solve_word_ladder("CAT", "DOGS")
    with pytest.raises(ValueError, match="at least one"):
        check_word_properties("12345!")
