"""Unit tests for superai-gradient-mesh-svg."""

from __future__ import annotations

import json

import pytest

from src.gradient_mesh_svg import (
    PLUGIN_ID,
    audit_gradient_overlay,
    generate_mesh_svg,
    generate_oklch_gradient,
    handle_tool_call,
    list_gradient_presets,
    main,
)


def test_generate_oklch_gradient_linear_and_radial() -> None:
    lin = generate_oklch_gradient(["#2563eb", "#10b981"], steps=5, kind="linear", angle_deg=120)
    assert lin["step_count"] == 5
    assert lin["stops"][0]["hex"] == "#2563eb"
    assert lin["stops"][-1]["hex"] == "#10b981"
    assert "in oklch shorter hue" in lin["oklch_css"]
    assert "background-image:" in lin["css"]

    rad = generate_oklch_gradient(["#f97316", "#6366f1"], steps=4, kind="radial", hue_mode="longer")
    assert rad["oklch_css"].startswith("radial-gradient(")
    assert "longer hue" in rad["oklch_css"]


def test_generate_oklch_gradient_handles_neutral_stop() -> None:
    res = generate_oklch_gradient(["#ffffff", "#2563eb"], steps=5)
    assert res["stops"][0]["hex"] == "#ffffff"
    assert res["stops"][-1]["hex"] == "#2563eb"


def test_generate_mesh_svg_is_deterministic() -> None:
    a = generate_mesh_svg(["#0f172a", "#2563eb", "#06b6d4"], width=800, height=450, seed=7)
    b = generate_mesh_svg(["#0f172a", "#2563eb", "#06b6d4"], width=800, height=450, seed=7)
    c = generate_mesh_svg(["#0f172a", "#2563eb", "#06b6d4"], width=800, height=450, seed=8)
    assert a["svg"] == b["svg"]
    assert a["svg"] != c["svg"]
    assert 'viewBox="0 0 800 450"' in a["svg"]


def test_audit_gradient_overlay_recommends_scrim() -> None:
    dark_grad = audit_gradient_overlay(["#0f172a", "#1e293b"], text_hex="#ffffff", target_ratio=4.5)
    assert dark_grad["passes_without_scrim"] is True
    assert dark_grad["recommended_scrim"]["opacity"] == 0.0

    mixed_grad = audit_gradient_overlay(["#0f172a", "#f8fafc"], text_hex="#ffffff", target_ratio=4.5)
    assert mixed_grad["passes_without_scrim"] is False
    assert mixed_grad["recommended_scrim"]["opacity"] > 0.3


def test_list_presets() -> None:
    presets = list_gradient_presets()
    assert "aurora" in presets["presets"]
    assert "sunset_silk" in presets["presets"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        generate_oklch_gradient(["#fff"])
    with pytest.raises(ValueError):
        generate_oklch_gradient(["#000", "#fff"], steps=2)
    with pytest.raises(ValueError):
        generate_mesh_svg(["#000", "#fff"], width=50)
    with pytest.raises(ValueError):
        audit_gradient_overlay([])


def test_mesh_svg_has_no_external_urls() -> None:
    svg = generate_mesh_svg(["#111827", "#3b82f6"])["svg"]
    assert "cdn." not in svg
    assert "<script" not in svg.lower()


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("generate_oklch_gradient", {"stops": ["#0ea5e9", "#6366f1"], "steps": 4})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
