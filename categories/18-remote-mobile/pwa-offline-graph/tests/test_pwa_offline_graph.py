"""Unit tests for pwa-offline-graph."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_precache_budget,
    audit_sw_routes,
    handle_tool_call,
    render_sw_mermaid,
    simulate_sw_match,
)
from src.pwa_offline_graph import main


def _clean_routes() -> list[dict]:
    return [
        {"name": "auth", "pattern": "/api/auth/*", "methods": ["GET", "POST"], "strategy": "network_only"},
        {"name": "api_read", "pattern": "/api/*", "methods": ["GET"], "strategy": "network_first", "cache_name": "api-v1", "max_entries": 50},
        {"name": "static", "pattern": "/assets/*", "methods": ["GET"], "strategy": "cache_first", "cache_name": "static-v1", "max_entries": 120},
        {"name": "pages", "pattern": "/*", "methods": ["GET"], "strategy": "stale_while_revalidate", "cache_name": "pages-v1", "max_entries": 30, "fallback": "/offline.html"},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-pwa-offline-graph"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_sw_routes",
        "audit_precache_budget",
        "simulate_sw_match",
        "render_sw_mermaid",
    }


def test_audit_sw_routes_clean() -> None:
    res = audit_sw_routes(_clean_routes())
    assert res["passed"] is True
    assert res["has_fallback"] is True
    assert res["counts"]["HIGH"] == 0


def test_audit_sw_routes_leaks_and_shadowing() -> None:
    bad = [
        {"name": "catchall", "pattern": "/*", "methods": ["GET", "POST"], "strategy": "cache_first"},
        {"name": "auth_bad", "pattern": "/api/auth/login", "methods": ["POST"], "strategy": "cache_first"},
    ]
    res = audit_sw_routes(bad)
    assert res["passed"] is False
    ids = {f["rule_id"] for f in res["findings"]}
    assert "POG-004" in ids
    assert "POG-005" in ids
    assert "POG-006" in ids
    assert "POG-007" in ids


def test_audit_precache_budget_pass_and_bloat() -> None:
    ok = audit_precache_budget([{"url": "/index.html", "bytes": 24_000}, {"url": "/app.js", "bytes": 180_000}])
    assert ok["passed"] is True
    assert ok["headroom_bytes"] > 0

    bloat = audit_precache_budget(
        [{"url": "/big.wasm", "bytes": 900_000}, {"url": "/big.wasm", "bytes": 900_000}],
        total_budget_bytes=800_000,
        per_file_cap_bytes=500_000,
    )
    assert bloat["passed"] is False
    assert len(bloat["oversized_assets"]) == 1
    assert bloat["duplicates"] == ["/big.wasm"]


def test_simulate_sw_match_order_and_miss() -> None:
    hit = simulate_sw_match("/api/auth/token", _clean_routes(), method="POST")
    assert hit["matched"] is True
    assert hit["route_name"] == "auth"
    assert hit["strategy"] == "network_only"

    miss = simulate_sw_match("/assets/logo.png", _clean_routes(), method="DELETE")
    assert miss["matched"] is False
    assert miss["strategy"] == "network_only"


def test_render_sw_mermaid() -> None:
    out = render_sw_mermaid(_clean_routes())
    assert out["route_count"] == 4
    assert "flowchart LR" in out["mermaid"]
    assert "static-v1" in out["mermaid"]


def test_audit_sw_routes_empty_fails() -> None:
    res = audit_sw_routes([])
    assert res["passed"] is False


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("simulate_sw_match", {"path": "/assets/a.css", "routes": _clean_routes()})
    assert res["strategy"] == "cache_first"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
