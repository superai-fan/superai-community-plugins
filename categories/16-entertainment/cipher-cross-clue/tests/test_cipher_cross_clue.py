"""Unit tests for cipher-cross-clue plugin."""

from __future__ import annotations

import pytest

from src.cipher_cross_clue import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_word_patterns,
    apply_cryptogram_guesses,
    export_cryptogram_html,
    generate_cryptogram,
    handle_tool_call,
)


def test_generate_cryptogram_has_zero_fixed_points() -> None:
    quote = "A quiet mind sees the bright path clearly."
    p = generate_cryptogram(quote, author="Anon", seed=42, reveal_count=2)
    assert p["fixed_point_count"] == 0
    assert len(p["starter_hints"]) == 2
    for plain, enc in ((v, k) for k, v in p["decode_key"].items()):
        assert plain != enc


def test_cryptogram_determinism() -> None:
    p1 = generate_cryptogram("Knowledge grows when shared.", seed=99)
    p2 = generate_cryptogram("Knowledge grows when shared.", seed=99)
    assert p1 == p2


def test_analyze_word_patterns_detects_clues() -> None:
    res = analyze_word_patterns("A QRRX'S VKKT")
    assert res["single_letter_candidates"] == ["A"]
    assert "QRRX'S" in res["apostrophe_words"]
    assert "QRRX" in res["double_letter_words"] or "QRRX'S" in res["double_letter_words"]
    pats = {row["word"]: row["pattern"] for row in res["word_patterns"]}
    assert pats["VKKT"] == "1223"


def test_apply_cryptogram_guesses_full_solve() -> None:
    quote = "Simple is better."
    p = generate_cryptogram(quote, seed=7, reveal_count=0)
    solved = apply_cryptogram_guesses(p["ciphertext"], p["decode_key"], expected_plaintext=quote)
    assert solved["completion_pct"] == 100.0
    assert solved["has_collisions"] is False
    assert solved["is_solved"] is True


def test_apply_guesses_detects_collisions_and_partial() -> None:
    res = apply_cryptogram_guesses("XYZ", {"X": "A", "Y": "A"})
    assert res["has_collisions"] is True
    assert res["collisions"][0]["plain_letter"] == "A"
    assert res["decoded_preview"] == "AA_"


def test_export_cryptogram_html_zero_cdn_and_escaped() -> None:
    p = generate_cryptogram("Read & Think <Deeply>", seed=3)
    out = export_cryptogram_html(p, title="Quote <Quiz>", show_solution=True)
    assert out["zero_cdn"] is True
    assert "Quote &lt;Quiz&gt;" in out["html"]
    assert "READ &amp; THINK &lt;DEEPLY&gt;" in out["html"]
    assert "cdn." not in out["html"]


def test_export_without_solution() -> None:
    p = generate_cryptogram("Hidden wisdom", seed=12)
    out = export_cryptogram_html(p, show_solution=False)
    assert "<details" not in out["html"]


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-cipher-cross-clue"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("generate_cryptogram", {"quote": "Hello world"})
    assert out["fixed_point_count"] == 0
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="at least one alphabetic"):
        generate_cryptogram("12345!")
    with pytest.raises(ValueError, match="cannot be empty"):
        analyze_word_patterns("   ")
