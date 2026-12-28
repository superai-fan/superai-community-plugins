"""Unit tests for prompt-fewshot-qa."""

from __future__ import annotations

import pytest

from src.prompt_fewshot_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_shot_tokens,
    audit_label_balance,
    check_example_formats,
    handle_tool_call,
    reorder_balanced_shots,
)


SKEWED_SHOTS = [
    {"input": "great product", "output": {"label": "pos", "score": 0.9}},
    {"input": "terrible service", "output": {"label": "neg", "score": 0.1}},
    {"input": "love it", "output": {"label": "pos", "score": 0.95}},
    {"input": "awesome value", "output": {"label": "pos", "score": 0.9}},
    {"input": "best ever", "output": {"label": "pos"}},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-prompt-fewshot-qa"
    assert len(TOOL_SPEC) == 4


def test_audit_label_balance_detects_skew_and_streak() -> None:
    res = audit_label_balance(SKEWED_SHOTS, expected_labels=["pos", "neg", "neu"], max_skew_ratio=2.0)
    assert res["balanced"] is False
    assert "label_skew_exceeded" in res["issues"]
    assert "missing_expected_labels" in res["issues"]
    assert "recency_tail_streak" in res["issues"]


def test_check_example_formats_detects_key_drift() -> None:
    res = check_example_formats(SKEWED_SHOTS)
    assert res["format_consistent"] is False
    assert res["all_json_outputs"] is True
    assert len(res["key_drift_examples"]) == 1
    assert res["key_drift_examples"][0]["missing_keys"] == ["score"]


def test_check_example_formats_detects_duplicates_and_mixed() -> None:
    shots = [
        {"input": "Hello", "output": {"a": 1}},
        {"input": "hello", "output": "plain text"},
    ]
    res = check_example_formats(shots)
    assert res["mixed_json_and_text"] is True
    assert res["duplicate_inputs"] == ["hello"]


def test_analyze_shot_tokens_finds_outlier() -> None:
    shots = [
        {"input": "short", "output": "ok"},
        {"input": "tiny", "output": "ok"},
        {"input": "very long " * 30, "output": "ok"},
    ]
    res = analyze_shot_tokens(shots, outlier_multiplier=2.5)
    assert 3 in res["outlier_indices"]
    assert res["total_tokens"] > res["median_shot_tokens"]


def test_reorder_balanced_shots_breaks_cluster() -> None:
    clustered = [
        {"input": "a", "output": "pos", "label": "pos"},
        {"input": "b", "output": "pos", "label": "pos"},
        {"input": "c", "output": "pos", "label": "pos"},
        {"input": "d", "output": "neg", "label": "neg"},
        {"input": "e", "output": "neg", "label": "neg"},
        {"input": "f", "output": "neg", "label": "neg"},
    ]
    res = reorder_balanced_shots(clustered)
    assert res["tail_streak_after"] == 1
    assert res["max_run_after"] == 1


def test_empty_examples_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        audit_label_balance([])


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("check_example_formats", {"examples": SKEWED_SHOTS})
    assert res["plugin_id"] == PLUGIN_ID
    assert "format_consistent" in res
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
