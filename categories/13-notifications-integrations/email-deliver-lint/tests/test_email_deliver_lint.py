"""Unit tests for email-deliver-lint."""

from __future__ import annotations

import json

import pytest

from src.email_deliver_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_dmarc_record,
    audit_spf_record,
    handle_tool_call,
    lint_email_html,
    main,
    score_spam_risk,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-email-deliver-lint"
    assert [t["name"] for t in TOOL_SPEC] == [
        "lint_email_html",
        "audit_spf_record",
        "audit_dmarc_record",
        "score_spam_risk",
    ]


def test_lint_email_html_clean_digest() -> None:
    doc = """<!DOCTYPE html>
    <html><head>
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta name="color-scheme" content="light dark">
    </head><body style="font-family:sans-serif">
    <img src="https://api.example.com/logo.png" alt="Acme logo">
    <a href="https://status.example.test/unsubscribe">Unsubscribe</a>
    </body></html>"""
    res = lint_email_html(doc, email_kind="digest")
    assert res["passed"] is True
    assert res["compatibility_score"] == 100
    assert res["has_dark_mode_meta"] is True
    assert res["has_unsubscribe"] is True


def test_lint_email_html_flags_script_and_missing_unsubscribe() -> None:
    bad = '<script>x()</script><img src="https://api.example.com/a.png"><a href="http://api.example.com/x">Go</a>'
    res = lint_email_html(bad, email_kind="marketing")
    assert res["passed"] is False
    assert any("<script>" in e for e in res["errors"])
    assert any("http://" in e for e in res["errors"])
    assert any("unsubscribe" in e for e in res["errors"])
    assert any("alt text" in w for w in res["warnings"])


def test_audit_spf_record_valid_and_violations() -> None:
    good = audit_spf_record("v=spf1 include:mail.example.com -all")
    assert good["valid"] is True
    assert good["lookup_count"] == 1
    assert good["all_policy"] == "-all"

    bad = audit_spf_record("v=spf1 " + " ".join(f"include:s{i}.example.com" for i in range(11)) + " +all")
    assert bad["valid"] is False
    assert bad["lookup_count"] == 11
    assert any("+all" in e for e in bad["errors"])
    assert any("limit of 10" in e for e in bad["errors"])


def test_audit_dmarc_record_valid_and_monitor_warning() -> None:
    strict = audit_dmarc_record("v=DMARC1; p=reject; rua=mailto:dmarc@example.test; adkim=s; aspf=s; pct=100")
    assert strict["valid"] is True
    assert strict["policy"] == "reject"
    assert strict["warnings"] == []

    weak = audit_dmarc_record("v=DMARC1; p=none; pct=50")
    assert weak["valid"] is True
    assert len(weak["warnings"]) >= 3

    invalid = audit_dmarc_record("v=DMARC1; p=allow; rua=https://example.test/report")
    assert invalid["valid"] is False


def test_score_spam_risk_low_vs_high() -> None:
    low = score_spam_risk("Your invoice #2026-04 is ready", "Download your receipt from the billing portal.")
    assert low["risk_tier"] == "low_risk"
    assert low["deliverability_score"] == 100.0

    high = score_spam_risk(
        "ACT NOW!!! FREE MONEY WINNER!!!",
        "Click here for limited time risk-free guarantee! https://api.example.com/1 https://api.example.com/2 https://api.example.com/3 https://api.example.com/4",
        has_plain_text_part=False,
    )
    assert high["risk_tier"] == "high_risk"
    assert len(high["matched_phrases"]) >= 3


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        audit_spf_record("")
    with pytest.raises(ValueError, match="email_kind"):
        lint_email_html("<p>hi</p>", email_kind="newsletter")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("audit_dmarc_record", {"record": "v=DMARC1; p=quarantine; rua=mailto:d@example.test"})
    assert out["ok"] is True
    assert out["result"]["policy"] == "quarantine"

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
