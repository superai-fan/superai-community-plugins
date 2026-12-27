"""Tests for hnsw-lite-index plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import hnsw_lite_index as mod

VECTORS = [
    {"id": f"v{i}", "values": [float(i) / 20.0, float((i * 7) % 13) / 13.0, float((i * 3) % 11) / 11.0, 1.0 - float(i) / 25.0]}
    for i in range(24)
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-hnsw-lite-index"
    assert manifest["slug"] == "hnsw-lite-index"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_build_index_and_inspect_layers() -> None:
    idx = mod.build_index(VECTORS, metric="l2", m=4, ef_construction=16)
    assert idx["node_count"] == 24
    assert idx["layers"][0]["node_count"] == 24
    assert idx["entry_point"] is not None

    insp = mod.inspect_layers(VECTORS, metric="cosine", m=4)
    assert insp["dimension"] == 4


def test_ann_search_exact_hit_cosine_and_l2() -> None:
    q = VECTORS[7]["values"]
    cos_res = mod.ann_search(VECTORS, q, top_k=3, metric="cosine", m=6, ef_search=12)
    assert cos_res["results"][0]["id"] == "v7"
    assert cos_res["results"][0]["distance"] < 1e-5

    l2_res = mod.ann_search(VECTORS, q, top_k=3, metric="l2", m=6, ef_search=12)
    assert l2_res["results"][0]["id"] == "v7"


def test_benchmark_recall_high_accuracy() -> None:
    queries = [VECTORS[2]["values"], VECTORS[10]["values"], VECTORS[19]["values"]]
    bm = mod.benchmark_recall(VECTORS, queries, k=3, metric="l2", m=8, ef_construction=20, ef_search=16)
    assert bm["recall_at_k"] >= 0.85
    assert bm["exact_distance_evals"] == 24


def test_tune_params_sweep() -> None:
    queries = [VECTORS[3]["values"], VECTORS[15]["values"]]
    res = mod.tune_params(VECTORS, queries, k=2, m_values=[4, 8], ef_values=[6, 12], target_recall=0.9, metric="l2")
    assert len(res["trials"]) == 4
    assert res["best"]["m"] in (4, 8)


def test_deterministic_builds() -> None:
    r1 = mod.build_index(VECTORS, metric="l2", m=4)
    r2 = mod.build_index(VECTORS, metric="l2", m=4)
    assert r1["entry_point"] == r2["entry_point"]
    assert r1["layers"] == r2["layers"]


def test_validation_errors() -> None:
    assert mod.handle_tool("ann_search", {"vectors": VECTORS, "query": [1.0, 2.0]})["ok"] is False
    assert mod.handle_tool("build_index", {"vectors": VECTORS, "m": 1})["ok"] is False
    assert mod.handle_tool("build_index", {"vectors": VECTORS, "metric": "manhattan"})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"vectors": VECTORS[:8], "query": VECTORS[2]["values"], "top_k": 2, "metric": "l2", "m": 4}
    assert mod.main(["--tool", "ann_search", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["results"][0]["id"] == "v2"
