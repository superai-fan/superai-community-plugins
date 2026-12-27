"""Unit tests for api-pagination-qa plugin."""

from __future__ import annotations

import json

import pytest

from src.api_pagination_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_list_endpoints,
    check_pagination_consistency,
    handle_tool_call,
    main,
    recommend_cursor_contract,
    render_pagination_qa_markdown,
)

GOOD_EPS = [
    {
        "path": "/v1/orders",
        "pagination": {"mode": "cursor", "limit_param": "limit", "default_limit": 25, "max_limit": 100},
        "sort": {"fields": ["created_at"], "tie_breaker": "id"},
        "filters": [{"name": "status", "type": "enum", "values": ["open", "paid"]}],
        "response_fields": ["data", "next_cursor"],
    }
]

MIXED_EPS = GOOD_EPS + [
    {
        "path": "/v1/users",
        "pagination": {"mode": "offset", "limit_param": "pageSize", "default_limit": 150, "max_limit": 100},
        "sort": {"fields": ["name"]},
        "filters": [{"name": "role", "type": "enum", "values": []}],
        "response_fields": ["data"],
    }
]


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-api-pagination-qa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_list_endpoints",
        "check_pagination_consistency",
        "recommend_cursor_contract",
        "render_pagination_qa_markdown",
    }


def test_audit_good_endpoints() -> None:
    res = audit_list_endpoints(GOOD_EPS)
    assert res["valid"] is True
    assert res["score"] == 100.0
    assert res["error_count"] == 0


def test_audit_mixed_endpoints_catches_errors() -> None:
    res = audit_list_endpoints(MIXED_EPS)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert {"default_gt_max", "empty_enum_filter", "missing_tie_breaker", "missing_total"}.issubset(codes)


def test_check_pagination_consistency() -> None:
    ok = check_pagination_consistency(GOOD_EPS)
    assert ok["consistent"] is True

    bad = check_pagination_consistency(MIXED_EPS)
    assert bad["consistent"] is False
    assert len(bad["warnings"]) == 2


def test_recommend_cursor_contract() -> None:
    c = recommend_cursor_contract(resource="invoices", default_limit=20, max_limit=100)
    assert c["example_url"] == "https://api.example.com/v1/invoices?limit=20"
    assert c["response_shape"]["page_info"]["limit"] == 20


def test_render_pagination_qa_markdown() -> None:
    rep = render_pagination_qa_markdown(MIXED_EPS, title="API List Audit")
    assert "# API List Audit" in rep["markdown"]
    assert "Consistency Warnings" in rep["markdown"]


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="non-empty list"):
        audit_list_endpoints([])
    with pytest.raises(ValueError, match="default_limit"):
        recommend_cursor_contract(default_limit=50, max_limit=10)


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("check_pagination_consistency", {"endpoints": GOOD_EPS})
    assert res["consistent"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
