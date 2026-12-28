"""Unit tests for mobile-deep-uri."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_deeplink_uri,
    expand_uri_template,
    handle_tool_call,
    main,
    match_uri_against_template,
    validate_template_catalog,
)


def test_expand_uri_template_valid_and_encoded() -> None:
    res = expand_uri_template(
        "https://app.example.test/orders/{order_id}/items/{slug}",
        params={"order_id": 42, "slug": "blue-widget"},
        param_specs={"order_id": {"type": "int", "min": 1}, "slug": {"type": "slug"}},
        query_params={"ref": "push mail"},
    )
    assert res["plugin_id"] == PLUGIN_ID
    assert res["uri"] == "https://app.example.test/orders/42/items/blue-widget?ref=push%20mail"


def test_match_uri_against_template_extracts_params() -> None:
    res = match_uri_against_template(
        "https://app.example.test/orders/{id}",
        "https://app.example.test/orders/123?tab=summary",
        param_specs={"id": {"type": "int", "min": 1}},
    )
    assert res["matched"] is True
    assert res["params"] == {"id": "123"}
    assert res["query"] == {"tab": "summary"}


def test_match_uri_rejects_bad_param_type() -> None:
    res = match_uri_against_template(
        "https://app.example.test/orders/{id}",
        "https://app.example.test/orders/abc",
        param_specs={"id": {"type": "int"}},
    )
    assert res["matched"] is False
    assert "invalid_param" in res["reason"]


def test_audit_deeplink_uri_pass() -> None:
    res = audit_deeplink_uri(
        "https://app.example.test/orders/42?tab=details",
        allowed_schemes=["https"],
        allowed_hosts=["app.example.test"],
    )
    assert res["status"] == "pass"
    assert res["findings"] == []


def test_audit_deeplink_uri_flags_hazards() -> None:
    res = audit_deeplink_uri(
        "http://evil.example.test/../secret?next=https://other.example.test/phish",
        allowed_schemes=["https"],
        allowed_hosts=["app.example.test"],
    )
    assert res["status"] == "fail"
    codes = {f["code"] for f in res["findings"]}
    assert {"URI-002", "URI-003", "URI-004", "URI-007"}.issubset(codes)


def test_validate_template_catalog_flags_collision_and_missing_specs() -> None:
    catalog = [
        {"name": "order_a", "template": "https://app.example.test/orders/{id}", "param_specs": {"id": {"type": "int"}}},
        {"name": "order_b", "template": "https://app.example.test/orders/{code}", "param_specs": {}},
    ]
    res = validate_template_catalog(catalog)
    codes = {f["code"] for f in res["findings"]}
    assert {"CAT-002", "CAT-003"}.issubset(codes)


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        expand_uri_template("https://app.example.test/{id}", {})
    with pytest.raises(ValueError):
        expand_uri_template("https://app.example.test/{id}", {"id": "not-int"}, {"id": {"type": "int"}})


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})
    out = handle_tool_call("audit_deeplink_uri", {"uri": "https://app.example.test/ok"})
    assert out["status"] == "pass"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
