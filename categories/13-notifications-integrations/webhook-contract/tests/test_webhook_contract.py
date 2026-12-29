"""Unit tests for webhook-contract."""

from __future__ import annotations

import json

import pytest

from src.webhook_contract import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_deprecation_notice,
    check_compatibility_gate,
    diff_event_schemas,
    handle_tool_call,
    main,
    validate_event_envelope,
)


def _v1_schema() -> dict[str, object]:
    return {
        "event": "order.paid",
        "version": "1.0.0",
        "fields": {
            "id": {"type": "string", "required": True},
            "amount": {"type": "number", "required": True},
            "currency": {"type": "string", "required": False, "enum": ["USD", "EUR"]},
        },
    }


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-webhook-contract"
    assert [t["name"] for t in TOOL_SPEC] == [
        "diff_event_schemas",
        "check_compatibility_gate",
        "validate_event_envelope",
        "build_deprecation_notice",
    ]


def test_additive_optional_field_passes_backward_gate() -> None:
    v2 = {
        "event": "order.paid",
        "version": "1.1.0",
        "fields": {
            "id": {"type": "string", "required": True},
            "amount": {"type": "number", "required": True},
            "currency": {"type": "string", "required": False, "enum": ["USD", "EUR"]},
            "memo": {"type": "string", "required": False},
        },
    }
    gate = check_compatibility_gate(_v1_schema(), v2, mode="backward")
    assert gate["passed"] is True
    assert gate["recommended_semver_bump"] == "minor"


def test_breaking_changes_fail_gate() -> None:
    v2 = {
        "event": "order.paid",
        "version": "2.0.0",
        "fields": {
            "id": {"type": "integer", "required": True},
            "currency": {"type": "string", "required": True, "enum": ["USD"]},
        },
    }
    diff = diff_event_schemas(_v1_schema(), v2)
    assert diff["backward_breaking_count"] >= 4
    gate = check_compatibility_gate(_v1_schema(), v2, mode="full")
    assert gate["passed"] is False
    assert gate["recommended_semver_bump"] == "major"


def test_validate_event_envelope_valid_and_errors() -> None:
    ok = validate_event_envelope({"id": "o-1", "amount": 19.5, "currency": "USD"}, _v1_schema())
    assert ok["valid"] is True

    bad = validate_event_envelope({"amount": "free", "currency": "GBP"}, _v1_schema())
    assert bad["valid"] is False
    assert bad["error_count"] == 3


def test_build_deprecation_notice_sunset_date() -> None:
    out = build_deprecation_notice(
        event_name="order.paid",
        old_version="1.0.0",
        new_version="2.0.0",
        announced_date="2026-06-30",
        deprecation_days=90,
        removed_fields=["legacy_tax"],
    )
    assert out["sunset_date"] == "2026-09-28"
    assert out["migration_url"] == "https://docs.example.com/webhooks/migrations/order.paid"
    assert "legacy_tax" in out["notice_text"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unsupported mode"):
        check_compatibility_gate(_v1_schema(), _v1_schema(), mode="sideways")
    with pytest.raises(ValueError, match="scheme"):
        build_deprecation_notice("ev", "1.0", "2.0", migration_url="ftp://docs.example.com")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("validate_event_envelope", {"payload": {"id": "1", "amount": 5}, "schema": _v1_schema()})
    assert out["ok"] is True
    assert out["result"]["valid"] is True

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_bool_not_accepted_as_integer() -> None:
    schema = {"fields": {"count": {"type": "integer", "required": True}}}
    res = validate_event_envelope({"count": True}, schema)
    assert res["valid"] is False
