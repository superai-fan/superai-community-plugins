import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


ITEMS = [[40, 4], [10, 1], [30, 3], [20, 2], [50, 5]]


def test_manifest_contract():
    manifest_path = Path(__file__).resolve().parent.parent / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(data.keys()) == expected_keys
    assert data["id"] == PLUGIN_ID == "superai-splay-tree-mem"
    assert data["slug"] == "splay-tree-mem"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_splay_ops_promotes_searched_key_to_root():
    resp = handle_tool("splay_ops", {"items": ITEMS, "searches": [10, 10], "deletes": [30]})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["bst_valid"] is True
    assert res["search_results"][1]["depth"] == 1
    assert res["delete_results"]["30"] is True
    assert res["size"] == 4
    assert res["rotations"]["total"] > 0


def test_split_and_join():
    sp = handle_tool("split_join", {"mode": "split", "items": ITEMS, "pivot": 30})
    assert sp["ok"] is True
    assert sp["result"]["left_keys"] == [10, 20, 30]
    assert sp["result"]["right_keys"] == [40, 50]
    assert sp["result"]["bst_valid"] is True

    jn = handle_tool("split_join", {"mode": "join", "left_items": [[1, 1], [2, 2]], "right_items": [[5, 5], [6, 6]]})
    assert jn["ok"] is True
    assert jn["result"]["keys"] == [1, 2, 5, 6]
    assert jn["result"]["bst_valid"] is True


def test_range_query():
    resp = handle_tool("range_query", {"items": ITEMS, "low": 20, "high": 40})
    assert resp["ok"] is True
    assert resp["result"]["count"] == 3
    assert resp["result"]["numeric_sum"] == 9.0


def test_benchmark_locality_beats_balanced_baseline():
    resp = handle_tool("benchmark_locality", {"num_keys": 128, "hot_keys": 3, "hot_prob": 0.92, "num_queries": 300})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["avg_splay_depth"] < res["balanced_bst_baseline"]
    assert res["speedup_ratio"] > 1.2


def test_inspect_tree():
    resp = handle_tool("inspect_tree", {"items": ITEMS, "searches": [20]})
    assert resp["ok"] is True
    assert resp["result"]["root_key"] == 20
    assert resp["result"]["inorder_keys"] == [10, 20, 30, 40, 50]


def test_delete_missing_and_empty_join():
    resp = handle_tool("splay_ops", {"items": [[1, "a"]], "deletes": [99]})
    assert resp["ok"] is True and resp["result"]["delete_results"]["99"] is False


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("split_join", {"mode": "bad"})["ok"] is False
    assert handle_tool("split_join", {"mode": "join", "left_items": [[5, 1]], "right_items": [[2, 1]]})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "inspect_tree", "--args", json.dumps({"items": ITEMS})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "inspect_tree", "--args", "{bad"])
    assert rc_bad == 2
