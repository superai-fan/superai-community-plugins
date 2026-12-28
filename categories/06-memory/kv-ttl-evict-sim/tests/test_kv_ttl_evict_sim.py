"""Tests for kv-ttl-evict-sim plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import kv_ttl_evict_sim as mod

TRACE = ["a", "b", "c", "a", "a", "b", "d", "a", "e", "a", "b", "f", "a"]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-kv-ttl-evict-sim"
    assert manifest["slug"] == "kv-ttl-evict-sim"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_simulate_lru_and_lfu() -> None:
    lru = mod.simulate_policy(TRACE, capacity=3, policy="lru")
    lfu = mod.simulate_policy(TRACE, capacity=3, policy="lfu")
    assert lru["hits"] + lru["misses"] == len(TRACE)
    assert lfu["hits"] >= lru["hits"]
    assert 0.0 < lru["hit_ratio"] <= 1.0


def test_simulate_ttl_expiration() -> None:
    ts_trace = [
        {"key": "x", "ts": 0, "size": 10},
        {"key": "x", "ts": 5, "size": 10},
        {"key": "x", "ts": 25, "size": 10},
    ]
    res = mod.simulate_policy(ts_trace, capacity=2, policy="ttl", ttl_seconds=10)
    assert res["hits"] == 1
    assert res["ttl_expirations"] == 1
    assert res["byte_hit_ratio"] == round(10 / 30, 4)


def test_simulate_arc_lite() -> None:
    res = mod.simulate_policy(TRACE, capacity=3, policy="arc_lite")
    assert res["total_requests"] == len(TRACE)
    assert res["hits"] > 0
    assert res["final_entries"] <= 3


def test_compare_policies_ranks_all_five() -> None:
    cmp_res = mod.compare_policies(TRACE, capacity=3)
    assert len(cmp_res["comparison"]) == 5
    assert cmp_res["recommended_policy"] == cmp_res["comparison"][0]["policy"]


def test_size_sweep_finds_capacity() -> None:
    sw = mod.size_sweep(TRACE, policy="lru", capacities=[1, 2, 3, 6], target_hit_ratio=0.5)
    assert len(sw["sweep"]) == 4
    assert sw["recommended_capacity"] is not None


def test_profile_trace_and_explain_evictions() -> None:
    prof = mod.profile_trace(TRACE, top_k=2)
    assert prof["unique_keys"] == 6
    assert prof["top_keys"][0]["key"] == "a"

    exp = mod.explain_evictions(TRACE, capacity=2, policy="fifo", limit=4)
    assert exp["evictions"] >= 4
    assert len(exp["events"]) == 4


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("simulate_policy", {"trace": TRACE, "capacity": 0})["ok"] is False
    assert mod.handle_tool("simulate_policy", {"trace": TRACE, "capacity": 2, "policy": "random"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compare_policies", "--args", json.dumps({"trace": TRACE, "capacity": 3})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert len(ran["result"]["comparison"]) == 5
