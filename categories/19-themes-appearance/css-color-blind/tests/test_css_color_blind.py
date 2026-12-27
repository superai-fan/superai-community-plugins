"""Unit tests for css-color-blind."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_css_cvd_safety,
    check_cvd_pair,
    handle_tool_call,
    main,
    simulate_cvd_color,
    suggest_cvd_semantic_palette,
)


RISKY_CSS = """
:root {
  --color-error: #dc2626;
  --color-success: #16a34a;
  --color-neutral: #64748b;
}
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-css-color-blind"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_css_cvd_safety",
        "simulate_cvd_color",
        "check_cvd_pair",
        "suggest_cvd_semantic_palette",
    }


def test_simulate_cvd_color_outputs_all_modes() -> None:
    sim = simulate_cvd_color("#dc2626")
    assert set(sim.keys()) == {"source", "protanopia", "deuteranopia", "tritanopia", "achromatopsia"}
    assert sim["source"] == "#dc2626"
    assert sim["achromatopsia"][1:3] == sim["achromatopsia"][3:5] == sim["achromatopsia"][5:7]


def test_check_cvd_pair_flags_red_green_confusion() -> None:
    rg = check_cvd_pair("#dc2626", "#16a34a", min_distance=45.0)
    assert rg["distinguishable"] is False
    assert "protanopia" in rg["failing_modes"] or "deuteranopia" in rg["failing_modes"]
    safe = check_cvd_pair("#0072b2", "#e69f00", min_distance=45.0)
    assert safe["distinguishable"] is True
    assert safe["failing_modes"] == []


def test_audit_css_cvd_safety_detects_risky_pair() -> None:
    report = audit_css_cvd_safety(RISKY_CSS)
    assert report["semantic_token_count"] == 2
    assert report["pairs_checked"] == 1
    assert report["passed"] is False
    assert report["risky_pair_count"] == 1


def test_suggest_cvd_semantic_palette_passes_audit() -> None:
    pal = suggest_cvd_semantic_palette()
    assert set(pal["palette"].keys()) == {"success", "warning", "error", "info"}
    audit = audit_css_cvd_safety(pal["css"], min_distance=30.0)
    assert audit["semantic_token_count"] == 4
    assert audit["passed"] is True


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("simulate_cvd_color", {"hex_color": "#00f"})
    assert res["source"] == "#0000ff"
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "suggest_cvd_semantic_palette", "--args", "{}"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert "success" in out["palette"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        simulate_cvd_color("not-hex")
    with pytest.raises(ValueError):
        check_cvd_pair("#fff", "#000", min_distance=0)
    with pytest.raises(ValueError):
        audit_css_cvd_safety("   ")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_cvd_pair_normal_vs_deficiency_contrast() -> None:
    bw = check_cvd_pair("#ffffff", "#000000")
    assert bw["contrast_ratio"] == 21.0
    assert bw["distinguishable"] is True
