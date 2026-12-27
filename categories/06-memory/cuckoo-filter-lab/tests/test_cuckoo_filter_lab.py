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
    assert data["id"] == PLUGIN_ID == "superai-cuckoo-filter-lab"
    assert data["slug"] == "cuckoo-filter-lab"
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
            "inserts": ["k1", "k2", "k3", "k4"],
            "lookups": ["k1", "k2", "missing"],
            "deletes": ["k2", "missing"],
            "num_buckets": 16,
            "fingerprint_bits": 16,
        },
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["inserted_ok"] == 4
    assert res["lookup_results"]["k1"] is True
    assert res["lookup_results"]["k2"] is True
    assert res["lookup_results"]["missing"] is False
    assert res["delete_results"]["k2"] is True
    assert res["delete_results"]["missing"] is False
    assert res["items_stored"] == 3


def test_measure_false_positives_zero_fn():
    pos = [f"pos_{i}" for i in range(40)]
    neg = [f"neg_{i}" for i in range(200)]
    resp = handle_tool("measure_false_positives", {"items": pos, "negative_items": neg, "num_buckets": 32, "fingerprint_bits": 8})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["false_negatives"] == 0
    assert res["empirical_fp_rate"] <= res["theoretical_fp_upper_bound"] + 0.05


def test_compare_with_bloom():
    resp = handle_tool("compare_with_bloom", {"expected_items": 10000, "target_fp_rate": 0.001})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["cuckoo"]["supports_delete"] is True
    assert res["bloom"]["supports_delete"] is False
    assert res["cuckoo"]["bits_per_item"] > 0
    assert res["bloom"]["bits_per_item"] > 0


def test_stress_load_factor_reaches_high_occupancy():
    resp = handle_tool("stress_load_factor", {"num_buckets": 32, "bucket_size": 4, "fingerprint_bits": 12})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["peak_load_factor"] >= 0.75
    assert res["total_kicks"] >= 0


def test_size_filter_power_of_two():
    resp = handle_tool("size_filter", {"expected_items": 5000, "target_fp_rate": 0.01})
    assert resp["ok"] is True
    res = resp["result"]
    nb = res["num_buckets"]
    assert nb & (nb - 1) == 0
    assert res["theoretical_fp_upper_bound"] <= 0.01


def test_duplicate_insert_and_delete():
    resp = handle_tool("simulate_ops", {"inserts": ["dup", "dup"], "lookups": ["dup"], "deletes": ["dup"], "num_buckets": 8})
    assert resp["ok"] is True
    assert resp["result"]["items_stored"] == 1
    assert resp["result"]["delete_results"]["dup"] is True


def test_error_handling_and_cli(capsys):
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("size_filter", {"expected_items": 0})["ok"] is False
    assert handle_tool("compare_with_bloom", {"expected_items": 100, "target_fp_rate": 1.5})["ok"] is False
    assert handle_tool("measure_false_positives", {"items": [], "negative_items": ["a"]})["ok"] is False

    rc_list = main(["--list-tools"])
    assert rc_list == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5

    rc_run = main(["--tool", "size_filter", "--args", json.dumps({"expected_items": 1000})])
    assert rc_run == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    rc_bad = main(["--tool", "size_filter", "--args", "{bad"])
    assert rc_bad == 2
