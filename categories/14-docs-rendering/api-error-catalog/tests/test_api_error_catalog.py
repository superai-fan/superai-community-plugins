"""Unit tests for api-error-catalog plugin."""

from __future__ import annotations

import json

import pytest

from src.api_error_catalog import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_problem_details,
    handle_tool_call,
    main,
    render_catalog_html,
    render_catalog_markdown,
    validate_error_catalog,
)

CATALOG = [
    {
        "code": "AUTH_TOKEN_EXPIRED",
        "numeric_code": 1001,
        "http_status": 401,
        "title_en": "Access token expired",
        "title_zh": "访问令牌已过期",
        "remediation_en": "Refresh the token and retry.",
        "remediation_zh": "刷新令牌后重试。",
        "retryable": False,
    },
    {
        "code": "UPSTREAM_TIMEOUT",
        "numeric_code": 2001,
        "http_status": 504,
        "title_en": "Upstream <timeout>",
        "title_zh": "上游服务超时",
        "remediation_en": "Retry with exponential backoff.",
        "remediation_zh": "使用指数退避重试。",
        "retryable": True,
    },
]


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-api-error-catalog"
    assert {t["name"] for t in TOOL_SPEC} == {
        "validate_error_catalog",
        "build_problem_details",
        "render_catalog_markdown",
        "render_catalog_html",
    }


def test_validate_error_catalog_clean() -> None:
    res = validate_error_catalog(CATALOG)
    assert res["valid"] is True
    assert res["entry_count"] == 2
    assert res["retryable_count"] == 1


def test_validate_error_catalog_collisions_and_bad_status() -> None:
    bad = [
        {"code": "badCode", "numeric_code": 100, "http_status": 200, "title_en": ""},
        {"code": "BADCODE", "numeric_code": 100, "http_status": 400, "title_en": "Bad", "retryable": True},
    ]
    res = validate_error_catalog(bad)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "DUPLICATE_CODE" in codes
    assert "DUPLICATE_NUMERIC_CODE" in codes
    assert "INVALID_HTTP_STATUS" in codes
    assert "SUSPECT_RETRYABLE" in codes


def test_build_problem_details_rfc9457() -> None:
    out = build_problem_details(CATALOG[0], instance="/v1/items/42")
    assert out["content_type"] == "application/problem+json"
    prob = out["problem"]
    assert prob["status"] == 401
    assert prob["type"] == "https://api.example.com/errors/auth-token-expired"
    assert prob["instance"] == "/v1/items/42"


def test_render_catalog_markdown() -> None:
    out = render_catalog_markdown(CATALOG, title="Service Errors")
    md = out["markdown"]
    assert "# Service Errors" in md
    assert "## 4xx Client Errors" in md
    assert "## 5xx Server Errors" in md
    assert "`AUTH_TOKEN_EXPIRED`" in md


def test_render_catalog_html_zero_cdn_and_escaped() -> None:
    out = render_catalog_html(CATALOG, title="Errors <v1>")
    doc = out["html"]
    assert "<!DOCTYPE html>" in doc
    assert "<script" not in doc
    assert "https://api.example.com/errors/" in doc
    assert "Errors &lt;v1&gt;" in doc
    assert "Upstream &lt;timeout&gt;" in doc


def test_validate_empty_catalog_raises() -> None:
    with pytest.raises(ValueError, match="non-empty list"):
        validate_error_catalog([])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("build_problem_details", {"error": CATALOG[1]})
    assert out["http_status"] == 504
