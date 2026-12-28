"""Tests for idempotency-ledger plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import idempotency_ledger as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-idempotency-ledger"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_simulate_ledger_begin_complete_replay() -> None:
    events = [
        {"op": "begin", "key": "pay-1", "payload": {"amt": 50}, "t_sec": 0},
        {"op": "begin", "key": "pay-1", "payload": {"amt": 50}, "t_sec": 2},
        {"op": "complete", "key": "pay-1", "response": {"tx": "t99"}, "t_sec": 5},
        {"op": "submit", "key": "pay-1", "payload": {"amt": 50}, "t_sec": 10},
    ]
    res = mod.simulate_ledger(events, in_flight_timeout_sec=30)
    outcomes = [t["outcome"] for t in res["trace"]]
    assert outcomes == ["executed", "conflict_in_flight", "marked_succeeded", "replayed_cached"]
    assert res["trace"][3]["response"] == {"tx": "t99"}


def test_simulate_ledger_payload_mismatch_and_expiry() -> None:
    events = [
        {"op": "submit", "key": "ord-1", "payload": {"amt": 10}, "t_sec": 0, "result": "ok"},
        {"op": "submit", "key": "ord-1", "payload": {"amt": 99}, "t_sec": 5, "result": "ok"},
        {"op": "submit", "key": "ord-1", "payload": {"amt": 99}, "t_sec": 120, "result": "ok"},
    ]
    res = mod.simulate_ledger(events, ttl_sec=60)
    assert [t["outcome"] for t in res["trace"]] == ["executed", "conflict_payload_mismatch", "executed"]
    assert res["counts"]["retried_after_expiry"] == 1


def test_simulate_ledger_lease_recovery_and_failed_retry() -> None:
    events = [
        {"op": "begin", "key": "k1", "payload": {"x": 1}, "t_sec": 0},
        {"op": "submit", "key": "k1", "payload": {"x": 1}, "t_sec": 100, "result": "fail"},
        {"op": "submit", "key": "k1", "payload": {"x": 1}, "t_sec": 105, "result": "ok"},
    ]
    res = mod.simulate_ledger(events, in_flight_timeout_sec=30, retry_on_failed=True)
    assert res["counts"]["lease_recovered"] == 1
    assert res["counts"]["retried_after_failure"] == 1


def test_detect_conflicts_missing_and_mismatches() -> None:
    events = [
        {"op": "submit", "key": "", "payload": {}, "t_sec": 0},
        {"op": "begin", "key": "a", "payload": {"v": 1}, "t_sec": 1},
        {"op": "submit", "key": "a", "payload": {"v": 2}, "t_sec": 2},
    ]
    rep = mod.detect_conflicts(events)
    assert rep["has_conflicts"] is True
    assert rep["missing_key_count"] == 1
    assert rep["payload_mismatch_count"] == 1


def test_compute_replay_metrics() -> None:
    events = [
        {"op": "submit", "key": "k1", "payload": {"a": 1}, "t_sec": 0, "result": "ok"},
        {"op": "submit", "key": "k1", "payload": {"a": 1}, "t_sec": 1},
        {"op": "submit", "key": "k2", "payload": {"a": 2}, "t_sec": 2, "result": "ok"},
        {"op": "submit", "key": "k2", "payload": {"a": 2}, "t_sec": 3},
    ]
    m = mod.compute_replay_metrics(events)
    assert m["total_submissions"] == 4
    assert m["executed_count"] == 2
    assert m["avoided_executions"] == 2
    assert m["duplicate_suppression_rate"] == 0.5


def test_prune_expired_entries() -> None:
    events = [
        {"op": "submit", "key": "old", "payload": {}, "t_sec": 0, "ttl_sec": 10},
        {"op": "submit", "key": "new", "payload": {}, "t_sec": 50, "ttl_sec": 100},
    ]
    sim = mod.simulate_ledger(events)
    pruned = mod.prune_expired(sim["ledger"], now_sec=20)
    assert pruned["pruned_count"] == 1
    assert pruned["after_count"] == 1
    assert "default:old" in pruned["pruned_keys"]


def test_audit_idempotency_policy() -> None:
    bad = mod.audit_idempotency_policy({"ttl_sec": 60})
    assert bad["verdict"] == "fail"
    codes = {f["code"] for f in bad["findings"]}
    assert {"short_ttl", "missing_in_flight_timeout", "missing_payload_hash_check"}.issubset(codes)

    good = mod.audit_idempotency_policy({
        "ttl_sec": 86400,
        "in_flight_timeout_sec": 60,
        "verify_payload_hash": True,
        "scoped_by_tenant": True,
        "store_response": True,
    })
    assert good["verdict"] == "pass"


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("simulate_ledger", {"events": []})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"policy": {"ttl_sec": 3600, "in_flight_timeout_sec": 30, "verify_payload_hash": True, "scoped_by_tenant": True, "store_response": True}})
    assert mod.main(["--tool", "audit_idempotency_policy", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["verdict"] == "pass"

    assert mod.main(["--tool", "simulate_ledger", "--args", "{bad"]) == 2
