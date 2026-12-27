"""Unit tests for css-dark-audit."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_dark_css,
    check_contrast_pair,
    extract_dark_blocks,
    handle_tool_call,
    main,
    suggest_dark_fixes,
)


SAMPLE_BAD_CSS = """
.card {
  background: #ffffff;
  color: #111827;
}
[data-theme="dark"] .card {
  background-color: #fff;
  color: #000000;
  border: 1px solid #000;
}
@media (prefers-color-scheme: dark) {
  .panel {
    background: rgb(248, 248, 255);
    color: #334155;
    border-color: #1e293b;
  }
}
"""

SAMPLE_GOOD_CSS = """
[data-theme="dark"] {
  color-scheme: dark;
  background-color: #0f172a;
  color: #e2e8f0;
  border-color: #64748b;
}
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-css-dark-audit"
    names = [item["name"] for item in TOOL_SPEC]
    assert set(names) == {
        "audit_dark_css",
        "extract_dark_blocks",
        "check_contrast_pair",
        "suggest_dark_fixes",
    }


def test_extract_dark_blocks_handles_comments_and_media() -> None:
    css = "/* .dark { color: red; } */\n" + SAMPLE_BAD_CSS
    result = extract_dark_blocks(css)
    assert result["dark_block_count"] == 2
    assert result["has_color_scheme_dark"] is False
    selectors = [b["selector"] for b in result["blocks"]]
    assert '[data-theme="dark"] .card' in selectors
    assert ".panel" in selectors


def test_audit_detects_pure_white_black_and_missing_color_scheme() -> None:
    report = audit_dark_css(SAMPLE_BAD_CSS)
    codes = {f["code"] for f in report["findings"]}
    assert "missing_color_scheme" in codes
    assert "pure_white_bg" in codes
    assert "near_white_bg" in codes
    assert "pure_black_text" in codes
    assert "pure_black_border" in codes
    assert report["passed"] is False
    assert report["score"] < 50


def test_audit_clean_dark_css_passes() -> None:
    report = audit_dark_css(SAMPLE_GOOD_CSS)
    assert report["passed"] is True
    assert report["has_color_scheme_dark"] is True
    assert report["summary"]["errors"] == 0
    assert report["score"] == 100


def test_check_contrast_pair_text_and_border() -> None:
    high = check_contrast_pair("#e2e8f0", "#0f172a")
    assert high["ratio"] > 12.0
    assert high["passes_aaa_normal"] is True
    border_ok = check_contrast_pair("#64748b", "#0f172a", is_border=True)
    assert border_ok["passes_target"] is True
    assert border_ok["required_ratio"] == 3.0
    border_low = check_contrast_pair("#1e293b", "#0f172a", is_border=True)
    assert border_low["passes_target"] is False


def test_suggest_dark_fixes_replaces_traps_and_injects_scheme() -> None:
    fixed = suggest_dark_fixes(SAMPLE_BAD_CSS)
    assert fixed["replacement_count"] >= 4
    patched = fixed["patched_css"]
    assert "color-scheme: dark;" in patched
    assert "#111827" in patched
    assert "#e5e7eb" in patched
    assert "#4b5563" in patched


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("check_contrast_pair", {"foreground": "white", "background": "black"})
    assert res["ratio"] == 21.0
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "audit_dark_css", "--args", json.dumps({"css": SAMPLE_GOOD_CSS})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["passed"] is True


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        extract_dark_blocks("   ")
    with pytest.raises(ValueError):
        extract_dark_blocks(".dark { background: #111;")
    with pytest.raises(ValueError):
        check_contrast_pair("not-a-color", "#0f172a")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
    with pytest.raises(ValueError):
        suggest_dark_fixes(SAMPLE_GOOD_CSS, surface_hex="badhex")
