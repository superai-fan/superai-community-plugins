"""Unit tests for superai-state-badge-kit."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    render_kpi_delta_pill,
    render_progress_stepper,
    render_status_badge,
    verify_badge_contrast,
)
from src.state_badge_kit import _TONE_PALETTES, main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-state-badge-kit"
    assert [t["name"] for t in TOOL_SPEC] == [
        "render_status_badge",
        "render_kpi_delta_pill",
        "render_progress_stepper",
        "verify_badge_contrast",
    ]


def test_all_builtin_tone_palettes_pass_wcag_aa() -> None:
    for tone, variants in _TONE_PALETTES.items():
        for variant, (fg, bg, _) in variants.items():
            res = verify_badge_contrast(fg, bg)
            assert res["passes_aa"] is True, f"{tone}/{variant} contrast {res['contrast_ratio']}"


def test_render_status_badge_escaped_and_zero_cdn() -> None:
    res = render_status_badge("<OK>", tone="success", variant="soft")
    assert "&lt;OK&gt;" in res["html"]
    assert "✓" in res["svg"]
    assert "https://" not in res["svg"]
    assert "http://" not in res["svg"]


def test_render_kpi_delta_pill_polarity() -> None:
    lat = render_kpi_delta_pill(180, 240, label="Latency", polarity="lower_is_better")
    assert lat["direction"] == "down"
    assert lat["tone"] == "success"
    assert lat["delta_pct"] == -25.0

    rev = render_kpi_delta_pill(120, 100, label="Revenue", polarity="higher_is_better")
    assert rev["direction"] == "up"
    assert rev["tone"] == "success"

    flat = render_kpi_delta_pill(50, 50)
    assert flat["direction"] == "flat"
    assert flat["tone"] == "neutral"


def test_render_progress_stepper_html_and_svg() -> None:
    html_res = render_progress_stepper(["Draft", "Review", "Live"], current_index=1, fmt="html")
    assert 'aria-current="step"' in html_res["markup"]
    assert 'data-state="complete"' in html_res["markup"]

    svg_res = render_progress_stepper(["Draft", "Review", "Live"], current_index=2, fmt="svg")
    assert "<svg " in svg_res["markup"]
    assert "step 3 of 3" in svg_res["markup"]


def test_verify_badge_contrast_failure_suggests_fix() -> None:
    res = verify_badge_contrast("#94a3b8", "#f1f5f9")
    assert res["passes_aa"] is False
    assert res["suggested_fg"] == "#0f172a"


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unsupported tone"):
        render_status_badge("Hi", tone="rainbow")
    with pytest.raises(ValueError, match="non-empty"):
        render_progress_stepper([])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("render_status_badge", {"label": "Live", "tone": "info"})
    assert res["contrast"]["passes_aa"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
