"""Unit tests for superai-design-grid-calc."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_spacing_scale,
    compute_grid_matrix,
    emit_grid_css,
    generate_fluid_clamp,
    handle_tool_call,
)
from src.design_grid_calc import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-design-grid-calc"
    assert [t["name"] for t in TOOL_SPEC] == [
        "compute_grid_matrix",
        "generate_fluid_clamp",
        "build_spacing_scale",
        "emit_grid_css",
    ]


def test_compute_grid_matrix_defaults_and_override() -> None:
    res = compute_grid_matrix()
    assert res["breakpoint_count"] == 6
    lg = [r for r in res["matrix"] if r["name"] == "lg"][0]
    assert lg["columns"] == 12
    assert lg["total_gutter_px"] == 264.0
    assert lg["content_width_px"] == 960.0
    assert lg["column_width_px"] == 58.0
    assert lg["spans_px"]["span_12"] == 960.0

    over = compute_grid_matrix(columns=8, gutter=16, margin=24)
    assert all(r["columns"] == 8 for r in over["matrix"])


def test_compute_grid_matrix_validation_errors() -> None:
    with pytest.raises(ValueError, match="margins exceed"):
        compute_grid_matrix(breakpoints=[{"name": "bad", "viewport": 300, "columns": 4, "gutter": 16, "margin": 200}])
    with pytest.raises(ValueError, match="gutters exceed"):
        compute_grid_matrix(breakpoints=[{"name": "bad", "viewport": 400, "columns": 12, "gutter": 50, "margin": 16}])


def test_generate_fluid_clamp_interpolation() -> None:
    res = generate_fluid_clamp({"h1": [32, 64], "pad": [16, 32]}, min_vw=400, max_vw=1200, root_px=16)
    h1 = res["tokens"]["h1"]
    assert h1["clamp"].startswith("clamp(2rem, ")
    assert h1["clamp"].endswith(", 4rem)")
    assert h1["samples_px"]["400px"] == 32.0
    assert h1["samples_px"]["800px"] == 48.0
    assert h1["samples_px"]["1200px"] == 64.0
    assert "--pad:" in res["css"]


def test_generate_fluid_clamp_errors() -> None:
    with pytest.raises(ValueError, match="max_vw"):
        generate_fluid_clamp({"a": [12, 16]}, min_vw=1000, max_vw=500)
    with pytest.raises(ValueError, match="pair"):
        generate_fluid_clamp({"a": [12]})


def test_build_spacing_scale_and_off_grid_audit() -> None:
    res = build_spacing_scale(base_px=8, audit_values=[8, 14, 24, 30])
    assert res["token_count"] == 13
    assert res["audit"]["off_grid_count"] == 2
    items = {item["input_px"]: item for item in res["audit"]["items"]}
    assert items[8.0]["on_grid"] is True
    assert items[14.0]["snapped_px"] == 16.0
    assert items[14.0]["tailwind"] == "4"
    assert "--space-2: 0.5rem;" in res["css"]
    assert "--space-4: 1rem;" in res["css"]


def test_emit_grid_css_and_tailwind() -> None:
    res = emit_grid_css(prefix="app", columns=12, gutter=24, margin=32, max_content=1200)
    assert ".app-container" in res["css"]
    assert ".app-grid" in res["css"]
    assert ".app-span-6" in res["css"]
    assert "@media (min-width: 1024px)" in res["css"]
    assert "lg:grid-cols-12" in res["tailwind_classes"]
    assert "gap-6" in res["tailwind_classes"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("build_spacing_scale", {"base_px": 4, "audit_values": [12]})
    assert res["base_px"] == 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="Missing required"):
        handle_tool_call("generate_fluid_clamp", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
