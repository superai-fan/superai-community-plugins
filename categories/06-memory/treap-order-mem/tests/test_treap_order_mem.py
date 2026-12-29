import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


ITEMS = [[30, 3], [10, 1], [50, 5], [20, 2], [40, 4]]


def test_manifest_contract():
    manifest_path = Path(__file__).resolve().parent.parent / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(data.keys()) == expected_keys
    assert data["id"] == PLUGIN_ID == "superai-treap-order-mem"
    assert data["slug"] == "treap-order-mem"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_treap_ops_invariants_and_delete():
    resp = handle_tool(
        "treap_ops",
        {"items": ITEMS, "deletes": [30, 999], "lookups": [20, 30], "seed": 7},
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["invariants_valid"] is True
    assert res["size"] == 4
    assert res["total_sum"] == 12
    assert res["delete_results"] == {"30": True, "999": False}
    assert res["lookup_results"]["20"] == {"found": True, "value": 2}
    assert res["lookup_results"]["30"]["found"] is False


def test_order_stats_kth_and_rank():
    resp = handle_tool("order_stats", {"items": ITEMS, "kth": [0, 2, 4, 9], "rank": [10, 25, 60]})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["kth"]["0"] == {"key": 10, "value": 1}
    assert res["kth"]["2"] == {"key": 30, "value": 3}
    assert res["kth"]["4"] == {"key": 50, "value": 5}
    assert res["kth"]["9"] is None
    assert res["rank"] == {"10": 0, "25": 2, "60": 5}


def test_split_at_pivot():
    resp = handle_tool("split_at", {"items": ITEMS, "pivot": 30, "inclusive_left": True})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["left"]["size"] == 3 and res["left"]["sum"] == 6
    assert res["right"]["size"] == 2 and res["right"]["sum"] == 9
    assert res["left"]["invariants_valid"] and res["right"]["invariants_valid"]


def test_range_sum_preserves_invariants():
    resp = handle_tool("range_sum", {"items": ITEMS, "low": 20, "high": 40})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["count"] == 3
    assert res["sum"] == 9
    assert res["min_key"] == 20 and res["max_key"] == 40
    assert res["invariants_valid"] is True


def test_merge_treaps_valid_and_overlap_error():
    ok = handle_tool("merge_treaps", {"left_items": [[1, 10], [2, 20]], "right_items": [[5, 50], [8, 80]]})
    assert ok["ok"] is True
    assert ok["result"]["size"] == 4
    assert ok["result"]["total_sum"] == 160
    assert ok["result"]["invariants_valid"] is True

    bad = handle_tool("merge_treaps", {"left_items": [[5, 1]], "right_items": [[3, 2]]})
    assert bad["ok"] is False


def test_duplicate_key_updates_value():
    resp = handle_tool("treap_ops", {"items": [[10, 5], [10, 12], [20, 3]]})
    assert resp["ok"] is True
    assert resp["result"]["size"] == 2
    assert resp["result"]["total_sum"] == 15


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("order_stats", {"items": "bad"})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "range_sum", "--args", json.dumps({"items": ITEMS, "low": 10, "high": 50})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["result"]["sum"] == 15

    rc_bad = main(["--tool", "range_sum", "--args", "{bad"])
    assert rc_bad == 2
