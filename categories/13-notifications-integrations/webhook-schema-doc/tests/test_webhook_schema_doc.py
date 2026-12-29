"""Unit tests for superai-webhook-schema-doc."""

from __future__ import annotations

import pytest

from src.webhook_schema_doc import (
    PLUGIN_ID,
    TOOL_SPEC,
    flatten_schema_fields,
    handle_tool_call,
    main,
    render_schema_html,
    render_schema_markdown,
    synthesize_sample_payload,
)


def _sample_schema():
    return {
        "type": "object",
        "required": ["event_id", "data"],
        "properties": {
            "event_id": {"type": "string", "format": "uuid", "description": "Unique event ID", "x-description-zh": "唯一事件标识"},
            "occurred_at": {"type": "string", "format": "date-time"},
            "legacy_code": {"type": "string", "deprecated": True},
            "data": {
                "type": "object",
                "required": ["amount"],
                "properties": {
                    "amount": {"type": "integer", "minimum": 100},
                    "currency": {"type": "string", "enum": ["USD", "CNY"]},
                    "items": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["sku"],
                            "properties": {
                                "sku": {"type": "string", "example": "sku-abc"},
                            },
                        },
                    },
                },
            },
        },
    }


def test_flatten_schema_nested_and_array_paths():
    flat = flatten_schema_fields(_sample_schema())
    paths = {f["path"]: f for f in flat["fields"]}
    assert "event_id" in paths and paths["event_id"]["required"] is True
    assert "data.amount" in paths and paths["data.amount"]["required"] is True
    assert "data.items[].sku" in paths and paths["data.items[].sku"]["required"] is True
    assert flat["deprecated_count"] == 1


def test_synthesize_sample_payload_honors_examples_and_formats():
    sample = synthesize_sample_payload(_sample_schema())
    payload = sample["payload"]
    assert payload["event_id"] == "00000000-0000-4000-8000-000000000001"
    assert payload["occurred_at"] == "2026-10-01T12:00:00Z"
    assert payload["data"]["amount"] == 100
    assert payload["data"]["currency"] == "USD"
    assert payload["data"]["items"][0]["sku"] == "sku-abc"


def test_synthesize_formats_uri_and_email():
    schema = {
        "type": "object",
        "properties": {
            "callback": {"type": "string", "format": "uri"},
            "contact": {"type": "string", "format": "email"},
        },
    }
    p = synthesize_sample_payload(schema)["payload"]
    assert p["callback"] == "https://hooks.example.org/events"
    assert p["contact"] == "ops@example.test"


def test_render_schema_markdown_bilingual():
    res = render_schema_markdown(
        "order.paid",
        _sample_schema(),
        summary_en="Order settled",
        summary_zh="订单支付完成",
        version="v2",
    )
    assert "# Webhook Event `order.paid` (v2)" in res["markdown"]
    assert "唯一事件标识" in res["markdown"]
    assert "enum=[USD, CNY]" in res["markdown"]
    assert "```json" in res["markdown"]


def test_render_schema_html_escapes_untrusted_text():
    schema = {
        "type": "object",
        "required": ["msg"],
        "properties": {"msg": {"type": "string", "description": "<img src=x onerror=1>"}},
    }
    out = render_schema_html("chat.msg", schema, summary_en="<b>bold</b>")
    doc = out["html"]
    assert "<img src=x onerror=1>" not in doc
    assert "&lt;img src=x onerror=1&gt;" in doc
    assert "cdn." not in doc.lower()


def test_constraints_min_max_length():
    schema = {
        "type": "object",
        "properties": {"tag": {"type": "string", "minLength": 2, "maxLength": 16}},
    }
    f = flatten_schema_fields(schema)["fields"][0]
    assert "minLen=2" in f["constraints"]
    assert "maxLen=16" in f["constraints"]


def test_validation_errors():
    with pytest.raises(ValueError):
        flatten_schema_fields({})
    with pytest.raises(ValueError):
        render_schema_markdown("", _sample_schema())
    with pytest.raises(ValueError):
        flatten_schema_fields(_sample_schema(), max_depth=0)


def test_dispatch_and_cli(capsys):
    assert PLUGIN_ID == "superai-webhook-schema-doc"
    assert len(TOOL_SPEC) == 4
    ok = handle_tool_call("synthesize_sample_payload", {"schema": _sample_schema()})
    assert ok["ok"] is True
    assert handle_tool_call("missing", {})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert PLUGIN_ID in capsys.readouterr().out
