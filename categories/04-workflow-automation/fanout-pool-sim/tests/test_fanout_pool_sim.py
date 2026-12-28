"""Tests for fanout-pool-sim plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import fanout_pool_sim as mod


def _burst_tasks() -> list[dict]:
    return [{"id": f"t{i}", "t_ms": i * 5, "duration_ms": 100} for i in range(8)]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-fanout-pool-sim"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True


def test_simulate_pool_drop_newest_and_oldest() -> None:
    dn = mod.simulate_pool(_burst_tasks(), workers=1, queue_capacity=2, policy="drop_newest")
    assert dn["dropped_count"] > 0
    assert dn["completed_count"] + dn["dropped_count"] == 8

    do = mod.simulate_pool(_burst_tasks(), workers=1, queue_capacity=2, policy="drop_oldest")
    assert do["dropped_count"] == dn["dropped_count"]
    assert "t1" in do["dropped_ids"]


def test_simulate_pool_block_and_shed_load() -> None:
    blk = mod.simulate_pool(_burst_tasks(), workers=1, queue_capacity=2, policy="block")
    assert blk["dropped_count"] == 0
    assert blk["blocked_producer_events"] > 0

    tasks = [{"id": f"p{i}", "t_ms": i * 5, "duration_ms": 100, "priority": "high" if i == 5 else "normal"} for i in range(7)]
    shed = mod.simulate_pool(tasks, workers=1, queue_capacity=4, policy="shed_load", shed_threshold_pct=50)
    assert shed["dropped_count"] > 0


def test_compare_policies() -> None:
    cmp_res = mod.compare_policies(_burst_tasks(), workers=1, queue_capacity=2)
    assert len(cmp_res["results"]) == 4
    assert cmp_res["lowest_drop_policy"] == "block"


def test_compute_backpressure_stats() -> None:
    sat = mod.compute_backpressure_stats(arrival_rps=50, workers=2, avg_duration_ms=100, queue_capacity=90)
    assert sat["will_saturate"] is True
    assert sat["time_to_full_sec"] == 3.0


def test_size_queue_buffer() -> None:
    sz = mod.size_queue_buffer(workers=4, avg_duration_ms=100, max_queue_wait_ms=250)
    assert sz["recommended_queue_capacity"] == 10


def test_audit_pool_config() -> None:
    bad = mod.audit_pool_config({"workers": 0, "policy": "none"})
    assert bad["verdict"] == "fail"

    good = mod.audit_pool_config({"workers": 4, "queue_capacity": 100, "policy": "drop_oldest", "task_timeout_ms": 5000})
    assert good["verdict"] == "pass"


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("simulate_pool", {"tasks": [], "workers": 1, "queue_capacity": 1})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"workers": 2, "avg_duration_ms": 50, "max_queue_wait_ms": 200})
    assert mod.main(["--tool", "size_queue_buffer", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "size_queue_buffer", "--args", "{bad"]) == 2
