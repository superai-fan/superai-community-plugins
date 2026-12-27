"""Unit tests for css-unit-auditor."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_css_units,
    convert_px_to_rem,
    handle_tool_call,
    main,
    patch_vh_to_dvh,
    summarize_unit_usage,
)


MIXED_CSS = """
body {
  font-size: 16px;
  line-height: 24px;
  min-height: 100vh;
  padding: 16px;
}
.card {
  margin: 1rem;
  font-size: 1.1em;
  width: 10.33px;
}
"""

CLEAN_CSS = """
body {
  font-size: 1rem;
  line-height: 1.5;
  min-height: 100vh;
  min-height: 100dvh;
  padding: 1rem;
  margin: 1.5rem;
}
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-css-unit-auditor"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_css_units",
        "summarize_unit_usage",
        "convert_px_to_rem",
        "patch_vh_to_dvh",
    }


def test_summarize_unit_usage_groups_correctly() -> None:
    res = summarize_unit_usage(MIXED_CSS)
    assert res["units"]["px"] == 4
    assert res["units"]["rem"] == 1
    assert res["units"]["vh"] == 1
    assert res["spacing_units"] == {"px": 1, "rem": 1}
    assert res["font_size_units"] == {"em": 1, "px": 1}


def test_audit_css_units_flags_traps_and_mixed_spacing() -> None:
    report = audit_css_units(MIXED_CSS)
    codes = {f["code"] for f in report["findings"]}
    assert "px_font_size" in codes
    assert "em_font_size" in codes
    assert "fixed_line_height" in codes
    assert "vh_mobile_trap" in codes
    assert "mixed_spacing_units" in codes
    assert "subpixel_px" in codes
    assert report["score"] < 60


def test_audit_clean_css_scores_100() -> None:
    report = audit_css_units(CLEAN_CSS)
    assert report["score"] == 100
    assert report["findings"] == []


def test_convert_px_to_rem_respects_targets() -> None:
    res = convert_px_to_rem("p { font-size: 16px; padding: 8px 24px; border-width: 1px; }", base_px=16.0)
    assert res["converted_count"] == 3
    assert "font-size: 1rem;" in res["patched_css"]
    assert "padding: 0.5rem 1.5rem;" in res["patched_css"]
    assert "border-width: 1px;" in res["patched_css"]


def test_patch_vh_to_dvh_idempotent() -> None:
    src = ".hero {\n  min-height: 100vh;\n}"
    first = patch_vh_to_dvh(src)
    assert first["patched_count"] == 1
    assert "min-height: 100dvh;" in first["patched_css"]
    second = patch_vh_to_dvh(first["patched_css"])
    assert second["patched_count"] == 0


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("summarize_unit_usage", {"css": CLEAN_CSS})
    assert res["units"]["dvh"] == 1
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "audit_css_units", "--args", json.dumps({"css": CLEAN_CSS})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["score"] == 100


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        audit_css_units("   ")
    with pytest.raises(ValueError):
        convert_px_to_rem(CLEAN_CSS, base_px=0)
    with pytest.raises(ValueError):
        patch_vh_to_dvh("")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
