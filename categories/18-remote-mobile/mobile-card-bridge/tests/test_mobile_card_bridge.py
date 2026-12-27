"""Unit tests for mobile-card-bridge."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_approval_card,
    compress_mobile_log,
    handle_tool_call,
    sign_approval_token,
    verify_approval_token,
)
from src.mobile_card_bridge import main

TEST_EPHEMERAL_KEY = "ephemeral-caller-key-for-unit-tests-only"


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-mobile-card-bridge"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "build_approval_card",
        "sign_approval_token",
        "verify_approval_token",
        "compress_mobile_log",
    }


def test_build_approval_card_zero_cdn_and_xss_escaping() -> None:
    card = build_approval_card(
        card_id="apr-2026-01",
        title="Restart <script>alert(1)</script>",
        requester="ops-bot",
        action_summary="Drain node-a.example.test & restart worker",
        risk_level="high",
        metadata={"host": "node-a.example.test", "region": "eu-west"},
        theme="dark",
        expires_at=1800000000,
        log_excerpt="INFO starting drain\nERROR timeout waiting for worker",
    )
    assert card["zero_cdn"] is True
    assert card["risk_level"] == "high"
    html_out = card["html"]
    assert "viewport" in html_out
    assert "http://" not in html_out
    assert "https://" not in html_out
    assert "<script>alert(1)</script>" not in html_out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_out
    assert "node-a.example.test" in html_out
    assert "<details" in html_out


def test_sign_and_verify_approval_token_happy_path() -> None:
    signed = sign_approval_token(
        secret_key=TEST_EPHEMERAL_KEY,
        card_id="apr-42",
        action="approve",
        actor="alice",
        ttl_seconds=600,
        issued_at=1700000000,
        nonce="nonce-abc123",
    )
    verified = verify_approval_token(
        secret_key=TEST_EPHEMERAL_KEY,
        token=signed["token"],
        expected_card_id="apr-42",
        expected_action="approve",
        expected_actor="alice",
        now=1700000200,
    )
    assert verified["valid"] is True
    assert verified["reason"] == "ok"
    assert verified["remaining_seconds"] == 400
    assert verified["claims"]["jti"] == "nonce-abc123"


def test_verify_approval_token_rejects_tampering_and_wrong_key() -> None:
    signed = sign_approval_token(
        secret_key=TEST_EPHEMERAL_KEY,
        card_id="apr-99",
        action="approve",
        actor="bob",
        ttl_seconds=300,
        issued_at=1700000000,
    )
    wrong_key = verify_approval_token(
        secret_key="different-ephemeral-key-0123456789",
        token=signed["token"],
        now=1700000010,
    )
    assert wrong_key["valid"] is False
    assert wrong_key["reason"] == "signature_mismatch"

    tampered = signed["token"][:-1] + ("A" if signed["token"][-1] != "A" else "B")
    bad_sig = verify_approval_token(secret_key=TEST_EPHEMERAL_KEY, token=tampered, now=1700000010)
    assert bad_sig["valid"] is False
    assert bad_sig["reason"] == "signature_mismatch"


def test_verify_approval_token_expiry_binding_and_replay() -> None:
    signed = sign_approval_token(
        secret_key=TEST_EPHEMERAL_KEY,
        card_id="apr-77",
        action="reject",
        actor="carol",
        ttl_seconds=60,
        issued_at=1700000000,
        nonce="once-only-999",
    )
    expired = verify_approval_token(secret_key=TEST_EPHEMERAL_KEY, token=signed["token"], now=1700000200)
    assert expired["valid"] is False
    assert expired["reason"] == "token_expired"

    mismatch = verify_approval_token(
        secret_key=TEST_EPHEMERAL_KEY,
        token=signed["token"],
        expected_action="approve",
        now=1700000010,
    )
    assert mismatch["valid"] is False
    assert mismatch["reason"] == "action_mismatch"

    replayed = verify_approval_token(
        secret_key=TEST_EPHEMERAL_KEY,
        token=signed["token"],
        now=1700000010,
        used_nonces=["once-only-999"],
    )
    assert replayed["valid"] is False
    assert replayed["reason"] == "nonce_replayed"


def test_sign_approval_token_enforces_key_length_and_ttl() -> None:
    with pytest.raises(ValueError, match="at least 16"):
        sign_approval_token(secret_key="short", card_id="apr-1", action="approve", actor="alice")
    with pytest.raises(ValueError, match="ttl_seconds"):
        sign_approval_token(
            secret_key=TEST_EPHEMERAL_KEY,
            card_id="apr-1",
            action="approve",
            actor="alice",
            ttl_seconds=0,
        )


def test_compress_mobile_log_groups_templates_and_marks_errors_open() -> None:
    raw = "\n".join(
        [
            "2026-01-01T10:00:01Z INFO job 101 finished in 12ms",
            "2026-01-01T10:00:02Z INFO job 102 finished in 15ms",
            "2026-01-01T10:00:03Z INFO job 103 finished in 19ms",
            "2026-01-01T10:00:04Z WARN retry attempt 1",
            "2026-01-01T10:00:05Z ERROR failed connecting to node-a.example.test",
        ]
    )
    res = compress_mobile_log(raw, include_html=True)
    assert res["total_lines"] == 5
    assert res["group_count"] == 3
    assert res["severity_counts"] == {"error": 1, "warn": 1, "info": 3, "debug": 0}
    assert res["groups"][0]["count"] == 3
    assert "mcb-sev-error\" open" in res["html"]


def test_compress_mobile_log_truncation_keeps_errors() -> None:
    distinct = "\n".join(
        [
            "INFO booting subsystem",
            "INFO loading config",
            "INFO verifying signature",
            "INFO mounting cache",
            "ERROR checksum mismatch",
        ]
    )
    res = compress_mobile_log(distinct, max_groups=2, include_html=True)
    assert res["group_count"] == 2
    assert res["truncated_groups"] == 3
    assert any(g["severity"] == "error" for g in res["groups"])
    assert "collapsed" in res["html"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    card = handle_tool_call(
        "build_approval_card",
        {
            "card_id": "apr-cli-1",
            "title": "CLI Card",
            "requester": "tester",
            "action_summary": "Run health check",
        },
    )
    assert card["card_id"] == "apr-cli-1"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
