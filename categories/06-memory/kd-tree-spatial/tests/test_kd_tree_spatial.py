import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


PTS_3D = [
    {"id": f"p{i}", "vec": [float(i), float((i * 3) % 11), float((i * 7) % 13)]}
    for i in range(25)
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
    assert data["id"] == PLUGIN_ID == "superai-kd-tree-spatial"
    assert data["slug"] == "kd-tree-spatial"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_build_index_balanced():
    resp = handle_tool("build_index", {"points": PTS_3D, "split_strategy": "max_spread"})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["point_count"] == 25
    assert res["dimensions"] == 3
    assert res["height_skew"] <= 1


def test_query_knn_euclidean_exact():
    target = PTS_3D[5]["vec"]
    resp = handle_tool("query_knn", {"points": PTS_3D, "query": target, "k": 3, "metric": "euclidean"})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["neighbors"][0]["id"] == "p5"
    assert res["neighbors"][0]["distance"] == 0.0
    assert len(res["neighbors"]) == 3


def test_query_knn_manhattan():
    pts = [
        {"id": "a", "vec": [0, 0]},
        {"id": "b", "vec": [2, 2]},
        {"id": "c", "vec": [3, 0]},
    ]
    resp = handle_tool("query_knn", {"points": pts, "query": [0, 0], "k": 2, "metric": "manhattan"})
    assert resp["ok"] is True
    assert resp["result"]["neighbors"][0]["id"] == "a"
    assert resp["result"]["neighbors"][1]["id"] == "c"
    assert resp["result"]["neighbors"][1]["distance"] == 3.0


def test_query_radius_exact():
    pts = [
        {"id": "o", "vec": [0.0, 0.0]},
        {"id": "in1", "vec": [0.5, 0.0]},
        {"id": "in2", "vec": [0.0, 0.8]},
        {"id": "out", "vec": [2.0, 2.0]},
    ]
    resp = handle_tool("query_radius", {"points": pts, "query": [0.0, 0.0], "radius": 1.0})
    assert resp["ok"] is True
    assert [m["id"] for m in resp["result"]["matches"]] == ["o", "in1", "in2"]


def test_benchmark_vs_bruteforce_100pct_recall():
    queries = [[0.2, 1.1, 2.3], [12.0, 4.0, 6.0], [20.5, 8.0, 1.0]]
    resp = handle_tool("benchmark_vs_bruteforce", {"points": PTS_3D, "queries": queries, "k": 3})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["recall_at_k_exact"] == 1.0
    assert res["avg_kd_visits"] <= res["bruteforce_scans_per_query"]


def test_audit_balance_cyclic():
    resp = handle_tool("audit_balance", {"points": PTS_3D, "split_strategy": "cyclic"})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["is_balanced"] is True
    assert len(res["axis_spreads"]) == 3


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("build_index", {"points": []})["ok"] is False
    assert handle_tool("query_knn", {"points": [{"id": "a", "vec": [1, 2]}], "query": [1]})["ok"] is False
    assert handle_tool("query_radius", {"points": [{"id": "a", "vec": [1, 2]}], "query": [1, 2], "radius": -1})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "build_index", "--args", json.dumps({"points": PTS_3D})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "build_index", "--args", "{bad"])
    assert rc_bad == 2
