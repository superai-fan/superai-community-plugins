"""Tests for model-quant-est plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import model_quant_est as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-model-quant-est"
    assert manifest["slug"] == "model-quant-est"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/model-quant-est"
    assert manifest["zero_trust_verified"] is True
    tags_low = [t.lower() for t in manifest["intent_tags"]]
    assert 6 <= len(tags_low) <= 10 and len(tags_low) == len(set(tags_low))


def test_estimate_vram_scales_with_quant_and_batch() -> None:
    fp16 = mod.estimate_vram(params_b=8, quant="FP16", context_len=4096, batch_size=1)
    q4 = mod.estimate_vram(params_b=8, quant="Q4_K_M", context_len=4096, batch_size=1)
    q4_b8 = mod.estimate_vram(params_b=8, quant="Q4_K_M", context_len=4096, batch_size=8)
    assert q4["weight_vram_gib"] < fp16["weight_vram_gib"]
    assert q4_b8["kv_cache_vram_gib"] > q4["kv_cache_vram_gib"] * 7


def test_gpu_fit_matrix_recommendations() -> None:
    mat = mod.gpu_fit_matrix(params_b=70, quant="Q4_K_M", context_len=8192, batch_size=1)
    by_tier = {r["gpu_tier"]: r for r in mat["recommendations"]}
    assert by_tier["tier-80g"]["gpus_needed"] == 1
    assert by_tier["tier-24g"]["gpus_needed"] >= 2


def test_estimate_throughput_moe_active_params() -> None:
    dense = mod.estimate_throughput(params_b=32, quant="Q4_K_M", gpu_bandwidth_gbs=1008.0)
    moe = mod.estimate_throughput(params_b=32, quant="Q4_K_M", gpu_bandwidth_gbs=1008.0, active_params_b=6)
    assert moe["est_decode_tokens_per_sec"] > dense["est_decode_tokens_per_sec"] * 4


def test_compare_quant_formats_monotonic_vram() -> None:
    res = mod.compare_quant_formats(params_b=14, formats=["FP16", "INT8", "INT4"])
    vrams = [r["total_vram_gib"] for r in res["comparison"]]
    assert vrams == sorted(vrams, reverse=True)


def test_kv_fp8_halves_kv_cache() -> None:
    fp16_kv = mod.estimate_vram(params_b=8, kv_dtype="FP16", context_len=16384)
    fp8_kv = mod.estimate_vram(params_b=8, kv_dtype="FP8", context_len=16384)
    assert round(fp8_kv["kv_cache_vram_gib"] * 2, 2) == round(fp16_kv["kv_cache_vram_gib"], 2)


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("estimate_vram", {"params_b": 7})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("estimate_vram", {"params_b": -1})["ok"] is False
    assert mod.handle_tool("estimate_vram", {"params_b": 7, "quant": "Q99"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"params_b": 8, "quant": "INT4"})
    assert mod.main(["--tool", "estimate_vram", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["weight_vram_gib"] < 5.0
