"""Unit tests for status-banner-kit."""

from __future__ import annotations

import json

import pytest

from src.status_banner_kit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_banner_spec,
    build_banner_theme_css,
    handle_tool_call,
    main,
    render_banner_stack,
    render_status_banner,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-status-banner-kit"
    assert [t["name"] for t in TOOL_SPEC] == [
        "render_status_banner",
        "audit_banner_spec",
        "render_banner_stack",
        "build_banner_theme_css",
    ]


def test_render_outage_banner_assertive_non_dismissible() -> None:
    res = render_status_banner(
        level="outage",
        title="Checkout degraded",
        message="Mitigation underway.",
        cta_label="Status Page",
        cta_url="https://status.example.test/incidents/42",
    )
    assert res["role"] == "alert"
    assert res["aria_live"] == "assertive"
    assert res["dismissible"] is False
    assert res["zero_cdn"] is True
    assert "Dismiss" not in res["html"]
    assert "https://status.example.test/incidents/42" in res["html"]


def test_render_info_banner_escapes_html_and_dark_mode() -> None:
    res = render_status_banner(level="info", title="New <Feature>", theme="dark")
    assert "New &lt;Feature&gt;" in res["html"]
    assert "Dismiss" in res["html"]
    assert "#052e16" in res["html"]


def test_audit_banner_spec_warnings_and_errors() -> None:
    warn = audit_banner_spec(title="Major outage", level="outage", dismissible=True)
    assert warn["valid"] is True
    assert any("non-dismissible" in w for w in warn["warnings"])

    bad = audit_banner_spec(title="Bad", cta_label="Click", cta_url="javascript:x()")
    assert bad["valid"] is False
    assert any("unsafe scheme" in e for e in bad["errors"])


def test_render_banner_stack_orders_and_caps() -> None:
    stack = render_banner_stack(
        [
            {"level": "info", "title": "Tip"},
            {"level": "outage", "title": "Down"},
            {"level": "warning", "title": "Slow"},
        ],
        max_visible=2,
    )
    assert stack["visible_count"] == 2
    assert stack["hidden_count"] == 1
    assert stack["html"].index("[OUTAGE]") < stack["html"].index("[WARNING]")
    assert "[INFO]" not in stack["html"]


def test_build_banner_theme_css() -> None:
    out = build_banner_theme_css()
    assert len(out["levels"]) == 4
    assert "prefers-color-scheme: dark" in out["css"]
    assert "--banner-outage-bg" in out["css"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unsupported level"):
        audit_banner_spec("x", level="fatal")
    with pytest.raises(ValueError, match="max_visible"):
        render_banner_stack([], max_visible=0)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("build_banner_theme_css", {})
    assert out["ok"] is True
    assert "css" in out["result"]

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
