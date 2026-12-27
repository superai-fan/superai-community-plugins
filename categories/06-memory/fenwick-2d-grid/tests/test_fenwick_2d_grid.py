import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


MAT = [
    [1, 2, 3, 4],
    [5, 6, 7, 8],
    [9, 10, 11, 12],
    [13, 14, 15, 16],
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
    assert data["id"] == PLUGIN_ID == "superai-fenwick-2d-grid"
    assert data["slug"] == "fenwick-2d-grid"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_rect_sum_queries_with_updates():
    resp = handle_tool(
        "rect_sum_queries",
        {
            "matrix": MAT,
            "updates": [{"r": 0, "c": 0, "delta": 9}, {"r": 3, "c": 3, "value": 20}],
            "queries": [[0, 0, 1, 1], [2, 2, 3, 3]],
        },
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["answers"][0]["sum"] == 23  # (1+9)+2+5+6
    assert res["answers"][0]["density"] == 5.75
    assert res["answers"][1]["sum"] == 58  # 11+12+15+20


def test_sparse_rect_query_huge_coords():
    pts = [
        {"r": 1000, "c": 2000, "value": 5},
        {"r": 50000, "c": 60000, "value": 12},
        {"r": 1200, "c": 2500, "value": 7},
    ]
    resp = handle_tool(
        "sparse_rect_query",
        {"points": pts, "queries": [[0, 0, 2000, 3000], [40000, 50000, 60000, 70000], [99999, 99999, 100000, 100000]]},
    )
    assert resp["ok"] is True
    assert [a["sum"] for a in resp["result"]["answers"]] == [12, 12, 0]
    assert resp["result"]["compressed_rows"] == 3


def test_find_hot_regions():
    resp = handle_tool("find_hot_regions", {"matrix": MAT, "window_h": 2, "window_w": 2, "top_k": 2})
    assert resp["ok"] is True
    top = resp["result"]["top_regions"][0]
    assert top["rect"] == [2, 2, 3, 3]
    assert top["sum"] == 54


def test_matrix_diff_quadrants():
    resp = handle_tool("matrix_diff", {"matrix": MAT, "updates": [{"r": 0, "c": 0, "delta": 4}]})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["total_delta"] == 4
    assert sum(res["quadrants"].values()) == res["total_after"]


def test_benchmark_2d_speedup():
    big = [[1] * 25 for _ in range(25)]
    resp = handle_tool("benchmark_2d", {"matrix": big, "queries": [[0, 0, 24, 24], [2, 2, 22, 22]]})
    assert resp["ok"] is True
    assert resp["result"]["speedup_ratio"] > 5.0


def test_single_cell_matrix():
    resp = handle_tool("matrix_diff", {"matrix": [[7]], "updates": [{"r": 0, "c": 0, "delta": 3}]})
    assert resp["ok"] is True
    assert resp["result"]["total_after"] == 10
    assert resp["result"]["quadrants"]["NW"] == 10


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("rect_sum_queries", {"matrix": []})["ok"] is False
    assert handle_tool("find_hot_regions", {"matrix": MAT, "window_h": 9})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "find_hot_regions", "--args", json.dumps({"matrix": MAT})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "find_hot_regions", "--args", "{bad"])
    assert rc_bad == 2
