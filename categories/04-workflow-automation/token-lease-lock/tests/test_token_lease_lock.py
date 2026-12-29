"""Tests for token-lease-lock plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import token_lease_lock as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-token-lease-lock"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True


def test_simulate_leases_takeover_and_fencing() -> None:
    events = [
        {"op": "acquire", "holder": "w1", "t_ms": 0},
        {"op": "acquire", "holder": "w2", "t_ms": 1000},
        {"op": "acquire", "holder": "w2", "t_ms": 5000},
        {"op": "write", "holder": "w2", "token": 2, "t_ms": 5050},
        {"op": "write", "holder": "w1", "token": 1, "t_ms": 5100},
    ]
    fenced = mod.simulate_leases(events, lease_ttl_ms=4000, enforce_fencing=True)
    assert fenced["counts"]["acquire_rejected"] == 1
    assert fenced["counts"]["takeovers"] == 1
    assert fenced["counts"]["fenced_stale_writes_blocked"] == 1

    unfenced = mod.simulate_leases(events, lease_ttl_ms=4000, enforce_fencing=False)
    assert unfenced["counts"]["split_brain_writes_accepted"] == 1


def test_simulate_leases_renew_and_release() -> None:
    events = [
        {"op": "acquire", "holder": "w1", "t_ms": 0},
        {"op": "renew", "holder": "w1", "t_ms": 3000},
        {"op": "acquire", "holder": "w2", "t_ms": 6000},
        {"op": "release", "holder": "w1", "t_ms": 6500},
        {"op": "acquire", "holder": "w2", "t_ms": 6600},
    ]
    res = mod.simulate_leases(events, lease_ttl_ms=4000)
    assert res["counts"]["renewed"] == 1
    assert res["counts"]["acquire_rejected"] == 1
    assert res["counts"]["released"] == 1
    assert res["counts"]["acquired"] == 2


def test_check_fencing_invariants() -> None:
    ok = mod.check_fencing_invariants([{"lock_id": "a", "token": 1}, {"lock_id": "a", "token": 2}])
    assert ok["valid"] is True

    bad = mod.check_fencing_invariants([{"lock_id": "a", "token": 5}, {"lock_id": "a", "token": 3}])
    assert bad["valid"] is False
    assert bad["violation_count"] == 1


def test_compute_clock_skew_risk() -> None:
    safe = mod.compute_clock_skew_risk(10000, 3000, max_clock_skew_ms=500, max_pause_ms=1000)
    assert safe["safe"] is True

    risky = mod.compute_clock_skew_risk(3000, 2000, max_clock_skew_ms=800, max_pause_ms=1000)
    assert risky["safe"] is False


def test_detect_contention_hotspots() -> None:
    events = [
        {"op": "acquire", "lock_id": "hot", "holder": "w1", "t_ms": 0},
        {"op": "acquire", "lock_id": "hot", "holder": "w2", "t_ms": 100},
        {"op": "acquire", "lock_id": "cold", "holder": "w3", "t_ms": 0},
    ]
    hs = mod.detect_contention_hotspots(events)
    assert hs["hotspots"][0]["lock_id"] == "hot"


def test_audit_lease_policy() -> None:
    bad = mod.audit_lease_policy({"lease_ttl_ms": 5000, "renew_interval_ms": 4000})
    assert bad["verdict"] == "fail"

    good = mod.audit_lease_policy({"lease_ttl_ms": 10000, "renew_interval_ms": 3000, "use_fencing_tokens": True, "release_on_exit": True})
    assert good["verdict"] == "pass"


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("simulate_leases", {"events": []})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"lease_ttl_ms": 10000, "renew_interval_ms": 3000})
    assert mod.main(["--tool", "compute_clock_skew_risk", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "simulate_leases", "--args", "{bad"]) == 2
