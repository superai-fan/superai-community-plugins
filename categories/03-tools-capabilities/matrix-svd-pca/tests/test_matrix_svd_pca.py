"""Tests for superai-matrix-svd-pca."""

from __future__ import annotations

import json
import math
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
    assert manifest["id"] == PLUGIN_ID == "superai-matrix-svd-pca"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/matrix-svd-pca")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 4


def test_jacobi_eigen_2x2() -> None:
    mat = [[4.0, 1.0], [1.0, 3.0]]
    res = handle_tool("jacobi_eigen", {"matrix": mat})
    assert res["ok"] is True
    data = res["result"]
    expected = [(7.0 + math.sqrt(5.0)) / 2.0, (7.0 - math.sqrt(5.0)) / 2.0]
    assert data["eigenvalues"][0] == pytest.approx(expected[0], abs=1e-7)
    assert data["eigenvalues"][1] == pytest.approx(expected[1], abs=1e-7)
    assert data["trace"] == pytest.approx(7.0, abs=1e-7)


def test_fit_pca_collinear_rank1() -> None:
    data = [[1, 2], [2, 4], [3, 6], [4, 8]]
    res = handle_tool("fit_pca", {"data": data, "n_components": 1})
    assert res["ok"] is True
    out = res["result"]
    assert out["explained_variance_ratio"][0] == pytest.approx(1.0, abs=1e-6)
    assert out["reconstruction_mse"] == pytest.approx(0.0, abs=1e-9)
    assert len(out["scores"]) == 4


def test_fit_pca_standardized_2d() -> None:
    data = [[1, 100], [2, 200], [3, 150], [4, 300], [5, 250]]
    res = handle_tool("fit_pca", {"data": data, "standardize": True})
    assert res["ok"] is True
    out = res["result"]
    assert out["cumulative_variance_ratio"] == pytest.approx(1.0, abs=1e-6)
    assert len(out["scree"]) == 2


def test_compute_svd_tall_and_wide() -> None:
    tall = [[3.0, 2.0], [2.0, 3.0], [2.0, -2.0]]
    r_tall = handle_tool("compute_svd", {"matrix": tall})
    assert r_tall["ok"] is True
    assert r_tall["result"]["frobenius_error"] < 1e-7
    assert r_tall["result"]["singular_values"][0] == pytest.approx(5.0, abs=1e-6)
    assert r_tall["result"]["singular_values"][1] == pytest.approx(3.0, abs=1e-6)

    wide = [[3.0, 2.0, 2.0], [2.0, 3.0, -2.0]]
    r_wide = handle_tool("compute_svd", {"matrix": wide})
    assert r_wide["ok"] is True
    assert r_wide["result"]["singular_values"][0] == pytest.approx(5.0, abs=1e-6)


def test_covariance_and_correlation() -> None:
    data = [[1, 2], [2, 4], [3, 6]]
    cov = handle_tool("covariance_matrix", {"data": data, "ddof": 1, "correlation": False})
    cor = handle_tool("covariance_matrix", {"data": data, "ddof": 1, "correlation": True})
    assert cov["ok"] and cor["ok"]
    assert cov["result"]["matrix"] == [[1.0, 2.0], [2.0, 4.0]]
    assert cor["result"]["matrix"][0][1] == pytest.approx(1.0, abs=1e-7)


def test_jacobi_3x3_diagonal() -> None:
    mat = [[5.0, 0.0, 0.0], [0.0, 2.0, 0.0], [0.0, 0.0, 9.0]]
    res = handle_tool("jacobi_eigen", {"matrix": mat})
    assert res["ok"] is True
    assert res["result"]["eigenvalues"] == [9.0, 5.0, 2.0]


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("jacobi_eigen", {"matrix": [[1, 2], [3, 4]]})["ok"] is False
    assert handle_tool("fit_pca", {"data": [[1, 2], [3, 4]], "n_components": 5})["ok"] is False
    assert handle_tool("covariance_matrix", {"data": [[1, 2]], "ddof": 1})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "jacobi_eigen", "--args", '{"matrix":[[2,0],[0,5]]}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["eigenvalues"] == [5.0, 2.0]
    assert main(["--tool", "jacobi_eigen", "--args", "{bad"]) == 1
