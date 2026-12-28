"""Tests for graph-algo-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import graph_algo_kit as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-graph-algo-kit"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_traverse_bfs_and_dfs() -> None:
    edges = [["A", "B"], ["A", "C"], ["B", "D"], ["C", "D"]]
    bfs = mod.traverse_graph(edges, source="A", method="bfs", directed=True)
    assert bfs["order"] == ["A", "B", "C", "D"]
    assert bfs["depths"]["D"] == 2

    dfs = mod.traverse_graph(edges, source="A", method="dfs", directed=True)
    assert dfs["order"][0] == "A" and dfs["visited_count"] == 4


def test_shortest_path_dijkstra() -> None:
    edges = [["A", "B", 2], ["B", "C", 3], ["A", "C", 10], ["C", "D", 1]]
    res = mod.shortest_path(edges, source="A", target="D", directed=True)
    assert res["reachable"] is True
    assert res["distance"] == 6.0
    assert res["path"] == ["A", "B", "C", "D"]


def test_topological_sort_dag_and_cycle() -> None:
    dag = mod.topological_sort([["build", "test"], ["test", "deploy"], ["lint", "test"]])
    assert dag["is_dag"] is True
    assert dag["order"].index("build") < dag["order"].index("test") < dag["order"].index("deploy")

    cyc = mod.topological_sort([["A", "B"], ["B", "C"], ["C", "A"]])
    assert cyc["is_dag"] is False
    assert len(cyc["cycle"]) >= 4


def test_components_bridges_and_mst() -> None:
    edges = [["A", "B", 1], ["B", "C", 2], ["C", "A", 4], ["C", "D", 3]]
    res = mod.components_and_mst(edges, nodes=["Z"])
    assert res["component_count"] == 2
    assert ["C", "D"] in res["bridges"]
    assert res["mst_weight"] == 6.0


def test_node_centrality_identifies_hub() -> None:
    edges = [["A", "B"], ["B", "C"], ["C", "D"], ["D", "E"]]
    res = mod.node_centrality(edges, directed=False)
    assert res["top_nodes"][0] == "C"
    assert abs(res["centrality"]["C"]["betweenness"] - 0.6667) < 0.001


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("shortest_path", {"edges": [["A", "B", -2]], "source": "A"})["ok"] is False
    assert mod.handle_tool("traverse_graph", {"edges": [["A", "B"]], "source": "MISSING"})["ok"] is False
    assert mod.handle_tool("traverse_graph", {"edges": [["A", "B"]], "source": "A", "method": "iddfs"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("topological_sort", {"edges": [["x", "y"]]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "topological_sort"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"edges": [["A", "B", 1], ["B", "C", 2]], "source": "A", "target": "C"})
    assert mod.main(["--tool", "shortest_path", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["distance"] == 3.0
