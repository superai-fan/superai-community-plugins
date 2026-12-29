"""Unit tests for superai-webhook-hmac-rot."""

from __future__ import annotations

import pytest

from src.webhook_hmac_rot import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_cutover_readiness,
    generate_rotation_runbook,
    handle_tool_call,
    main,
    sign_webhook_probe,
    simulate_rotation_window,
)


def test_sign_and_verify_active_and_draining_keys():
    keys = [
        {"key_id": "v1", "secret": "demo-alpha-2026", "state": "draining"},
        {"key_id": "v2", "secret": "demo-beta-2026", "state": "active"},
    ]
    res = sign_webhook_probe(
        payload='{"event":"order.paid"}',
        timestamp=1760000000,
        active_keys=keys,
        signing_key_id="v1",
    )
    assert res["verification"]["accepted"] is True
    assert res["verification"]["matched_key_id"] == "v1"
    assert res["verification"]["matched_state"] == "draining"
    assert res["header_value"].startswith("sha256=")


def test_sign_probe_rejects_retired_and_clock_skew():
    keys = [
        {"key_id": "v1", "secret": "demo-old-2026", "state": "retired"},
        {"key_id": "v2", "secret": "demo-new-2026", "state": "active"},
    ]
    retired_res = sign_webhook_probe(
        payload='{"event":"ping"}',
        timestamp="2026-10-01T12:00:00Z",
        active_keys=keys,
        signing_key_id="v1",
    )
    assert retired_res["verification"]["accepted"] is False
    assert retired_res["verification"]["reason"] == "signature_mismatch"

    skew_res = sign_webhook_probe(
        payload='{"event":"ping"}',
        timestamp=1760000000,
        verify_timestamp=1760000600,
        active_keys=keys,
        signing_key_id="v2",
        max_skew_seconds=300,
    )
    assert skew_res["verification"]["accepted"] is False
    assert skew_res["verification"]["reason"] == "clock_skew_exceeded"


def test_dual_sign_header_verifies_on_second_signature():
    keys = [
        {"key_id": "v1", "secret": "demo-old-2026", "state": "retired"},
        {"key_id": "v2", "secret": "demo-new-2026", "state": "active"},
    ]
    res = sign_webhook_probe(
        payload='{"ok":true}',
        timestamp=1760000000,
        active_keys=keys,
        dual_sign_key_ids=["v1", "v2"],
    )
    assert len(res["signatures"]) == 2
    assert "," in res["header_value"]
    assert res["verification"]["accepted"] is True
    assert res["verification"]["matched_key_id"] == "v2"


def test_simulate_zero_downtime_rotation_window():
    sim = simulate_rotation_window(
        start_epoch="2026-10-01T00:00:00Z",
        overlap_minutes=60,
        producer_switch_minute=30,
        consumers=[
            {"name": "billing", "dual_accept_minute": 10, "retire_old_minute": 100},
            {"name": "analytics", "dual_accept_minute": 20, "retire_old_minute": 90},
        ],
        step_minutes=10,
    )
    assert sim["zero_downtime"] is True
    assert sim["rejected_checks"] == 0
    assert sim["acceptance_rate_pct"] == 100.0
    assert all(r["safe"] for r in sim["consumer_risks"])


def test_simulate_detects_early_producer_switch_gap():
    sim = simulate_rotation_window(
        start_epoch=1760000000,
        overlap_minutes=60,
        producer_switch_minute=20,
        consumers=[
            {"name": "slow-consumer", "dual_accept_minute": 40, "retire_old_minute": 100},
        ],
        step_minutes=10,
    )
    assert sim["zero_downtime"] is False
    assert sim["rejected_checks"] >= 2
    assert sim["transitions"][0]["to_accepted"] is False
    assert sim["transitions"][-1]["to_accepted"] is True
    assert sim["consumer_risks"][0]["safe"] is False


def test_audit_cutover_readiness_blocked_and_ready():
    blocked = audit_cutover_readiness(
        consumers=[
            {"name": "a", "accepts_new_key": True, "signature_error_rate_pct": 0.0},
            {"name": "b", "accepts_new_key": False, "signature_error_rate_pct": 1.5},
        ],
        producer_switched=True,
        elapsed_since_switch_minutes=20,
        required_overlap_minutes=60,
        inflight_retries_pending=3,
    )
    assert blocked["safe_to_retire"] is False
    assert blocked["recommendation"] == "hold_legacy_key"
    assert len(blocked["blockers"]) == 3

    ready = audit_cutover_readiness(
        consumers=[
            {"name": "a", "accepts_new_key": True, "signature_error_rate_pct": 0.0},
            {"name": "b", "accepts_new_key": True, "signature_error_rate_pct": 0.0},
        ],
        producer_switched=True,
        elapsed_since_switch_minutes=90,
        required_overlap_minutes=60,
        max_skew_seconds=300,
    )
    assert ready["safe_to_retire"] is True
    assert ready["recommendation"] == "safe_to_retire"
    assert ready["readiness_score"] == 100


def test_generate_rotation_runbook_and_validation():
    book = generate_rotation_runbook(
        service_name="billing-webhooks",
        old_key_id="k-2026-09",
        new_key_id="k-2026-10",
        start_epoch="2026-10-01T08:00:00Z",
        overlap_minutes=90,
    )
    assert len(book["steps"]) == 4
    assert "billing-webhooks" in book["markdown"]
    assert "Rollback Procedure" in book["markdown"]
    with pytest.raises(ValueError):
        generate_rotation_runbook("svc", "k1", "k1", 1760000000)


def test_dispatch_and_cli_listing(capsys):
    assert PLUGIN_ID == "superai-webhook-hmac-rot"
    assert len(TOOL_SPEC) == 4
    unknown = handle_tool_call("nonexistent_tool", {})
    assert unknown["ok"] is False
    bad_args = handle_tool_call("audit_cutover_readiness", {"consumers": []})
    assert bad_args["ok"] is False
    rc = main(["--list-tools"])
    assert rc == 0
    assert PLUGIN_ID in capsys.readouterr().out
