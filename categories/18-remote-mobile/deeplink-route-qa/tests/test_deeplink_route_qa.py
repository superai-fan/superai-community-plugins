"""Unit tests for deeplink-route-qa."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_aasa_config,
    audit_assetlinks,
    audit_route_table,
    handle_tool_call,
    match_deeplink_url,
)
from src.deeplink_route_qa import main


def _valid_routes() -> list[dict]:
    return [
        {"pattern": "/orders/new", "screen": "OrderCreate", "fallback_url": "https://app.example.com/orders/new"},
        {"pattern": "/orders/:id", "screen": "OrderDetail", "fallback_url": "https://app.example.com/orders"},
        {"pattern": "/settings/*", "screen": "SettingsRouter", "fallback_url": "https://app.example.com/settings"},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-deeplink-route-qa"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_aasa_config",
        "audit_assetlinks",
        "audit_route_table",
        "match_deeplink_url",
    }


def test_audit_aasa_config_valid_and_invalid() -> None:
    good = {
        "applinks": {
            "details": [
                {
                    "appIDs": ["ABCDE12345.com.example.mobile"],
                    "components": [{"/": "/orders/*"}],
                }
            ]
        }
    }
    assert audit_aasa_config(good)["valid"] is True

    bad = {
        "applinks": {
            "details": [
                {
                    "appIDs": ["bad-id"],
                    "paths": ["*", "NOT /logout"],
                }
            ]
        }
    }
    res = audit_aasa_config(bad)
    assert res["valid"] is False
    ids = {f["rule_id"] for f in res["findings"]}
    assert "DLQ-AASA-005" in ids
    assert "DLQ-AASA-009" in ids


def test_audit_assetlinks_valid_and_bad_fingerprint() -> None:
    fp = ":".join(["AB"] * 32)
    good = [
        {
            "relation": ["delegate_permission/common.handle_all_urls"],
            "target": {
                "namespace": "android_app",
                "package_name": "com.example.mobile",
                "sha256_cert_fingerprints": [fp],
            },
        }
    ]
    assert audit_assetlinks(good)["valid"] is True

    bad = [
        {
            "relation": ["delegate_permission/common.handle_all_urls"],
            "target": {
                "namespace": "android_app",
                "package_name": "BAD",
                "sha256_cert_fingerprints": ["12:34"],
            },
        }
    ]
    res = audit_assetlinks(bad)
    assert res["valid"] is False
    assert any(f["rule_id"] == "DLQ-AND-006" for f in res["findings"])
    assert any(f["rule_id"] == "DLQ-AND-009" for f in res["findings"])


def test_audit_route_table_collision_and_open_redirect() -> None:
    routes = [
        {"pattern": "/items/:id", "screen": "ItemA", "fallback_url": "https://app.example.com/items"},
        {"pattern": "/items/:id", "screen": "ItemB", "fallback_url": "http://app.example.com/items"},
        {"pattern": "/login", "screen": "Login", "allow_params": ["next"], "scheme": "myapp"},
    ]
    res = audit_route_table(routes)
    assert res["passed"] is False
    ids = {f["rule_id"] for f in res["findings"]}
    assert "DLQ-RT-008" in ids
    assert "DLQ-RT-005" in ids
    assert "DLQ-RT-006" in ids
    assert "DLQ-RT-007" in ids


def test_match_deeplink_url_prefers_static_over_param() -> None:
    hit_static = match_deeplink_url("https://app.example.com/orders/new", _valid_routes())
    assert hit_static["matched"] is True
    assert hit_static["screen"] == "OrderCreate"

    hit_param = match_deeplink_url("https://app.example.com/orders/42?next=https://evil.example.test", _valid_routes())
    assert hit_param["matched"] is True
    assert hit_param["screen"] == "OrderDetail"
    assert hit_param["params"] == {"id": "42"}
    assert len(hit_param["redirect_warnings"]) == 1


def test_match_deeplink_url_wildcard_and_miss() -> None:
    wc = match_deeplink_url("https://app.example.com/settings/privacy/tokens", _valid_routes())
    assert wc["matched"] is True
    assert wc["params"]["wildcard"] == "privacy/tokens"

    miss = match_deeplink_url("https://app.example.com/unknown/path", _valid_routes())
    assert miss["matched"] is False


def test_audit_route_table_parameter_overlap() -> None:
    routes = [
        {"pattern": "/u/:id", "screen": "ById", "fallback_url": "https://app.example.com/u"},
        {"pattern": "/u/:slug", "screen": "BySlug", "fallback_url": "https://app.example.com/u"},
    ]
    res = audit_route_table(routes)
    assert res["collision_count"] == 1
    assert res["collisions"][0]["type"] == "parameter_overlap"


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("audit_route_table", {"routes": _valid_routes()})
    assert res["route_count"] == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
