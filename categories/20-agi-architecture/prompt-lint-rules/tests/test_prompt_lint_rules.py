"""Unit tests for prompt-lint-rules."""

from __future__ import annotations

import pytest

from src.prompt_lint_rules import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_output_spec,
    detect_contradictions,
    find_duplicate_sentences,
    handle_tool_call,
    lint_prompt,
)


CLEAN_PROMPT = (
    "You are a concise technical reviewer. "
    "Return output strictly in JSON format. "
    "Never invent metrics not present in the input."
)

MESSY_PROMPT = (
    "Be brief and concise. "
    "Provide an exhaustive deep-dive explanation. "
    "Always do a good job and make it awesome. "
    "Do not guess unknown facts. "
    "Do not guess unknown facts."
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-prompt-lint-rules"
    assert len(TOOL_SPEC) == 4


def test_lint_prompt_clean() -> None:
    res = lint_prompt(CLEAN_PROMPT)
    assert res["grade"] == "clean"
    assert res["clarity_score"] == 100.0
    assert res["contradictions"] == []


def test_detect_contradictions_finds_conflicts() -> None:
    res = detect_contradictions(MESSY_PROMPT)
    assert res["contradiction_count"] >= 1
    assert any(c["code"] == "brevity_vs_exhaustive" for c in res["contradictions"])


def test_find_duplicate_sentences_exact_and_near() -> None:
    res = find_duplicate_sentences(MESSY_PROMPT, similarity_threshold=0.72)
    assert res["duplicate_pair_count"] >= 1
    assert res["estimated_wasted_tokens"] > 0


def test_check_output_spec_complete_vs_missing() -> None:
    assert check_output_spec(CLEAN_PROMPT)["complete"] is True
    missing = check_output_spec("Summarize this article please.")
    assert missing["complete"] is False
    assert "role_definition" in missing["missing_elements"]


def test_lint_prompt_detects_bloat() -> None:
    huge = "Keep it simple. " * 200
    res = lint_prompt(huge, max_tokens=100)
    assert res["token_bloat"] is True
    assert res["grade"] == "needs_rewrite"


def test_empty_prompt_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        lint_prompt("   ")


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("lint_prompt", {"prompt": CLEAN_PROMPT})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["grade"] == "clean"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
