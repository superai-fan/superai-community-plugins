"""Unit tests for superai-aria-live-linter."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_live_regions,
    extract_live_regions,
    handle_tool_call,
    recommend_live_region_attrs,
    render_live_region_snippet,
)
from src.aria_live_linter import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-aria-live-linter"
    assert [t["name"] for t in TOOL_SPEC] == [
        "extract_live_regions",
        "audit_live_regions",
        "recommend_live_region_attrs",
        "render_live_region_snippet",
    ]


def test_extract_live_regions_implicit_and_explicit() -> None:
    markup = '<div role="alert" id="a1"></div><div role="status" id="s1"></div><p aria-live="polite" id="p1"></p>'
    res = extract_live_regions(markup)
    assert res["region_count"] == 3
    assert res["assertive_count"] == 1
    assert res["polite_count"] == 2


def test_audit_live_regions_clean() -> None:
    markup = '<div role="status" aria-live="polite" aria-atomic="true">Saved</div><div role="alert">Err</div>'
    res = audit_live_regions(markup)
    assert res["passed"] is True
    assert res["score"] == 100


def test_audit_live_regions_flags_conflicts_and_overload() -> None:
    markup = (
        '<div role="alert" aria-live="polite" id="c1"></div>'
        '<div role="status" aria-live="off" id="c2"></div>'
        '<div role="log" aria-atomic="true" id="c3"></div>'
        '<div aria-live="shout" aria-hidden="true" aria-relevant="bogus all" id="c4"></div>'
        '<div aria-live="assertive" id="c5"></div>'
        '<div aria-live="assertive" id="c6"></div>'
    )
    res = audit_live_regions(markup, max_assertive=1)
    rules = {i["rule"] for i in res["issues"]}
    assert res["passed"] is False
    assert {
        "alert-polite-conflict",
        "status-off-conflict",
        "log-atomic-chatter",
        "invalid-aria-live",
        "aria-hidden-live-region",
        "invalid-aria-relevant",
        "assertive-overload",
    } <= rules


def test_recommend_live_region_attrs() -> None:
    chat = recommend_live_region_attrs("chat_message")
    assert chat["attributes"]["role"] == "log"
    assert chat["attributes"]["aria-atomic"] == "false"

    err = recommend_live_region_attrs("validation_error")
    assert err["attributes"]["aria-live"] == "assertive"


def test_render_live_region_snippet_escaped() -> None:
    res = render_live_region_snippet("toast_success", element_id="toast<1>", initial_text="<b>Saved</b>")
    assert 'role="status"' in res["html"]
    assert "&lt;b&gt;Saved&lt;/b&gt;" in res["html"]
    assert "<1>" not in res["html"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        extract_live_regions("   ")
    with pytest.raises(ValueError, match="Unsupported scenario"):
        recommend_live_region_attrs("unknown")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("recommend_live_region_attrs", {"scenario": "countdown_timer"})
    assert res["attributes"]["aria-live"] == "off"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
