"""Tests for superai-bezier-geom-2d."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-bezier-geom-2d"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/bezier-geom-2d")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_eval_split_preserves_length() -> None:
    pts = [[0, 0], [1, 3], [3, 3], [4, 0]]
    sp = handle_tool("eval_split", {"points": pts, "t": 0.5})
    assert sp["ok"] is True
    assert sp["result"]["point"] == [pytest.approx(2.0), pytest.approx(2.25)]
    l_len = handle_tool("arc_length", {"points": sp["result"]["left"]})["result"]["arc_length"]
    r_len = handle_tool("arc_length", {"points": sp["result"]["right"]})["result"]["arc_length"]
    full = handle_tool("arc_length", {"points": pts})["result"]["arc_length"]
    assert l_len + r_len == pytest.approx(full, abs=1e-6)


def test_arc_length_straight_line_exact() -> None:
    pts = [[0, 0], [1, 0], [3, 0], [4, 0]]
    res = handle_tool("arc_length", {"points": pts, "samples": 5})
    assert res["ok"] is True
    assert res["result"]["arc_length"] == pytest.approx(4.0, abs=1e-9)
    assert len(res["result"]["samples"]) == 5


def test_tight_bbox_symmetric_arch() -> None:
    pts = [[0, 0], [0, 4], [4, 4], [4, 0]]
    res = handle_tool("tight_bbox", {"points": pts})
    assert res["ok"] is True
    bb = res["result"]["bbox"]
    assert bb["min_x"] == pytest.approx(0.0)
    assert bb["max_x"] == pytest.approx(4.0)
    assert bb["max_y"] == pytest.approx(3.0, abs=1e-6)


def test_curvature_and_inflection_s_curve() -> None:
    s_curve = [[0, 0], [0, 4], [4, -4], [4, 0]]
    res = handle_tool("curvature_analysis", {"points": s_curve, "samples": 11})
    assert res["ok"] is True
    infs = res["result"]["inflection_t"]
    assert len(infs) >= 1
    assert any(abs(t - 0.5) < 1e-6 for t in infs)


def test_intersect_curves_crossing() -> None:
    ca = [[0, 0], [2, 4], [4, 0]]
    cb = [[0, 2], [2, 0], [4, 2]]
    res = handle_tool("intersect_curves", {"curve_a": ca, "curve_b": cb})
    assert res["ok"] is True
    assert res["result"]["intersection_count"] == 2


def test_quadratic_eval_midpoint() -> None:
    quad = [[0, 0], [2, 4], [4, 0]]
    res = handle_tool("eval_split", {"points": quad, "t": 0.5})
    assert res["ok"] is True
    assert res["result"]["degree"] == 2
    assert res["result"]["point"] == [pytest.approx(2.0), pytest.approx(2.0)]


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("eval_split", {"points": [[0, 0], [1, 1]]})["ok"] is False
    assert handle_tool("eval_split", {"points": [[0, 0], [1, 2], [2, 0]], "t": 1.5})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = main(["--tool", "arc_length", "--args", '{"points":[[0,0],[3,4],[6,8]]}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["arc_length"] == pytest.approx(10.0, abs=1e-6)
    assert main(["--tool", "arc_length", "--args", "{bad"]) == 1
