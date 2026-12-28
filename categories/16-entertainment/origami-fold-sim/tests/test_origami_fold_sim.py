"""Unit tests for origami-fold-sim plugin."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from src.origami_fold_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_crease_pattern,
    check_vertex_flat_fold,
    export_crease_svg,
    generate_crease_preset,
    handle_tool_call,
)


def test_vertex_kawasaki_and_maekawa_valid() -> None:
    edges = [
        {"angle_deg": 0, "type": "M"},
        {"angle_deg": 90, "type": "M"},
        {"angle_deg": 180, "type": "M"},
        {"angle_deg": 270, "type": "V"},
    ]
    res = check_vertex_flat_fold(edges)
    assert res["kawasaki_valid"] is True
    assert res["maekawa_valid"] is True
    assert res["flat_foldable"] is True
    assert res["alternating_sums_deg"] == [180.0, 180.0]


def test_vertex_fails_maekawa_when_mv_balanced() -> None:
    edges = [
        {"angle_deg": 0, "type": "M"},
        {"angle_deg": 90, "type": "V"},
        {"angle_deg": 180, "type": "M"},
        {"angle_deg": 270, "type": "V"},
    ]
    res = check_vertex_flat_fold(edges)
    assert res["kawasaki_valid"] is True
    assert res["maekawa_valid"] is False
    assert res["flat_foldable"] is False


def test_vertex_fails_kawasaki_with_skewed_angles() -> None:
    edges = [
        {"angle_deg": 0, "type": "M"},
        {"angle_deg": 60, "type": "M"},
        {"angle_deg": 180, "type": "M"},
        {"angle_deg": 270, "type": "V"},
    ]
    res = check_vertex_flat_fold(edges)
    assert res["kawasaki_valid"] is False
    assert res["flat_foldable"] is False


def test_waterbomb_and_preliminary_presets_are_flat_foldable() -> None:
    wb = generate_crease_preset("waterbomb")
    assert wb["audit"]["interior_vertex_count"] == 1
    assert wb["audit"]["all_interior_flat_foldable"] is True

    pre = generate_crease_preset("preliminary")
    assert pre["audit"]["all_interior_flat_foldable"] is True


def test_miura_ori_tessellation_all_vertices_flat_foldable() -> None:
    miura = generate_crease_preset("miura_ori", cols=4, rows=3, slant_deg=70)
    assert miura["audit"]["interior_vertex_count"] == 6
    assert miura["audit"]["all_interior_flat_foldable"] is True


def test_audit_detects_dangling_and_duplicate_edges() -> None:
    verts = [{"id": "a", "x": 0, "y": 0}, {"id": "b", "x": 1, "y": 0}]
    edges = [
        {"a": "a", "b": "b", "type": "M"},
        {"a": "a", "b": "b", "type": "V"},
        {"a": "a", "b": "missing", "type": "B"},
    ]
    res = audit_crease_pattern(verts, edges)
    assert res["all_interior_flat_foldable"] is False
    assert len(res["issues"]) >= 2


def test_export_crease_svg_zero_cdn_mv_styles() -> None:
    pat = generate_crease_preset("pinwheel")
    out = export_crease_svg(pat, size=240, title="Pinwheel <Fold>")
    assert out["zero_cdn"] is True
    assert "<script" not in out["svg"]
    assert "#dc2626" in out["svg"]  # Mountain red
    assert "#2563eb" in out["svg"]  # Valley blue
    assert "stroke-dasharray" in out["svg"]
    ET.fromstring(out["svg"])


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-origami-fold-sim"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("generate_crease_preset", {"preset": "pinwheel"})
    assert out["audit"]["all_interior_flat_foldable"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="Unknown preset"):
        generate_crease_preset("crane_invalid")
    with pytest.raises(ValueError, match="at least 2"):
        check_vertex_flat_fold([{"angle_deg": 0, "type": "M"}])
