"""Tests for superai-two-phase-commit."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import two_phase_commit as mod  # noqa: E402


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == "superai-two-phase-commit"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_simulate_2pc_tx_commit_and_abort() -> None:
    ok = mod.handle_tool("simulate_2pc_tx", {"tx_id": "tx1", "votes": {"db1": "yes", "db2": "yes"}})
    assert ok["ok"] is True
    assert ok["result"]["decision"] == "commit"
    assert ok["result"]["all_consistent"] is True

    ab = mod.handle_tool("simulate_2pc_tx", {"tx_id": "tx2", "votes": {"db1": "yes", "db2": "no"}, "presumed_abort": True})
    assert ab["result"]["decision"] == "abort"
    assert ab["result"]["coordinator_wal_flushes"] == 0
    assert ab["result"]["abort_triggers"] == ["db2"]


def test_simulate_coordinator_crash() -> None:
    blocked = mod.handle_tool(
        "simulate_coordinator_crash",
        {"crash_stage": "after_prepare_before_decision", "participant_states": {"p1": "prepared", "p2": "prepared"}},
    )
    assert blocked["result"]["blocking_required"] is True
    assert blocked["result"]["consistency_preserved"] is True

    resolved = mod.handle_tool(
        "simulate_coordinator_crash",
        {"crash_stage": "after_decision_logged", "decision_logged": "commit", "participant_states": {"p1": "prepared", "p2": "committed"}},
    )
    assert resolved["result"]["blocking_required"] is False
    assert set(resolved["result"]["resolved_committed"]) == {"p1", "p2"}


def test_compare_presumed_abort() -> None:
    res = mod.handle_tool("compare_presumed_abort", {"participant_count": 3, "commit_count": 50, "abort_count": 50})
    assert res["ok"] is True
    data = res["result"]
    assert data["presumed_abort_wal_flushes"] < data["classic_wal_flushes"]
    assert data["wal_flush_savings_pct"] > 0


def test_measure_blocking_window() -> None:
    res = mod.handle_tool(
        "measure_blocking_window",
        {"participant_prepare_ms": {"fast": 10, "slow": 60}, "coordinator_decide_ms": 15, "outage_delay_ms": 100, "network_rtt_ms": 5},
    )
    assert res["ok"] is True
    assert res["result"]["per_participant_hold_ms"]["fast"] == 170.0
    assert res["result"]["per_participant_hold_ms"]["slow"] == 120.0


def test_audit_2pc_config() -> None:
    good = mod.handle_tool("audit_2pc_config", {"config": {"prepare_timeout_ms": 500, "durable_coordinator_wal": True, "presumed_abort": True, "participant_count": 3}})
    assert good["result"]["grade"] == "pass"
    bad = mod.handle_tool("audit_2pc_config", {"config": {"durable_coordinator_wal": False, "cross_region": True, "participant_count": 12}})
    assert bad["result"]["grade"] == "fail"


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("simulate_2pc_tx", {"tx_id": "", "votes": {}})["ok"] is False
    assert mod.handle_tool("simulate_2pc_tx", {"tx_id": "t", "votes": {"a": "maybe"}})["ok"] is False
    assert mod.handle_tool("simulate_coordinator_crash", {"crash_stage": "unknown", "participant_states": {"a": "prepared"}})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-two-phase-commit"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"tx_id": "tx-cli", "votes": {"a": "yes", "b": "yes"}})
    assert mod.main(["--tool", "simulate_2pc_tx", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "simulate_2pc_tx", "--args", "{bad"]) == 2
