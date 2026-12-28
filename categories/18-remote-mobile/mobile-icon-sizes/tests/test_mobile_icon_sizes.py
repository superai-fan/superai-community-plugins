"""Unit tests for mobile-icon-sizes."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_icon_matrix,
    compute_safe_zone_box,
    get_required_icon_specs,
    handle_tool_call,
    main,
    render_icon_checklist_md,
)


def _complete_pwa_assets() -> list[dict]:
    return [
        {"platform": "pwa", "size_px": 512, "purpose": "any", "has_alpha": True},
        {"platform": "pwa", "size_px": 512, "purpose": "maskable", "has_alpha": False, "safe_zone_pct": 82.0},
        {"platform": "pwa", "size_px": 192, "purpose": "any", "has_alpha": True},
        {"platform": "pwa", "size_px": 192, "purpose": "maskable", "has_alpha": False, "safe_zone_pct": 80.0},
    ]


def test_audit_icon_matrix_complete_pwa_pass() -> None:
    res = audit_icon_matrix(_complete_pwa_assets(), platforms=["pwa"])
    assert res["plugin_id"] == PLUGIN_ID
    assert res["status"] == "pass"
    assert res["coverage_pct"] == 100.0
    assert res["missing_count"] == 0


def test_audit_icon_matrix_flags_alpha_nonsquare_and_missing() -> None:
    assets = [
        {"platform": "ios", "width_px": 1024, "height_px": 1024, "has_alpha": True},
        {"platform": "android", "width_px": 192, "height_px": 180, "purpose": "any"},
        {"platform": "pwa", "size_px": 512, "purpose": "maskable", "safe_zone_pct": 70.0},
    ]
    res = audit_icon_matrix(assets, platforms=["ios", "android", "pwa"])
    assert res["status"] == "fail"
    codes = {f["code"] for f in res["findings"]}
    assert {"ICN-003", "ICN-005", "ICN-006", "ICN-008"}.issubset(codes)


def test_get_required_icon_specs_counts() -> None:
    res = get_required_icon_specs(["ios", "android", "pwa"])
    assert res["total_required"] == 20
    assert len(res["specs"]["ios"]) == 8


def test_compute_safe_zone_box_pwa_and_android() -> None:
    pwa = compute_safe_zone_box(512, platform="pwa")
    assert pwa["safe_diameter_px"] == 409.6
    assert pwa["margin_each_side_px"] == 51.2

    and_box = compute_safe_zone_box(432, platform="android")
    assert and_box["safe_diameter_px"] == 264.0


def test_render_icon_checklist_md_contains_marks() -> None:
    res = render_icon_checklist_md(_complete_pwa_assets()[:2], platforms=["pwa"])
    assert res["coverage_pct"] == 50.0
    assert "| [x] | pwa | pwa-large | 512 |" in res["markdown_checklist"]
    assert "| [ ] | pwa | pwa-standard | 192 |" in res["markdown_checklist"]


def test_android_foreground_safe_zone_warning() -> None:
    res = audit_icon_matrix(
        [{"platform": "android", "size_px": 432, "purpose": "foreground", "safe_zone_pct": 50.0}],
        platforms=["android"],
    )
    assert any(f["code"] == "ICN-007" for f in res["findings"])


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        get_required_icon_specs(["blackberry"])
    with pytest.raises(ValueError):
        compute_safe_zone_box(8, platform="pwa")


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})
    out = handle_tool_call("compute_safe_zone_box", {"size_px": 1024, "platform": "ios"})
    assert out["margin_each_side_px"] == 0.0

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
