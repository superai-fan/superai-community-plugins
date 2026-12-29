"""Unit tests for theme-print-qa."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_print_css,
    check_ink_efficiency,
    extract_print_rules,
    generate_print_patch,
    handle_tool_call,
    main,
)


BAD_PRINT_CSS = """
@media print {
  body {
    background: #111827;
    font-size: 10px;
  }
  .card {
    background-color: #94a3b8;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.4);
  }
}
"""

GOOD_PRINT_CSS = """
@page {
  size: A4;
  margin: 15mm;
}
@media print {
  body {
    background: #ffffff;
    color: #111827;
    font-size: 10.5pt;
  }
  h1, h2 {
    break-after: avoid;
  }
  pre, table, .card {
    break-inside: avoid;
  }
  a[href]::after {
    content: " (" attr(href) ")";
  }
}
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-theme-print-qa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_print_css",
        "extract_print_rules",
        "check_ink_efficiency",
        "generate_print_patch",
    }


def test_extract_print_rules_and_page_rule() -> None:
    extracted = extract_print_rules("/* @media print { .x { color: red; } } */\n" + GOOD_PRINT_CSS)
    assert extracted["has_print_media"] is True
    assert extracted["has_page_rule"] is True
    assert extracted["print_rule_count"] == 4
    assert extracted["page_rule_count"] == 1


def test_audit_print_css_flags_ink_shadow_font_and_guards() -> None:
    report = audit_print_css(BAD_PRINT_CSS)
    codes = {f["code"] for f in report["findings"]}
    assert report["passed"] is False
    assert "dark_print_background" in codes
    assert "tinted_print_background" in codes
    assert "print_shadow_waste" in codes
    assert "tiny_print_font" in codes
    assert "missing_break_inside" in codes
    assert "missing_heading_break_after" in codes
    assert "missing_link_url_reveal" in codes
    assert "missing_page_rule" in codes


def test_audit_clean_print_css_scores_100() -> None:
    report = audit_print_css(GOOD_PRINT_CSS)
    assert report["passed"] is True
    assert report["score"] == 100
    assert report["findings"] == []


def test_check_ink_efficiency_heavy_vs_clean() -> None:
    heavy = check_ink_efficiency(BAD_PRINT_CSS, assume_print=False)
    assert heavy["rating"] == "heavy"
    assert heavy["heavy_background_count"] == 2
    clean = check_ink_efficiency(GOOD_PRINT_CSS, assume_print=False)
    assert clean["rating"] == "excellent"
    assert clean["avg_ink_density"] == 0.0


def test_generate_print_patch_passes_own_audit() -> None:
    patch = generate_print_patch(page_size="Letter", margin="12mm", font_size_pt=10.5)
    assert "@page" in patch["css"]
    assert "Letter" in patch["css"]
    assert "attr(href)" in patch["css"]
    audit = audit_print_css(patch["css"], min_font_pt=8.0)
    assert audit["passed"] is True
    assert audit["summary"]["errors"] == 0


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("check_ink_efficiency", {"css": GOOD_PRINT_CSS, "assume_print": False})
    assert res["rating"] == "excellent"
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "audit_print_css", "--args", json.dumps({"css": GOOD_PRINT_CSS})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["passed"] is True


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        extract_print_rules("   ")
    with pytest.raises(ValueError):
        audit_print_css("@media print { body { color: black;")
    with pytest.raises(ValueError):
        audit_print_css(GOOD_PRINT_CSS, min_font_pt=0)
    with pytest.raises(ValueError):
        generate_print_patch(font_size_pt=4.0)
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
