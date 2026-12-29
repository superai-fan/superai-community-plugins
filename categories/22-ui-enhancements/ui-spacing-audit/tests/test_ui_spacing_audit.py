"""Unit tests for superai-ui-spacing-audit."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_spacing_histogram,
    handle_tool_call,
    rewrite_css_spacing,
    scan_css_spacing,
    suggest_spacing_tokens,
)
from src.ui_spacing_audit import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-ui-spacing-audit"
    assert [t["name"] for t in TOOL_SPEC] == [
        "scan_css_spacing",
        "suggest_spacing_tokens",
        "rewrite_css_spacing",
        "compute_spacing_histogram",
    ]


def test_scan_css_spacing_detects_off_grid() -> None:
    css = ".card { padding: 13px 16px; margin-top: 10px; gap: 0.5rem; }"
    res = scan_css_spacing(css, base_px=4)
    assert res["on_grid_count"] == 2
    assert res["off_grid_count"] == 2
    assert res["all_aligned"] is False


def test_scan_css_spacing_clean() -> None:
    css = ".box { padding: 16px 24px; gap: 8px; margin: 0 auto; }"
    res = scan_css_spacing(css, base_px=8)
    assert res["all_aligned"] is True
    assert res["compliance_pct"] == 100.0


def test_suggest_spacing_tokens() -> None:
    res = suggest_spacing_tokens(".a { padding: 14px; }", base_px=8)
    assert "--space-8:" in res["token_css"]
    assert res["mappings"][0]["suggested_token"] == "--space-16"


def test_rewrite_css_spacing_px_and_vars() -> None:
    px_res = rewrite_css_spacing(".a { padding: 13px 18px; }", base_px=4, use_vars=False)
    assert "12px" in px_res["rewritten_css"]
    assert "16px" in px_res["rewritten_css"]

    var_res = rewrite_css_spacing(".a { gap: 15px; }", base_px=4, use_vars=True)
    assert "var(--space-16)" in var_res["rewritten_css"]


def test_compute_spacing_histogram_near_dups() -> None:
    css = ".a { gap: 14px; } .b { gap: 16px; } .c { padding: 16px; }"
    res = compute_spacing_histogram(css)
    assert res["histogram"]["16px"] == 2
    assert [14.0, 16.0] in res["near_duplicates"]


def test_validation_error() -> None:
    with pytest.raises(ValueError, match="4 or 8"):
        scan_css_spacing(".a{gap:5px}", base_px=5)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("scan_css_spacing", {"css": ".a{gap:8px}"})
    assert res["all_aligned"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
