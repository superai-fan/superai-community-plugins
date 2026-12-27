"""Unit tests for embed-cost-planner."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_quantization_options,
    estimate_embedding_fees,
    estimate_index_footprint,
    handle_tool_call,
    plan_rag_index_budget,
)
from src.embed_cost_planner import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-embed-cost-planner"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "estimate_embedding_fees",
        "estimate_index_footprint",
        "compare_quantization_options",
        "plan_rag_index_budget",
    }


def test_estimate_embedding_fees_overlap_and_batch():
    res = estimate_embedding_fees(
        total_corpus_tokens=10_000_000,
        chunk_size_tokens=512,
        chunk_overlap_tokens=64,
        embed_cost_per_1m_tokens=0.02,
        monthly_churn_ratio=0.2,
        monthly_queries=500_000,
        batch_discount_rate=0.5,
    )
    assert res["estimated_chunks"] > 20_000
    assert res["overlap_amplification_factor"] > 1.1
    assert res["monthly_churn_reembed_cost_usd"] == pytest.approx(res["initial_ingest_cost_usd"] * 0.2, abs=1e-3)
    assert res["monthly_query_embed_cost_usd"] > 0


def test_estimate_index_footprint_hnsw_vs_flat():
    hnsw = estimate_index_footprint(vector_count=1_000_000, dimensions=1536, index_type="hnsw", quantization="fp32")
    flat = estimate_index_footprint(vector_count=1_000_000, dimensions=1536, index_type="flat", quantization="fp32")
    assert hnsw["total_ram_gb"] > flat["total_ram_gb"]
    assert hnsw["monthly_hosting_cost_usd"] > 20.0


def test_ivf_and_replicas_scaling():
    r1 = estimate_index_footprint(500_000, dimensions=768, index_type="ivf", quantization="int8", replicas=1)
    r2 = estimate_index_footprint(500_000, dimensions=768, index_type="ivf", quantization="int8", replicas=2)
    assert r2["total_ram_gb"] == pytest.approx(r1["total_ram_gb"] * 2.0, abs=0.01)


def test_compare_quantization_options_savings():
    res = compare_quantization_options(vector_count=2_000_000, dimensions=1536)
    rows = {r["quantization"]: r for r in res["comparison"]}
    assert rows["fp32"]["ram_savings_vs_fp32_pct"] == 0.0
    assert rows["int8"]["ram_savings_vs_fp32_pct"] > 50.0
    assert rows["binary"]["ram_savings_vs_fp32_pct"] > rows["int8"]["ram_savings_vs_fp32_pct"]


def test_plan_rag_index_budget_and_dispatch():
    plan = handle_tool_call(
        "plan_rag_index_budget",
        {
            "total_corpus_tokens": 500_000_000,
            "dimensions": 1536,
            "chunk_size_tokens": 512,
            "chunk_overlap_tokens": 128,
            "quantization": "fp32",
            "horizon_months": 12,
        },
    )
    assert plan["horizon_total_tco_usd"] > plan["monthly_total_recurring_usd"] * 12.0 - 0.1
    assert len(plan["optimization_tips"]) >= 2


def test_zero_corpus_edge_case():
    res = estimate_embedding_fees(0, monthly_queries=0)
    assert res["estimated_chunks"] == 0
    assert res["initial_ingest_cost_usd"] == 0.0


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        estimate_embedding_fees(1000, chunk_size_tokens=128, chunk_overlap_tokens=128)
    with pytest.raises(ValueError):
        estimate_index_footprint(100, index_type="unknown")
    with pytest.raises(ValueError):
        estimate_index_footprint(100, quantization="fp4")
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
