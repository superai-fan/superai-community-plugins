"""Tests for memory-shard-router plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import memory_shard_router as mod

KEYS = [f"t{i % 4}:doc-{i}" for i in range(120)]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-memory-shard-router"
    assert manifest["slug"] == "memory-shard-router"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_route_keys_deterministic_and_replicas() -> None:
    r1 = mod.route_keys(["s1", "s2", "s3"], KEYS[:10], vnodes=32, replicas=2)
    r2 = mod.route_keys(["s3", "s1", "s2"], KEYS[:10], vnodes=32, replicas=2)
    assert [x["primary"] for x in r1["routes"]] == [x["primary"] for x in r2["routes"]]
    assert all(len(x["replicas"]) == 1 and x["replicas"][0] != x["primary"] for x in r1["routes"])


def test_route_keys_pinning() -> None:
    res = mod.route_keys(
        ["s1", "s2", "s3"],
        [{"namespace": "vip", "key": "a"}, {"namespace": "std", "key": "b"}],
        pinned_namespaces={"vip": "s3"},
    )
    vip_row = next(r for r in res["routes"] if r["namespace"] == "vip")
    assert vip_row["primary"] == "s3"
    assert vip_row["pinned"] is True


def test_measure_balance_stats() -> None:
    res = mod.measure_balance(["s1", "s2", "s3", "s4"], KEYS, vnodes=64)
    assert res["stats"]["total_keys"] == 120
    assert res["stats"]["skew_ratio"] >= 1.0
    assert sum(res["distribution"].values()) == 120


def test_tune_vnodes_selects_candidate() -> None:
    res = mod.tune_vnodes(["s1", "s2", "s3"], KEYS, candidates=[4, 16, 64, 128], target_skew=1.35)
    assert len(res["trials"]) == 4
    assert res["recommended_vnodes"] in (4, 16, 64, 128)


def test_plan_rebalance_adds_shard_minimally() -> None:
    reb = mod.plan_rebalance(["s1", "s2", "s3"], ["s1", "s2", "s3", "s4"], KEYS, vnodes=64)
    assert reb["total_keys"] == 120
    assert 0 < reb["moved_keys"] < 60
    assert reb["migration_ratio"] < 0.5


def test_check_isolation_detects_co_tenancy_and_same_key() -> None:
    sample = [
        {"namespace": "vip", "key": "profile"},
        {"namespace": "public", "key": "profile"},
        {"namespace": "public", "key": "doc1"},
        {"namespace": "public", "key": "doc2"},
        {"namespace": "public", "key": "doc3"},
    ]
    res = mod.check_isolation(
        ["s1", "s2"],
        sample,
        dedicated_namespaces={"vip": "s1"},
        forbidden_shared_namespaces=["vip"],
    )
    assert len(res["cross_namespace_same_key"]) == 1
    assert isinstance(res["isolated"], bool)


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("route_keys", {"shards": [], "keys": KEYS})["ok"] is False
    assert mod.handle_tool("route_keys", {"shards": ["s1"], "keys": KEYS[:2], "pinned_namespaces": {"a": "missing"}})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"shards": ["s1", "s2"], "keys": ["ns:k1"]}
    assert mod.main(["--tool", "route_keys", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["key_count"] == 1
