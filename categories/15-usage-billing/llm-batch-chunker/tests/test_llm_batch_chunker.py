"""Unit tests for llm-batch-chunker."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_retry_manifest,
    estimate_batch_pack_cost,
    handle_tool_call,
    slice_batch_jobs,
    validate_shard_limits,
)
from src.llm_batch_chunker import main


def _items() -> list[dict]:
    return [
        {"custom_id": "r1", "input_tokens": 600, "max_output_tokens": 200},
        {"custom_id": "r2", "input_tokens": 600, "max_output_tokens": 200},
        {"custom_id": "r3", "input_tokens": 600, "max_output_tokens": 200},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-llm-batch-chunker"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "slice_batch_jobs",
        "estimate_batch_pack_cost",
        "build_retry_manifest",
        "validate_shard_limits",
    }


def test_slice_batch_jobs_respects_token_limit():
    res = slice_batch_jobs(_items(), max_tokens_per_shard=1700, job_prefix="job")
    assert res["shard_count"] == 2
    assert res["packed_items"] == 3
    assert res["shards"][0]["shard_id"] == "job_0001"


def test_slice_flags_duplicates_and_oversized():
    items = _items() + [
        {"custom_id": "r1", "input_tokens": 100, "max_output_tokens": 50},
        {"custom_id": "huge", "input_tokens": 50_000, "max_output_tokens": 100},
    ]
    res = slice_batch_jobs(items, max_tokens_per_shard=5_000)
    assert res["duplicate_ids"] == ["r1"]
    assert res["oversized_ids"] == ["huge"]
    assert res["packed_items"] == 3


def test_estimate_batch_pack_cost():
    res = estimate_batch_pack_cost(_items(), input_cost_per_1m=2.0, output_cost_per_1m=10.0, batch_discount_rate=0.5)
    assert res["savings_pct"] == pytest.approx(50.0)
    assert res["batch_cost_usd"] == pytest.approx(res["realtime_cost_usd"] * 0.5, abs=1e-4)


def test_build_retry_manifest_and_missing_ids():
    res = build_retry_manifest(_items(), failed_ids=["r2", "r99"], attempt=3)
    assert res["matched_retry_items"] == 1
    assert res["missing_failed_ids"] == ["r99"]
    assert res["shard_count"] == 1
    assert res["recommended_delay_seconds"] == 120


def test_validate_shard_limits_and_dispatch():
    shards = [
        {"shard_id": "s1", "request_count": 100, "bytes": 5000, "total_tokens": 10000},
        {"shard_id": "s2", "request_count": 60000, "bytes": 5000, "total_tokens": 3000000},
    ]
    res = handle_tool_call("validate_shard_limits", {"shards": shards})
    assert res["valid"] is False
    assert res["violations"][0]["shard_id"] == "s2"
    assert "exceeds_max_requests" in res["violations"][0]["issues"]


def test_prompt_text_token_estimation():
    items = [{"custom_id": "p1", "prompt": "Summarize this billing report concisely.", "max_output_tokens": 100}]
    res = slice_batch_jobs(items)
    assert res["shards"][0]["input_tokens"] > 0


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        slice_batch_jobs([])
    with pytest.raises(ValueError):
        estimate_batch_pack_cost([])
    with pytest.raises(ValueError):
        validate_shard_limits([])
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
