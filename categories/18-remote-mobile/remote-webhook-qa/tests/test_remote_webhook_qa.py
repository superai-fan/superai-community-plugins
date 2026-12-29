"""Unit tests for remote-webhook-qa."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_webhook_endpoints,
    build_timeout_matrix,
    check_event_subscriptions,
    handle_tool_call,
    main,
    render_webhook_report,
)


def _good_endpoint() -> dict:
    return {
        "id": "orders-hook",
        "url": "https://hooks.example.test/v1/orders",
        "timeout_ms": 3000,
        "retry_max": 3,
        "verify_signature": True,
        "signature_header": "X-SuperAI-Signature",
        "idempotency_header": "X-Event-Id",
        "tls_min_version": "1.3",
        "events": ["order.created", "order.paid"],
    }


def test_audit_webhook_endpoints_pass() -> None:
    res = audit_webhook_endpoints([_good_endpoint()])
    assert res["plugin_id"] == PLUGIN_ID
    assert res["status"] == "pass"
    assert res["score"] == 100
    assert res["findings"] == []


def test_audit_webhook_endpoints_flags_insecure_config() -> None:
    bad = {
        "id": "legacy",
        "url": "http://legacy.example.test/hook",
        "timeout_ms": 25000,
        "retry_max": 10,
        "verify_signature": False,
        "idempotency_header": "",
        "tls_min_version": "1.1",
        "events": ["*"],
    }
    res = audit_webhook_endpoints([bad])
    assert res["status"] == "fail"
    codes = {f["code"] for f in res["findings"]}
    assert {"WHK-002", "WHK-005", "WHK-006", "WHK-008", "WHK-009", "WHK-010", "WHK-011"}.issubset(codes)


def test_audit_webhook_embedded_credentials_flagged() -> None:
    ep = _good_endpoint()
    ep["url"] = "https://user:demo@hooks.example.test/hook"
    res = audit_webhook_endpoints([ep])
    assert any(f["code"] == "WHK-003" for f in res["findings"])


def test_build_timeout_matrix_detects_sla_breach() -> None:
    slow = _good_endpoint()
    slow["id"] = "slow"
    slow["timeout_ms"] = 10000
    slow["retry_max"] = 5
    res = build_timeout_matrix([_good_endpoint(), slow], delivery_sla_ms=30000)
    assert "slow" in res["sla_breaches"]
    assert "orders-hook" not in res["sla_breaches"]


def test_check_event_subscriptions_coverage_and_overlap() -> None:
    ep2 = _good_endpoint()
    ep2["id"] = "analytics"
    ep2["events"] = ["order.paid", "user.signup"]
    res = check_event_subscriptions(
        [_good_endpoint(), ep2],
        catalog_events=["order.created", "order.paid", "invoice.voided"],
    )
    assert "invoice.voided" in res["uncovered_catalog_events"]
    assert "user.signup" in res["unknown_subscribed_events"]
    assert "order.paid" in res["multi_subscribed_events"]


def test_render_webhook_report_markdown() -> None:
    out = render_webhook_report([_good_endpoint()], catalog_events=["order.created"])
    assert out["status"] == "pass"
    assert "# Webhook Endpoint Hygiene Report" in out["markdown_report"]
    assert "| orders-hook |" in out["markdown_report"]


def test_error_handling_validation() -> None:
    with pytest.raises(ValueError):
        audit_webhook_endpoints([], min_timeout_ms=5000, max_timeout_ms=1000)
    with pytest.raises(ValueError):
        build_timeout_matrix([], delivery_sla_ms=0)


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})
    out = handle_tool_call("audit_webhook_endpoints", {"endpoints": [_good_endpoint()]})
    assert out["status"] == "pass"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
