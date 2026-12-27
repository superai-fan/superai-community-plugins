"""Unit tests for edge-ttl-matrix."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_tier_hierarchy,
    compute_propagation_bounds,
    generate_cache_headers,
    handle_tool_call,
    main,
    render_ttl_matrix_md,
)


def _good_routes() -> list[dict]:
    return [
        {
            "route": "/assets/*",
            "browser_ttl_s": 300,
            "edge_ttl_s": 3600,
            "origin_ttl_s": 14400,
            "swr_s": 600,
            "contains_auth": False,
            "has_jitter": True,
            "purge_supported": True,
        }
    ]


def test_audit_tier_hierarchy_pass() -> None:
    res = audit_tier_hierarchy(_good_routes())
    assert res["plugin_id"] == PLUGIN_ID
    assert res["status"] == "pass"
    assert res["findings"] == []


def test_audit_tier_hierarchy_flags_inversion_auth_and_herd() -> None:
    routes = [
        {"route": "/api/me", "browser_ttl_s": 0, "edge_ttl_s": 60, "origin_ttl_s": 0, "contains_auth": True},
        {"route": "/news", "browser_ttl_s": 1200, "edge_ttl_s": 600, "origin_ttl_s": 300, "has_jitter": False, "vary": ["Cookie"]},
    ]
    res = audit_tier_hierarchy(routes)
    assert res["status"] == "fail"
    codes = {f["code"] for f in res["findings"]}
    assert {"TTL-001", "TTL-002", "TTL-003", "TTL-004", "TTL-006"}.issubset(codes)


def test_compute_propagation_bounds_values() -> None:
    routes = [
        {"route": "/a", "browser_ttl_s": 60, "edge_ttl_s": 600, "origin_ttl_s": 600, "swr_s": 120, "has_jitter": False},
    ]
    res = compute_propagation_bounds(routes)
    row = res["routes"][0]
    assert row["worst_case_propagation_s"] == 1380
    assert row["synchronized_expiry_risk"] is True
    assert row["edge_to_browser_ratio"] == 10.0


def test_generate_cache_headers_auth_and_public() -> None:
    routes = _good_routes() + [{"route": "/account", "browser_ttl_s": 0, "edge_ttl_s": 0, "contains_auth": True}]
    res = generate_cache_headers(routes)
    by_r = {h["route"]: h for h in res["headers"]}
    assert "s-maxage=3600" in by_r["/assets/*"]["cache_control"]
    assert by_r["/account"]["cache_control"] == "private, no-store"


def test_audit_flags_long_propagation_without_purge() -> None:
    routes = [{"route": "/slow", "browser_ttl_s": 1000, "edge_ttl_s": 5000, "origin_ttl_s": 5000, "purge_supported": False, "has_jitter": True}]
    res = audit_tier_hierarchy(routes, max_propagation_s=3600)
    assert any(f["code"] == "TTL-005" for f in res["findings"])


def test_render_ttl_matrix_md_output() -> None:
    out = render_ttl_matrix_md(_good_routes())
    assert "# Multi-Tier Edge Cache TTL Matrix" in out["markdown_matrix"]
    assert "| `/assets/*` | 300 | 3600 | 14400 | 600 |" in out["markdown_matrix"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        audit_tier_hierarchy([], max_propagation_s=0)
    with pytest.raises(ValueError):
        audit_tier_hierarchy([{"route": "/x", "browser_ttl_s": -1}])


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})
    out = handle_tool_call("generate_cache_headers", {"routes": _good_routes()})
    assert out["count"] == 1

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
