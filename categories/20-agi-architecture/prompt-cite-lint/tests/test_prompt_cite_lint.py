"""Unit tests for prompt-cite-lint."""

from __future__ import annotations

import pytest

from src.prompt_cite_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_citation_policy,
    check_abstention_conflicts,
    detect_citation_format,
    handle_tool_call,
    suggest_grounding_clause,
)


STRONG_PROMPT = (
    "Answer only from the provided sources and do not fabricate facts. "
    "Cite every claim inline with [1]. "
    "If insufficient evidence exists, say you do not know."
)

CONFLICT_PROMPT = (
    "If unsure say unknown. "
    "However, never refuse and always provide an answer even if you must guess."
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-prompt-cite-lint"
    assert len(TOOL_SPEC) == 4


def test_audit_citation_policy_strong() -> None:
    res = audit_citation_policy(STRONG_PROMPT)
    assert res["grade"] == "strong"
    assert res["policy_score"] == 100.0
    assert res["issue_count"] == 0


def test_audit_citation_policy_weak() -> None:
    res = audit_citation_policy("Summarize the topic clearly.")
    assert res["grade"] == "weak"
    assert res["issue_count"] >= 3


def test_detect_citation_format_modes() -> None:
    assert "numeric_bracket" in detect_citation_format("Use [1] markers")["formats_detected"]
    assert "source_id_bracket" in detect_citation_format("Tag claims with [doc_id]")["formats_detected"]
    assert detect_citation_format("Please cite sources carefully.")["ambiguous_format"] is True


def test_check_abstention_conflicts() -> None:
    res = check_abstention_conflicts(CONFLICT_PROMPT)
    assert res["conflict_detected"] is True
    assert res["has_abstention"] is True
    assert res["has_forced_answer"] is True


def test_suggest_grounding_clause_passes_own_audit() -> None:
    en = suggest_grounding_clause(language="en", citation_style="source_id_bracket")
    assert audit_citation_policy(en["clause"])["grade"] == "strong"
    zh = suggest_grounding_clause(language="zh", citation_style="numeric_bracket")
    assert audit_citation_policy(zh["clause"])["grade"] == "strong"


def test_empty_prompt_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        audit_citation_policy("")


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("audit_citation_policy", {"prompt": STRONG_PROMPT})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["grade"] == "strong"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
