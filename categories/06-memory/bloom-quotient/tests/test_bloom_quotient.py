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
    assert data["id"] == PLUGIN_ID == "superai-bloom-quotient"
    assert data["slug"] == "bloom-quotient"
    assert data["category"] == "记忆"
    assert data["execution_mode"] == "local_bridge"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_simulate_ops_insert_lookup_delete():
    resp = handle_tool(
        "simulate_ops",
        {
            "inserts": ["alpha", "beta", "gamma"],
            "lookups": ["alpha", "beta", "absent"],
            "deletes": ["beta", "absent"],
            "q_bits": 5,
            "r_bits": 10,
        },
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["lookup_results"]["alpha"] is True
    assert res["lookup_results"]["beta"] is True
    assert res["lookup_results"]["absent"] is False
    assert res["delete_results"]["beta"] is True
    assert res["delete_results"]["absent"] is False
    assert res["metrics"]["items_stored"] == 2


def test_cluster_stats_metrics():
    items = [f"k_{i}" for i in range(40)]
    resp = handle_tool("cluster_stats", {"items": items, "q_bits": 6, "r_bits": 8})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["capacity"] == 64
    assert res["cluster_count"] >= 1
    assert res["max_cluster_length"] >= 1


def test_merge_filters_zero_rehash():
    resp = handle_tool(
        "merge_filters",
        {
            "items_left": ["a1", "a2", "a3"],
            "items_right": ["b1", "b2", "a2"],
            "queries": ["a1", "a2", "b1", "b2", "missing"],
            "q_bits": 5,
            "r_bits": 12,
        },
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["zero_rehash"] is True
    assert res["merged_count"] == 5
    assert res["lookup_results"]["a1"] is True
    assert res["lookup_results"]["b2"] is True
    assert res["lookup_results"]["missing"] is False


def test_measure_fp_rate_zero_fn():
    pos = [f"in_{i}" for i in range(50)]
    neg = [f"out_{i}" for i in range(200)]
    resp = handle_tool("measure_fp_rate", {"items": pos, "negative_items": neg, "q_bits": 7, "r_bits": 6})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["false_negatives"] == 0
    assert res["empirical_fp_rate"] <= 0.15


def test_size_quotient_math():
    resp = handle_tool("size_quotient", {"expected_items": 1000, "target_fp_rate": 0.01})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["table_slots"] == (1 << res["q_bits"])
    assert res["quotient_bits_per_item"] > res["r_bits"]


def test_duplicate_insert_is_idempotent():
    resp = handle_tool("simulate_ops", {"inserts": ["same", "same", "same"], "q_bits": 4, "r_bits": 8})
    assert resp["ok"] is True
    assert resp["result"]["metrics"]["items_stored"] == 1


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("cluster_stats", {"items": []})["ok"] is False
    assert handle_tool("size_quotient", {"expected_items": 0})["ok"] is False
    assert handle_tool("measure_fp_rate", {"items": [], "negative_items": ["x"]})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "size_quotient", "--args", json.dumps({"expected_items": 500})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "size_quotient", "--args", "{bad"])
    assert rc_bad == 2
