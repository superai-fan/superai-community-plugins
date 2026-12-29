"""Tests for poly-roots-solver plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import poly_roots_solver as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-poly-roots-solver"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_poly_arithmetic_and_calculus() -> None:
    assert mod.poly_arithmetic("multiply", [1, -1], [1, 1])["coeffs"] == [1.0, 0.0, -1.0]
    div = mod.poly_arithmetic("divide", [1, 0, -1], [1, -1])
    assert div["quotient"] == [1.0, 1.0]
    assert div["remainder"] == [0.0]
    assert mod.poly_arithmetic("differentiate", [3, 2, 1])["coeffs"] == [6.0, 2.0]
    assert mod.poly_arithmetic("integrate", [3, 2], constant=5)["coeffs"] == [1.5, 2.0, 5.0]


def test_poly_compute_horner() -> None:
    res = mod.poly_compute([1, -2, 1], [0, 1, 3])
    assert [r["value"] for r in res["results"]] == [1.0, 0.0, 4.0]
    assert res["results"][1]["derivative"] == 0.0


def test_find_roots_cubic_and_complex() -> None:
    # (x-1)(x-2)(x-3) = x^3 - 6x^2 + 11x - 6
    cubic = mod.find_roots([1, -6, 11, -6])
    assert cubic["converged"] is True
    assert all(abs(a - b) < 1e-5 for a, b in zip(cubic["real_roots"], [1.0, 2.0, 3.0]))

    cplx = mod.find_roots([1, 0, 1])
    assert len(cplx["real_roots"]) == 0
    assert len(cplx["roots"]) == 2


def test_lagrange_interpolate_exact() -> None:
    res = mod.lagrange_interpolate([0, 1, 2], [1, 3, 7], query_x=[3])
    # x^2 + x + 1 -> at x=3 gives 13
    assert res["coeffs"] == [1.0, 1.0, 1.0]
    assert abs(res["predictions"][0]["y"] - 13.0) < 1e-6


def test_poly_least_squares_fit() -> None:
    xs = [0, 1, 2, 3, 4]
    ys = [2 * x * x - x + 3 for x in xs]
    fit = mod.poly_least_squares_fit(xs, ys, degree=2)
    assert fit["r_squared"] > 0.999999
    assert all(abs(a - b) < 1e-5 for a, b in zip(fit["coeffs"], [2.0, -1.0, 3.0]))


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("poly_arithmetic", {"op": "divide", "a": [1, 1], "b": [0]})["ok"] is False
    assert mod.handle_tool("lagrange_interpolate", {"xs": [1, 1], "ys": [2, 3]})["ok"] is False
    assert mod.handle_tool("poly_least_squares_fit", {"xs": [1, 2], "ys": [1, 2], "degree": 5})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("poly_compute", {"coeffs": [2, 1], "xs": [3]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "poly_compute"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"coeffs": [1, 0, -9]})
    assert mod.main(["--tool", "find_roots", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["real_roots"] == [-3.0, 3.0]
