"""Tests for dedupe-simhash-lab plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dedupe_simhash_lab as mod

DOCS = [
    {"id": "d1", "text": "Use exponential retry backoff with jitter for RPC gateways", "timestamp": "2026-01-01", "score": 0.7},
    {"id": "d2", "text": "Use exponential retry backoff with jitter for RPC gateways safely", "timestamp": "2026-06-01", "score": 0.9},
    {"id": "d3", "text": "Markdown header chunker preserves heading breadcrumbs across sections", "timestamp": "2026-03-01", "score": 0.8},
    {"id": "d4", "text": "本地记忆检索使用 BM25 与 RRF 混合召回", "timestamp": "2026-05-01", "score": 0.6},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-dedupe-simhash-lab"
    assert manifest["slug"] == "dedupe-simhash-lab"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_compute_simhash_hex_and_cjk() -> None:
    res = mod.compute_simhash(["hello world test", {"id": "zh", "text": "记忆检索混合召回"}], shingle_size=1)
    assert res["count"] == 2
    assert len(res["fingerprints"][0]["simhash_hex"]) == 16
    assert res["fingerprints"][1]["id"] == "zh"


def test_compare_pair_identical_and_near_dup() -> None:
    same = mod.compare_pair("bm25 rrf hybrid recall", "bm25 rrf hybrid recall")
    assert same["hamming_distance"] == 0
    assert same["exact_jaccard"] == 1.0
    assert same["minhash_jaccard"] == 1.0

    near = mod.compare_pair(DOCS[0]["text"], DOCS[1]["text"], shingle_size=1)
    assert near["exact_jaccard"] > 0.8
    assert near["simhash_similarity"] > 0.7


def test_minhash_lsh_pairs_finds_dup() -> None:
    res = mod.minhash_lsh_pairs(DOCS, num_perm=64, bands=16, min_jaccard=0.6, shingle_size=1)
    assert res["match_count"] >= 1
    assert res["matches"][0]["pair"] == ["d1", "d2"]


def test_dedupe_memories_simhash_and_keep_strategies() -> None:
    res_long = mod.dedupe_memories(DOCS, method="simhash", max_hamming=16, keep_strategy="longest", shingle_size=1)
    assert res_long["kept_count"] == 3
    assert "d2" in res_long["kept_ids"]
    assert "d1" in res_long["dropped_ids"]

    res_mh = mod.dedupe_memories(DOCS, method="minhash", min_jaccard=0.6, keep_strategy="highest_score", shingle_size=1)
    assert "d2" in res_mh["kept_ids"]


def test_benchmark_dedupe_metrics() -> None:
    bm = mod.benchmark_dedupe(DOCS, exact_threshold=0.6, max_hamming=16, num_perm=64, shingle_size=1)
    assert bm["exact_duplicate_pairs"] == 1
    assert bm["minhash"]["recall"] == 1.0
    assert bm["simhash"]["recall"] == 1.0


def test_shingle_size_validation() -> None:
    assert mod.handle_tool("compute_simhash", {"texts": ["abc"], "shingle_size": 9})["ok"] is False
    assert mod.handle_tool("minhash_lsh_pairs", {"documents": DOCS, "num_perm": 64, "bands": 10})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("dedupe_memories", {"documents": DOCS, "method": "bad"})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compare_pair", "--args", json.dumps({"left": "a b c", "right": "a b c"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["hamming_distance"] == 0
