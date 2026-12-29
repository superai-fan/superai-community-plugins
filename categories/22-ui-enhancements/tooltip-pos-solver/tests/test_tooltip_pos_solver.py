"""Unit tests for superai-tooltip-pos-solver."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_tooltip_collisions,
    evaluate_all_placements,
    handle_tool_call,
    render_placement_svg,
    solve_popover_position,
)
from src.tooltip_pos_solver import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-tooltip-pos-solver"
    assert [t["name"] for t in TOOL_SPEC] == [
        "solve_popover_position",
        "evaluate_all_placements",
        "check_tooltip_collisions",
        "render_placement_svg",
    ]


def test_solve_popover_flip_from_top_to_bottom() -> None:
    res = solve_popover_position(
        anchor={"x": 200, "y": 10, "width": 80, "height": 32},
        popover={"width": 160, "height": 80},
        viewport={"width": 640, "height": 480},
        placement="top",
    )
    assert res["flipped"] is True
    assert res["placement"] == "bottom"
    assert res["fits_viewport"] is True
    assert res["y"] == 50.0


def test_solve_popover_shift_clamp_on_edge() -> None:
    res = solve_popover_position(
        anchor={"x": 4, "y": 150, "width": 40, "height": 30},
        popover={"width": 200, "height": 80},
        viewport={"width": 400, "height": 300},
        placement="bottom",
        padding_px=8,
    )
    assert res["shifted"] is True
    assert res["x"] == 8.0
    assert res["fits_viewport"] is True


def test_solve_popover_invalid_placement() -> None:
    with pytest.raises(ValueError, match="Unsupported placement"):
        solve_popover_position(
            anchor={"x": 0, "y": 0, "width": 10, "height": 10},
            popover={"width": 10, "height": 10},
            viewport={"width": 100, "height": 100},
            placement="diagonal",
        )


def test_evaluate_all_placements_ranks_twelve() -> None:
    res = evaluate_all_placements(
        anchor={"x": 20, "y": 20, "width": 60, "height": 30},
        popover={"width": 160, "height": 80},
        viewport={"width": 500, "height": 400},
    )
    assert len(res["candidates"]) == 12
    assert res["candidates"][0]["fits_viewport"] is True
    assert res["candidates"][0]["flipped"] is False


def test_check_tooltip_collisions() -> None:
    res = check_tooltip_collisions(
        rects=[
            {"id": "a", "x": 10, "y": 10, "width": 120, "height": 60},
            {"id": "b", "x": 100, "y": 50, "width": 120, "height": 60},
            {"id": "c", "x": 350, "y": 10, "width": 100, "height": 40},
        ],
        viewport={"width": 400, "height": 300},
    )
    assert res["collision_free"] is False
    assert res["overlap_count"] == 1
    assert res["clipped_count"] == 1


def test_render_placement_svg_zero_cdn() -> None:
    res = render_placement_svg(
        anchor={"x": 180, "y": 120, "width": 80, "height": 32},
        popover={"width": 160, "height": 70},
        viewport={"width": 480, "height": 300},
        placement="bottom",
    )
    assert "<svg " in res["svg"]
    assert "https://" not in res["svg"]
    assert "http://" not in res["svg"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call(
        "solve_popover_position",
        {"anchor": {"x": 200, "y": 200, "width": 60, "height": 30}, "popover": {"width": 100, "height": 50}, "viewport": {"width": 600, "height": 500}},
    )
    assert res["fits_viewport"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
