"""Unit tests for superai-webhook-retry-hdr."""

from __future__ import annotations

import pytest

from src.webhook_retry_hdr import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_burst_budget,
    handle_tool_call,
    main,
    parse_ratelimit_headers,
    parse_retry_after,
    plan_retry_schedule,
)


def test_parse_retry_after_delta_and_clamping():
    r1 = parse_retry_after("45")
    assert r1["valid"] is True
    assert r1["kind"] == "delta_seconds"
    assert r1["wait_seconds"] == 45.0

    r2 = parse_retry_after("7200", max_wait_seconds=600)
    assert r2["clamped"] is True
    assert r2["wait_seconds"] == 600.0


def test_parse_retry_after_http_date():
    r = parse_retry_after("Thu, 01 Oct 2026 12:02:00 GMT", now_utc="2026-10-01T12:00:00Z")
    assert r["valid"] is True
    assert r["kind"] == "http_date"
    assert r["wait_seconds"] == 120.0


def test_parse_retry_after_invalid_values():
    assert parse_retry_after("-5")["valid"] is False
    assert parse_retry_after("not-a-date")["valid"] is False


def test_parse_ratelimit_headers_ietf_and_legacy():
    ietf = parse_ratelimit_headers(
        {"RateLimit-Limit": "100", "RateLimit-Remaining": "10", "RateLimit-Reset": "20"}
    )
    assert ietf["style"] == "ietf_standard"
    assert ietf["quota_state"] == "low_quota"
    assert ietf["reset_seconds"] == 20.0

    legacy = parse_ratelimit_headers(
        {"X-RateLimit-Limit": "60", "X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1790856060"},
        now_utc=1790856000,
    )
    assert legacy["style"] == "legacy_x_prefix"
    assert legacy["quota_state"] == "exhausted"
    assert legacy["reset_kind"] == "epoch_timestamp"
    assert legacy["reset_seconds"] == 60.0


def test_plan_retry_schedule_honors_header_floor():
    plan = plan_retry_schedule(
        {"Retry-After": "30", "X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "45"},
        max_attempts=4,
        base_delay_seconds=2.0,
        jitter_ratio=0.1,
    )
    assert plan["header_floor_seconds"] == 45.0
    assert plan["schedule"][0]["wait_seconds"] == 45.0
    assert plan["schedule"][0]["source"] == "header_floor"
    assert plan["schedule"][1]["source"] == "exponential_backoff"


def test_compute_burst_budget_computable_and_missing():
    b = compute_burst_budget(
        {"RateLimit-Limit": "100", "RateLimit-Remaining": "40", "RateLimit-Reset": "20"},
        safety_margin=0.5,
    )
    assert b["computable"] is True
    assert b["safe_burst"] == 20
    assert b["sustainable_rps"] == 1.0
    assert b["recommended_interval_ms"] == 1000.0

    missing = compute_burst_budget({"Retry-After": "5"})
    assert missing["computable"] is False


def test_validation_errors():
    with pytest.raises(ValueError):
        parse_retry_after("")
    with pytest.raises(ValueError):
        plan_retry_schedule({}, max_attempts=0)
    with pytest.raises(ValueError):
        compute_burst_budget({}, safety_margin=0.05)


def test_dispatch_and_cli(capsys):
    assert PLUGIN_ID == "superai-webhook-retry-hdr"
    assert len(TOOL_SPEC) == 4
    ok = handle_tool_call("parse_retry_after", {"value": "15"})
    assert ok["ok"] is True
    assert handle_tool_call("unknown", {})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert PLUGIN_ID in capsys.readouterr().out
