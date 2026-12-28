"""Tests for outbox-relay-sim plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import outbox_relay_sim as mod


def _sample_events() -> list[dict]:
    return [
        {"seq": i, "partition": f"p{i % 2}", "created_at_ms": i * 20, "fail_count": 0}
        for i in range(1, 11)
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-outbox-relay-sim"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_simulate_outbox_relay_checkpoints_and_order() -> None:
    res = mod.simulate_outbox_relay(_sample_events(), poll_interval_ms=100, batch_size=4)
    assert res["published_count"] == 10
    assert res["dlq_count"] == 0
    assert res["final_cursor_seq"] == 10
    assert res["order_preserved"] is True
    assert res["lag_p95_ms"] >= res["lag_p50_ms"]


def test_simulate_outbox_relay_dlq_on_exhaustion() -> None:
    evs = [
        {"seq": 1, "partition": "p0", "created_at_ms": 0, "fail_count": 5},
        {"seq": 2, "partition": "p0", "created_at_ms": 10, "fail_count": 1},
    ]
    res = mod.simulate_outbox_relay(evs, max_retries=2)
    assert res["dlq_count"] == 1
    assert res["published_count"] == 1


def test_sweep_batch_sizes() -> None:
    sw = mod.sweep_batch_sizes(_sample_events(), batch_sizes=[1, 5, 10])
    assert len(sw["results"]) == 3
    assert sw["optimal_batch_size"] in (1, 5, 10)


def test_verify_partition_order_detects_out_of_order() -> None:
    ok = mod.verify_partition_order([{"partition": "p0", "seq": 1}, {"partition": "p0", "seq": 2}])
    assert ok["valid"] is True

    bad = mod.verify_partition_order([{"partition": "p0", "seq": 5}, {"partition": "p0", "seq": 3}])
    assert bad["valid"] is False
    assert len(bad["violations"]) == 1


def test_compute_cdc_lag_budget() -> None:
    b = mod.compute_cdc_lag_budget(write_rps=50, poll_interval_ms=200, batch_size=50, publish_ms_per_msg=5)
    assert b["can_keep_up"] is True
    assert b["bottleneck"] == "poll_interval"


def test_audit_outbox_policy() -> None:
    bad = mod.audit_outbox_policy({"poll_interval_ms": 10000})
    assert bad["verdict"] == "fail"

    good = mod.audit_outbox_policy({
        "checkpoint_enabled": True,
        "dlq_enabled": True,
        "poll_interval_ms": 200,
        "preserve_partition_order": True,
        "idempotent_consumer": True,
    })
    assert good["verdict"] == "pass"


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("simulate_outbox_relay", {"events": []})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"write_rps": 20, "poll_interval_ms": 100, "batch_size": 20, "publish_ms_per_msg": 5})
    assert mod.main(["--tool", "compute_cdc_lag_budget", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "compute_cdc_lag_budget", "--args", "{bad"]) == 2
