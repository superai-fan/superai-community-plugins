"""Unit tests for webhook-sig-verify."""

from __future__ import annotations

import json

import pytest

from src.webhook_sig_verify import (
    PLUGIN_ID,
    TOOL_SPEC,
    canonicalize_headers,
    check_replay_nonces,
    handle_tool_call,
    main,
    sign_webhook_payload,
    verify_webhook_signature,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-webhook-sig-verify"
    assert [t["name"] for t in TOOL_SPEC] == [
        "sign_webhook_payload",
        "verify_webhook_signature",
        "check_replay_nonces",
        "canonicalize_headers",
    ]


def test_sign_and_verify_primary_secret() -> None:
    signed = sign_webhook_payload(
        payload='{"event":"invoice.paid","id":"evt-1"}',
        secret="demo-signing-key-alpha",
        timestamp="2026-06-25T10:00:00Z",
        nonce="n-001",
    )
    assert signed["signature_header"].startswith("t=")
    res = verify_webhook_signature(
        payload='{"event":"invoice.paid","id":"evt-1"}',
        signature_header=signed["signature_header"],
        secrets=["demo-signing-key-alpha"],
        now="2026-06-25T10:02:00Z",
        tolerance_seconds=300,
    )
    assert res["valid"] is True
    assert res["matched_secret_slot"] == "primary"
    assert res["rotation_warning"] is False
    assert res["nonce"] == "n-001"


def test_verify_supports_dual_secret_rotation() -> None:
    signed = sign_webhook_payload(
        payload='{"event":"ping"}',
        secret="demo-signing-key-beta",
        timestamp="2026-06-25T10:00:00Z",
    )
    res = verify_webhook_signature(
        payload='{"event":"ping"}',
        signature_header=signed["signature_header"],
        secrets=["demo-signing-key-alpha", "demo-signing-key-beta"],
        now="2026-06-25T10:01:00Z",
    )
    assert res["valid"] is True
    assert res["matched_secret_index"] == 1
    assert res["rotation_warning"] is True


def test_verify_rejects_tampered_payload_and_stale_timestamp() -> None:
    signed = sign_webhook_payload(
        payload='{"amount":10}',
        secret="demo-signing-key-alpha",
        timestamp="2026-06-25T10:00:00Z",
    )
    tampered = verify_webhook_signature(
        payload='{"amount":999}',
        signature_header=signed["signature_header"],
        secrets=["demo-signing-key-alpha"],
        now="2026-06-25T10:00:30Z",
    )
    assert tampered["valid"] is False
    assert tampered["reason"] == "signature_mismatch"

    stale = verify_webhook_signature(
        payload='{"amount":10}',
        signature_header=signed["signature_header"],
        secrets=["demo-signing-key-alpha"],
        now="2026-06-25T10:20:00Z",
        tolerance_seconds=300,
    )
    assert stale["valid"] is False
    assert "timestamp_skew_exceeded" in stale["reason"]


def test_sign_and_verify_with_canonical_headers() -> None:
    hdrs = {"Content-Type": "application/json", "X-Event-Type": "order.created"}
    signed = sign_webhook_payload(
        payload='{"ok":true}',
        secret="demo-signing-key-alpha",
        timestamp="2026-06-25T10:00:00Z",
        headers=hdrs,
        signed_headers=["x-event-type", "content-type"],
    )
    ok = verify_webhook_signature(
        payload='{"ok":true}',
        signature_header=signed["signature_header"],
        secrets=["demo-signing-key-alpha"],
        now="2026-06-25T10:00:10Z",
        headers={"content-type": "application/json", "x-event-type": "order.created"},
    )
    assert ok["valid"] is True

    bad = verify_webhook_signature(
        payload='{"ok":true}',
        signature_header=signed["signature_header"],
        secrets=["demo-signing-key-alpha"],
        now="2026-06-25T10:00:10Z",
        headers={"content-type": "application/json", "x-event-type": "order.deleted"},
    )
    assert bad["valid"] is False


def test_canonicalize_headers_deterministic() -> None:
    a = canonicalize_headers({"X-B": "  two   words ", "X-A": "1"})
    b = canonicalize_headers({"x-a": "1", "x-b": "two words"})
    assert a["headers_sha256"] == b["headers_sha256"]
    assert a["signed_headers"] == ["x-a", "x-b"]


def test_check_replay_nonces_blocks_duplicates_and_expired() -> None:
    deliveries = [
        {"nonce": "n-1", "timestamp": "2026-06-25T09:58:00Z"},
        {"nonce": "n-1", "timestamp": "2026-06-25T09:59:00Z"},
        {"nonce": "n-2", "timestamp": "2026-06-25T09:40:00Z"},
        {"nonce": "n-3", "timestamp": "2026-06-25T10:00:00Z"},
    ]
    res = check_replay_nonces(deliveries, now="2026-06-25T10:00:00Z", window_seconds=300)
    assert res["accepted_count"] == 2
    assert res["replay_blocked_count"] == 1
    assert res["expired_blocked_count"] == 1


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("canonicalize_headers", {"headers": {"X-Test": "ok"}})
    assert out["ok"] is True
    assert out["result"]["header_count"] == 1

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("invalid", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
