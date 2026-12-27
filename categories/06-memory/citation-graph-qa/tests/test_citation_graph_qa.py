"""Tests for citation-graph-qa plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import citation_graph_qa as mod

CITATIONS = [
    {"src": "survey1", "dst": "bm25"},
    {"src": "survey1", "dst": "rrf"},
    {"src": "survey2", "dst": "bm25"},
    {"src": "survey2", "dst": "rrf"},
    {"src": "rrf", "dst": "bm25"},
    {"src": "note3", "dst": "bm25"},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-citation-graph-qa"
    assert manifest["slug"] == "citation-graph-qa"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_compute_pagerank_surfaces_foundational() -> None:
    res = mod.compute_pagerank(CITATIONS, top_k=3)
    assert res["top_nodes"][0]["id"] == "bm25"
    assert abs(sum(res["scores"].values()) - 1.0) < 1e-4


def test_compute_hits_hubs_and_authorities() -> None:
    res = mod.compute_hits(CITATIONS, top_k=2)
    assert res["authorities"][0]["id"] == "bm25"
    hub_ids = {h["id"] for h in res["hubs"]}
    assert "survey1" in hub_ids and "survey2" in hub_ids


def test_find_cocitations() -> None:
    res = mod.find_cocitations(CITATIONS, min_count=2)
    assert res["pair_count"] == 1
    assert res["cocitations"][0]["pair"] == ["bm25", "rrf"]
    assert res["cocitations"][0]["cocitation_count"] == 2


def test_detect_cycles_clean_and_cyclic() -> None:
    assert mod.detect_cycles(CITATIONS)["acyclic"] is True

    cyclic = CITATIONS + [
        {"src": "bm25", "dst": "rrf"},
        {"src": "note3", "dst": "note3"},
    ]
    res = mod.detect_cycles(cyclic)
    assert res["acyclic"] is False
    assert res["self_citation_count"] == 1
    assert res["cycle_count"] == 1


def test_rank_foundational() -> None:
    res = mod.rank_foundational(CITATIONS, top_k=3)
    assert res["ranked"][0]["id"] == "bm25"
    assert res["ranked"][0]["in_degree"] == 4


def test_validation_errors() -> None:
    assert mod.handle_tool("compute_pagerank", {"citations": []})["ok"] is False
    assert mod.handle_tool("compute_pagerank", {"citations": CITATIONS, "damping": 1.0})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"citations": CITATIONS, "top_k": 2}
    assert mod.main(["--tool", "rank_foundational", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["ranked"][0]["id"] == "bm25"
