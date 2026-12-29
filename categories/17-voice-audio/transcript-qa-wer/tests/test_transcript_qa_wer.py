"""Unit tests for transcript-qa-wer."""

from __future__ import annotations

import pytest

from src.transcript_qa_wer import (
    PLUGIN_ID,
    TOOL_SPEC,
    aligned_transcript_diff,
    compute_cer,
    compute_wer,
    evaluate_asr_batch,
    handle_tool_call,
)


def test_compute_wer_exact_match():
    res = compute_wer("Hello, World!", "hello world")
    assert res["wer"] == 0.0
    assert res["word_accuracy"] == 1.0
    assert res["hits"] == 2
    assert res["substitutions"] == 0
    assert res["deletions"] == 0
    assert res["insertions"] == 0


def test_compute_wer_sdi_breakdown():
    res = compute_wer("a b c d e f", "a c x e f g")
    assert res["ref_words"] == 6
    assert res["hits"] == 4
    assert res["substitutions"] == 1
    assert res["deletions"] == 1
    assert res["insertions"] == 1
    assert res["distance"] == 3
    assert res["wer"] == 0.5


def test_compute_wer_empty_reference_handling():
    assert compute_wer("", "")["wer"] == 0.0
    assert compute_wer("", "extra words")["wer"] == 1.0


def test_compute_cer_cjk_with_punctuation():
    res = compute_cer("今天天气真不错，我们去散步。", "今天天气真不错我们去跑步")
    assert res["ref_chars"] == 12
    assert res["substitutions"] == 1
    assert res["distance"] == 1
    assert res["cer"] == round(1 / 12, 4)


def test_aligned_transcript_diff_word_markup():
    res = aligned_transcript_diff("open the door", "open a door now", unit="word")
    assert res["substitutions"] == 1
    assert res["insertions"] == 1
    assert "[-the|+a-]" in res["inline_diff"]
    assert "[+now+]" in res["inline_diff"]


def test_aligned_transcript_diff_char_mode():
    res = aligned_transcript_diff("语音识别", "语音石别", unit="char")
    assert res["unit"] == "char"
    assert res["distance"] == 1
    assert "[-识|+石-]" in res["inline_diff"]


def test_evaluate_asr_batch_micro_and_macro():
    res = evaluate_asr_batch(
        [
            {"id": "u1", "reference": "one two three four", "hypothesis": "one two three four"},
            {"id": "u2", "reference": "alpha beta", "hypothesis": "alpha gamma"},
        ]
    )
    assert res["sample_count"] == 2
    assert res["micro_wer"] == round(1 / 6, 4)
    assert res["macro_wer"] == 0.25
    assert res["worst_samples"][0]["id"] == "u2"


def test_handle_tool_call_and_error_cases():
    assert PLUGIN_ID == "superai-transcript-qa-wer"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("compute_cer", {"reference": "你好", "hypothesis": "你好"})
    assert out["cer"] == 0.0
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})
    with pytest.raises(ValueError, match="Unsupported unit"):
        aligned_transcript_diff("a", "b", unit="syllable")
    with pytest.raises(ValueError, match="non-empty"):
        evaluate_asr_batch([])
