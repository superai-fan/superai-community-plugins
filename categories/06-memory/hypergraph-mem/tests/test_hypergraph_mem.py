import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


EDGES = [
    {"id": "e1", "label": "design", "nodes": ["alice", "bob", "api_v2"], "weight": 2.0},
    {"id": "e2", "label": "review", "nodes": ["alice", "bob", "spec"], "weight": 1.0},
    {"id": "e3", "label": "deploy", "nodes": ["bob", "carol", "prod"], "weight": 1.5},
    {"id": "e4", "label": "incident", "nodes": ["carol", "dave", "prod"], "weight": 1.0},
]


def test_manifest_contract():
    manifest_path = Path(__file__).resolve().parent.parent / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(data.keys()) == expected_keys
    assert data["id"] == PLUGIN_ID == "superai-hypergraph-mem"
    assert data["slug"] == "hypergraph-mem"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_build_hypergraph_stats():
    resp = handle_tool("build_hypergraph", {"hyperedges": EDGES})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["hyperedge_count"] == 4
    assert res["node_count"] == 7
    assert res["total_incidences"] == 12
    assert res["avg_arity"] == 3.0


def test_expand_graph_clique_and_star():
    clq = handle_tool("expand_graph", {"hyperedges": EDGES, "mode": "clique"})
    assert clq["ok"] is True
    assert clq["result"]["expanded_edge_count"] > 4
    top_edge = clq["result"]["edges"][0]
    assert top_edge["src"] == "alice" and top_edge["dst"] == "bob"
    assert top_edge["weight"] == 3.0

    star = handle_tool("expand_graph", {"hyperedges": EDGES, "mode": "star"})
    assert star["ok"] is True
    assert star["result"]["expanded_edge_count"] == 12


def test_cooccurrence_search_all_and_any():
    r_all = handle_tool("cooccurrence_search", {"hyperedges": EDGES, "seeds": ["alice", "bob"], "mode": "all"})
    assert r_all["ok"] is True
    assert r_all["result"]["matched_hyperedge_count"] == 2
    assert r_all["result"]["companions"][0]["entity"] == "api_v2"

    r_any = handle_tool("cooccurrence_search", {"hyperedges": EDGES, "seeds": ["dave", "api_v2"], "mode": "any"})
    assert r_any["ok"] is True
    assert r_any["result"]["matched_hyperedge_count"] == 2


def test_degree_stats_hubs():
    resp = handle_tool("degree_stats", {"hyperedges": EDGES, "top_k": 3})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["top_hubs"][0] == {"entity": "bob", "degree": 3}
    assert res["arity_histogram"] == {"3": 4}


def test_find_hyperpath_found_and_missing():
    ok = handle_tool("find_hyperpath", {"hyperedges": EDGES, "source": "alice", "target": "dave"})
    assert ok["ok"] is True
    assert ok["result"]["found"] is True
    assert ok["result"]["hops"] == 3

    miss = handle_tool("find_hyperpath", {"hyperedges": EDGES, "source": "alice", "target": "unknown"})
    assert miss["ok"] is True
    assert miss["result"]["found"] is False


def test_self_hyperpath():
    resp = handle_tool("find_hyperpath", {"hyperedges": EDGES, "source": "bob", "target": "bob"})
    assert resp["ok"] is True
    assert resp["result"]["found"] is True and resp["result"]["hops"] == 0


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("build_hypergraph", {"hyperedges": []})["ok"] is False
    assert handle_tool("expand_graph", {"hyperedges": EDGES, "mode": "invalid"})["ok"] is False
    assert handle_tool("cooccurrence_search", {"hyperedges": EDGES, "seeds": []})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "degree_stats", "--args", json.dumps({"hyperedges": EDGES})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "degree_stats", "--args", "{bad"])
    assert rc_bad == 2
