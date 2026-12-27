"""Unit tests for mobile-cache-ttl."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_cache_policies,
    build_cache_header_plan,
    estimate_cellular_savings,
    handle_tool_call,
    main,
    simulate_stale_exposure,
)


def _sample_endpoints() -> list[dict]:
    return [
        {
            "endpoint": "/v1/catalog",
            "method": "GET",
            "volatility": "low",
            "ttl_s": 3600,
            "swr_s": 600,
            "offline_ok": True,
            "avg_payload_kb": 40,
            "daily_calls": 1000,
            "update_interval_s": 86400,
        },
        {
            "endpoint": "/v1/profile",
            "method": "GET",
            "volatility": "medium",
            "ttl_s": 120,
            "swr_s": 0,
            "contains_pii": True,
            "scope": "private",
            "avg_payload_kb": 8,
            "daily_calls": 400,
            "update_interval_s": 3600,
        },
    ]


def test_audit_cache_policies_pass() -> None:
    res = audit_cache_policies(_sample_endpoints())
    assert res["plugin_id"] == PLUGIN_ID
    assert res["status"] == "pass"
    assert res["critical_count"] == 0


def test_audit_cache_policies_flags_mutation_and_pii_public() -> None:
    bad = [
        {"endpoint": "/v1/order", "method": "POST", "volatility": "high", "ttl_s": 30},
        {"endpoint": "/v1/me", "method": "GET", "volatility": "medium", "ttl_s": 300, "contains_pii": True, "scope": "public"},
        {"endpoint": "/v1/feed", "method": "GET", "volatility": "high", "ttl_s": 900},
    ]
    res = audit_cache_policies(bad)
    assert res["status"] == "fail"
    codes = {f["code"] for f in res["findings"]}
    assert {"CCH-001", "CCH-002", "CCH-003"}.issubset(codes)


def test_audit_flags_zero_ttl_read_endpoint() -> None:
    res = audit_cache_policies([{"endpoint": "/v1/help", "method": "GET", "volatility": "static", "ttl_s": 0}])
    codes = {f["code"] for f in res["findings"]}
    assert "CCH-004" in codes
    assert "CCH-006" in codes


def test_estimate_cellular_savings_positive() -> None:
    res = estimate_cellular_savings(_sample_endpoints(), session_window_s=1800)
    assert res["total_saved_daily_mb"] > 0
    assert res["overall_savings_pct"] > 50.0


def test_build_cache_header_plan_headers() -> None:
    eps = _sample_endpoints() + [{"endpoint": "/v1/pay", "method": "POST", "volatility": "realtime", "ttl_s": 0}]
    res = build_cache_header_plan(eps)
    by_ep = {p["endpoint"]: p for p in res["plans"]}
    assert "public, max-age=3600, stale-while-revalidate=600, stale-if-error=3600" == by_ep["/v1/catalog"]["cache_control"]
    assert by_ep["/v1/profile"]["cache_control"] == "private, max-age=120"
    assert by_ep["/v1/pay"]["cache_control"] == "no-store"


def test_simulate_stale_exposure_ranks_risk() -> None:
    eps = [
        {"endpoint": "/v1/ticker", "volatility": "high", "ttl_s": 60, "swr_s": 60, "update_interval_s": 30},
        {"endpoint": "/v1/terms", "volatility": "static", "ttl_s": 300, "swr_s": 60, "update_interval_s": 86400},
    ]
    res = simulate_stale_exposure(eps)
    assert res["endpoints"][0]["risk"] == "high"
    assert res["endpoints"][1]["risk"] == "low"


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        audit_cache_policies([{"endpoint": "/x", "volatility": "unknown"}])
    with pytest.raises(ValueError):
        estimate_cellular_savings([], session_window_s=0)


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})
    out = handle_tool_call("build_cache_header_plan", {"endpoints": _sample_endpoints()})
    assert out["count"] == 2

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
