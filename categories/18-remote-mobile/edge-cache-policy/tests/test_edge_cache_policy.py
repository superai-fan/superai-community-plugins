"""Unit tests for edge-cache-policy."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_route_cache_headers,
    estimate_edge_hit_ratio,
    generate_cache_preset,
    handle_tool_call,
    parse_cache_control,
)
from src.edge_cache_policy import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-edge-cache-policy"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "parse_cache_control",
        "audit_route_cache_headers",
        "generate_cache_preset",
        "estimate_edge_hit_ratio",
    }


def test_parse_cache_control_ttls_and_private() -> None:
    pub = parse_cache_control("public, max-age=60, s-maxage=300, stale-while-revalidate=120")
    assert pub["effective_browser_ttl"] == 60
    assert pub["effective_edge_ttl"] == 300
    assert pub["directives"]["stale-while-revalidate"] == 120

    priv = parse_cache_control("private, max-age=120, s-maxage=600")
    assert priv["effective_browser_ttl"] == 120
    assert priv["effective_edge_ttl"] == 0


def test_audit_route_cache_headers_clean() -> None:
    routes = [
        {
            "path": "/assets/app.abc123.js",
            "cache_control": "public, max-age=31536000, immutable",
            "vary": "Accept-Encoding",
            "has_etag": True,
            "hashed_asset": True,
        },
        {
            "path": "/api/me",
            "cache_control": "private, no-store",
            "personalized": True,
            "sets_cookie": True,
        },
    ]
    res = audit_route_cache_headers(routes)
    assert res["passed"] is True
    assert res["counts"]["HIGH"] == 0


def test_audit_route_cache_headers_leaks_and_conflicts() -> None:
    routes = [
        {
            "path": "/api/profile",
            "cache_control": "public, private, max-age=300",
            "sets_cookie": True,
            "personalized": True,
            "vary": "*",
        },
        {
            "path": "/static/app.js",
            "cache_control": "no-store, immutable",
            "hashed_asset": False,
        },
    ]
    res = audit_route_cache_headers(routes)
    assert res["passed"] is False
    ids = {f["rule_id"] for f in res["findings"]}
    assert "ECP-003" in ids
    assert "ECP-005" in ids
    assert "ECP-006" in ids
    assert "ECP-007" in ids
    assert "ECP-009" in ids


def test_generate_cache_preset_and_override() -> None:
    preset = generate_cache_preset("public_api", max_age_override=10, s_maxage_override=180)
    assert "max-age=10" in preset["headers"]["Cache-Control"]
    assert "s-maxage=180" in preset["headers"]["Cache-Control"]

    with pytest.raises(ValueError, match="Unsupported route_type"):
        generate_cache_preset("ftp_dump")


def test_estimate_edge_hit_ratio() -> None:
    routes = [
        {"path": "/assets/*", "traffic_pct": 60, "cache_control": "public, max-age=31536000, immutable"},
        {"path": "/api/live", "traffic_pct": 40, "cache_control": "private, no-store"},
    ]
    est = estimate_edge_hit_ratio(routes, avg_obj_reuse_rate=0.85)
    assert est["estimated_hit_pct"] > 50.0
    assert est["estimated_hit_pct"] < 65.0
    assert round(est["estimated_hit_pct"] + est["origin_miss_pct"], 1) == 100.0


def test_parse_invalid_directive_warns() -> None:
    parsed = parse_cache_control("max-age=abc, mystery-flag")
    assert len(parsed["warnings"]) == 2


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("generate_cache_preset", {"route_type": "hashed_static"})
    assert "immutable" in res["headers"]["Cache-Control"]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
