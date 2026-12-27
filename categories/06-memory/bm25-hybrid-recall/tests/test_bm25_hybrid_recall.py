"""Tests for bm25-hybrid-recall plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import bm25_hybrid_recall as mod

SAMPLE_DOCS = [
    {
        "id": "m1",
        "title": "Retry Backoff Policy",
        "text": "Use exponential retry backoff with jitter for flaky RPC gateways.",
        "tags": ["reliability", "python"],
        "source": "notes",
        "timestamp": "2026-10-01T00:00:00Z",
    },
    {
        "id": "m2",
        "title": "记忆检索架构",
        "text": "本地记忆检索使用 BM25 倒排索引与字符 n-gram 进行 RRF 混合召回。",
        "tags": ["memory", "cjk", "bm25"],
        "source": "design",
        "timestamp": "2026-12-01T00:00:00Z",
    },
    {
        "id": "m3",
        "title": "Vector Free Search",
        "text": "Hybrid keyword search avoids heavy GPU embeddings and handles CJK bigrams cleanly.",
        "tags": ["memory", "search"],
        "source": "design",
        "timestamp": "2026-12-15T00:00:00Z",
    },
    {
        "id": "m4",
        "title": "Old Retry Note",
        "text": "Use exponential retry backoff policy with fixed sleep interval.",
        "tags": ["reliability", "legacy"],
        "source": "archive",
        "timestamp": "2025-01-01T00:00:00Z",
    },
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-bm25-hybrid-recall"
    assert manifest["slug"] == "bm25-hybrid-recall"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"] == "https://superai.fan/plugins/bm25-hybrid-recall"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_tokenize_en_cjk_bigrams() -> None:
    out = mod.tokenize_text("The 记忆检索 engine runs BM25 词", remove_stopwords=True, ngram_size=3)
    assert "the" not in out["tokens"]
    assert "记忆" in out["tokens"]
    assert "忆检" in out["tokens"]
    assert "检索" in out["tokens"]
    assert "词" in out["tokens"]
    assert "bm25" in out["tokens"]
    assert out["ngram_count"] > 0


def test_build_index_stats() -> None:
    res = mod.build_index(SAMPLE_DOCS, top_idf_limit=5)
    assert res["total_docs"] == 4
    assert res["vocab_size"] > 10
    assert res["avg_doc_length"] > 0
    assert res["unique_tags"] == 7
    assert len(res["top_idf_terms"]) == 5


def test_hybrid_search_cjk_and_rrf() -> None:
    res = mod.hybrid_search(SAMPLE_DOCS, "记忆检索 RRF", top_k=3)
    assert res["returned"] >= 1
    assert res["results"][0]["id"] == "m2"
    assert res["results"][0]["rank"] == 1
    assert res["results"][0]["rrf_contributions"]["bm25"] > 0


def test_hybrid_search_filters_and_recency_decay() -> None:
    filtered = mod.hybrid_search(
        SAMPLE_DOCS,
        "retry backoff",
        filters={"source": "notes", "tags": ["python"]},
    )
    assert [r["id"] for r in filtered["results"]] == ["m1"]

    decayed = mod.hybrid_search(
        SAMPLE_DOCS,
        "exponential retry backoff",
        half_life_days=90.0,
        reference_time="2026-12-20T00:00:00Z",
    )
    assert decayed["results"][0]["id"] == "m1"
    by_id = {r["id"]: r for r in decayed["results"]}
    assert by_id["m1"]["recency_multiplier"] > by_id["m4"]["recency_multiplier"]


def test_hybrid_search_ngram_typo_tolerance() -> None:
    res = mod.hybrid_search(SAMPLE_DOCS, "embeddngs bigrm", top_k=2)
    assert res["returned"] >= 1
    assert res["results"][0]["id"] == "m3"
    assert res["results"][0]["ngram_score"] > 0


def test_explain_match_matched_and_unmatched() -> None:
    hit = mod.explain_match(SAMPLE_DOCS, "BM25 记忆检索", "m2")
    assert hit["matched"] is True
    assert hit["rank"] == 1
    assert hit["shared_ngram_count"] > 0
    assert len(hit["breakdown"]["bm25_terms"]) >= 2

    miss = mod.explain_match(SAMPLE_DOCS, "zzzzzzqqqqq", "m1")
    assert miss["matched"] is False
    assert miss["score"] == 0.0


def test_evaluate_recall_metrics() -> None:
    queries = [
        {"query": "记忆检索 RRF", "relevant_ids": ["m2"]},
        {"query": "retry backoff", "relevant_ids": ["m1", "m4"]},
    ]
    res = mod.evaluate_recall(SAMPLE_DOCS, queries, k=2)
    assert res["num_queries"] == 2
    assert res["recall_at_k"] == 1.0
    assert res["hit_rate_at_k"] == 1.0
    assert res["mrr"] == 1.0
    assert 0.9 <= res["ndcg_at_k"] <= 1.0


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown_tool", {})["ok"] is False
    assert mod.handle_tool("hybrid_search", {"documents": SAMPLE_DOCS, "query": "   "})["ok"] is False
    assert mod.handle_tool("explain_match", {"documents": SAMPLE_DOCS, "query": "retry", "doc_id": "missing"})["ok"] is False
    assert mod.handle_tool("build_index", {"documents": [{"id": "dup", "text": "a"}, {"id": "dup", "text": "b"}]})["ok"] is False

    ok = mod.handle_tool("tokenize_text", {"text": "hybrid recall"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "tokenize_text"

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "hybrid_search", "--args", json.dumps({"documents": SAMPLE_DOCS, "query": "CJK bigrams", "top_k": 1})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["results"][0]["id"] == "m3"
