"""Unit tests for design-scale-lint."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_naming_conventions,
    check_monotonic_scale,
    handle_tool_call,
    lint_design_scales,
    main,
    suggest_canonical_scale,
)


MESSY_TOKENS = {
    "fontSize": {
        "xs": "12px",
        "sm": "1rem",
        "md": "15px",
        "lg": "20px",
    },
    "spacing": {
        "space-sm": "8px",
        "space_md": "16px",
        "spaceLg": "16px",
    },
    "radius": {
        "sm": "4px",
        "md": "8px",
        "lg": "6px",
    },
}

CLEAN_TOKENS = {
    "typography": {
        "xs": "0.75rem",
        "sm": "0.875rem",
        "md": "1rem",
        "lg": "1.25rem",
        "xl": "1.5rem",
    },
    "spacing": {
        "xs": "4px",
        "sm": "8px",
        "md": "16px",
        "lg": "24px",
    },
    "elevation": {
        "sm": "0 1px 2px rgba(0, 0, 0, 0.1)",
        "md": "0 4px 8px rgba(0, 0, 0, 0.15)",
        "lg": "0 12px 24px rgba(0, 0, 0, 0.2)",
    },
    "semantic": {
        "body-text": "{typography.md}",
        "card-gap": "{spacing.md}",
    },
}


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-design-scale-lint"
    assert {t["name"] for t in TOOL_SPEC} == {
        "lint_design_scales",
        "check_monotonic_scale",
        "audit_naming_conventions",
        "suggest_canonical_scale",
    }


def test_check_monotonic_scale_flags_order_units_and_dups() -> None:
    res = check_monotonic_scale(MESSY_TOKENS["fontSize"], scale_name="fontSize")
    codes = {f["code"] for f in res["findings"]}
    assert "non_monotonic_order" in codes
    assert "mixed_units" in codes
    assert "near_duplicate" in codes
    assert res["is_monotonic"] is False


def test_check_monotonic_scale_exact_duplicate_and_clean_ratios() -> None:
    dup = check_monotonic_scale({"sm": "8px", "md": "16px", "lg": "16px"}, scale_name="spacing")
    assert any(f["code"] == "exact_duplicate" for f in dup["findings"])
    clean = check_monotonic_scale(CLEAN_TOKENS["typography"], scale_name="typography")
    assert clean["is_monotonic"] is True
    assert clean["findings"] == []
    assert len(clean["step_ratios"]) == 4


def test_audit_naming_conventions_detects_drift() -> None:
    drift = audit_naming_conventions(MESSY_TOKENS["spacing"])
    assert drift["has_drift"] is True
    assert drift["drift_count"] >= 2
    clean = audit_naming_conventions({"card-padding": "16px", "button-gap": "8px"})
    assert clean["has_drift"] is False
    assert clean["dominant_style"] == "kebab"


def test_lint_design_scales_messy_vs_clean() -> None:
    messy = lint_design_scales(MESSY_TOKENS)
    codes = {f["code"] for f in messy["findings"]}
    assert messy["passed"] is False
    assert "non_monotonic_order" in codes
    assert "naming_drift" in codes
    assert "missing_semantic_aliases" in codes
    assert messy["score"] < 60

    clean = lint_design_scales(CLEAN_TOKENS)
    assert clean["passed"] is True
    assert clean["alias_count"] == 2
    assert clean["score"] == 100


def test_suggest_canonical_scale_snaps_and_aliases() -> None:
    res = suggest_canonical_scale([4, 7, 8, 15, 16, 24], kind="spacing", unit="rem")
    assert res["dropped_duplicates"] == 2
    assert list(res["canonical_scale"].values()) == ["0.25rem", "0.5rem", "1rem", "1.5rem"]
    assert "gutter" in res["semantic_aliases"]
    radius = suggest_canonical_scale([3, 7, 9999], kind="radius", unit="px")
    assert "full" in radius["canonical_scale"]


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("lint_design_scales", {"tokens": CLEAN_TOKENS})
    assert res["passed"] is True
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "suggest_canonical_scale", "--args", '{"values": [4, 8, 16], "kind": "spacing"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["output_count"] == 3


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        check_monotonic_scale({})
    with pytest.raises(ValueError):
        audit_naming_conventions({})
    with pytest.raises(ValueError):
        lint_design_scales({})
    with pytest.raises(ValueError):
        suggest_canonical_scale([], kind="spacing")
    with pytest.raises(ValueError):
        suggest_canonical_scale(["not-a-size"], kind="spacing")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
