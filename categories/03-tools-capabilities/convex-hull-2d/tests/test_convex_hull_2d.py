"""Tests for superai-convex-hull-2d."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parent.parent


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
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
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == PLUGIN_ID == "superai-convex-hull-2d"
    assert manifest["slug"] == "convex-hull-2d"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"].startswith("https://")
    assert manifest["homepage"].endswith("/plugins/convex-hull-2d")
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert len(TOOL_SPEC) == 5


def test_convex_hull_square_with_interior_and_duplicates() -> None:
    pts = [[0, 0], [4, 0], [4, 3], [0, 3], [2, 1], [1, 2], [4, 0], [2, 0]]
    res = handle_tool("convex_hull", {"points": pts})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    data = res["result"]
    assert data["hull_count"] == 4
    assert data["unique_count"] == 7
    assert data["interior_count"] == 3
    assert data["area"] == pytest.approx(12.0)
    assert data["perimeter"] == pytest.approx(14.0)
    assert data["is_degenerate"] is False


def test_convex_hull_collinear_mode() -> None:
    pts = [[0, 0], [1, 0], [2, 0], [3, 0], [0, 2], [3, 2]]
    strict = handle_tool("convex_hull", {"points": pts, "include_collinear": False})
    keep = handle_tool("convex_hull", {"points": pts, "include_collinear": True})
    assert strict["ok"] and keep["ok"]
    assert strict["result"]["hull_count"] == 4
    assert keep["result"]["hull_count"] == 6
    assert keep["result"]["area"] == pytest.approx(6.0)


def test_polygon_metrics_convex_and_concave_and_self_intersecting() -> None:
    rect_cw = [[0, 0], [0, 3], [4, 3], [4, 0], [0, 0]]
    m_cw = handle_tool("polygon_metrics", {"polygon": rect_cw})["result"]
    assert m_cw["vertex_count"] == 4
    assert m_cw["orientation"] == "cw"
    assert m_cw["signed_area"] == pytest.approx(-12.0)
    assert m_cw["area"] == pytest.approx(12.0)
    assert m_cw["centroid"] == [2.0, 1.5]
    assert m_cw["is_convex"] is True
    assert m_cw["is_simple"] is True

    concave = [[0, 0], [4, 0], [4, 4], [2, 1], [0, 4]]
    m_con = handle_tool("polygon_metrics", {"polygon": concave})["result"]
    assert m_con["is_convex"] is False
    assert m_con["is_simple"] is True

    bowtie = [[0, 0], [4, 4], [4, 0], [0, 4]]
    m_bow = handle_tool("polygon_metrics", {"polygon": bowtie})["result"]
    assert m_bow["is_simple"] is False


def test_point_in_polygon_classification() -> None:
    square = [[0, 0], [10, 0], [10, 10], [0, 10]]
    queries = [[5, 5], [0, 5], [10, 10], [-1, 5], [11, 11]]
    res = handle_tool("point_in_polygon", {"polygon": square, "queries": queries})
    assert res["ok"] is True
    statuses = [item["status"] for item in res["result"]["results"]]
    assert statuses == ["inside", "boundary", "boundary", "outside", "outside"]
    assert res["result"]["counts"] == {"inside": 1, "boundary": 2, "outside": 2}


def test_hull_diameter_and_min_width() -> None:
    pts = [[0, 0], [3, 0], [3, 4], [0, 4], [1, 1], [2, 2]]
    res = handle_tool("hull_diameter", {"points": pts})
    assert res["ok"] is True
    data = res["result"]
    assert data["diameter"] == pytest.approx(5.0)
    assert data["min_width"] == pytest.approx(3.0)
    assert data["elongation"] == pytest.approx(5.0 / 3.0)
    assert data["bounding_box"]["area"] == pytest.approx(12.0)


def test_closest_pair_divide_and_conquer_and_duplicates() -> None:
    pts = [[0, 0], [10, 10], [3.0, 4.0], [3.3, 4.4], [8, 1], [-5, 7], [20, 20]]
    res = handle_tool("closest_pair", {"points": pts})
    assert res["ok"] is True
    assert res["result"]["distance"] == pytest.approx(0.5, abs=1e-6)
    assert res["result"]["has_duplicate"] is False

    dup_pts = [[1, 1], [5, 5], [1, 1], [2, 1]]
    dup_res = handle_tool("closest_pair", {"points": dup_pts, "deduplicate": False})
    assert dup_res["result"]["has_duplicate"] is True
    assert dup_res["result"]["distance"] == pytest.approx(0.0)

    dedup_res = handle_tool("closest_pair", {"points": dup_pts, "deduplicate": True})
    assert dedup_res["result"]["has_duplicate"] is False
    assert dedup_res["result"]["distance"] == pytest.approx(1.0)


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("missing_tool", {})["ok"] is False
    assert handle_tool("convex_hull", {"points": []})["ok"] is False
    assert handle_tool("polygon_metrics", {"polygon": [[0, 0], [1, 1]]})["ok"] is False
    assert handle_tool("closest_pair", {"points": [[1, 2], [1, 2]], "deduplicate": True})["ok"] is False
    assert handle_tool("convex_hull", "not-a-dict")["ok"] is False  # type: ignore[arg-type]

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = main(["--tool", "convex_hull", "--args", '{"points": [[0,0],[1,0],[0,1]]}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["area"] == pytest.approx(0.5)

    assert main(["--tool", "convex_hull", "--args", "{bad"]) == 1
