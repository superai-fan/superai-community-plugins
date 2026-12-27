"""Tests for concept-map-bridge plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import concept_map_bridge as mod

DOCS = [
    {"id": "d1", "title": "BM25", "text": "BM25 inverted index ranking baseline", "cluster": "retrieval"},
    {"id": "d2", "title": "RRF", "text": "Ranking fusion combines signals using RRF", "cluster": "fusion"},
    {"id": "d3", "title": "Decay", "text": "RRF memory pruning applies decay curves", "cluster": "lifecycle"},
    {"id": "d4", "title": "Isolated", "text": "Unrelated quantum optics note", "cluster": "other"},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-concept-map-bridge"
    assert manifest["slug"] == "concept-map-bridge"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_build_concept_matrix() -> None:
    res = mod.build_concept_matrix(DOCS, min_df=2)
    assert res["doc_count"] == 4
    concepts = {c["concept"] for c in res["top_concepts"]}
    assert "ranking" in concepts and "rrf" in concepts


def test_find_bridge_concepts() -> None:
    res = mod.find_bridge_concepts(DOCS, top_k=5)
    assert res["cluster_count"] == 4
    names = {b["concept"] for b in res["bridges"]}
    assert "ranking" in names and "rrf" in names
    assert all(b["cluster_count"] >= 2 for b in res["bridges"])


def test_link_documents() -> None:
    lk = mod.link_documents(DOCS, min_shared=1)
    pairs = {tuple(r["pair"]) for r in lk["links"]}
    assert ("d1", "d2") in pairs
    assert ("d2", "d3") in pairs


def test_topic_coverage() -> None:
    cov = mod.topic_coverage(DOCS, ["bm25", "rrf", "encryption"])
    assert cov["covered_topics"] == 2
    assert cov["missing_topics"] == ["encryption"]
    assert cov["coverage_ratio"] == round(2 / 3, 4)


def test_suggest_reading_path() -> None:
    p = mod.suggest_reading_path(DOCS, "d1", "d3")
    assert p["found"] is True
    assert p["path"] == ["d1", "d2", "d3"]
    assert p["hops"] == 2

    miss = mod.suggest_reading_path(DOCS, "d1", "d4")
    assert miss["found"] is False


def test_validation_errors() -> None:
    assert mod.handle_tool("suggest_reading_path", {"documents": DOCS, "start_id": "d1", "end_id": "nope"})["ok"] is False
    assert mod.handle_tool("topic_coverage", {"documents": DOCS, "topics": []})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"documents": DOCS, "start_id": "d1", "end_id": "d3"}
    assert mod.main(["--tool", "suggest_reading_path", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["hops"] == 2
