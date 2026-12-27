"""Unit tests for host-service-proxy."""

from __future__ import annotations

import json
import pytest

from src.host_service_proxy import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_cors_policy,
    audit_proxy_routes,
    handle_tool_call,
    main,
    render_proxy_manifest,
    simulate_cors_preflight,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-host-service-proxy"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_cors_policy",
        "audit_proxy_routes",
        "simulate_cors_preflight",
        "render_proxy_manifest",
    }


def test_audit_cors_policy_clean() -> None:
    res = audit_cors_policy({
        "allowed_origins": ["http://localhost:3000", "https://app.example.test"],
        "allowed_methods": ["GET", "POST", "OPTIONS"],
        "allowed_headers": ["Content-Type", "Authorization"],
        "allow_credentials": True,
        "max_age": 600,
    })
    assert res["valid"] is True
    assert res["security_score"] == 100


def test_audit_cors_policy_flags_wildcard_and_bad_fields() -> None:
    res = audit_cors_policy({
        "allowed_origins": ["*", "http://localhost:3000/"],
        "allowed_methods": ["GET", "FETCH"],
        "allowed_headers": ["*"],
        "allow_credentials": True,
        "max_age": 999999,
    })
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "WILDCARD_ORIGIN_WITH_CREDENTIALS",
        "INVALID_ORIGIN_FORMAT",
        "INVALID_HTTP_METHOD",
        "WILDCARD_HEADERS_WITH_CREDENTIALS",
        "EXCESSIVE_MAX_AGE",
    } <= codes


def test_audit_proxy_routes_clean() -> None:
    res = audit_proxy_routes([
        {"prefix": "/api/v2", "upstream": "http://localhost:8002"},
        {"prefix": "/api", "upstream": "http://localhost:8001"},
    ])
    assert res["valid"] is True
    assert res["health_score"] == 100


def test_audit_proxy_routes_detects_shadow_dup_and_bad_upstream() -> None:
    res = audit_proxy_routes([
        {"prefix": "/api", "upstream": "http://localhost:8001"},
        {"prefix": "/api/v2", "upstream": "http://localhost:8002"},
        {"prefix": "/api", "upstream": "http://localhost:8003"},
        {"prefix": "noslash", "upstream": "http://localhost:8004"},
        {"prefix": "/bad", "upstream": "localhost:99999"},
    ])
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "SHADOWED_ROUTE_PREFIX",
        "DUPLICATE_ROUTE_PREFIX",
        "INVALID_ROUTE_PREFIX",
        "INVALID_UPSTREAM_URL",
    } <= codes


def test_simulate_cors_preflight_allow_and_deny() -> None:
    policy = {
        "allowed_origins": ["http://localhost:3000"],
        "allowed_methods": ["GET", "POST"],
        "allowed_headers": ["Content-Type"],
        "allow_credentials": True,
    }
    ok = simulate_cors_preflight(policy, "http://localhost:3000", "POST", ["Content-Type"])
    assert ok["allowed"] is True
    assert ok["response_headers"]["Access-Control-Allow-Credentials"] == "true"

    bad = simulate_cors_preflight(policy, "https://other.example.test", "DELETE", ["X-Evil"])
    assert bad["allowed"] is False
    assert "X-Evil" in bad["denied_headers"]
    assert len(bad["reasons"]) == 3


def test_render_proxy_manifest_sorts_specific_first() -> None:
    res = render_proxy_manifest(
        routes=[
            {"prefix": "/api", "upstream": "http://localhost:8001"},
            {"prefix": "/api/v2", "upstream": "http://localhost:8002"},
        ],
        cors_policy={"allowed_origins": ["http://localhost:3000"]},
    )
    assert res["apply_ready"] is True
    assert [r["prefix"] for r in res["routes"]] == ["/api/v2", "/api"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("audit_proxy_routes", {"routes": [{"prefix": "/ok", "upstream": "http://localhost:9000"}]})
    assert res["valid"] is True
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
