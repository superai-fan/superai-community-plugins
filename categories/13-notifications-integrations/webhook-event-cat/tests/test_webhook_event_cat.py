"""Unit tests for superai-webhook-event-cat."""

from __future__ import annotations

import pytest

from src.webhook_event_cat import (
    PLUGIN_ID,
    TOOL_SPEC,
    diff_event_catalogs,
    handle_tool_call,
    main,
    render_catalog_html,
    render_catalog_markdown,
    validate_event_registry,
)


def _sample_events():
    return [
        {
            "name": "order.paid",
            "category": "billing",
            "version": "v1",
            "status": "ga",
            "summary_en": "Fired when an order settles.",
            "summary_zh": "订单结算完成时触发。",
            "sample_payload": {"order_id": "ord_101", "amount": 2500},
        },
        {
            "name": "invoice.voided",
            "category": "billing",
            "version": "v1",
            "status": "deprecated",
            "summary_en": "Legacy void notification.",
            "summary_zh": "旧版作废通知。",
            "replacement": "invoice.canceled",
            "sample_payload": {"invoice_id": "inv_22"},
        },
        {
            "name": "alert.opened",
            "category": "ops",
            "version": "v2",
            "status": "beta",
            "summary_en": "New incident opened.",
            "summary_zh": "新故障单创建。",
            "sample_payload": {"alert_id": "al_9"},
        },
    ]


def test_validate_valid_registry():
    res = validate_event_registry(_sample_events())
    assert res["valid"] is True
    assert res["event_count"] == 3
    assert res["error_count"] == 0
    assert res["warning_count"] == 0


def test_validate_catches_errors_and_warnings():
    bad = [
        {"name": "InvalidName", "status": "unknown", "summary_en": "only en"},
        {"name": "order.paid", "status": "deprecated"},
        {"name": "order.paid", "status": "ga"},
    ]
    res = validate_event_registry(bad)
    assert res["valid"] is False
    assert res["error_count"] == 3
    assert res["warning_count"] >= 2


def test_render_catalog_markdown_groups_and_headers():
    md = render_catalog_markdown(_sample_events(), title="Demo Catalog")
    assert md["category_count"] == 2
    assert "# Demo Catalog" in md["markdown"]
    assert "X-Webhook-Signature-256" in md["markdown"]
    assert "## Category: `billing`" in md["markdown"]
    assert "`invoice.canceled`" in md["markdown"]


def test_render_catalog_html_escapes_and_has_no_cdn():
    events = [
        {
            "name": "msg.created",
            "category": "chat",
            "version": "v1",
            "status": "ga",
            "summary_en": "<script>alert(1)</script>",
            "summary_zh": "消息已创建",
            "sample_payload": {"text": "<b>hi</b>"},
        }
    ]
    out = render_catalog_html(events, title="Safe <Catalog>")
    doc = out["html"]
    assert "<script>alert(1)</script>" not in doc
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in doc
    assert "cdn." not in doc.lower()
    assert "data-search=" in doc


def test_diff_event_catalogs_detects_breaking_and_deprecation():
    before = _sample_events()
    after = [
        {**before[0], "version": "v2"},
        {**before[2], "status": "deprecated", "replacement": "incident.opened"},
        {
            "name": "incident.opened",
            "category": "ops",
            "version": "v1",
            "status": "ga",
            "summary_en": "Incident created.",
            "summary_zh": "故障已创建。",
            "sample_payload": {"id": "inc_1"},
        },
    ]
    diff = diff_event_catalogs(before, after)
    assert diff["breaking_changes"] is True
    assert diff["added"] == ["incident.opened"]
    assert diff["removed"] == ["invoice.voided"]
    assert diff["newly_deprecated"] == ["alert.opened"]
    assert diff["version_bumped"] == ["order.paid"]


def test_empty_registry_raises():
    with pytest.raises(ValueError):
        validate_event_registry([])


def test_dispatch_handles_valid_and_unknown_tools():
    assert PLUGIN_ID == "superai-webhook-event-cat"
    assert len(TOOL_SPEC) == 4
    ok = handle_tool_call("validate_event_registry", {"events": _sample_events()})
    assert ok["ok"] is True
    bad = handle_tool_call("missing_tool", {})
    assert bad["ok"] is False


def test_cli_list_tools(capsys):
    rc = main(["--list-tools"])
    assert rc == 0
    assert PLUGIN_ID in capsys.readouterr().out
