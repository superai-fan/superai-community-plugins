"""Tests for graph-community-iq plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import graph_community_iq as mod

EDGES = [
    {"src": "a1", "dst": "a2", "weight": 2.0},
    {"src": "a2", "dst": "a3", "weight": 2.0},
    {"src": "a3", "dst": "a1", "weight": 2.0},
    {"src": "b1", "dst": "b2", "weight": 2.0},
    {"src": "b2", "dst": "b3", "weight": 2.0},
    {"src": "b3", "dst": "b1", "weight": 2.0},
    {"src": "a1", "dst": "b1", "weight": 0.5},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-graph-community-iq"
    assert manifest["slug"] == "graph-community-iq"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_detect_communities_finds_two_clusters() -> None:
    res = mod.detect_communities(EDGES)
    assert res["community_count"] == 2
    assert res["modularity"] > 0.4
    assert res["inter_edges"] == 1
    assert res["intra_edges"] == 6


def test_score_modularity_beats_single_cluster() -> None:
    good = {"a1": "c0", "a2": "c0", "a3": "c0", "b1": "c1", "b2": "c1", "b3": "c1"}
    single = {k: "c0" for k in good}
    assert mod.score_modularity(EDGES, good)["modularity"] > mod.score_modularity(EDGES, single)["modularity"]


def test_find_bridge_edges() -> None:
    br = mod.find_bridge_edges(EDGES)
    assert br["bridge_edge_count"] == 1
    assert br["bridge_edges"][0]["src"] == "a1"
    assert br["bridge_edges"][0]["dst"] == "b1"


def test_compare_partitions() -> None:
    pa = {"a1": "c0", "a2": "c0", "b1": "c1", "b2": "c1"}
    pb = {"a1": "x", "a2": "x", "b1": "y", "b2": "y"}
    cmp_res = mod.compare_partitions(pa, pb)
    assert cmp_res["rand_index"] == 1.0
    assert cmp_res["purity_a_to_b"] == 1.0


def test_cluster_summaries() -> None:
    cs = mod.cluster_summaries(EDGES)
    assert cs["community_count"] == 2
    assert all(s["internal_density"] == 1.0 for s in cs["summaries"])


def test_validation_errors() -> None:
    assert mod.handle_tool("detect_communities", {"edges": []})["ok"] is False
    assert mod.handle_tool("compare_partitions", {"partition_a": {"a": "0"}, "partition_b": {"a": "1"}})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"edges": EDGES}
    assert mod.main(["--tool", "detect_communities", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["community_count"] == 2
