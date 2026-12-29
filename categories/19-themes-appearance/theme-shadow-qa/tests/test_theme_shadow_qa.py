"""Unit tests for theme-shadow-qa."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_elevation_theme,
    check_surface_separation,
    handle_tool_call,
    main,
    parse_shadow_layers,
    recommend_dark_elevation,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-theme-shadow-qa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_elevation_theme",
        "check_surface_separation",
        "parse_shadow_layers",
        "recommend_dark_elevation",
    }


def test_parse_shadow_layers_multi_and_none() -> None:
    none_res = parse_shadow_layers("none")
    assert none_res["is_none"] is True
    assert none_res["layer_count"] == 0
    multi = parse_shadow_layers("0 1px 0 rgba(255, 255, 255, 0.08) inset, 0 8px 24px rgba(0, 0, 0, 0.35)")
    assert multi["layer_count"] == 2
    assert multi["layers"][0]["inset"] is True
    assert multi["layers"][1]["blur"] == 24.0
    assert multi["layers"][1]["alpha"] == 0.35


def test_check_surface_separation_grades() -> None:
    clear = check_surface_separation("#1e293b", "#0f172a", mode="dark")
    assert clear["clarity"] in {"clear", "subtle"}
    assert clear["contrast_ratio"] > 1.1
    flat = check_surface_separation("#0f172a", "#0f172a", mode="dark")
    assert flat["clarity"] == "flat"
    assert flat["contrast_ratio"] == 1.0


def test_audit_elevation_theme_dark_invisible_shadow() -> None:
    bad = audit_elevation_theme(
        [{"name": "card", "surface": "#0f172a", "shadow": "0 8px 24px rgba(0, 0, 0, 0.5)"}],
        mode="dark",
        parent_bg="#0f172a",
    )
    assert bad["passed"] is False
    assert any(f["code"] == "invisible_dark_shadow" for f in bad["findings"])


def test_audit_elevation_theme_light_harsh_shadow() -> None:
    bad = audit_elevation_theme(
        [{"name": "modal", "surface": "#ffffff", "shadow": "0 12px 30px rgba(0, 0, 0, 0.65)"}],
        mode="light",
        parent_bg="#f8fafc",
    )
    assert any(f["code"] == "harsh_light_shadow" for f in bad["findings"])


def test_recommend_dark_elevation_passes_own_audit() -> None:
    rec = recommend_dark_elevation(base_hex="#0f172a", levels=4)
    assert rec["level_count"] == 4
    audit = audit_elevation_theme(rec["levels"], mode="dark", parent_bg="#0f172a")
    assert audit["passed"] is True
    assert audit["score"] == 100


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("parse_shadow_layers", {"shadow": "0 4px 12px rgba(0, 0, 0, 0.2)"})
    assert res["layer_count"] == 1
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "recommend_dark_elevation", "--args", '{"levels": 3}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["level_count"] == 3


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        audit_elevation_theme([], mode="dark")
    with pytest.raises(ValueError):
        audit_elevation_theme([{"name": "a"}], mode="sepia")
    with pytest.raises(ValueError):
        check_surface_separation("bad", "#0f172a")
    with pytest.raises(ValueError):
        recommend_dark_elevation(levels=9)
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
