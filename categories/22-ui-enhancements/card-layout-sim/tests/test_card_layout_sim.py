"""Unit tests for superai-card-layout-sim."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_card_layouts,
    handle_tool_call,
    pack_equal_height_rows,
    pack_masonry_columns,
    render_layout_comparison_svg,
)
from src.card_layout_sim import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-card-layout-sim"
    assert [t["name"] for t in TOOL_SPEC] == [
        "pack_masonry_columns",
        "pack_equal_height_rows",
        "compare_card_layouts",
        "render_layout_comparison_svg",
    ]


def test_pack_masonry_columns() -> None:
    res = pack_masonry_columns([180, 260, 120, 240, 140, 200], columns=3, gap_px=16)
    assert res["card_count"] == 6
    assert res["placements"][3]["column"] == 2
    assert res["total_height_px"] > 0


def test_pack_equal_height_rows() -> None:
    res = pack_equal_height_rows([100, 300, 100, 200, 200, 200], columns=3, gap_px=16)
    assert res["total_height_px"] == 516.0
    assert res["dead_space_pct"] > 20.0


def test_compare_card_layouts_skewed_vs_uniform() -> None:
    skewed = compare_card_layouts([120, 380, 130, 360, 110, 340], columns=3)
    assert skewed["recommended"] == "masonry"
    assert skewed["height_saved_by_masonry_px"] > 0

    uniform = compare_card_layouts([200, 210, 205, 195, 200, 208], columns=3)
    assert uniform["recommended"] == "equal_height_rows"


def test_render_layout_comparison_svg_zero_cdn() -> None:
    res = render_layout_comparison_svg([140, 260, 180, 220], columns=2)
    assert "<svg " in res["svg"]
    assert "Masonry" in res["svg"]
    assert "Equal Rows" in res["svg"]
    assert "https://" not in res["svg"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        pack_masonry_columns([])
    with pytest.raises(ValueError, match="positive"):
        pack_equal_height_rows([100, -10])
    with pytest.raises(ValueError, match="columns"):
        pack_masonry_columns([100], columns=0)


def test_above_fold_count() -> None:
    res = pack_masonry_columns([200, 200, 200, 200], columns=2, gap_px=16, fold_height_px=250)
    assert res["above_fold_count"] == 4


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("compare_card_layouts", {"heights": [150, 150, 150]})
    assert res["recommended"] == "equal_height_rows"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
