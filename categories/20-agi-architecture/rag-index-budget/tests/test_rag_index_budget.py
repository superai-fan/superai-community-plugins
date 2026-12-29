"""Unit tests for rag-index-budget."""

from __future__ import annotations

import pytest

from src.rag_index_budget import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_index_strategies,
    estimate_index_memory,
    handle_tool_call,
    plan_shard_layout,
    recommend_index_config,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-rag-index-budget"
    assert len(TOOL_SPEC) == 4


def test_estimate_index_memory_quantization_saves() -> None:
    fp32 = estimate_index_memory(500_000, 1024, "hnsw", "fp32")
    int8 = estimate_index_memory(500_000, 1024, "hnsw", "int8")
    assert int8["total_memory_gb"] < fp32["total_memory_gb"]
    assert int8["vector_compression_ratio"] == 4.0


def test_compare_index_strategies() -> None:
    res = compare_index_strategies(1_000_000, 1024, quantization="fp16")
    assert len(res["options"]) == 3
    assert res["smallest_memory"] == "ivf_pq"
    assert res["lowest_latency"] in ("hnsw", "ivf_pq")


def test_plan_shard_layout_splits_large_corpus() -> None:
    res = plan_shard_layout(2_000_000, 1536, index_type="hnsw", quantization="fp16", max_shard_gb=4.0, replicas=2)
    assert res["primary_shards"] >= 2
    assert res["total_shard_copies"] == res["primary_shards"] * 2
    assert res["ram_per_shard_gb"] <= 4.0


def test_recommend_index_config_picks_feasible() -> None:
    res = recommend_index_config(500_000, 768, max_memory_gb=4.0, min_recall=0.92, max_p95_ms=25.0)
    assert res["constraints_met"] is True
    assert res["recommended"]["total_memory_gb"] <= 4.0
    assert res["recommended"]["estimated_recall_at_10"] >= 0.92


def test_invalid_quantization_raises() -> None:
    with pytest.raises(ValueError, match="unsupported quantization"):
        estimate_index_memory(1000, 128, quantization="fp8")


def test_invalid_dimensions_raises() -> None:
    with pytest.raises(ValueError, match="positive integers"):
        estimate_index_memory(0, 128)


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("compare_index_strategies", {"num_vectors": 100_000, "dimensions": 512})
    assert res["plugin_id"] == PLUGIN_ID
    assert len(res["options"]) == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
