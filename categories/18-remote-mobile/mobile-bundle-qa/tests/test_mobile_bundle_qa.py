"""Unit tests for mobile-bundle-qa."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_asset_inventory,
    check_feature_budgets,
    find_duplicate_assets,
    handle_tool_call,
    main,
    suggest_format_savings,
)


def _sample_assets() -> list[dict]:
    return [
        {"path": "shared/icon.svg", "bytes": 4096, "sha256": "h-svg", "feature": "shared"},
        {"path": "home/hero.png", "bytes": 320000, "sha256": "h-hero", "feature": "home", "width_px": 2400, "height_px": 1200},
        {"path": "promo/splash.bmp", "bytes": 600000, "sha256": "h-bmp", "feature": "promo"},
        {"path": "home/badge.webp", "bytes": 24000, "sha256": "h-dup", "feature": "home"},
        {"path": "profile/badge.webp", "bytes": 24000, "sha256": "h-dup", "feature": "profile"},
    ]


def test_audit_asset_inventory_flags_legacy_size_dim_and_dups() -> None:
    res = audit_asset_inventory(_sample_assets(), max_image_kb=200.0, max_dimension_px=2048)
    assert res["plugin_id"] == PLUGIN_ID
    assert res["status"] == "fail"
    codes = {f["code"] for f in res["findings"]}
    assert {"AST-001", "AST-002", "AST-004", "AST-005"}.issubset(codes)


def test_audit_asset_inventory_clean_pass() -> None:
    assets = [
        {"path": "ui/logo.svg", "bytes": 2048, "sha256": "a1", "feature": "shared"},
        {"path": "ui/card.webp", "bytes": 32768, "sha256": "a2", "feature": "home", "width_px": 800, "height_px": 600},
    ]
    res = audit_asset_inventory(assets)
    assert res["status"] == "pass"
    assert res["modern_format_pct"] == 100.0


def test_find_duplicate_assets_reclaimable_bytes() -> None:
    res = find_duplicate_assets(_sample_assets())
    assert res["duplicate_group_count"] == 1
    assert res["reclaimable_bytes"] == 24000
    assert res["groups"][0]["canonical_path"] == "home/badge.webp"


def test_check_feature_budgets_flags_overruns() -> None:
    res = check_feature_budgets(
        _sample_assets(),
        budgets_kb={"home": 250.0, "promo": 500.0, "profile": 100.0},
    )
    assert "home" in res["over_budget_features"]
    assert "promo" in res["over_budget_features"]
    assert "profile" not in res["over_budget_features"]


def test_suggest_format_savings_ranks_largest_first() -> None:
    res = suggest_format_savings(_sample_assets())
    assert res["candidate_count"] == 2
    assert res["recommendations"][0]["path"] == "promo/splash.bmp"
    assert res["estimated_saved_bytes"] > 500000
    assert "# Mobile Asset Format Savings Report" in res["markdown_report"]


def test_audit_total_bundle_cap_exceeded() -> None:
    big = [{"path": "video/intro.bin", "bytes": 2 * 1024 * 1024, "sha256": "b1", "feature": "core"}]
    res = audit_asset_inventory(big, max_total_mb=1.0)
    assert any(f["code"] == "AST-006" for f in res["findings"])


def test_input_validation_errors() -> None:
    with pytest.raises(ValueError):
        audit_asset_inventory([{"path": "x.png", "bytes": -5}])
    with pytest.raises(ValueError):
        check_feature_budgets([], default_budget_kb=0)


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("no_tool", {})
    out = handle_tool_call("find_duplicate_assets", {"assets": _sample_assets()})
    assert out["duplicate_group_count"] == 1

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
