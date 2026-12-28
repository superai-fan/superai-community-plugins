"""Tests for superai-kalman-ekf-2d."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-kalman-ekf-2d"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/kalman-ekf-2d")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 3


def test_track_2d_reduces_rmse_vs_raw() -> None:
    sim = handle_tool("simulate_track", {"steps": 40, "vx": 1.0, "vy": 0.5, "noise_std": 0.8, "seed": 7})["result"]
    res = handle_tool(
        "track_2d",
        {"measurements": sim["measurements"], "ground_truth": sim["truth"], "meas_var": 0.64, "process_var": 0.01},
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["rmse_filtered"] < data["rmse_raw"]
    assert data["nis_consistent_95"] is True


def test_mahalanobis_gating_rejects_outlier() -> None:
    sim = handle_tool("simulate_track", {"steps": 25, "noise_std": 0.3, "outliers": [12], "outlier_magnitude": 20.0, "seed": 9})["result"]
    res = handle_tool(
        "track_2d",
        {"measurements": sim["measurements"], "ground_truth": sim["truth"], "meas_var": 0.09, "process_var": 0.02, "gate_chi2": 9.21},
    )
    assert res["ok"] is True
    assert res["result"]["gated_outliers"] == 1
    assert res["result"]["estimates"][12]["status"] == "gated_outlier"
    assert res["result"]["rmse_filtered"] < 0.8


def test_track_2d_handles_dropouts() -> None:
    meas = [[0, 0], [1, 0], None, None, [4, 0], [5, 0]]
    res = handle_tool("track_2d", {"measurements": meas, "dt": 1.0})
    assert res["ok"] is True
    assert res["result"]["dropouts"] == 2
    assert res["result"]["estimates"][2]["status"] == "predicted_only"
    assert res["result"]["estimates"][3]["pos_std_x"] > res["result"]["estimates"][1]["pos_std_x"]


def test_predict_horizon_uncertainty_grows() -> None:
    res = handle_tool("predict_horizon", {"state": [0, 0, 2, 1], "dt": 1.0, "steps": 4, "process_var": 0.1})
    assert res["ok"] is True
    preds = res["result"]["predictions"]
    assert preds[-1]["x"] == pytest.approx(8.0)
    assert preds[-1]["y"] == pytest.approx(4.0)
    assert preds[-1]["pos_std_x"] > preds[0]["pos_std_x"]


def test_exact_noiseless_velocity_recovery() -> None:
    meas = [[i * 2.0, i * -1.0] for i in range(15)]
    res = handle_tool("track_2d", {"measurements": meas, "dt": 1.0, "process_var": 1e-5, "meas_var": 0.01})
    assert res["ok"] is True
    final = res["result"]["final_state"]
    assert final[2] == pytest.approx(2.0, abs=0.05)
    assert final[3] == pytest.approx(-1.0, abs=0.05)


def test_simulate_track_deterministic() -> None:
    r1 = handle_tool("simulate_track", {"steps": 10, "seed": 123})
    r2 = handle_tool("simulate_track", {"steps": 10, "seed": 123})
    assert r1["result"]["measurements"] == r2["result"]["measurements"]


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("track_2d", {"measurements": []})["ok"] is False
    assert handle_tool("predict_horizon", {"state": [0, 0]})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3

    rc = main(["--tool", "predict_horizon", "--args", '{"state":[1,2,3,4],"steps":2}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["predictions"][-1]["x"] == pytest.approx(7.0)
    assert main(["--tool", "track_2d", "--args", "{bad"]) == 1
