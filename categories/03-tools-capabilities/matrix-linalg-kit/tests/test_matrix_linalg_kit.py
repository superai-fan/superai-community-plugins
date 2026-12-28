"""Tests for matrix-linalg-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import matrix_linalg_kit as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-matrix-linalg-kit"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_matrix_basic_ops_and_norms() -> None:
    a = [[1, 2], [3, 4]]
    b = [[5, 6], [7, 8]]
    assert mod.matrix_basic_op("add", a, b)["result"] == [[6, 8], [10, 12]]
    assert mod.matrix_basic_op("multiply", a, b)["result"] == [[19, 22], [43, 50]]
    assert mod.matrix_basic_op("transpose", a)["result"] == [[1, 3], [2, 4]]
    assert mod.matrix_basic_op("trace", a)["result"] == 5.0
    norms = mod.matrix_basic_op("norms", a)
    assert norms["norm_1"] == 6.0 and norms["norm_inf"] == 7.0


def test_lu_solve_det_inverse_and_singular() -> None:
    a = [[2, 1], [1, 3]]
    res = mod.lu_solve_and_inv(a, b=[5, 10])
    assert res["singular"] is False
    assert abs(res["determinant"] - 5.0) < 1e-6
    assert abs(res["solution"][0] - 1.0) < 1e-6
    assert abs(res["solution"][1] - 3.0) < 1e-6
    assert res["condition_number_inf"] > 0

    sing = mod.lu_solve_and_inv([[1, 2], [2, 4]])
    assert sing["singular"] is True and sing["determinant"] == 0.0


def test_qr_decompose_orthogonality_and_residual() -> None:
    a = [[12, -51, 4], [6, 167, -68], [-4, 24, -41]]
    res = mod.qr_decompose(a)
    assert res["reconstruction_error"] < 1e-9
    assert res["orthogonality_error"] < 1e-9


def test_power_eigen_symmetric() -> None:
    a = [[4, 1], [1, 3]]
    res = mod.power_eigen(a)
    assert res["converged"] is True
    assert abs(res["eigenvalue"] - (3.5 + 1.25 ** 0.5)) < 1e-5
    assert res["residual"] < 1e-5


def test_vector_similarity_pair_and_matrix() -> None:
    pair = mod.vector_similarity(u=[1, 0], v=[0, 1])
    assert pair["cosine_similarity"] == 0.0
    assert abs(pair["euclidean_distance"] - 2 ** 0.5) < 1e-6

    mat = mod.vector_similarity(vectors=[[1, 0], [1, 0], [-1, 0]])
    assert mat["cosine_matrix"][0][1] == 1.0
    assert mat["cosine_matrix"][0][2] == -1.0


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("matrix_basic_op", {"op": "multiply", "a": [[1, 2]], "b": [[1, 2]]})["ok"] is False
    assert mod.handle_tool("lu_solve_and_inv", {"a": [[1, 2, 3]]})["ok"] is False
    assert mod.handle_tool("vector_similarity", {"u": [1, 2], "v": [1]})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("matrix_basic_op", {"op": "trace", "a": [[2, 0], [0, 3]]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "matrix_basic_op"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"a": [[2, 0], [0, 4]], "b": [6, 8]})
    assert mod.main(["--tool", "lu_solve_and_inv", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["solution"] == [3.0, 2.0]
