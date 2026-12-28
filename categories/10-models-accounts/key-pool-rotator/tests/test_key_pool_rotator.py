"""Tests for superai-key-pool-rotator."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import key_pool_rotator as mod  # noqa: E402


def _slots() -> list[dict]:
    return [
        {"slot_id": "slot-alpha", "hint": "****a1b2", "health_score": 80},
        {"slot_id": "slot-beta", "hint": "****c3d4", "health_score": 95},
        {"slot_id": "slot-gamma", "hint": "****e5f6", "health_score": 60},
    ]


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-key-pool-rotator"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["license"] == "MIT"
    assert len(manifest) == 14


def test_round_robin_and_lru_rotation() -> None:
    p1 = mod.select_slot(_slots(), strategy="round_robin", cursor=0, now_ts=10)
    assert p1["selected_slot"] == "slot-alpha"
    p2 = mod.select_slot(p1["slots"], strategy="round_robin", cursor=p1["next_cursor"], now_ts=11)
    assert p2["selected_slot"] == "slot-beta"
    p3 = mod.select_slot(p2["slots"], strategy="lru", now_ts=12)
    assert p3["selected_slot"] == "slot-gamma"


def test_health_selection() -> None:
    pick = mod.select_slot(_slots(), strategy="health", now_ts=5)
    assert pick["selected_slot"] == "slot-beta"
    assert pick["audit_log"][-1]["action"] == "slot_selected"


def test_cooldown_and_quota_exhaustion_failover() -> None:
    ev1 = mod.record_slot_event(_slots(), "slot-alpha", "rate_limited", now_ts=100, cooldown_s=60)
    ev2 = mod.record_slot_event(ev1["slots"], "slot-beta", "quota_exhausted", now_ts=100, quota_reset_s=3600, audit_log=ev1["audit_log"])

    # Only slot-gamma is active at t=110.
    pick = mod.select_slot(ev2["slots"], strategy="round_robin", now_ts=110, audit_log=ev2["audit_log"])
    assert pick["selected_slot"] == "slot-gamma"
    assert len(pick["skipped"]) == 2

    # slot-alpha recovers after cooldown expires at t=170.
    status = mod.pool_status(ev2["slots"], now_ts=170, audit_log=ev2["audit_log"])
    assert status["available_slots"] == 2
    assert status["status_counts"]["quota_exhausted"] == 1


def test_revoked_and_unmasked_hint_rejected() -> None:
    ev = mod.record_slot_event(_slots(), "slot-alpha", "auth_error", now_ts=10)
    assert ev["slot"]["status"] == "revoked"
    status = mod.pool_status(ev["slots"], now_ts=99999)
    assert status["status_counts"]["revoked"] == 1

    # Unmasked hint must be rejected to keep real secrets out of the pool.
    bad = mod.handle_tool("select_slot", {"slots": [{"slot_id": "slot-x", "hint": "plain_unmasked_text"}]})
    assert bad["ok"] is False


def test_all_slots_unavailable_records_audit() -> None:
    s1 = mod.record_slot_event([{"slot_id": "slot-only", "hint": "****1111"}], "slot-only", "rate_limited", now_ts=1, cooldown_s=30)
    pick = mod.select_slot(s1["slots"], now_ts=5, audit_log=s1["audit_log"])
    assert pick["selected_slot"] is None
    assert pick["audit_log"][-1]["action"] == "select_failed"


def test_handle_tool_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown_tool", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3

    args = json.dumps({"slots": _slots(), "now_ts": 1.0})
    assert mod.main(["--tool", "pool_status", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["available_slots"] == 3
