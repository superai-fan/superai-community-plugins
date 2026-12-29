"""Unit tests for theme-radius-qa."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_css_radii,
    check_concentric_nesting,
    generate_radius_tokens,
    handle_tool_call,
    main,
    snap_radii_to_scale,
)


MESSY_CSS = """
.card { border-radius: 36px; }
.chip { border-radius: 7px; }
.badge { border-radius: 8px; }
.input { border-radius: 0.5rem; }
"""

CLEAN_CSS = """
.card { border-radius: 16px; }
.btn { border-radius: 8px; }
.pill { border-radius: 9999px; }
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-theme-radius-qa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_css_radii",
        "check_concentric_nesting",
        "snap_radii_to_scale",
        "generate_radius_tokens",
    }


def test_audit_css_radii_flags_off_scale_mixed_and_near_dups() -> None:
    res = audit_css_radii(MESSY_CSS)
    codes = {f["code"] for f in res["findings"]}
    assert "off_scale_radius" in codes
    assert "oversized_card_radius" in codes
    assert "mixed_radius_units" in codes
    assert "near_duplicate_radius" in codes
    assert res["score"] < 70


def test_audit_clean_css_scores_100() -> None:
    res = audit_css_radii(CLEAN_CSS)
    assert res["passed"] is True
    assert res["score"] == 100
    assert res["findings"] == []


def test_check_concentric_nesting_exact_and_mismatch() -> None:
    ok = check_concentric_nesting(outer_px=16, inner_px=8, padding_px=8)
    assert ok["concentric"] is True
    assert ok["error_px"] == 0.0
    bad = check_concentric_nesting(outer_px=16, inner_px=16, padding_px=8)
    assert bad["concentric"] is False
    assert bad["expected_inner_px"] == 8.0
    assert bad["expected_outer_px"] == 24.0


def test_snap_radii_to_scale_rewrites_magic_values() -> None:
    res = snap_radii_to_scale(".a { border-radius: 7.4px; } .b { border-radius: 13px; }")
    assert res["snapped_count"] == 2
    assert "border-radius: 8px;" in res["patched_css"]
    assert "border-radius: 12px;" in res["patched_css"]


def test_generate_radius_tokens_outputs_css_and_json() -> None:
    out = generate_radius_tokens([0, 4, 8, 16, 9999], prefix="rad")
    assert out["count"] == 5
    assert "--rad-none: 0px;" in out["css"]
    assert "--rad-full: 9999px;" in out["css"]


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("check_concentric_nesting", {"outer_px": 20, "inner_px": 12, "padding_px": 8})
    assert res["concentric"] is True
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "audit_css_radii", "--args", json.dumps({"css": CLEAN_CSS})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["score"] == 100


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        audit_css_radii("   ")
    with pytest.raises(ValueError):
        audit_css_radii(CLEAN_CSS, allowed_scale_px=[])
    with pytest.raises(ValueError):
        check_concentric_nesting(-1, 8, 4)
    with pytest.raises(ValueError):
        snap_radii_to_scale(CLEAN_CSS, base_rem_px=0)
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
