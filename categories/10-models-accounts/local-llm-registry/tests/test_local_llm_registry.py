"""Tests for superai-local-llm-registry."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import local_llm_registry as mod  # noqa: E402


def _catalog() -> list[dict]:
    return [
        {"id": "llama:8b-q4", "family": "llama", "format": "ollama", "params_b": 8, "quantization": "Q4_K_M", "context_length": 32768, "capabilities": ["chat", "tools"]},
        {"id": "coder:14b-q8", "family": "qwen", "format": "gguf", "params_b": 14, "quantization": "Q8_0", "context_length": 16384, "capabilities": ["chat", "code"]},
        {"id": "tiny:1.5b-fp16", "family": "qwen", "format": "gguf", "params_b": 1.5, "quantization": "FP16", "context_length": 4096, "capabilities": ["chat"]},
    ]


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-local-llm-registry"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert len(manifest) == 14


def test_estimate_vram_scales_with_quantization() -> None:
    q4 = mod.estimate_vram(8.0, "Q4_K_M", context_length=4096, available_vram_gb=12.0)
    q8 = mod.estimate_vram(8.0, "Q8_0", context_length=4096, available_vram_gb=12.0)
    fp16 = mod.estimate_vram(8.0, "FP16", context_length=4096, available_vram_gb=12.0)
    assert q4["weights_gb"] < q8["weights_gb"] < fp16["weights_gb"]
    assert q4["fits_vram"] is True
    assert fp16["fits_vram"] is False
    assert q4["kv_cache_gb"] > 0


def test_kv_cache_quant_reduces_memory() -> None:
    kv16 = mod.estimate_vram(8.0, "Q4_K_M", context_length=32768, kv_cache_quant="FP16")
    kv4 = mod.estimate_vram(8.0, "Q4_K_M", context_length=32768, kv_cache_quant="Q4_0")
    assert kv4["kv_cache_gb"] < kv16["kv_cache_gb"]


def test_match_models_constraints() -> None:
    res = mod.match_models(_catalog(), required_capabilities=["chat"], min_context=8192, max_vram_gb=10.0)
    assert [m["id"] for m in res["matches"]] == ["llama:8b-q4"]
    assert res["rejected_count"] == 2

    code_res = mod.match_models(_catalog(), required_capabilities=["code"], formats=["gguf"])
    assert [m["id"] for m in code_res["matches"]] == ["coder:14b-q8"]


def test_merge_manifests_deduplicates_and_unions_metadata() -> None:
    m1 = {
        "source": "ollama-local",
        "models": [
            {"id": "llama:8b-q4", "family": "llama", "params_b": 8, "quantization": "Q4_K_M", "context_length": 8192, "capabilities": ["chat"], "updated_at": "2026-01-01"}
        ],
    }
    m2 = {
        "source": "gguf-dir",
        "models": [
            {"id": "llama-8b-q4.gguf", "family": "llama", "params_b": 8, "quantization": "Q4_K_M", "context_length": 32768, "capabilities": ["tools"], "tags": ["local"], "updated_at": "2026-02-01"}
        ],
    }
    merged = mod.merge_manifests([m1, m2], conflict_policy="prefer_latest")
    assert merged["unique_models"] == 1
    assert merged["duplicates_merged"] == 1
    entry = merged["models"][0]
    assert entry["id"] == "llama-8b-q4.gguf"
    assert entry["context_length"] == 32768
    assert entry["capabilities"] == ["chat", "tools"]
    assert entry["sources"] == ["ollama-local", "gguf-dir"]


def test_handle_tool_validation_errors() -> None:
    assert mod.handle_tool("estimate_vram", {"params_b": -1})["ok"] is False
    assert mod.handle_tool("estimate_vram", {"params_b": 7, "quantization": "UNKNOWN"})["ok"] is False
    assert mod.handle_tool("merge_manifests", {"manifests": []})["ok"] is False
    assert mod.handle_tool("nonexistent", {})["ok"] is False


def test_cli_entry(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3

    assert mod.main(["--tool", "estimate_vram", "--args", json.dumps({"params_b": 7, "quantization": "Q4"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["quantization"] == "Q4"
