"""Unit tests for mobile-app-links."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_route_parity,
    find_route_conflicts,
    handle_tool_call,
    main,
    render_route_matrix_md,
    resolve_deep_link,
)


def test_audit_route_parity_pass() -> None:
    res = audit_route_parity(
        ios_paths=["/items/*", "/profile"],
        android_patterns=["/items/.*", "/profile"],
        web_routes=["/items/*", "/profile"],
        sample_paths=["/items/42", "/profile"],
    )
    assert res["plugin_id"] == PLUGIN_ID
    assert res["status"] == "pass"
    assert res["findings"] == []


def test_audit_route_parity_flags_mismatch_fallback_and_dead_end() -> None:
    res = audit_route_parity(
        ios_paths=["/orders/*", "/beta"],
        android_patterns=["/orders/.*"],
        web_routes=["/orders/*"],
        sample_paths=["/beta", "/missing/page"],
    )
    assert res["status"] == "fail"
    codes = {f["code"] for f in res["findings"]}
    assert {"APL-001", "APL-002", "APL-003"}.issubset(codes)


def test_resolve_deep_link_full_url_normalized() -> None:
    res = resolve_deep_link(
        "https://app.example.test/items/99?ref=email#top",
        ios_paths=["/items/*"],
        android_patterns=["/items/.*"],
        web_routes=["/items/*"],
    )
    assert res["path"] == "/items/99"
    assert res["parity_ok"] is True
    assert res["has_web_fallback"] is True


def test_find_route_conflicts_shadow_and_duplicate() -> None:
    res = find_route_conflicts(["/items/*", "/items/new", "/items/new"], platform="ios")
    assert res["conflict_count"] >= 2
    kinds = {c["kind"] for c in res["conflicts"]}
    assert kinds == {"wildcard_shadow", "duplicate"}


def test_find_route_conflicts_android_regex_wildcard() -> None:
    res = find_route_conflicts(["/docs/.*", "/docs/intro"], platform="android")
    assert res["conflict_count"] == 1
    assert res["conflicts"][0]["kind"] == "wildcard_shadow"


def test_render_route_matrix_md_table() -> None:
    out = render_route_matrix_md(["/a"], ["/a"], ["/a"], ["/a"])
    assert "# Mobile Deep-Link Route Parity Matrix" in out["markdown_matrix"]
    assert "| `/a` | /a | /a | /a | ok |" in out["markdown_matrix"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        find_route_conflicts([], platform="symbian")
    with pytest.raises(ValueError):
        audit_route_parity("bad", [], [], [])  # type: ignore[arg-type]


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})
    out = handle_tool_call("resolve_deep_link", {"path": "/ok", "ios_paths": ["/ok"], "android_patterns": ["/ok"], "web_routes": ["/ok"]})
    assert out["parity_ok"] is True

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
