"""Tests for bloom-filter-lab plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import bloom_filter_lab as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-bloom-filter-lab"
    assert manifest["slug"] == "bloom-filter-lab"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_size_filter_optimal() -> None:
    sz = mod.size_filter(1000, 0.01)
    assert sz["optimal_bits"] > 9000
    assert sz["optimal_hashes"] == 7
    assert sz["expected_fp_at_capacity"] <= 0.011


def test_bloom_query_zero_false_negatives() -> None:
    items = [f"k-{i}" for i in range(50)]
    res = mod.bloom_query(items, items, target_fp_rate=0.01)
    assert all(r["probably_present"] for r in res["results"])
    assert res["theoretical_fp_rate"] < 0.02


def test_counting_bloom_insert_delete_query() -> None:
    ops = [
        {"op": "insert", "item": "alpha"},
        {"op": "insert", "item": "beta"},
        {"op": "query", "item": "alpha"},
        {"op": "delete", "item": "alpha"},
        {"op": "query", "item": "alpha"},
        {"op": "query", "item": "beta"},
    ]
    res = mod.counting_bloom_ops(ops, buckets=256, hashes=4)
    assert res["query_results"][0]["probably_present"] is True
    assert res["query_results"][1]["probably_present"] is False
    assert res["query_results"][2]["probably_present"] is True
    assert res["net_inserts"] == 1


def test_measure_fp_rate() -> None:
    inserts = [f"in-{i}" for i in range(100)]
    negs = [f"neg-{i}" for i in range(200)]
    res = mod.measure_fp_rate(inserts, negs, bits=256, hashes=3)
    assert res["negative_probes"] == 200
    assert 0.0 < res["empirical_fp_rate"] < 1.0
    assert res["theoretical_fp_rate"] > 0.0


def test_capacity_headroom() -> None:
    low = mod.capacity_headroom(bits=1000, hashes=5, set_bits=200, target_fp_rate=0.01)
    high = mod.capacity_headroom(bits=1000, hashes=5, set_bits=800, target_fp_rate=0.01)
    assert low["within_target_fp"] is True
    assert low["remaining_headroom"] > 0
    assert high["within_target_fp"] is False


def test_validation_errors() -> None:
    assert mod.handle_tool("size_filter", {"expected_items": 0, "target_fp_rate": 0.01})["ok"] is False
    assert mod.handle_tool("size_filter", {"expected_items": 100, "target_fp_rate": 1.2})["ok"] is False
    assert mod.handle_tool("counting_bloom_ops", {"operations": [{"op": "drop", "item": "x"}]})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"expected_items": 100, "target_fp_rate": 0.05}
    assert mod.main(["--tool", "size_filter", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["optimal_bits"] > 0
