"""Unit tests for battleship-grid."""

import pytest

from src.battleship_grid import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_heatmap,
    handle_tool_call,
    render_heatmap_svg,
    resolve_shots,
    validate_fleet,
)


def _standard_ships() -> list[dict]:
    return [
        {"name": "carrier", "start": "A1", "orientation": "H", "length": 5},
        {"name": "battleship", "start": "C2", "orientation": "H", "length": 4},
        {"name": "cruiser", "start": "E3", "orientation": "V", "length": 3},
        {"name": "submarine", "start": "E6", "orientation": "V", "length": 3},
        {"name": "destroyer", "start": "I8", "orientation": "H", "length": 2},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-battleship-grid"
    assert {t["name"] for t in TOOL_SPEC} == {
        "validate_fleet",
        "resolve_shots",
        "compute_heatmap",
        "render_heatmap_svg",
    }


def test_validate_standard_fleet_valid() -> None:
    res = validate_fleet(_standard_ships(), allow_touching=False, require_standard_fleet=True)
    assert res["valid"] is True
    assert res["occupied_cells"] == 17
    assert res["issues"] == []


def test_validate_fleet_catches_overlap_bounds_and_touching() -> None:
    bad = [
        {"name": "s1", "start": "A1", "orientation": "H", "length": 3},
        {"name": "s2", "start": "A3", "orientation": "V", "length": 3},
        {"name": "s3", "start": "J9", "orientation": "H", "length": 3},
    ]
    res = validate_fleet(bad, allow_touching=False, require_standard_fleet=True)
    assert res["valid"] is False
    assert any("Overlap" in msg for msg in res["issues"])
    assert any("outside" in msg for msg in res["issues"])
    assert any("Non-standard" in msg for msg in res["issues"])


def test_resolve_shots_sinks_and_accuracy() -> None:
    mini = [{"name": "destroyer", "start": "B2", "orientation": "H", "length": 2}]
    res = resolve_shots(mini, ["A1", "B2", "B2", "B3"])
    assert res["hits"] == 2
    assert res["misses"] == 1
    assert res["sunk_ships"] == ["destroyer"]
    assert res["game_over"] is True
    assert res["accuracy"] == round(2 / 3, 4)


def test_compute_heatmap_hunt_mode_prefers_center() -> None:
    res = compute_heatmap()
    assert res["mode"] == "hunt"
    assert res["best_target"] in {"E5", "E6", "F5", "F6"}


def test_compute_heatmap_target_mode_follows_hit_line() -> None:
    res = compute_heatmap(hits=["E5", "E6"], misses=["D5", "F5"])
    assert res["mode"] == "target"
    top_coords = {t["coord"] for t in res["top_targets"][:2]}
    assert "E4" in top_coords or "E7" in top_coords


def test_render_heatmap_svg_zero_cdn() -> None:
    out = render_heatmap_svg(hits=["E5", "E6"], misses=["D5"], sunk_cells=["A1", "A2"])
    svg = out["svg"]
    assert svg.startswith("<svg") and 'xmlns="http://www.w3.org/2000/svg"' in svg
    assert "<script" not in svg.lower() and "cdn." not in svg.lower()
    assert out["max_score"] > 0


def test_dispatch_and_validation_errors() -> None:
    out = handle_tool_call("compute_heatmap", {"top_k": 3})
    assert len(out["top_targets"]) == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Invalid coordinate"):
        compute_heatmap(hits=["Z9"])
