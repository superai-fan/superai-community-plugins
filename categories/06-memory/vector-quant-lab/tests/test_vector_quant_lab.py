"""Tests for vector-quant-lab plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import vector_quant_lab as mod

VECTORS = [
    {"id": "v1", "values": [1.0, 0.2, -0.5, 0.8, -0.1, 0.4, 0.9, -0.6]},
    {"id": "v2", "values": [0.9, 0.3, -0.4, 0.7, -0.2, 0.5, 0.8, -0.5]},
    {"id": "v3", "values": [-0.8, 0.1, 0.9, -0.7, 0.6, -0.4, -0.2, 0.8]},
    {"id": "v4", "values": [0.0, 0.9, 0.1, 0.2, 0.8, 0.3, -0.7, 0.4]},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-vector-quant-lab"
    assert manifest["slug"] == "vector-quant-lab"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_search_vectors_metrics() -> None:
    q = [1.0, 0.2, -0.5, 0.8, -0.1, 0.4, 0.9, -0.6]
    for metric in ("cosine", "dot", "l2"):
        res = mod.search_vectors(VECTORS, q, metric=metric, top_k=2)
        assert res["results"][0]["id"] == "v1"
        assert res["results"][1]["id"] == "v2"


def test_quantize_int8_fidelity() -> None:
    res = mod.quantize_int8(VECTORS, mode="per_vector", include_quantized=True)
    assert res["compression_ratio"] > 2.5
    assert res["avg_cosine_fidelity"] > 0.999
    assert res["mse"] < 1e-4
    assert len(res["quantized"]) == 4


def test_quantize_int8_global_mode() -> None:
    res = mod.quantize_int8(VECTORS, mode="global")
    assert res["compression_ratio"] > 3.5
    assert res["avg_cosine_fidelity"] > 0.999


def test_quantize_binary_search() -> None:
    res = mod.quantize_binary(VECTORS, query=VECTORS[0]["values"], top_k=2)
    assert res["compression_ratio"] == 32.0
    assert res["results"][0]["id"] == "v1"
    assert res["results"][0]["hamming_distance"] == 0


def test_benchmark_quantization_recall() -> None:
    queries = [VECTORS[0]["values"], VECTORS[2]["values"]]
    bm = mod.benchmark_quantization(VECTORS, queries, k=2, metric="cosine")
    assert bm["int8"]["recall_at_k"] == 1.0
    assert bm["binary_1bit"]["compression_ratio"] == 32.0
    assert 0.5 <= bm["binary_1bit"]["recall_at_k"] <= 1.0


def test_vector_stats() -> None:
    st = mod.vector_stats(VECTORS)
    assert st["vector_count"] == 4
    assert st["dimension"] == 8
    assert st["float32_bytes"] == 128
    assert st["sparsity_ratio"] > 0.0


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("search_vectors", {"vectors": VECTORS, "query": [1.0, 2.0]})["ok"] is False
    assert mod.handle_tool("search_vectors", {"vectors": VECTORS, "query": VECTORS[0]["values"], "metric": "bad"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"vectors": VECTORS}
    assert mod.main(["--tool", "vector_stats", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["dimension"] == 8
