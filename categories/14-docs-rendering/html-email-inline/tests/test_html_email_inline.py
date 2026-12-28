"""Unit tests for html-email-inline plugin."""

from __future__ import annotations

import json

import pytest

from src.html_email_inline import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_email_compatibility,
    extract_style_rules,
    handle_tool_call,
    inline_email_css,
    main,
    strip_email_scripts,
)

EMAIL_HTML = """<!doctype html>
<html>
<head>
<style>
  p { color: #333333; font-size: 14px; }
  .lead { color: #111111; display: grid; }
  #cta { background: #2563eb; position: fixed; }
</style>
</head>
<body>
  <p class="lead" style="font-size: 18px">Welcome!</p>
  <a id="cta" href="https://example.com">Start</a>
  <img src="https://example.com/banner.png">
</body>
</html>"""


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-html-email-inline"
    assert {t["name"] for t in TOOL_SPEC} == {
        "inline_email_css",
        "audit_email_compatibility",
        "extract_style_rules",
        "strip_email_scripts",
    }


def test_extract_style_rules_specificity() -> None:
    res = extract_style_rules(EMAIL_HTML)
    assert res["rule_count"] == 3
    specs = {r["selector"]: r["specificity"] for r in res["rules"]}
    assert specs["p"] == [0, 0, 1]
    assert specs[".lead"] == [0, 1, 0]
    assert specs["#cta"] == [1, 0, 0]


def test_inline_email_css_precedence_and_warnings() -> None:
    out = inline_email_css(EMAIL_HTML, strip_style_tag=True, strip_unsupported=False)
    assert "<style>" not in out["html"]
    assert "color: #111111" in out["html"]
    assert "font-size: 18px" in out["html"]
    assert out["inlined_elements"] == 2
    assert len(out["warnings"]) >= 2


def test_inline_email_css_strips_unsupported() -> None:
    out = inline_email_css(EMAIL_HTML, strip_style_tag=True, strip_unsupported=True)
    assert "display: grid" not in out["html"]
    assert "position: fixed" not in out["html"]
    assert len(out["stripped_properties"]) == 2


def test_strip_email_scripts() -> None:
    dirty = '<div onclick="alert(1)">Hi</div><script>evil()</script><p>Safe</p>'
    res = strip_email_scripts(dirty)
    assert res["removed_script_tags"] == 1
    assert res["removed_event_handlers"] == 1
    assert "<script" not in res["html"].lower()
    assert "onclick" not in res["html"].lower()
    assert "Safe" in res["html"]


def test_audit_email_compatibility() -> None:
    audit = audit_email_compatibility(EMAIL_HTML)
    assert audit["compatible"] is True
    codes = {i["code"] for i in audit["issues"]}
    assert "missing_alt" in codes
    assert "css_compat" in codes


def test_audit_flags_script_error() -> None:
    bad = "<script>x()</script><p>Hello</p>"
    audit = audit_email_compatibility(bad)
    assert audit["compatible"] is False
    assert audit["error_count"] == 1


def test_errors_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="must be a string"):
        inline_email_css(123)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert handle_tool_call("extract_style_rules", {"html_content": EMAIL_HTML})["rule_count"] == 3
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
