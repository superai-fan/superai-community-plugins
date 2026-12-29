"""Tests for superai-sparse-matrix-kit."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-sparse-matrix-kit"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/sparse-matrix-kit")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_convert_dense_and_memory_savings() -> None:
    dense = [[1 if i == j else 0 for j in range(10)] for i in range(10)]
    res = handle_tool("convert_sparse", {"matrix": {"dense": dense}})
    assert res["ok"] is True
    data = res["result"]
    assert data["nnz"] == 10
    assert data["memory"]["sparsity"] == pytest.approx(0.9)
    assert data["memory"]["csr_savings_ratio"] > 0.7


def test_sparse_matvec_csr_input() -> None:
    mat = {
        "shape": [3, 3],
        "csr": {"indptr": [0, 2, 3, 4], "indices": [0, 2, 1, 0], "data": [2.0, 3.0, 4.0, -1.0]},
    }
    res = handle_tool("sparse_matvec", {"matrix": mat, "vector": [1.0, 2.0, 3.0]})
    assert res["ok"] is True
    assert res["result"]["y"] == [11.0, 8.0, -1.0]


def test_sparse_transpose_and_matmul() -> None:
    a = {"shape": [2, 3], "coo": [[0, 0, 1], [0, 2, 2], [1, 1, 3]]}
    tr = handle_tool("sparse_transpose", {"matrix": a})
    assert tr["ok"] is True
    assert tr["result"]["shape"] == [3, 2]
    assert tr["result"]["coo"] == [[0, 0, 1.0], [1, 1, 3.0], [2, 0, 2.0]]

    prod = handle_tool("sparse_matmul", {"a": a, "b": {"shape": [3, 2], "coo": tr["result"]["coo"]}})
    assert prod["ok"] is True
    # A * A^T = [[5, 0], [0, 9]]
    assert prod["result"]["coo"] == [[0, 0, 5.0], [1, 1, 9.0]]


def test_solve_cg_2x2_spd() -> None:
    a = {"shape": [2, 2], "coo": [[0, 0, 4], [0, 1, 1], [1, 0, 1], [1, 1, 3]]}
    res = handle_tool("solve_cg", {"matrix": a, "b": [1, 2]})
    assert res["ok"] is True
    data = res["result"]
    assert data["converged"] is True
    assert data["x"][0] == pytest.approx(1.0 / 11.0, abs=1e-7)
    assert data["x"][1] == pytest.approx(7.0 / 11.0, abs=1e-7)


def test_solve_cg_1d_poisson_tridiag() -> None:
    n = 5
    coo = []
    for i in range(n):
        coo.append([i, i, 2.0])
        if i + 1 < n:
            coo.append([i, i + 1, -1.0])
            coo.append([i + 1, i, -1.0])
    res = handle_tool("solve_cg", {"matrix": {"shape": [n, n], "coo": coo}, "b": [1, 0, 0, 0, 1]})
    assert res["ok"] is True
    assert res["result"]["converged"] is True
    assert res["result"]["x"] == [pytest.approx(1.0, abs=1e-7)] * n


def test_coo_duplicate_summation() -> None:
    mat = {"shape": [2, 2], "coo": [[0, 1, 2], [0, 1, 3], [1, 0, 4], [1, 0, -4]]}
    res = handle_tool("convert_sparse", {"matrix": mat})
    assert res["ok"] is True
    assert res["result"]["nnz"] == 1
    assert res["result"]["coo"] == [[0, 1, 5.0]]


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("sparse_matmul", {"a": {"shape": [2, 3], "coo": []}, "b": {"shape": [2, 2], "coo": []}})["ok"] is False
    assert handle_tool("solve_cg", {"matrix": {"shape": [2, 2], "coo": [[0, 1, 2]]}, "b": [1, 1]})["ok"] is False
    assert handle_tool("solve_cg", {"matrix": {"shape": [2, 2], "coo": [[0, 0, -1], [1, 1, -1]]}, "b": [1, 1]})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = main(["--tool", "sparse_matvec", "--args", '{"matrix":{"shape":[2,2],"coo":[[0,0,3],[1,1,4]]},"vector":[2,5]}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["y"] == [6.0, 20.0]
    assert main(["--tool", "convert_sparse", "--args", "{bad"]) == 1
