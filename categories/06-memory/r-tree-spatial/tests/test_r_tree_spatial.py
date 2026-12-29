import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


BOXES = [
    {"id": f"b{i}", "bbox": [float(i * 3), float((i % 4) * 5), float(i * 3 + 2), float((i % 4) * 5 + 2)]}
    for i in range(18)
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
    assert data["id"] == PLUGIN_ID == "superai-r-tree-spatial"
    assert data["slug"] == "r-tree-spatial"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_build_rtree_splits_correctly():
    resp = handle_tool("build_rtree", {"boxes": BOXES, "max_entries": 4})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["entry_count"] == 18
    assert res["height"] >= 2
    assert res["split_count"] >= 4
    assert res["leaf_count"] >= 5


def test_query_intersect_exact():
    resp = handle_tool("query_intersect", {"boxes": BOXES, "query": [0, 0, 5, 6], "max_entries": 3})
    assert resp["ok"] is True
    ids = [m["id"] for m in resp["result"]["matches"]]
    assert ids == ["b0", "b1"]


def test_query_nearest_ordered_distances():
    resp = handle_tool("query_nearest", {"boxes": BOXES, "x": 0.5, "y": 0.5, "k": 3})
    assert resp["ok"] is True
    neighbors = resp["result"]["neighbors"]
    assert neighbors[0]["id"] == "b0"
    assert neighbors[0]["distance"] == 0.0
    dists = [n["distance"] for n in neighbors]
    assert dists == sorted(dists)


def test_audit_overlap_metrics():
    resp = handle_tool("audit_overlap", {"boxes": BOXES, "max_entries": 4})
    assert resp["ok"] is True
    res = resp["result"]
    assert 0.0 <= res["index_health_score"] <= 100.0
    assert res["total_sibling_overlap_area"] >= 0.0


def test_benchmark_queries_100pct_recall():
    queries = [[0, 0, 4, 4], [10, 4, 25, 16], [40, 0, 55, 20]]
    resp = handle_tool("benchmark_queries", {"boxes": BOXES, "queries": queries, "max_entries": 3})
    assert resp["ok"] is True
    assert resp["result"]["exact_recall_ratio"] == 1.0


def test_overlapping_boxes_all_returned():
    stacked = [{"id": f"s{i}", "bbox": [0, 0, 5, 5]} for i in range(7)]
    resp = handle_tool("query_intersect", {"boxes": stacked, "query": [2, 2, 3, 3], "max_entries": 3})
    assert resp["ok"] is True
    assert resp["result"]["match_count"] == 7


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("build_rtree", {"boxes": []})["ok"] is False
    assert handle_tool("query_intersect", {"boxes": BOXES, "query": [5, 5, 1, 1]})["ok"] is False
    assert handle_tool("query_nearest", {"boxes": BOXES, "x": 0, "y": 0, "k": 0})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "build_rtree", "--args", json.dumps({"boxes": BOXES[:5]})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "build_rtree", "--args", "{bad"])
    assert rc_bad == 2
