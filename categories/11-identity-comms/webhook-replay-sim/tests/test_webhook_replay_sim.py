"""Tests for webhook-replay-sim plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import webhook_replay_sim as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-webhook-replay-sim"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_estimate_catchup_time_stable_and_unstable() -> None:
    ok = mod.estimate_catchup_time(1200, rate_per_second=10, incoming_per_second=2, sla_seconds=300)
    assert ok["stable"] is True
    assert ok["recovery_seconds"] == 150.0
    assert ok["sla_met"] is True

    unstable = mod.estimate_catchup_time(500, rate_per_second=5, incoming_per_second=5)
    assert unstable["stable"] is False
    assert unstable["recovery_seconds"] is None
    assert unstable["sla_met"] is False


def test_plan_backoff_schedule_capped() -> None:
    sched = mod.plan_backoff_schedule(max_attempts=5, base_seconds=10, multiplier=2, max_delay_seconds=30)
    delays = [s["delay_seconds"] for s in sched["schedule"]]
    assert delays == [0.0, 10.0, 20.0, 30.0, 30.0]
    assert sched["total_window_seconds"] == 90.0


def test_simulate_replay_queue_dedupe_dlq_and_hol_block() -> None:
    events = [
        {"id": "e1", "partition": "p1", "idempotency_key": "k1"},
        {"id": "e2", "partition": "p1", "idempotency_key": "k1"},  # deduped
        {"id": "e3", "partition": "p1", "permanent_fail": True},  # dlq -> blocks p1
        {"id": "e4", "partition": "p1"},  # blocked
        {"id": "e5", "partition": "p2", "fail_times": 1},  # delivered on retry
    ]
    res = mod.simulate_replay_queue(events, rate_per_second=2.0, max_attempts=3, enforce_ordering=True)
    assert res["summary"] == {"delivered": 2, "deduped": 1, "dlq": 1, "blocked_by_order": 1}
    assert res["blocked_partitions"] == ["p1"]


def test_simulate_replay_queue_without_ordering_delivers_all_others() -> None:
    events = [
        {"id": "e1", "partition": "p1", "permanent_fail": True},
        {"id": "e2", "partition": "p1"},
    ]
    res = mod.simulate_replay_queue(events, enforce_ordering=False)
    assert res["summary"]["dlq"] == 1
    assert res["summary"]["delivered"] == 1


def test_detect_out_of_order_anomalies() -> None:
    events = [
        {"id": "a", "partition": "p1", "seq": 1},
        {"id": "b", "partition": "p1", "seq": 3},  # gap
        {"id": "c", "partition": "p1", "seq": 2},  # out_of_order
        {"id": "d", "partition": "p1", "seq": 3},  # duplicate
    ]
    res = mod.detect_out_of_order(events)
    assert res["ordered"] is False
    kinds = {a["kind"] for a in res["anomalies"]}
    assert kinds == {"sequence_gap", "out_of_order", "duplicate_seq"}


def test_compare_replay_strategies() -> None:
    res = mod.compare_replay_strategies(1000, [2, 5, 10, 20], incoming_per_second=2, sla_seconds=200)
    assert res["recommended_min_rate"] == 10.0


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("estimate_catchup_time", {"backlog_size": 100, "rate_per_second": 0})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"backlog_size": 600, "rate_per_second": 4, "incoming_per_second": 1, "sla_seconds": 250})
    assert mod.main(["--tool", "estimate_catchup_time", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["recovery_seconds"] == 200.0
