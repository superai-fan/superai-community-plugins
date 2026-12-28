"""Unit tests for eval-error-bucket."""

from __future__ import annotations

import pytest

from src.eval_error_bucket import (
    PLUGIN_ID,
    TOOL_SPEC,
    bucket_failures,
    build_fix_roadmap,
    cluster_error_texts,
    diff_error_profiles,
    handle_tool_call,
)


FAILURES = [
    {"id": "f1", "error": "JSON parse error missing key status"},
    {"id": "f2", "error": "JSON parse error missing key score"},
    {"id": "f3", "error": "Invalid JSON schema output"},
    {"id": "f4", "error": "Request timed out after 30 seconds"},
    {"id": "f5", "error": "Ungrounded citation fabricated claim"},
    {"id": "f6", "error": "Bizarre cosmic anomaly event 42"},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-eval-error-bucket"
    assert len(TOOL_SPEC) == 4


def test_bucket_failures_pareto() -> None:
    res = bucket_failures(FAILURES)
    assert res["total_failures"] == 6
    assert res["top_bucket"] == "format_json"
    assert res["buckets"][0]["count"] == 3
    assert res["buckets"][-1]["cumulative_pct"] == 100.0


def test_cluster_error_texts_groups_similar() -> None:
    res = cluster_error_texts(FAILURES, similarity_threshold=0.50)
    assert res["cluster_count"] < res["total_failures"]
    biggest = res["clusters"][0]
    assert set(biggest["member_ids"]) == {"f1", "f2"}


def test_diff_error_profiles() -> None:
    base = FAILURES
    cand = [{"id": "c1", "error": "JSON parse error"}, {"id": "c2", "error": "timeout error"}]
    res = diff_error_profiles(base, cand)
    assert res["total_delta"] == -4
    fmt = next(d for d in res["bucket_diffs"] if d["bucket"] == "format_json")
    assert fmt["delta"] == -2


def test_build_fix_roadmap_target_coverage() -> None:
    res = build_fix_roadmap(FAILURES, target_coverage=0.65)
    assert res["achieved_coverage_pct"] >= 65.0
    assert res["roadmap"][0]["bucket"] == "format_json"
    assert res["roadmap"][0]["recommended_action"] != ""


def test_custom_taxonomy_supported() -> None:
    res = bucket_failures([{"id": "z1", "error": "custom cosmic anomaly"}], custom_taxonomy={"cosmic": ["cosmic"]})
    assert res["top_bucket"] == "cosmic"


def test_empty_failures_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        bucket_failures([])


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("bucket_failures", {"failures": FAILURES})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["top_bucket"] == "format_json"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
