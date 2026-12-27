"""Unit tests for superai-colorblind-sim-lab."""

from __future__ import annotations

import json

import pytest

from src.colorblind_sim_lab import (
    PLUGIN_ID,
    audit_palette_cvd,
    delta_e_76,
    handle_tool_call,
    main,
    safe_palette_presets,
    simulate_color,
    suggest_cvd_fixes,
)


def test_simulate_color_neutrals_and_zero_severity() -> None:
    same = simulate_color("#e11d48", cvd_type="all", severity=0.0)
    for info in same["simulations"].values():
        assert info["hex"] == "#e11d48"

    gray = simulate_color("#808080", cvd_type="achromatopsia", severity=1.0)
    assert gray["simulations"]["achromatopsia"]["delta_e_from_source"] < 1.0


def test_simulate_color_red_green_shifts() -> None:
    red = simulate_color("#e11d48", cvd_type="deuteranopia", severity=1.0)
    assert red["simulations"]["deuteranopia"]["hex"] != "#e11d48"
    assert red["simulations"]["deuteranopia"]["delta_e_from_source"] > 10.0


def test_delta_e_identity_and_extremes() -> None:
    assert delta_e_76("#2563eb", "#2563eb") == pytest.approx(0.0, abs=1e-6)
    assert delta_e_76("#000000", "#ffffff") == pytest.approx(100.0, abs=0.5)


def test_audit_palette_cvd_flags_red_green_collision() -> None:
    res = audit_palette_cvd(["#d94646", "#58a54c", "#2563eb"], min_delta_e=18.0, severity=1.0)
    assert res["confusing_pair_count"] >= 1
    assert any(p["cvd_type"] in ("protanopia", "deuteranopia") for p in res["confusing_pairs"])


def test_suggest_cvd_fixes_improves_separation() -> None:
    colliding = ["#d94646", "#58a54c", "#2563eb"]
    fixed = suggest_cvd_fixes(colliding, min_delta_e=18.0)
    assert fixed["improved"] is True
    assert fixed["after_worst_delta_e"] > fixed["before_worst_delta_e"]
    assert len(fixed["changes"]) >= 1


def test_safe_palette_presets_and_invalid_inputs() -> None:
    preset = safe_palette_presets("okabe_ito")
    assert len(preset["colors"]) == 8
    assert preset["worst_cvd_delta_e"] >= 10.0

    with pytest.raises(ValueError):
        safe_palette_presets("unknown")
    with pytest.raises(ValueError):
        simulate_color("#fff", severity=1.5)
    with pytest.raises(ValueError):
        audit_palette_cvd(["#fff"])


def test_audit_include_achromatopsia() -> None:
    res = audit_palette_cvd(["#2563eb", "#dc2626"], include_achromatopsia=True)
    assert "achromatopsia" in res["by_cvd_type"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("simulate_color", {"hex": "#22c55e", "cvd_type": "protanopia"})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
