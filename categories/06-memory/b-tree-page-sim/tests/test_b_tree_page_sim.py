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
    assert data["id"] == PLUGIN_ID == "superai-b-tree-page-sim"
    assert data["slug"] == "b-tree-page-sim"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_simulate_btree_splits_and_updates():
    resp = handle_tool(
        "simulate_btree",
        {"num_keys": 200, "pattern": "random", "leaf_capacity": 8, "page_size_bytes": 4096},
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["leaf_pages"] > 1
    assert res["leaf_splits"] == res["leaf_pages"] - 1
    assert res["height"] >= 2
    assert res["amplification"]["write_amp"] >= 1.0

    dup = handle_tool("simulate_btree", {"keys": [1, 2, 1, 2, 3], "leaf_capacity": 4})
    assert dup["ok"] is True
    assert dup["result"]["unique_keys"] == 3
    assert dup["result"]["updates"] == 2


def test_simulate_lsm_leveled_vs_tiered():
    lv = handle_tool("simulate_lsm", {"num_keys": 3000, "memtable_size_bytes": 32768, "strategy": "leveled", "size_ratio": 4})
    ti = handle_tool("simulate_lsm", {"num_keys": 3000, "memtable_size_bytes": 32768, "strategy": "tiered", "size_ratio": 4})
    assert lv["ok"] is True and ti["ok"] is True
    assert lv["result"]["flushes"] == ti["result"]["flushes"]
    assert ti["result"]["amplification"]["write_amp"] <= lv["result"]["amplification"]["write_amp"]
    assert lv["result"]["bloom_fpr"] < 0.05


def test_compare_engines_returns_ranked_winner():
    resp = handle_tool("compare_engines", {"num_keys": 600, "pattern": "random", "write_ratio": 0.8})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["winner"] == res["ranking"][0]["engine"]
    assert len(res["ranking"]) == 3


def test_sweep_tuning_lsm_and_btree():
    r_lsm = handle_tool("sweep_tuning", {"engine": "lsm_leveled", "values": [4, 8, 12], "num_keys": 1500})
    assert r_lsm["ok"] is True
    assert len(r_lsm["result"]["results"]) == 3
    assert r_lsm["result"]["best"]["value"] in (4, 8, 12)

    r_bt = handle_tool("sweep_tuning", {"engine": "btree", "values": [2048, 4096], "num_keys": 300})
    assert r_bt["ok"] is True
    assert len(r_bt["result"]["results"]) == 2


def test_recommend_engine_write_vs_range():
    write_heavy = handle_tool(
        "recommend_engine",
        {"write_ratio": 0.9, "point_lookup_ratio": 0.05, "range_scan_ratio": 0.05, "max_space_amp": 3.0},
    )
    assert write_heavy["ok"] is True
    assert write_heavy["result"]["recommended_engine"] == "lsm_tiered"

    range_heavy = handle_tool(
        "recommend_engine",
        {"write_ratio": 0.1, "point_lookup_ratio": 0.3, "range_scan_ratio": 0.6, "max_space_amp": 1.3},
    )
    assert range_heavy["ok"] is True
    assert range_heavy["result"]["recommended_engine"] == "btree"


def test_sequential_vs_random_fill_factor():
    seq = handle_tool("simulate_btree", {"num_keys": 200, "pattern": "sequential", "leaf_capacity": 10})
    rnd = handle_tool("simulate_btree", {"num_keys": 200, "pattern": "random", "leaf_capacity": 10})
    assert seq["ok"] is True and rnd["ok"] is True
    assert seq["result"]["avg_leaf_fill"] > 0.45
    assert rnd["result"]["avg_leaf_fill"] > 0.45


def test_error_handling_and_cli(capsys):
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("simulate_btree", {"leaf_capacity": 2})["ok"] is False
    assert handle_tool("simulate_lsm", {"strategy": "bad"})["ok"] is False
    assert handle_tool("sweep_tuning", {"engine": "hash"})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "recommend_engine", "--args", json.dumps({"write_ratio": 0.8})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "simulate_lsm", "--args", "bad-json"])
    assert rc_bad == 2
