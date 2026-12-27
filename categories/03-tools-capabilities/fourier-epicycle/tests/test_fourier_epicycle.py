"""Tests for superai-fourier-epicycle."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parent.parent


def _circle(n: int = 32, r: float = 1.0) -> list[list[float]]:
    return [[r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n)] for i in range(n)]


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
    assert manifest["id"] == PLUGIN_ID == "superai-fourier-epicycle"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/fourier-epicycle")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 4


def test_extract_circle_single_harmonic() -> None:
    pts = _circle(32, r=5.0)
    res = handle_tool("extract_descriptors", {"points": pts, "samples": 32, "top_k": 4})
    assert res["ok"] is True
    data = res["result"]
    assert data["epicycles"][0]["freq"] == 1
    assert data["epicycles"][0]["amplitude"] == pytest.approx(5.0, abs=1e-2)
    assert data["energy_captured_ratio"] > 0.999


def test_compare_shapes_translation_scale_rotation_invariance() -> None:
    sq1 = [[0, 0], [1, 0], [1, 1], [0, 1]]
    ang = 0.7
    sq2 = [
        [10 + 5 * (x * math.cos(ang) - y * math.sin(ang)), -3 + 5 * (x * math.sin(ang) + y * math.cos(ang))]
        for x, y in sq1
    ]
    res = handle_tool("compare_shapes", {"shape_a": sq1, "shape_b": sq2, "samples": 64, "harmonics": 8})
    assert res["ok"] is True
    assert res["result"]["distance"] < 0.05
    assert res["result"]["is_similar"] is True


def test_compare_shapes_square_vs_triangle_distinct() -> None:
    sq = [[0, 0], [2, 0], [2, 2], [0, 2]]
    tri = [[0, 0], [2, 0], [1, 1.732]]
    res = handle_tool("compare_shapes", {"shape_a": sq, "shape_b": tri, "samples": 64, "harmonics": 8})
    assert res["ok"] is True
    assert res["result"]["distance"] > 0.1


def test_reconstruct_contour_error_decreases_with_k() -> None:
    sq = [[0, 0], [4, 0], [4, 4], [0, 4]]
    r2 = handle_tool("reconstruct_contour", {"points": sq, "samples": 32, "k": 2})["result"]["rmse"]
    r16 = handle_tool("reconstruct_contour", {"points": sq, "samples": 32, "k": 16})["result"]["rmse"]
    assert r16 < r2


def test_normalize_descriptors_length() -> None:
    sq = [[0, 0], [1, 0], [1, 1], [0, 1]]
    res = handle_tool("normalize_descriptors", {"points": sq, "samples": 32, "harmonics": 6})
    assert res["ok"] is True
    assert res["result"]["descriptor_length"] == 10


def test_cw_vs_ccw_invariance() -> None:
    ccw = [[0, 0], [2, 0], [2, 1], [0, 1]]
    cw = list(reversed(ccw))
    res = handle_tool("compare_shapes", {"shape_a": ccw, "shape_b": cw, "samples": 64, "harmonics": 8})
    assert res["ok"] is True
    assert res["result"]["distance"] < 0.02


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("extract_descriptors", {"points": [[0, 0], [1, 1]]})["ok"] is False
    assert handle_tool("normalize_descriptors", {"points": [[0, 0], [1, 0], [0, 1]], "samples": 16, "harmonics": 10})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "extract_descriptors", "--args", '{"points":[[0,0],[1,0],[1,1],[0,1]],"samples":16}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "extract_descriptors", "--args", "{bad"]) == 1
