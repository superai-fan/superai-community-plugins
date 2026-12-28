"""Unit tests for offline-sync-plan."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_tombstone_coverage,
    build_resume_checkpoint,
    evaluate_sync_window,
    handle_tool_call,
    plan_delta_batches,
)
from src.offline_sync_plan import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-offline-sync-plan"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "evaluate_sync_window",
        "plan_delta_batches",
        "build_resume_checkpoint",
        "audit_tombstone_coverage",
    }


def test_evaluate_sync_window_delta_and_full_resync() -> None:
    delta = evaluate_sync_window(1700000000, 1700000000 + 86400 * 5, tombstone_ttl_days=30, safety_margin_days=2)
    assert delta["mode"] == "delta_sync"
    assert delta["safe_for_delta"] is True

    stale = evaluate_sync_window(1700000000, 1700000000 + 86400 * 29, tombstone_ttl_days=30, safety_margin_days=2)
    assert stale["mode"] == "full_resync"
    assert stale["reason"] == "tombstone_window_expired"

    ahead = evaluate_sync_window(1700005000, 1700000000)
    assert ahead["mode"] == "full_resync"
    assert ahead["reason"] == "client_watermark_ahead_of_server"


def test_plan_delta_batches_byte_and_count_caps() -> None:
    recs = [
        {"id": "r1", "watermark": 10, "bytes": 400},
        {"id": "r2", "watermark": 20, "bytes": 400},
        {"id": "r3", "watermark": 30, "bytes": 400},
        {"id": "r4", "watermark": 40, "bytes": 1200},
    ]
    plan = plan_delta_batches(recs, max_batch_bytes=900, max_batch_items=5)
    assert plan["batch_count"] == 3
    assert plan["oversized_record_ids"] == ["r4"]


def test_build_resume_checkpoint_partial_and_zero() -> None:
    recs = [{"id": f"r{i}", "watermark": i * 10, "bytes": 200} for i in range(1, 5)]
    plan = plan_delta_batches(recs, max_batch_bytes=450, max_batch_items=5)
    cp0 = build_resume_checkpoint(plan["batches"], 0, initial_watermark=5)
    assert cp0["resume_watermark"] == 5

    cp1 = build_resume_checkpoint(plan["batches"], 1, initial_watermark=5)
    assert cp1["complete"] is False
    assert cp1["resume_watermark"] == 20
    assert cp1["remaining_batches"] == 1


def test_audit_tombstone_coverage() -> None:
    now = 1700000000 + 86400 * 40
    tbs = [
        {"id": "old-1", "deleted_at": 1700000000, "version": 1},
        {"id": "new-1", "deleted_at": now - 86400, "version": 2},
        {"id": "new-1", "deleted_at": now - 86400, "version": 2},
    ]
    res = audit_tombstone_coverage(tbs, now_ts=now, ttl_days=30)
    assert res["expired_count"] == 1
    assert res["duplicate_count"] == 1
    assert res["valid"] is False


def test_plan_delta_batches_empty() -> None:
    res = plan_delta_batches([])
    assert res["batch_count"] == 0
    assert res["total_bytes"] == 0


def test_build_resume_checkpoint_complete() -> None:
    batches = [{"batch": 1, "item_count": 2, "total_bytes": 400, "max_watermark": 50}]
    cp = build_resume_checkpoint(batches, 1)
    assert cp["complete"] is True
    assert cp["progress_pct"] == 100.0


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("evaluate_sync_window", {"client_watermark_ts": 100, "server_watermark_ts": 200})
    assert res["mode"] == "delta_sync"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
