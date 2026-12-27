"""Tests for graph-path-recall plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import graph_path_recall as mod

SAMPLE_EDGES = [
    {"src": "bm25", "dst": "rrf", "rel": "feeds", "weight": 1.0},
    {"src": "ngram", "dst": "rrf", "rel": "feeds", "weight": 1.0},
    {"src": "rrf", "dst": "recall", "rel": "improves", "weight": 1.0},
    {"src": "bm25", "dst": "recall", "rel": "direct", "weight": 5.0},
    {"src": "recall", "dst": "answer", "rel": "grounds", "weight": 1.0},
    {"src": "answer", "dst": "eval", "rel": "measured_by", "weight": 1.0},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-graph-path-recall"
    assert manifest["slug"] == "graph-path-recall"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_shortest_path_bfs_and_weighted() -> None:
    bfs = mod.shortest_path(SAMPLE_EDGES, "bm25", "recall", directed=True, weighted=False)
    assert bfs["found"] is True
    assert bfs["hops"] == 1
    assert bfs["path"] == ["bm25", "recall"]

    dij = mod.shortest_path(SAMPLE_EDGES, "bm25", "recall", directed=True, weighted=True)
    assert dij["found"] is True
    assert dij["path"] == ["bm25", "rrf", "recall"]
    assert dij["total_cost"] == 2.0


def test_shortest_path_missing_and_same() -> None:
    assert mod.shortest_path(SAMPLE_EDGES, "eval", "bm25", directed=True)["found"] is False
    same = mod.shortest_path(SAMPLE_EDGES, "bm25", "bm25")
    assert same["found"] is True and same["hops"] == 0


def test_spreading_activation_ranks_seed_and_neighbors() -> None:
    res = mod.spreading_activation(SAMPLE_EDGES, ["bm25"], damping=0.85, iterations=25, top_k=5)
    nodes = [r["node"] for r in res["ranked"]]
    assert nodes[0] == "bm25"
    assert "rrf" in nodes[:4]
    assert "recall" in nodes[:4]


def test_extract_subgraph_hops_and_relation_filter() -> None:
    sub = mod.extract_subgraph(SAMPLE_EDGES, ["rrf"], hops=1)
    assert sub["node_count"] == 4
    filtered = mod.extract_subgraph(SAMPLE_EDGES, ["rrf"], hops=2, relations=["feeds"])
    assert filtered["edge_count"] == 2


def test_rank_hubs_bridges() -> None:
    res = mod.rank_hubs_bridges(SAMPLE_EDGES, top_k=5)
    assert "recall" in res["bridge_nodes"]
    assert "answer" in res["bridge_nodes"]
    assert res["top_hubs"][0]["degree"] >= 3


def test_graph_summary_with_isolated() -> None:
    s = mod.graph_summary(SAMPLE_EDGES, nodes=["orphan"], directed=True)
    assert s["node_count"] == 7
    assert s["edge_count"] == 6
    assert s["component_count"] == 2
    assert s["isolated_nodes"] == ["orphan"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("spreading_activation", {"edges": SAMPLE_EDGES, "seeds": ["nope"]})["ok"] is False
    assert mod.handle_tool("spreading_activation", {"edges": SAMPLE_EDGES, "seeds": ["bm25"], "damping": 1.2})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"edges": SAMPLE_EDGES, "source": "bm25", "target": "eval"}
    assert mod.main(["--tool", "shortest_path", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["found"] is True
