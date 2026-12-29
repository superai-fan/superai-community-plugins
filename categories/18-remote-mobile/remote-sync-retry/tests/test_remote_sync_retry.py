"""Unit tests for remote-sync-retry."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_sync_journal,
    deduplicate_journal_ops,
    handle_tool_call,
    main,
    plan_replay_checkpoint,
    simulate_retry_replay,
)


def _clean_ops() -> list[dict]:
    return [
        {"seq": 1, "op_id": "op-1", "batch_id": "b1", "acked": True, "attempts": 1},
        {"seq": 2, "op_id": "op-2", "batch_id": "b1", "acked": True, "attempts": 1},
        {"seq": 3, "op_id": "op-3", "batch_id": "b2", "acked": False, "attempts": 1},
    ]


def test_audit_sync_journal_pass() -> None:
    res = audit_sync_journal(_clean_ops())
    assert res["plugin_id"] == PLUGIN_ID
    assert res["status"] == "pass"
    assert res["findings"] == []


def test_audit_sync_journal_flags_all_anomalies() -> None:
    bad = [
        {"seq": 1, "op_id": "op-1", "batch_id": "b1", "acked": True, "attempts": 1},
        {"seq": 1, "op_id": "op-1", "batch_id": "b1", "acked": False, "attempts": 5},
        {"seq": 4, "op_id": "", "batch_id": "b2", "acked": False, "attempts": 2},
    ]
    res = audit_sync_journal(bad, max_attempts=5)
    assert res["status"] == "fail"
    codes = {f["code"] for f in res["findings"]}
    assert {"SYN-001", "SYN-002", "SYN-003", "SYN-004", "SYN-005", "SYN-006"}.issubset(codes)


def test_deduplicate_journal_ops_merges_ack_and_attempts() -> None:
    ops = [
        {"seq": 1, "op_id": "u1", "acked": False, "attempts": 1},
        {"seq": 2, "op_id": "u1", "acked": True, "attempts": 3},
        {"seq": 3, "op_id": "u2", "acked": True, "attempts": 1},
    ]
    res = deduplicate_journal_ops(ops)
    assert res["collapsed_duplicates"] == 1
    assert res["output_count"] == 2
    assert res["ops"][0]["acked"] is True
    assert res["ops"][0]["attempts"] == 3


def test_plan_replay_checkpoint_separates_pending_and_poisoned() -> None:
    ops = [
        {"seq": 1, "op_id": "a", "acked": True, "attempts": 1},
        {"seq": 2, "op_id": "b", "acked": True, "attempts": 1},
        {"seq": 3, "op_id": "c", "acked": False, "attempts": 2},
        {"seq": 4, "op_id": "d", "acked": True, "attempts": 1},
        {"seq": 5, "op_id": "e", "acked": False, "attempts": 6},
    ]
    res = plan_replay_checkpoint(ops, max_attempts=5)
    assert res["committed_checkpoint_seq"] == 2
    assert res["pending_replay_count"] == 1
    assert res["quarantined_count"] == 1


def test_simulate_retry_replay_zero_double_apply() -> None:
    ops = [
        {"seq": 1, "op_id": "a"},
        {"seq": 2, "op_id": "b"},
        {"seq": 3, "op_id": "b"},
        {"seq": 4, "op_id": ""},
    ]
    res = simulate_retry_replay(ops, already_applied_ids=["a"])
    assert res["newly_applied"] == 1
    assert res["skipped_duplicate"] == 2
    assert res["rejected_missing_id"] == 1
    assert res["double_apply_count"] == 0


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        audit_sync_journal([{"seq": 0, "op_id": "a"}])
    with pytest.raises(ValueError):
        plan_replay_checkpoint([], max_attempts=0)


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})
    out = handle_tool_call("plan_replay_checkpoint", {"ops": _clean_ops()})
    assert out["committed_checkpoint_seq"] == 2

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_checkpoint_empty_journal() -> None:
    res = plan_replay_checkpoint([])
    assert res["committed_checkpoint_seq"] == 0
    assert res["pending_replay_count"] == 0
