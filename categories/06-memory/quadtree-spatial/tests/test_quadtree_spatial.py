import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


SAMPLE_POINTS = [
    {"id": "a1", "x": 1.0, "y": 1.0},
    {"id": "a2", "x": 1.2, "y": 1.4},
    {"id": "a3", "x": 1.5, "y": 1.1},
    {"id": "b1", "x": 9.0, "y": 9.0},
    {"id": "b2", "x": 9.2, "y": 8.8},
    {"id": "b3", "x": 9.4, "y": 9.3},
    {"id": "c1", "x": 5.0, "y": 2.0},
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
    assert data["id"] == PLUGIN_ID == "superai-quadtree-spatial"
    assert data["slug"] == "quadtree-spatial"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_build_index_subdivides_and_reports_telemetry():
    resp = handle_tool("build_index", {"points": SAMPLE_POINTS, "bounds": [0, 0, 10, 10], "capacity": 2})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["inserted_items"] == 7
    assert res["split_count"] >= 1
    assert res["max_depth_used"] >= 1
    assert res["leaf_count"] >= 4


def test_query_range_bbox_and_circle():
    rb = handle_tool("query_range", {"points": SAMPLE_POINTS, "bounds": [0, 0, 10, 10], "capacity": 2, "bbox": [0, 0, 2, 2]})
    assert rb["ok"] is True
    assert [m["id"] for m in rb["result"]["matches"]] == ["a1", "a2", "a3"]

    rc = handle_tool("query_range", {"points": SAMPLE_POINTS, "bounds": [0, 0, 10, 10], "capacity": 2, "circle": {"x": 9.1, "y": 9.0, "radius": 0.6}})
    assert rc["ok"] is True
    assert [m["id"] for m in rc["result"]["matches"]] == ["b1", "b2", "b3"]


def test_query_range_with_boxes():
    boxes = [
        {"id": "r1", "x_min": 0, "y_min": 0, "x_max": 2, "y_max": 2},
        {"id": "r2", "x_min": 7, "y_min": 7, "x_max": 9, "y_max": 9},
    ]
    resp = handle_tool("query_range", {"boxes": boxes, "bounds": [0, 0, 10, 10], "bbox": [1, 1, 3, 3]})
    assert resp["ok"] is True
    assert [m["id"] for m in resp["result"]["matches"]] == ["r1"]


def test_query_knn_exact_ordering():
    resp = handle_tool("query_knn", {"points": SAMPLE_POINTS, "bounds": [0, 0, 10, 10], "capacity": 2, "x": 1.0, "y": 1.0, "k": 3})
    assert resp["ok"] is True
    ids = [n["id"] for n in resp["result"]["neighbors"]]
    assert ids == ["a1", "a2", "a3"]
    assert resp["result"]["neighbors"][0]["distance"] == 0.0


def test_density_clusters_finds_two_hotspots():
    resp = handle_tool("density_clusters", {"points": SAMPLE_POINTS, "bounds": [0, 0, 10, 10], "capacity": 3, "min_points": 2})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["cluster_count"] == 2
    member_sets = [set(c["member_ids"]) for c in res["clusters"]]
    assert {"a1", "a2", "a3"} in member_sets
    assert {"b1", "b2", "b3"} in member_sets


def test_get_telemetry_quadrant_distribution():
    resp = handle_tool("get_telemetry", {"points": SAMPLE_POINTS, "bounds": [0, 0, 10, 10], "capacity": 2})
    assert resp["ok"] is True
    qd = resp["result"]["quadrant_distribution"]
    assert qd["SW"] >= 3
    assert qd["NE"] >= 3


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("build_index", {"points": []})["ok"] is False
    assert handle_tool("query_range", {"points": SAMPLE_POINTS})["ok"] is False
    assert handle_tool("query_knn", {"points": SAMPLE_POINTS, "x": 0, "y": 0, "k": 0})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "query_knn", "--args", json.dumps({"points": SAMPLE_POINTS, "x": 9, "y": 9, "k": 1})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["result"]["neighbors"][0]["id"] == "b1"

    rc_bad = main(["--tool", "build_index", "--args", "invalid"])
    assert rc_bad == 2
