"""Unit tests for mobile-form-kb."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_form_fields,
    audit_html_inputs,
    handle_tool_call,
    render_mobile_form_html,
    suggest_field_attributes,
)
from src.mobile_form_kb import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-mobile-form-kb"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_form_fields",
        "audit_html_inputs",
        "suggest_field_attributes",
        "render_mobile_form_html",
    }


def test_suggest_field_attributes_otp_and_search() -> None:
    otp = suggest_field_attributes("otp", is_last=True)
    assert otp["attributes"]["inputmode"] == "numeric"
    assert otp["attributes"]["autocomplete"] == "one-time-code"
    assert otp["attributes"]["enterkeyhint"] == "done"

    srch = suggest_field_attributes("search")
    assert srch["attributes"]["enterkeyhint"] == "search"


def test_audit_form_fields_clean_pass() -> None:
    fields = [
        {"name": "user_email", "type": "email", "inputmode": "email", "autocomplete": "email", "autocapitalize": "none", "enterkeyhint": "next"},
        {"name": "otp_code", "type": "text", "inputmode": "numeric", "autocomplete": "one-time-code", "autocapitalize": "none", "enterkeyhint": "done"},
    ]
    res = audit_form_fields(fields)
    assert res["passed"] is True
    assert res["score"] == 100


def test_audit_form_fields_flags_missing_otp_and_email_hints() -> None:
    fields = [
        {"name": "email", "type": "text"},
        {"name": "otp", "type": "text"},
    ]
    res = audit_form_fields(fields)
    assert res["passed"] is False
    ids = {f["rule_id"] for f in res["findings"]}
    assert "MFK-001" in ids
    assert "MFK-002" in ids
    assert "MFK-003" in ids
    assert "MFK-005" in ids


def test_audit_html_inputs_parses_markup() -> None:
    markup = '<form><input type="hidden" name="csrf"><input type="text" name="phone"></form>'
    res = audit_html_inputs(markup)
    assert res["field_count"] == 1
    assert any(f["rule_id"] == "MFK-006" for f in res["findings"])


def test_render_mobile_form_html_escapes_labels() -> None:
    out = render_mobile_form_html(
        [{"name": "email", "label": "Email <tag>", "intent": "email", "required": True}, {"name": "otp", "intent": "otp"}],
        submit_label="Sign in",
    )
    html_out = out["html"]
    assert "Email &lt;tag&gt;" in html_out
    assert 'autocomplete="one-time-code"' in html_out
    assert 'enterkeyhint="done"' in html_out


def test_invalid_intent_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported intent"):
        suggest_field_attributes("ssn_raw")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("suggest_field_attributes", {"intent": "amount"})
    assert res["attributes"]["inputmode"] == "decimal"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
