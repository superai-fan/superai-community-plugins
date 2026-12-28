"""Unit tests for superai-form-schema-ui."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_form_accessibility,
    extract_default_payload,
    handle_tool_call,
    render_accessible_form,
    validate_form_payload,
)
from src.form_schema_ui import main


def _sample_schema() -> dict:
    return {
        "title": "User Registration",
        "type": "object",
        "required": ["username", "email"],
        "additionalProperties": False,
        "properties": {
            "username": {"type": "string", "minLength": 3, "maxLength": 20, "pattern": "^[a-z0-9_]+$"},
            "email": {"type": "string", "format": "email", "description": "Work email"},
            "age": {"type": "integer", "minimum": 18, "maximum": 120},
            "role": {"type": "string", "enum": ["admin", "editor", "viewer"], "default": "viewer"},
            "bio": {"type": "string", "maxLength": 500},
            "newsletter": {"type": "boolean", "default": False},
            "tags": {"type": "array", "uniqueItems": True, "items": {"type": "string"}},
        },
    }


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-form-schema-ui"
    assert [t["name"] for t in TOOL_SPEC] == [
        "render_accessible_form",
        "validate_form_payload",
        "audit_form_accessibility",
        "extract_default_payload",
    ]


def test_render_accessible_form_and_zero_cdn() -> None:
    rendered = render_accessible_form(_sample_schema(), locale="zh", initial_values={"username": "ada"})
    markup = rendered["html"]
    assert rendered["field_count"] == 7
    assert 'lang="zh-CN"' in markup
    assert 'autocomplete="email"' in markup
    assert 'aria-required="true"' in markup
    assert 'role="alert"' in markup
    assert "<textarea" in markup
    assert "<select" in markup
    assert "https://" not in markup
    assert "http://" not in markup


def test_render_radio_enum_and_escaping() -> None:
    schema = {
        "title": "<script>x</script>",
        "type": "object",
        "properties": {
            "plan": {"type": "string", "enum": ["free", "pro"], "x-widget": "radio", "default": "pro"},
        },
    }
    res = render_accessible_form(schema, standalone=False)
    assert "<script>" not in res["html"]
    assert 'type="radio"' in res["html"]
    assert "<fieldset" in res["html"]


def test_validate_form_payload_valid() -> None:
    payload = {
        "username": "ada_01",
        "email": "ada@example.org",
        "age": 30,
        "role": "admin",
        "newsletter": True,
        "tags": ["ui", "ai"],
    }
    res = validate_form_payload(_sample_schema(), payload)
    assert res["valid"] is True
    assert res["error_count"] == 0


def test_validate_form_payload_bilingual_errors() -> None:
    payload = {
        "username": "A!",
        "email": "not-an-email",
        "age": 12,
        "role": "guest",
        "tags": ["a", "a"],
        "extra": 1,
    }
    res = validate_form_payload(_sample_schema(), payload)
    assert res["valid"] is False
    codes = {err["code"] for err in res["errors"]}
    assert {"minLength", "pattern", "format", "minimum", "enum", "uniqueItems", "additionalProperties"} <= codes
    for err in res["errors"]:
        assert err["message_en"]
        assert err["message_zh"]


def test_validate_numeric_constraints_and_formats() -> None:
    schema = {
        "type": "object",
        "properties": {
            "ratio": {"type": "number", "exclusiveMinimum": 0, "exclusiveMaximum": 1, "multipleOf": 0.25},
            "id": {"type": "string", "format": "uuid"},
            "day": {"type": "string", "format": "date"},
            "ver": {"const": "2.0"},
        },
    }
    ok = validate_form_payload(
        schema,
        {"ratio": 0.5, "id": "550e8400-e29b-41d4-a716-446655440000", "day": "2026-12-26", "ver": "2.0"},
    )
    assert ok["valid"] is True
    bad = validate_form_payload(schema, {"ratio": 0.3, "id": "bad", "day": "26/12/2026", "ver": "1.0"})
    assert {e["code"] for e in bad["errors"]} == {"multipleOf", "format", "const"}


def test_audit_form_accessibility_passes_generated_form() -> None:
    rendered = render_accessible_form(_sample_schema())
    audit = audit_form_accessibility(rendered["html"])
    assert audit["passed"] is True
    assert audit["score"] == 100
    assert audit["issue_count"] == 0


def test_audit_form_accessibility_catches_issues() -> None:
    bad_html = (
        '<form><input type="text" id="a" tabindex="2">'
        '<input type="email" id="a">'
        '<input type="radio" name="r"></form>'
    )
    audit = audit_form_accessibility(bad_html)
    rules = {i["rule"] for i in audit["issues"]}
    assert audit["passed"] is False
    assert {"duplicate-id", "missing-label", "radio-fieldset", "positive-tabindex", "missing-autocomplete"} <= rules


def test_extract_default_payload() -> None:
    res = extract_default_payload(_sample_schema())
    assert res["defaults"] == {"role": "viewer", "newsletter": False}
    full = extract_default_payload(_sample_schema(), include_empty_defaults=True)
    assert full["defaults"]["username"] == ""
    assert full["defaults"]["age"] == 18


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("extract_default_payload", {"schema": _sample_schema()})
    assert res["defaults"]["role"] == "viewer"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
