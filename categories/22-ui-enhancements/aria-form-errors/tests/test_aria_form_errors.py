"""Unit tests for superai-aria-form-errors."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_error_summary,
    audit_form_error_wiring,
    generate_form_error_report,
    handle_tool_call,
    render_error_summary_html,
)
from src.aria_form_errors import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-aria-form-errors"
    assert [t["name"] for t in TOOL_SPEC] == [
        "audit_form_error_wiring",
        "audit_error_summary",
        "render_error_summary_html",
        "generate_form_error_report",
    ]


def test_audit_form_error_wiring_valid() -> None:
    markup = '<input id="email" aria-invalid="true" aria-describedby="email-err"><p id="email-err" role="alert">Invalid email</p>'
    res = audit_form_error_wiring(markup)
    assert res["passed"] is True
    assert res["score"] == 100


def test_audit_form_error_wiring_catches_broken_and_missing() -> None:
    markup = (
        '<input id="a" aria-invalid="true">'
        '<input id="b" aria-invalid="true" aria-describedby="ghost">'
        '<input id="c" aria-invalid="true" aria-describedby="empty-e" required aria-required="false">'
        '<p id="empty-e"></p>'
    )
    res = audit_form_error_wiring(markup)
    rules = {i["rule"] for i in res["issues"]}
    assert res["passed"] is False
    assert {"invalid-missing-describedby", "invalid-broken-describedby", "empty-error-message", "required-conflict"} <= rules


def test_audit_error_summary() -> None:
    good = '<div role="alert" tabindex="-1"><a href="#email">Fix email</a></div><input id="email">'
    assert audit_error_summary(good)["passed"] is True

    bad = '<div role="alert"><a href="#missing">Fix missing</a></div>'
    res = audit_error_summary(bad)
    rules = {i["rule"] for i in res["issues"]}
    assert {"summary-not-focusable", "summary-broken-anchor"} <= rules


def test_render_error_summary_html_zero_cdn_and_escaped() -> None:
    res = render_error_summary_html([{"field_id": "email", "label": "<b>Email</b>", "message": "Required"}])
    assert 'role="alert"' in res["html"]
    assert 'tabindex="-1"' in res["html"]
    assert "&lt;b&gt;Email&lt;/b&gt;" in res["html"]
    assert "https://" not in res["html"]


def test_generate_form_error_report() -> None:
    res = generate_form_error_report('<form><input id="u" aria-invalid="true"></form>')
    assert res["passed"] is False
    assert res["invalid_control_count"] == 1


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        audit_form_error_wiring("   ")
    with pytest.raises(ValueError, match="non-empty"):
        render_error_summary_html([])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("render_error_summary_html", {"errors": [{"field_id": "x", "message": "Bad"}]})
    assert res["error_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
