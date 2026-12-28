"""Unit tests for gpu-vram-estimator."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_quantization_matrix,
    estimate_max_context_length,
    estimate_vram_footprint,
    handle_tool_call,
    recommend_gpu_topology,
)
from src.gpu_vram_estimator import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-gpu-vram-estimator"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "estimate_vram_footprint",
        "recommend_gpu_topology",
        "compare_quantization_matrix",
        "estimate_max_context_length",
    }


def test_vram_footprint_quantization_scaling():
    fp16 = estimate_vram_footprint(params_billion=8, quantization="fp16", context_length=4096, batch_size=1)
    int4 = estimate_vram_footprint(params_billion=8, quantization="int4", context_length=4096, batch_size=1)
    assert fp16["weights_gb"] > int4["weights_gb"] * 3.0
    assert fp16["total_vram_gb"] > int4["total_vram_gb"]
    assert fp16["optimizer_states_gb"] == 0.0


def test_gqa_reduces_kv_cache():
    mha = estimate_vram_footprint(8, num_attention_heads=32, num_kv_heads=32, context_length=16384, batch_size=2)
    gqa = estimate_vram_footprint(8, num_attention_heads=32, num_kv_heads=8, context_length=16384, batch_size=2)
    assert gqa["gqa_ratio"] == 4.0
    assert gqa["kv_cache_gb"] == pytest.approx(mha["kv_cache_gb"] / 4.0, rel=1e-2)


def test_training_modes_include_gradients_and_optimizer():
    lora = estimate_vram_footprint(7, mode="lora")
    full = estimate_vram_footprint(7, mode="full_finetune")
    assert lora["gradients_gb"] > 0 and lora["optimizer_states_gb"] > 0
    assert full["optimizer_states_gb"] > lora["optimizer_states_gb"] * 10.0


def test_recommend_gpu_topology_power_of_two():
    topo = recommend_gpu_topology(required_vram_gb=120.0, headroom_ratio=1.15, max_gpus=8)
    best = topo["recommended"]
    assert best is not None
    assert best["tensor_parallel"] in {1, 2, 4, 8}
    assert best["total_vram_gb"] >= topo["target_vram_with_headroom_gb"]
    assert best["monthly_cost_usd"] == pytest.approx(best["hourly_cost_usd"] * 730.0, abs=0.5)


def test_compare_quantization_matrix_savings():
    matrix = compare_quantization_matrix(params_billion=70, quantizations=["fp16", "int8", "int4"], num_layers=80, hidden_size=8192, num_attention_heads=64, num_kv_heads=8)
    rows = matrix["matrix"]
    assert len(rows) == 3
    assert rows[0]["vram_reduction_vs_first_pct"] == 0.0
    assert rows[2]["vram_reduction_vs_first_pct"] > 50.0
    assert rows[2]["monthly_cost_usd"] < rows[0]["monthly_cost_usd"]


def test_estimate_max_context_length_and_dispatch():
    res = handle_tool_call(
        "estimate_max_context_length",
        {
            "total_vram_gb": 24.0,
            "params_billion": 8.0,
            "quantization": "int4",
            "num_layers": 32,
            "hidden_size": 4096,
            "num_attention_heads": 32,
            "num_kv_heads": 8,
            "batch_size": 1,
        },
    )
    assert res["fits"] is True
    assert res["max_context_length"] > 10_000

    tight = estimate_max_context_length(total_vram_gb=4.0, params_billion=70.0, quantization="fp16")
    assert tight["fits"] is False
    assert tight["max_context_length"] == 0


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        estimate_vram_footprint(params_billion=-1)
    with pytest.raises(ValueError):
        estimate_vram_footprint(params_billion=8, quantization="fp2")
    with pytest.raises(ValueError):
        handle_tool_call("bad_tool", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
