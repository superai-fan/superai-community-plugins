"""Unit tests for pwa-manifest-audit."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_icon_matrix,
    audit_pwa_manifest,
    check_scope_alignment,
    generate_sw_cache_plan,
    handle_tool_call,
)
from src.pwa_manifest_audit import main


def _valid_manifest() -> dict:
    return {
        "id": "/app/",
        "name": "Field Operations Console",
        "short_name": "FieldOps",
        "description": "Mobile-first offline operations companion.",
        "lang": "en",
        "start_url": "/app/",
        "scope": "/app/",
        "display": "standalone",
        "orientation": "portrait-primary",
        "theme_color": "#1b4332",
        "background_color": "#f4f7f5",
        "icons": [
            {"src": "/icons/192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "/icons/512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": "/icons/mask-192.png", "sizes": "192x192", "type": "image/png", "purpose": "maskable"},
            {"src": "/icons/mask-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
        "shortcuts": [
            {"name": "Alerts", "url": "/app/alerts"},
        ],
    }


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-pwa-manifest-audit"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_pwa_manifest",
        "analyze_icon_matrix",
        "check_scope_alignment",
        "generate_sw_cache_plan",
    }


def test_audit_pwa_manifest_perfect_score() -> None:
    report = audit_pwa_manifest(_valid_manifest())
    assert report["installable"] is True
    assert report["score"] == 100
    assert report["grade"] == "A"
    assert report["findings"] == []


def test_audit_pwa_manifest_detects_missing_core_fields() -> None:
    report = audit_pwa_manifest({"display": "browser", "theme_color": "not-a-color"})
    assert report["installable"] is False
    assert report["score"] < 55
    assert report["grade"] == "F"
    rule_ids = {f["rule_id"] for f in report["findings"]}
    assert "PWA-MAN-001" in rule_ids
    assert "PWA-MAN-006" in rule_ids
    assert "PWA-ICO-001" in rule_ids


def test_analyze_icon_matrix_mixed_purpose_and_missing_512() -> None:
    icons = [
        {"src": "/icons/192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
        {"src": "/icons/192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
    ]
    res = analyze_icon_matrix(icons)
    assert res["valid"] is False
    assert 512 in res["coverage"]["missing_required_any"]
    rule_ids = {f["rule_id"] for f in res["findings"]}
    assert "PWA-ICO-008" in rule_ids
    assert "PWA-ICO-010" in rule_ids
    assert "PWA-ICO-011" in rule_ids


def test_analyze_icon_matrix_svg_any_satisfies_sizes() -> None:
    icons = [
        {"src": "/icons/app.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"},
        {"src": "/icons/m192.png", "sizes": "192x192", "type": "image/png", "purpose": "maskable"},
        {"src": "/icons/m512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
    ]
    res = analyze_icon_matrix(icons)
    assert res["valid"] is True
    assert res["has_svg"] is True


def test_check_scope_alignment_cross_origin_and_escape() -> None:
    m = _valid_manifest()
    m["start_url"] = "/other/"
    m["shortcuts"] = [{"name": "External", "url": "https://other.example.test/page"}]
    res = check_scope_alignment(m, base_url="https://app.example.com")
    assert res["aligned"] is False
    rule_ids = {f["rule_id"] for f in res["findings"]}
    assert "PWA-SCP-003" in rule_ids
    assert "PWA-SCP-007" in rule_ids


def test_generate_sw_cache_plan_includes_assets_and_api_routes() -> None:
    plan = generate_sw_cache_plan(
        _valid_manifest(),
        cache_version="2026.1",
        offline_fallback="/app/offline.html",
        static_assets=["/app/styles.css", "/app/bundle.js"],
        api_prefixes=["/api/v1/"],
        max_runtime_entries=60,
    )
    assert plan["cache_prefix"] == "fieldops-2026.1"
    assert "/app/styles.css" in plan["precache_urls"]
    assert "/icons/192.png" in plan["precache_urls"]
    assert any(r["match"] == "prefix:/api/v1/" for r in plan["runtime_routes"])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("check_scope_alignment", {"manifest": _valid_manifest()})
    assert res["aligned"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
