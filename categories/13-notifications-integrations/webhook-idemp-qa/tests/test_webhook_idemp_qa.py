"""Unit tests for superai-webhook-idemp-qa."""

from __future__ import annotations

import pytest

from src.webhook_idemp_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_idempotency_key_spec,
    generate_delivery_chaos,
    handle_tool_call,
    main,
    simulate_idempotent_consumer,
    verify_state_convergence,
)


def _canonical():
    return [
        {"event_id": "e1", "entity_id": "ord-1", "seq": 1, "state": "created", "delivered_at_seconds": 0},
        {"event_id": "e2", "entity_id": "ord-1", "seq": 2, "state": "paid", "delivered_at_seconds": 10},
        {"event_id": "e3", "entity_id": "ord-1", "seq": 3, "state": "shipped", "delivered_at_seconds": 20},
    ]


def test_generate_delivery_chaos_deterministic():
    c1 = generate_delivery_chaos(_canonical(), duplicate_rate=1.0, reorder_window=2, seed=7)
    c2 = generate_delivery_chaos(_canonical(), duplicate_rate=1.0, reorder_window=2, seed=7)
    assert c1["duplicates_added"] == 3
    assert c1["delivered_count"] == 6
    assert c1["deliveries"] == c2["deliveries"]


def test_simulate_idempotent_consumer_dedup_and_stale():
    deliveries = [
        {"event_id": "e3", "entity_id": "ord-1", "seq": 3, "state": "shipped", "delivered_at_seconds": 30},
        {"event_id": "e3", "entity_id": "ord-1", "seq": 3, "state": "shipped", "delivered_at_seconds": 40},
        {"event_id": "e1", "entity_id": "ord-1", "seq": 1, "state": "created", "delivered_at_seconds": 50},
    ]
    res = simulate_idempotent_consumer(deliveries, ttl_seconds=60)
    assert res["applied_count"] == 1
    assert res["dedup_dropped"] == 1
    assert res["stale_dropped"] == 1
    assert res["final_states"]["ord-1"]["state"] == "shipped"


def test_ttl_expiry_replay_caught_by_watermark():
    deliveries = [
        {"event_id": "e2", "entity_id": "ord-1", "seq": 2, "state": "paid", "delivered_at_seconds": 0},
        {"event_id": "e2", "entity_id": "ord-1", "seq": 2, "state": "paid", "delivered_at_seconds": 500},
    ]
    res = simulate_idempotent_consumer(deliveries, ttl_seconds=60, use_sequence_watermark=True)
    assert res["ttl_expired_replays"] == 1
    assert res["stale_dropped"] == 1
    assert res["applied_count"] == 1


def test_verify_state_convergence_out_of_order():
    deliveries = [
        {"event_id": "e3", "entity_id": "ord-1", "seq": 3, "state": "shipped", "delivered_at_seconds": 10},
        {"event_id": "e2", "entity_id": "ord-1", "seq": 2, "state": "paid", "delivered_at_seconds": 20},
        {"event_id": "e1", "entity_id": "ord-1", "seq": 1, "state": "created", "delivered_at_seconds": 30},
    ]
    conv = verify_state_convergence(_canonical(), deliveries)
    assert conv["guarded_converged"] is True
    assert conv["idempotency_only_converged"] is False
    assert conv["naive_converged"] is False


def test_audit_idempotency_key_spec_bad_fields():
    res = audit_idempotency_key_spec(["event_id", "attempt"], ttl_seconds=3600, max_retry_horizon_seconds=86400)
    codes = {i["code"] for i in res["issues"]}
    assert res["safe"] is False
    assert "mutable_key_field" in codes
    assert "ttl_shorter_than_retries" in codes


def test_audit_idempotency_key_spec_collision_and_clean():
    colliding = audit_idempotency_key_spec(["event_type", "status"])
    assert colliding["safe"] is False
    assert colliding["issues"][0]["code"] == "high_collision_key"

    clean = audit_idempotency_key_spec(["event_id"], ttl_seconds=172800, max_retry_horizon_seconds=86400)
    assert clean["safe"] is True
    assert clean["score"] == 100


def test_validation_errors():
    with pytest.raises(ValueError):
        generate_delivery_chaos(_canonical(), duplicate_rate=1.5)
    with pytest.raises(ValueError):
        simulate_idempotent_consumer([])
    with pytest.raises(ValueError):
        audit_idempotency_key_spec([])


def test_dispatch_and_cli(capsys):
    assert PLUGIN_ID == "superai-webhook-idemp-qa"
    assert len(TOOL_SPEC) == 4
    ok = handle_tool_call("audit_idempotency_key_spec", {"key_fields": ["event_id"]})
    assert ok["ok"] is True
    assert handle_tool_call("unknown", {})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert PLUGIN_ID in capsys.readouterr().out
