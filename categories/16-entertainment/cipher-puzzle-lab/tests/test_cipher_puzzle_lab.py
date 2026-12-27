"""Unit tests for cipher-puzzle-lab plugin."""

from __future__ import annotations

import pytest

from src.cipher_puzzle_lab import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_frequency,
    crack_caesar,
    generate_cipher_puzzle,
    handle_tool_call,
    transform_cipher,
)


def test_caesar_and_atbash_roundtrip() -> None:
    enc = transform_cipher("caesar", "Meet me at Dawn!", mode="encode", key=5)
    assert enc["output"] == "Rjjy rj fy Ifbs!"
    dec = transform_cipher("caesar", enc["output"], mode="decode", key=5)
    assert dec["output"] == "Meet me at Dawn!"

    at = transform_cipher("atbash", "AbcZ")
    assert at["output"] == "ZyxA"
    assert transform_cipher("atbash", at["output"], mode="decode")["output"] == "AbcZ"


def test_vigenere_roundtrip() -> None:
    enc = transform_cipher("vigenere", "Attack at dawn", mode="encode", key="LEMON")
    assert enc["output"] == "Lxfopv ef rnhr"
    dec = transform_cipher("vigenere", enc["output"], mode="decode", key="LEMON")
    assert dec["output"] == "Attack at dawn"


def test_rail_fence_roundtrip() -> None:
    text = "WEAREDISCOVEREDFLEEATONCE"
    enc = transform_cipher("rail_fence", text, mode="encode", key=3)
    assert enc["output"] == "WECRLTEERDSOEEFEAOCAIVDEN"
    dec = transform_cipher("rail_fence", enc["output"], mode="decode", key=3)
    assert dec["output"] == text


def test_playfair_roundtrip() -> None:
    enc = transform_cipher("playfair", "HIDE THE GOLD IN THE TREE STUMP", mode="encode", key="PLAYFAIR EXAMPLE")
    assert enc["output"] == "BMODZBXDNABEKUDMUIXMMOUVIF"
    dec = transform_cipher("playfair", enc["output"], mode="decode", key="PLAYFAIR EXAMPLE")
    assert dec["output"].startswith("HIDETHEGOLD")


def test_frequency_analysis_and_ioc() -> None:
    sample = (
        "In the quiet garden beside the river the old librarian kept a lantern burning "
        "through the evening while the wind whispered across the stone wall and the trees"
    )
    res = analyze_frequency(sample, top_n=5)
    assert res["letter_count"] > 50
    assert res["index_of_coincidence"] > 0.055
    assert res["cipher_hint"] == "monoalphabetic_or_plaintext"
    assert len(res["top_bigrams"]) == 5
    assert "T:" in res["ascii_chart"]


def test_crack_caesar_recovers_shift() -> None:
    plain = "This secret message is encoded with a classical substitution cipher for students."
    encoded = transform_cipher("caesar", plain, mode="encode", key=13)["output"]
    cracked = crack_caesar(encoded, top_k=3)
    assert cracked["best_shift"] == 13
    assert cracked["best_guess"] == plain


def test_generate_cipher_puzzle_difficulty_tiers() -> None:
    beg = generate_cipher_puzzle("HELLO WORLD", "vigenere", key="KEY", difficulty="beginner")
    assert len(beg["hint_ladder"]) == 4
    chal = generate_cipher_puzzle("HELLO WORLD", "vigenere", key="KEY", difficulty="challenge")
    assert len(chal["hint_ladder"]) == 2


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-cipher-puzzle-lab"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("transform_cipher", {"cipher": "caesar", "text": "abc", "key": 1})
    assert out["output"] == "bcd"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad", {})
    with pytest.raises(ValueError, match="Unsupported cipher"):
        transform_cipher("enigma", "HELLO")
    with pytest.raises(ValueError, match="between 2 and 20"):
        transform_cipher("rail_fence", "HELLO", key=1)
