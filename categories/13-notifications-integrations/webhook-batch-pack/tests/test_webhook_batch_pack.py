"""Unit tests for superai-webhook-batch-pack."""

from __future__ import annotations

import pytest

from src.webhook_batch_pack import (
    PLUGIN_ID,
    TOOL_SPEC,
    estimate_batch_savings,
    handle_tool_call,
    main,
    pack_webhook_batches,
    tune_batch_limits,
    unpack_and_verify_batches,
)


def _sample_events():
    return [
        {"id": "e1", "partition": "acct-1", "payload": {"msg": "alpha" * 5}},
        {"id": "e2", "partition": "acct-2", "payload": {"msg": "beta" * 5}},
        {"id": "e3", "partition": "acct-1", "payload": {"msg": "gamma" * 5}},
        {"id": "e4", "partition": "acct-1", "payload": {"msg": "delta" * 5}},
    ]


def test_pack_preserves_partition_order():
    res = pack_webhook_batches(_sample_events(), max_batch_bytes=2048, max_events=10, preserve_partition_order=True)
    assert res["batch_count"] == 2
    assert res["packed_event_count"] == 4
    assert res["http_call_reduction_pct"] == 50.0
    acct1_batch = next(b for b in res["batches"] if b["partition"] == "acct-1")
    assert [e["id"] for e in acct1_batch["events"]] == ["e1", "e3", "e4"]


def test_pack_quarantines_oversized_events():
    events = _sample_events() + [{"id": "huge", "partition": "acct-1", "payload": {"blob": "x" * 1000}}]
    res = pack_webhook_batches(events, max_batch_bytes=512, max_events=10)
    assert res["oversized_count"] == 1
    assert res["oversized"][0]["id"] == "huge"


def test_pack_count_cap_splits_batches():
    res = pack_webhook_batches(_sample_events(), max_batch_bytes=4096, max_events=2, preserve_partition_order=False)
    assert res["batch_count"] == 2
    assert all(b["event_count"] == 2 for b in res["batches"])


def test_estimate_batch_savings():
    sav = estimate_batch_savings(_sample_events(), max_batch_bytes=4096, max_events=10, preserve_partition_order=False, cost_per_call_usd=0.01)
    assert sav["single_calls"] == 4
    assert sav["batched_calls"] == 1
    assert sav["calls_saved"] == 3
    assert sav["estimated_savings_usd"] == 0.03


def test_unpack_and_verify_batches_ok_and_tampered():
    packed = pack_webhook_batches(_sample_events(), max_batch_bytes=2048, max_events=10)
    ok = unpack_and_verify_batches(packed["batches"], expected_event_ids=["e1", "e2", "e3", "e4"])
    assert ok["valid"] is True

    packed["batches"][0]["events"][0]["payload"]["msg"] = "tampered"
    bad = unpack_and_verify_batches(packed["batches"])
    assert bad["valid"] is False
    assert len(bad["digest_failures"]) == 1


def test_tune_batch_limits():
    tuned = tune_batch_limits(
        _sample_events(),
        candidate_byte_caps=[512, 2048],
        candidate_max_events=[1, 4],
        preserve_partition_order=False,
    )
    assert tuned["trials_evaluated"] == 4
    assert tuned["recommended"]["batch_count"] == 1
    assert tuned["recommended"]["oversized_count"] == 0


def test_validation_errors():
    with pytest.raises(ValueError):
        pack_webhook_batches([], max_batch_bytes=512)
    with pytest.raises(ValueError):
        pack_webhook_batches(_sample_events(), max_batch_bytes=64, envelope_overhead_bytes=128)
    with pytest.raises(ValueError):
        pack_webhook_batches(_sample_events(), max_events=0)


def test_dispatch_and_cli(capsys):
    assert PLUGIN_ID == "superai-webhook-batch-pack"
    assert len(TOOL_SPEC) == 4
    ok = handle_tool_call("pack_webhook_batches", {"events": _sample_events()})
    assert ok["ok"] is True
    assert handle_tool_call("unknown", {})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert PLUGIN_ID in capsys.readouterr().out
