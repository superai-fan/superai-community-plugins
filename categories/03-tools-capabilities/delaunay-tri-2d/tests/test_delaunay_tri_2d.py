"""Tests for superai-delaunay-tri-2d."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parent.parent


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-delaunay-tri-2d"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/delaunay-tri-2d")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_triangulate_square_with_center() -> None:
    pts = [[0, 0], [4, 0], [4, 4], [0, 4], [2, 2]]
    res = handle_tool("triangulate", {"points": pts})
    assert res["ok"] is True
    data = res["result"]
    assert data["site_count"] == 5
    assert data["triangle_count"] == 4
    assert data["boundary_edge_count"] == 4
    assert data["edge_count"] == 8
    assert data["total_area"] == pytest.approx(16.0)


def test_triangulate_deduplicates_points() -> None:
    pts = [[0, 0], [2, 0], [0, 2], [0, 0], [2, 0]]
    res = handle_tool("triangulate", {"points": pts})
    assert res["ok"] is True
    assert res["result"]["site_count"] == 3
    assert res["result"]["triangle_count"] == 1
    assert res["result"]["total_area"] == pytest.approx(2.0)


def test_circumcircles_empty_property() -> None:
    pts = [[0, 0], [5, 0], [6, 3], [2, 5], [-1, 2], [2.5, 2.0]]
    res = handle_tool("circumcircles", {"points": pts})
    assert res["ok"] is True
    data = res["result"]
    assert data["triangle_count"] >= 4
    assert data["all_empty_circle_ok"] is True
    assert all(c["empty_circle_ok"] for c in data["circles"])


def test_mesh_quality_metrics() -> None:
    pts = [[0, 0], [4, 0], [4, 4], [0, 4], [2, 2]]
    res = handle_tool("mesh_quality", {"points": pts})
    assert res["ok"] is True
    data = res["result"]
    assert data["triangle_count"] == 4
    assert data["min_angle_deg"] == pytest.approx(45.0, abs=1e-3)
    assert data["max_angle_deg"] == pytest.approx(90.0, abs=1e-3)
    assert data["total_area"] == pytest.approx(16.0)


def test_locate_point_barycentric() -> None:
    pts = [[0, 0], [4, 0], [4, 4], [0, 4]]
    queries = [[1, 1], [2, 0], [0, 0], [5, 5]]
    res = handle_tool("locate_point", {"points": pts, "queries": queries})
    assert res["ok"] is True
    locs = [r["location"] for r in res["result"]["results"]]
    assert locs == ["interior", "edge", "vertex", "outside"]
    assert res["result"]["inside_count"] == 3


def test_export_svg_mesh_no_script() -> None:
    pts = [[0, 0], [3, 0], [3, 3], [0, 3], [1.5, 1.5]]
    res = handle_tool("export_svg_mesh", {"points": pts, "width": 320, "height": 240, "padding": 10})
    assert res["ok"] is True
    data = res["result"]
    assert data["triangle_count"] == 4
    assert "<svg" in data["svg"]
    assert "<script" not in data["svg"].lower()
    assert len(data["polygons"]) == 4


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("triangulate", {"points": [[0, 0], [1, 1]]})["ok"] is False
    assert handle_tool("triangulate", {"points": [[0, 0], [0, 0], [1, 0]]})["ok"] is False
    assert handle_tool("export_svg_mesh", {"points": [[0, 0], [1, 0], [0, 1]], "width": 10, "padding": 10})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = main(["--tool", "triangulate", "--args", '{"points": [[0,0],[2,0],[0,2]]}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["triangle_count"] == 1
    assert main(["--tool", "triangulate", "--args", "{bad"]) == 1
