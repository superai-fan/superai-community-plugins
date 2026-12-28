import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


EDGES = [
    ["a", "b"], ["b", "c"], ["a", "c"],  # triangle (2-core)
    ["c", "bridge"],
    ["bridge", "d"], ["d", "e"], ["e", "f"], ["d", "f"],  # second triangle (2-core)
    ["f", "leaf"],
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
    assert data["id"] == PLUGIN_ID == "superai-kg-centrality-hub"
    assert data["slug"] == "kg-centrality-hub"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_betweenness_spots_bridge():
    resp = handle_tool("betweenness_centrality", {"edges": EDGES, "directed": False})
    assert resp["ok"] is True
    top_node = resp["result"]["top"][0]["entity"]
    assert top_node in ("bridge", "c", "d")
    assert resp["result"]["scores"]["leaf"] == 0.0


def test_closeness_centrality_disconnected_safe():
    edges = [["a", "b"], ["b", "c"], ["x", "y"]]
    resp = handle_tool("closeness_centrality", {"edges": edges, "directed": False})
    assert resp["ok"] is True
    scores = resp["result"]["scores"]
    assert scores["b"] > scores["a"]
    assert scores["a"] > scores["x"]


def test_eigenvector_katz_convergence():
    resp = handle_tool("eigenvector_katz", {"edges": EDGES, "alpha": 0.1, "max_iter": 100})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["residual"] < 1e-4
    assert len(res["top_eigenvector"]) >= 5
    assert len(res["top_katz"]) >= 5


def test_k_core_decomposition_exact():
    resp = handle_tool("k_core_decomposition", {"edges": EDGES})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["degeneracy"] == 2
    assert set(res["max_core_nodes"]) == {"a", "b", "c", "bridge", "d", "e", "f"}
    assert res["core_numbers"]["bridge"] == 2
    assert res["core_numbers"]["leaf"] == 1


def test_hub_leaderboard():
    resp = handle_tool("hub_leaderboard", {"edges": EDGES, "top_k": 4})
    assert resp["ok"] is True
    lb = resp["result"]["leaderboard"]
    assert len(lb) == 4
    assert lb[0]["composite_score"] >= lb[-1]["composite_score"]


def test_directed_star_graph():
    star = [["center", "n1"], ["center", "n2"], ["center", "n3"]]
    resp = handle_tool("closeness_centrality", {"edges": star, "directed": True})
    assert resp["ok"] is True
    assert resp["result"]["scores"]["center"] == 1.0
    assert resp["result"]["scores"]["n1"] == 0.0


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("betweenness_centrality", {"edges": []})["ok"] is False
    assert handle_tool("eigenvector_katz", {"edges": EDGES, "alpha": 1.5})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "k_core_decomposition", "--args", json.dumps({"edges": EDGES})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["result"]["degeneracy"] == 2

    rc_bad = main(["--tool", "k_core_decomposition", "--args", "{bad"])
    assert rc_bad == 2
