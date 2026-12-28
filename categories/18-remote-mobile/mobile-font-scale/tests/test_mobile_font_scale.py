"""Unit tests for mobile-font-scale."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_font_scale_matrix,
    compute_text_wrap_metrics,
    handle_tool_call,
    main,
    render_font_scale_report_md,
    suggest_container_bounds,
)


def test_compute_text_wrap_metrics_cjk_and_latin() -> None:
    small = compute_text_wrap_metrics("立即确认订单提交", base_font_pt=16, container_width_pt=144, scale_factor=1.0)
    large = compute_text_wrap_metrics("立即确认订单提交", base_font_pt=16, container_width_pt=144, scale_factor=2.0)
    assert small["plugin_id"] == PLUGIN_ID
    assert small["wrapped_lines"] == 1
    assert large["wrapped_lines"] >= 2
    assert large["required_height_pt"] > small["required_height_pt"]


def test_suggest_container_bounds_flexible() -> None:
    res = suggest_container_bounds("Proceed to payment", base_font_pt=15, container_width_pt=120, target_scale=2.0)
    assert res["use_flexible_height"] is True
    assert res["recommended_max_lines"] >= 2
    assert res["recommended_min_height_pt"] > 60


def test_audit_font_scale_matrix_pass_flexible() -> None:
    comps = [
        {
            "id": "subtitle",
            "text": "Saved offline",
            "base_font_pt": 14,
            "container_width_pt": 280,
            "container_height_pt": 80,
            "fixed_height": False,
            "max_lines": 0,
            "allows_scaling": True,
        }
    ]
    res = audit_font_scale_matrix(comps)
    assert res["status"] == "pass"
    assert res["findings"] == []


def test_audit_font_scale_matrix_flags_fixed_height_clipping_and_disabled() -> None:
    comps = [
        {
            "id": "cta-btn",
            "text": "Confirm and submit order now",
            "base_font_pt": 16,
            "container_width_pt": 140,
            "container_height_pt": 40,
            "fixed_height": True,
            "max_lines": 1,
            "allows_scaling": True,
        },
        {
            "id": "locked-label",
            "text": "Title",
            "base_font_pt": 14,
            "container_width_pt": 120,
            "allows_scaling": False,
        },
    ]
    res = audit_font_scale_matrix(comps, scales=[1.0, 1.5, 2.0])
    assert res["status"] == "fail"
    codes = {f["code"] for f in res["findings"]}
    assert {"FSC-001", "FSC-002", "FSC-003"}.issubset(codes)


def test_single_token_overflow_flagged() -> None:
    res = compute_text_wrap_metrics("SUPERLONGUNBREAKABLETOKEN", base_font_pt=16, container_width_pt=100, scale_factor=1.5)
    assert res["single_token_overflow"] is True


def test_render_font_scale_report_md_table() -> None:
    out = render_font_scale_report_md(
        [{"id": "hdr", "text": "Hello", "base_font_pt": 16, "container_width_pt": 200}],
        scales=[1.0, 2.0],
    )
    assert "# Mobile Font-Scale Accessibility Matrix" in out["markdown_report"]
    assert "| hdr | ok | ok |" in out["markdown_report"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        compute_text_wrap_metrics("hi", base_font_pt=0, container_width_pt=100)
    with pytest.raises(ValueError):
        audit_font_scale_matrix([{"text": "missing id"}])


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})
    out = handle_tool_call("suggest_container_bounds", {"text": "Save", "base_font_pt": 14, "container_width_pt": 120})
    assert out["use_flexible_height"] is True

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
