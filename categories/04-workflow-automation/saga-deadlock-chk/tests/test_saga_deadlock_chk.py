"""Tests for saga-deadlock-chk plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import saga_deadlock_chk as mod


def _deadlock_txs() -> list[dict]:
    return [
        {"id": "t1", "holds": ["r1"], "waits_for": ["r2"], "abort_cost": 10},
        {"id": "t2", "holds": ["r2"], "waits_for": ["r1"], "abort_cost": 50},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert manifest["id"] == mod.PLUGIN_ID == "superai-saga-deadlock-chk"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_detect_deadlocks() -> None:
    res = mod.detect_deadlocks(_deadlock_txs())
    assert res["has_deadlock"] is True
    assert res["cycle_count"] == 1
    assert res["involved_transactions"] == ["t1", "t2"]


def test_detect_deadlocks_clean() -> None:
    ok = mod.detect_deadlocks([{"id": "t1", "holds": ["r1"], "waits_for": ["r2"]}, {"id": "t2", "holds": ["r2"], "waits_for": []}])
    assert ok["has_deadlock"] is False


def test_select_abort_victims_cheapest() -> None:
    vic = mod.select_abort_victims(_deadlock_txs())
    assert vic["victim_count"] == 1
    assert vic["victims"][0]["id"] == "t1"
    assert vic["total_abort_cost"] == 10.0


def test_check_lock_ordering_conflict() -> None:
    seqs = [
        {"workflow": "wf_a", "locks": ["accounts", "orders"]},
        {"workflow": "wf_b", "locks": ["orders", "accounts"]},
    ]
    res = mod.check_lock_ordering(seqs)
    assert res["consistent"] is False
    assert res["conflict_count"] == 1
    assert res["recommended_global_order"] == ["accounts", "orders"]


def test_simulate_lock_timeline() -> None:
    events = [
        {"op": "lock", "tx": "a", "resource": "r1"},
        {"op": "lock", "tx": "b", "resource": "r2"},
        {"op": "lock", "tx": "a", "resource": "r2"},
        {"op": "lock", "tx": "b", "resource": "r1"},
    ]
    sim = mod.simulate_lock_timeline(events)
    assert sim["deadlock_detected"] is True


def test_audit_locking_hygiene() -> None:
    bad = mod.audit_locking_hygiene(_deadlock_txs(), lock_timeout_ms=0)
    assert bad["verdict"] == "fail"

    good = mod.audit_locking_hygiene([{"id": "t1", "holds": ["r1"], "waits_for": []}], lock_timeout_ms=5000)
    assert good["verdict"] == "pass"


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("check_lock_ordering", {"sequences": []})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"transactions": _deadlock_txs()})
    assert mod.main(["--tool", "detect_deadlocks", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "detect_deadlocks", "--args", "{bad"]) == 2
