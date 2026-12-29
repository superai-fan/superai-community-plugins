"""Tests for superai-spline-interp-kit."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-spline-interp-kit"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/spline-interp-kit")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_clamped_cubic_exact_on_quadratic() -> None:
    xs = [0, 1, 2, 3]
    ys = [x * x for x in xs]
    res = handle_tool(
        "fit_cubic_spline",
        {"x": xs, "y": ys, "bc": "clamped", "dy0": 0.0, "dyn": 6.0, "queries": [0.5, 1.5, 2.5]},
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["total_integral"] == pytest.approx(9.0, abs=1e-6)
    for ev in data["evaluations"]:
        assert ev["y"] == pytest.approx(ev["x"] ** 2, abs=1e-6)
        assert ev["dy"] == pytest.approx(2.0 * ev["x"], abs=1e-6)
        assert ev["d2y"] == pytest.approx(2.0, abs=1e-6)


def test_natural_cubic_passes_through_knots() -> None:
    xs = [0, 1, 2, 4]
    ys = [1, 3, 2, 5]
    res = handle_tool("fit_cubic_spline", {"x": xs, "y": ys, "queries": xs})
    assert res["ok"] is True
    for ev, expected in zip(res["result"]["evaluations"], ys):
        assert ev["y"] == pytest.approx(expected, abs=1e-9)


def test_pchip_preserves_monotonicity() -> None:
    xs = [0, 1, 2, 3, 4]
    ys = [0, 0, 1, 1, 1]
    res = handle_tool("eval_pchip", {"x": xs, "y": ys, "queries": [0.5, 1.2, 1.5, 1.8, 2.5, 3.5]})
    assert res["ok"] is True
    vals = [ev["y"] for ev in res["result"]["evaluations"]]
    assert all(0.0 <= v <= 1.0 for v in vals)
    assert all(vals[i] <= vals[i + 1] + 1e-9 for i in range(len(vals) - 1))


def test_catmull_rom_evaluation_and_tension() -> None:
    xs = [0, 1, 2, 3]
    ys = [0, 2, 1, 3]
    r0 = handle_tool("eval_catmull_rom", {"x": xs, "y": ys, "queries": [0.5, 1.0, 2.5], "tension": 0.0})
    r1 = handle_tool("eval_catmull_rom", {"x": xs, "y": ys, "queries": [0.5, 1.0, 2.5], "tension": 1.0})
    assert r0["ok"] and r1["ok"]
    assert r0["result"]["evaluations"][1]["y"] == pytest.approx(2.0)
    # Tension=1 zeroes tangent slopes (flat plateaus at knots)
    assert r1["result"]["evaluations"][1]["dy"] == pytest.approx(0.0)


def test_resample_curve_all_methods() -> None:
    xs = [0, 2, 4]
    ys = [0, 4, 8]
    for method in ("linear", "cubic", "pchip", "catmull_rom"):
        res = handle_tool("resample_curve", {"x": xs, "y": ys, "samples": 5, "method": method})
        assert res["ok"] is True
        assert res["result"]["sample_count"] == 5
        assert res["result"]["x"] == [0.0, 1.0, 2.0, 3.0, 4.0]
        assert res["result"]["y"][0] == pytest.approx(0.0)
        assert res["result"]["y"][-1] == pytest.approx(8.0)


def test_integrate_spline_subinterval_and_reverse() -> None:
    xs = [0, 1, 2, 3, 4]
    ys = [0, 2, 4, 6, 8]
    fwd = handle_tool("integrate_spline", {"x": xs, "y": ys, "method": "cubic", "a": 1, "b": 3})
    rev = handle_tool("integrate_spline", {"x": xs, "y": ys, "method": "cubic", "a": 3, "b": 1})
    assert fwd["ok"] and rev["ok"]
    assert fwd["result"]["integral"] == pytest.approx(8.0, abs=1e-6)
    assert fwd["result"]["average_value"] == pytest.approx(4.0, abs=1e-6)
    assert rev["result"]["integral"] == pytest.approx(-8.0, abs=1e-6)


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("fit_cubic_spline", {"x": [0, 0, 1], "y": [1, 2, 3]})["ok"] is False
    assert handle_tool("fit_cubic_spline", {"x": [0, 1], "y": [1]})["ok"] is False
    assert handle_tool("eval_pchip", {"x": [0, 1], "y": [0, 1], "queries": [2.0]})["ok"] is False
    assert handle_tool("integrate_spline", {"x": [0, 1], "y": [0, 1], "a": -1, "b": 1})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = main(["--tool", "integrate_spline", "--args", '{"x":[0,1,2],"y":[0,1,2],"method":"linear"}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["integral"] == pytest.approx(2.0)
    assert main(["--tool", "integrate_spline", "--args", "{bad"]) == 1
