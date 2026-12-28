"""Unit tests for superai-font-pair-advisor."""

from __future__ import annotations

import json

import pytest

from src.font_pair_advisor import (
    PLUGIN_ID,
    export_typography_css,
    generate_type_scale,
    handle_tool_call,
    main,
    recommend_pairing,
    score_readability,
)


def test_recommend_pairing_contains_cjk_fallbacks() -> None:
    rec = recommend_pairing("editorial")
    assert rec["tone"] == "editorial"
    assert "Noto Serif SC" in rec["pairing"]["heading_stack"]
    assert rec["pairing"]["recommended_ratio"] == "perfect_fourth"


def test_recommend_pairing_invalid_tone() -> None:
    with pytest.raises(ValueError):
        recommend_pairing("comic_party")


def test_generate_type_scale_monotonic_and_clamp() -> None:
    scale = generate_type_scale(base_px=16.0, ratio="golden_ratio", steps_down=1, steps_up=4, fluid=True)
    assert scale["ratio"] == pytest.approx(1.618, abs=1e-3)
    sizes = [step["px"] for step in scale["steps"]]
    assert sizes == sorted(sizes)
    base_step = next(step for step in scale["steps"] if step["step"] == 0)
    assert base_step["px"] == 16.0
    assert base_step["clamp"].startswith("clamp(")


def test_generate_type_scale_numeric_ratio_and_errors() -> None:
    scale = generate_type_scale(base_px=15.0, ratio="1.3", fluid=False)
    assert scale["ratio_name"] == "custom"
    assert "clamp" not in scale["steps"][0]

    with pytest.raises(ValueError):
        generate_type_scale(base_px=8.0)
    with pytest.raises(ValueError):
        generate_type_scale(ratio="9.5")


def test_score_readability_optimal_vs_poor() -> None:
    good = score_readability(font_size_px=16.0, line_height=1.65, container_width_px=560.0, script="mixed")
    assert good["score"] == 100
    assert good["grade"] == "A"
    assert good["hints"] == []

    wide_tight = score_readability(font_size_px=12.0, line_height=1.1, container_width_px=1200.0, script="latin")
    assert wide_tight["score"] < 60
    assert wide_tight["grade"] == "D"
    assert len(wide_tight["hints"]) >= 3


def test_score_readability_cjk_narrow_measure() -> None:
    narrow = score_readability(font_size_px=16.0, line_height=1.75, container_width_px=240.0, script="cjk")
    assert narrow["estimated_cpl"] == pytest.approx(15.0, abs=0.2)
    assert narrow["score"] < 90
    assert any("narrow" in h for h in narrow["hints"])


def test_export_typography_css_output() -> None:
    out = export_typography_css(tone="technical_docs", base_px=16.0, fluid=True, prefix="doc")
    css = out["css"]
    assert "--doc-font-heading:" in css
    assert "--doc-size-base: clamp(" in css
    assert "text-wrap: balance;" in css


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("score_readability", {
        "font_size_px": 16,
        "line_height": 1.6,
        "container_width_px": 560,
        "script": "latin",
    })
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("missing", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
