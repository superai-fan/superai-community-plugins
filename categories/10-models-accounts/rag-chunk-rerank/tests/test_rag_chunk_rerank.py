"""Tests for rag-chunk-rerank plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import rag_chunk_rerank as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-rag-chunk-rerank"
    assert manifest["slug"] == "rag-chunk-rerank"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/rag-chunk-rerank"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_rerank_chunks_promotes_exact_phrase() -> None:
    chunks = [
        {"id": "c1", "text": "General database scaling overview.", "position": 0, "score": 0.8},
        {"id": "c2", "text": "Circuit breaker timeout resets after half-open probes.", "position": 1, "score": 0.5},
        {"id": "c3", "text": "Retry backoff notes without timeout settings.", "position": 2, "score": 0.4},
    ]
    res = mod.rerank_chunks("circuit breaker timeout", chunks, top_k=2)
    assert res["ranked"][0]["id"] == "c2"
    assert res["ranked"][0]["breakdown"]["phrase"] == 1.0
    assert res["ranked"][0]["rank_delta"] == 1


def test_rerank_chunks_mmr_penalizes_duplicate() -> None:
    chunks = [
        {"id": "dup1", "text": "alpha beta gamma delta"},
        {"id": "dup2", "text": "alpha beta gamma delta"},
        {"id": "div", "text": "alpha unique epsilon zeta"},
    ]
    res = mod.rerank_chunks("alpha", chunks, top_k=2, lambda_mmr=0.5)
    ids = [r["id"] for r in res["ranked"]]
    assert "div" in ids


def test_reciprocal_rank_fusion() -> None:
    fused = mod.reciprocal_rank_fusion([["a", "b", "c"], ["b", "a", "d"]], k=10, top_k=3)
    assert fused["fused"][0]["id"] in ("a", "b")
    assert fused["fused"][0]["list_hits"] == 2
    assert len(fused["fused"]) == 3


def test_explain_pair_identifies_winner() -> None:
    out = mod.explain_pair(
        "token budget",
        {"id": "a", "text": "Manage strict token budget caps."},
        {"id": "b", "text": "Unrelated UI theme settings."},
    )
    assert out["winner"] == "a"
    assert out["advantage_a_minus_b"]["phrase"] == 1.0


def test_evaluate_ranking_metrics() -> None:
    m = mod.evaluate_ranking(["x", "r1", "y", "r2"], ["r1", "r2"], k=4)
    assert m["hit_at_k"] == 1.0
    assert m["mrr"] == 0.5
    assert 0.0 < m["ndcg_at_k"] < 1.0


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("evaluate_ranking", {"ranked_ids": ["a"], "relevant_ids": ["a"]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("rerank_chunks", {"query": "", "chunks": [{"id": "1", "text": "x"}]})["ok"] is False
    assert mod.handle_tool("rerank_chunks", {"query": "x", "chunks": [{"id": "1", "text": "x"}], "lambda_mmr": 1.5})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"rankings": [["a", "b"], ["b", "a"]]})
    assert mod.main(["--tool", "reciprocal_rank_fusion", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert len(out["result"]["fused"]) == 2
