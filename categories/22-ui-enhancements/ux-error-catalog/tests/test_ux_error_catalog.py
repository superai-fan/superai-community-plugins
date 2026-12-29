"""Unit tests for superai-ux-error-catalog."""

from __future__ import annotations

import json
import pytest

from src import (
    DEFAULT_CATALOG,
    PLUGIN_ID,
    TOOL_SPEC,
    audit_error_catalog,
    export_error_matrix_md,
    handle_tool_call,
    render_error_catalog_html,
    resolve_error_state,
)
from src.ux_error_catalog import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-ux-error-catalog"
    assert [t["name"] for t in TOOL_SPEC] == [
        "audit_error_catalog",
        "resolve_error_state",
        "export_error_matrix_md",
        "render_error_catalog_html",
    ]


def test_audit_default_catalog_healthy() -> None:
    res = audit_error_catalog(DEFAULT_CATALOG)
    assert res["healthy"] is True
    assert res["score"] == 100


def test_audit_error_catalog_flags_issues() -> None:
    entries = [
        {"code": "E1", "severity": "critical", "retryable": False, "title_en": "Oops", "cause_en": "You broke it via traceback", "action_en": ""},
        {"code": "E1", "title_en": "Dup", "cause_en": "x", "action_en": "y"},
    ]
    res = audit_error_catalog(entries)
    rules = {i["rule"] for i in res["issues"]}
    assert res["healthy"] is False
    assert {"duplicate-code", "missing-en-field", "missing-zh-field", "blaming-tone", "raw-jargon", "missing-support-ref"} <= rules


def test_resolve_error_state_and_fallback() -> None:
    zh = resolve_error_state("ERR_RATE_LIMIT", locale="zh")
    assert zh["is_fallback"] is False
    assert zh["role"] == "status"
    assert "请求" in zh["title"]

    fb = resolve_error_state("ERR_UNKNOWN_999", locale="en")
    assert fb["is_fallback"] is True
    assert fb["role"] == "alert"


def test_export_error_matrix_md() -> None:
    res = export_error_matrix_md(title="My Matrix")
    assert res["entry_count"] == len(DEFAULT_CATALOG)
    assert "# My Matrix" in res["markdown"]
    assert "`ERR_AUTH`" in res["markdown"]


def test_render_error_catalog_html_zero_cdn_and_escaped() -> None:
    entries = [{"code": "E<1>", "severity": "error", "title_en": "Fail", "cause_en": "Bad", "action_en": "Retry", "title_zh": "失败", "cause_zh": "原因", "action_zh": "重试"}]
    res = render_error_catalog_html(title="Ref <v1>", entries=entries)
    markup = res["html"]
    assert "Ref &lt;v1&gt;" in markup
    assert "E&lt;1&gt;" in markup
    assert "https://" not in markup
    assert "http://" not in markup


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        audit_error_catalog([])
    with pytest.raises(ValueError, match="locale"):
        resolve_error_state("ERR_AUTH", locale="fr")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("resolve_error_state", {"code": "ERR_NETWORK"})
    assert res["support_ref"] == "NET-101"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
