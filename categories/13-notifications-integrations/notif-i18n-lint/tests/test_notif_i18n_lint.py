"""Unit tests for superai-notif-i18n-lint."""

from __future__ import annotations

import pytest

from src.notif_i18n_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_locale_parity,
    audit_plural_forms,
    check_expansion_risks,
    check_placeholder_consistency,
    handle_tool_call,
    main,
)


def _sample_catalogs():
    return {
        "en": {
            "welcome": "Hello {name}",
            "items": {"one": "{count} alert", "other": "{count} alerts"},
            "cta": "View details",
        },
        "zh": {
            "welcome": "你好 {name}",
            "items": {"other": "{count} 条告警"},
            "cta": "查看详情",
        },
        "ar": {
            "welcome": "مرحبا {user}",
            "items": {"one": "{count}", "other": "{count}"},
        },
    }


def test_audit_locale_parity_detects_missing_and_rtl():
    res = audit_locale_parity("en", _sample_catalogs())
    assert res["all_parity_ok"] is False
    assert res["locales"]["zh"]["coverage_pct"] == 100.0
    assert res["locales"]["ar"]["missing_keys"] == ["cta"]
    assert res["locales"]["ar"]["is_rtl"] is True


def test_check_placeholder_consistency_flags_mismatch():
    res = check_placeholder_consistency("en", _sample_catalogs())
    assert res["consistent"] is False
    assert res["mismatch_count"] == 1
    m = res["mismatches"][0]
    assert m["locale"] == "ar"
    assert m["missing_vars"] == ["name"]
    assert m["extra_vars"] == ["user"]


def test_audit_plural_forms_cldr_check():
    res = audit_plural_forms(_sample_catalogs())
    assert res["compliant"] is False
    ar_gap = next(g for g in res["gaps"] if g["locale"] == "ar")
    assert "few" in ar_gap["missing_forms"]
    assert all(g["locale"] != "zh" for g in res["gaps"])


def test_check_expansion_risks_flags_long_and_rtl():
    catalogs = {
        "en": {"msg": "Alert open for {svc}"},
        "de": {"msg": "Sehr lange Benachrichtigungsmeldung für den Dienst {svc} im Produktionssystem"},
        "ar": {"msg": "تنبيه {svc}"},
    }
    res = check_expansion_risks("en", catalogs, max_expansion_ratio=1.5, channel_width_cap=50)
    assert res["risk_count"] == 2
    de_risk = next(r for r in res["risks"] if r["locale"] == "de")
    assert any("exceeds_channel_cap" in reason for reason in de_risk["reasons"])
    ar_risk = next(r for r in res["risks"] if r["locale"] == "ar")
    assert "rtl_bidi_placeholder_check" in ar_risk["reasons"]


def test_double_brace_placeholders_supported():
    cats = {
        "en": {"x": "Reset {{token}}"},
        "zh": {"x": "重置 {{token}}"},
    }
    assert check_placeholder_consistency("en", cats)["consistent"] is True


def test_empty_value_flagged_in_parity():
    cats = {"en": {"a": "Hi"}, "zh": {"a": "   "}}
    res = audit_locale_parity("en", cats)
    assert res["locales"]["zh"]["empty_keys"] == ["a"]


def test_validation_errors():
    with pytest.raises(ValueError):
        audit_locale_parity("fr", _sample_catalogs())
    with pytest.raises(ValueError):
        check_expansion_risks("en", _sample_catalogs(), max_expansion_ratio=0.9)


def test_dispatch_and_cli(capsys):
    assert PLUGIN_ID == "superai-notif-i18n-lint"
    assert len(TOOL_SPEC) == 4
    ok = handle_tool_call("audit_locale_parity", {"base_locale": "en", "catalogs": _sample_catalogs()})
    assert ok["ok"] is True
    assert handle_tool_call("unknown", {})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert PLUGIN_ID in capsys.readouterr().out
