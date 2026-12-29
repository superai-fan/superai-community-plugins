import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


def test_manifest_contract():
    manifest_path = Path(__file__).resolve().parent.parent / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(data.keys()) == expected_keys
    assert data["id"] == PLUGIN_ID == "superai-segment-tree-rng"
    assert data["slug"] == "segment-tree-rng"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_range_query_sum_min_max_with_update():
    vals = [3, 1, 4, 1, 5, 9]
    r_sum = handle_tool("range_query", {"values": vals, "op": "sum", "updates": [{"index": 1, "value": 6}], "queries": [[0, 2], [2, 5]]})
    assert r_sum["ok"] is True
    assert [a["value"] for a in r_sum["result"]["answers"]] == [13, 19]

    r_min = handle_tool("range_query", {"values": vals, "op": "min", "queries": [[0, 2], [4, 5]]})
    assert [a["value"] for a in r_min["result"]["answers"]] == [1, 5]

    r_max = handle_tool("range_query", {"values": vals, "op": "max", "queries": [[0, 3], [0, 5]]})
    assert [a["value"] for a in r_max["result"]["answers"]] == [4, 9]


def test_range_query_gcd():
    resp = handle_tool("range_query", {"values": [12, 18, 24, 9, 15], "op": "gcd", "queries": [[0, 2], [2, 4]]})
    assert resp["ok"] is True
    assert [a["value"] for a in resp["result"]["answers"]] == [6, 3]


def test_range_add_query_lazy_propagation():
    ops = [
        {"type": "add", "l": 1, "r": 3, "delta": 10},
        {"type": "sum", "l": 0, "r": 4},
        {"type": "min", "l": 1, "r": 3},
        {"type": "max", "l": 0, "r": 4},
    ]
    resp = handle_tool("range_add_query", {"values": [1, 2, 3, 4, 5], "ops": ops})
    assert resp["ok"] is True
    res = resp["result"]["query_results"]
    assert res[0]["value"] == 45
    assert res[1]["value"] == 12
    assert res[2]["value"] == 14


def test_fenwick_prefix_search():
    resp = handle_tool(
        "fenwick_prefix_search",
        {
            "values": [10, 20, 15, 30, 25],
            "updates": [{"index": 1, "delta": 5}],
            "range_queries": [[1, 3]],
            "lower_bound_targets": [35, 50, 105, 999],
        },
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["total_sum"] == 105
    assert res["range_sums"][0]["sum"] == 70
    assert [b["first_index"] for b in res["lower_bounds"]] == [1, 2, 4, -1]


def test_timeline_window_stats():
    resp = handle_tool(
        "timeline_window_stats",
        {
            "values": [4, 8, 6, 10, 2],
            "windows": [{"name": "early", "l": 0, "r": 2}, {"name": "late", "l": 3, "r": 4}],
        },
    )
    assert resp["ok"] is True
    wins = resp["result"]["windows"]
    assert wins[0] == {"name": "early", "l": 0, "r": 2, "count": 3, "sum": 18, "min": 4, "max": 8, "avg": 6.0}
    assert wins[1]["sum"] == 12


def test_benchmark_ops_shows_speedup():
    vals = list(range(1, 201))
    queries = [[0, 199], [10, 190], [20, 180], [5, 195]]
    resp = handle_tool("benchmark_ops", {"values": vals, "queries": queries, "op": "sum"})
    assert resp["ok"] is True
    assert resp["result"]["speedup_ratio"] > 5.0


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("range_query", {"values": []})["ok"] is False
    assert handle_tool("range_query", {"values": [1, 2], "op": "xor"})["ok"] is False
    assert handle_tool("range_query", {"values": [1, 2], "queries": [[1, 5]]})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "range_query", "--args", json.dumps({"values": [1, 2, 3], "queries": [[0, 2]]})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["result"]["answers"][0]["value"] == 6

    rc_bad = main(["--tool", "range_query", "--args", "{bad"])
    assert rc_bad == 2
