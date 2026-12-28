"""Tests for kalman-1d-filter plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import kalman_1d_filter as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-kalman-1d-filter"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_kalman_filter_reduces_roughness() -> None:
    noisy = [10.0, 12.0, 8.5, 11.5, 9.0, 11.0, 9.5, 10.5]
    res = mod.kalman_filter_1d(noisy, q=0.05, r=1.0)
    assert len(res["smoothed"]) == len(noisy)
    metrics = mod.signal_metrics(noisy, res["smoothed"])
    assert metrics["roughness_reduction_percent"] > 30


def test_holt_smooth_tracks_trend_and_forecasts() -> None:
    series = [10.0, 12.0, 14.0, 16.0, 18.0, 20.0]
    res = mod.holt_smooth(series, alpha=0.8, beta=0.5, forecast_steps=2)
    assert len(res["forecast"]) == 2
    assert abs(res["forecast"][0] - 22.0) < 0.5
    assert abs(res["forecast"][1] - 24.0) < 0.5


def test_hampel_despike_removes_isolated_spike() -> None:
    sig = [5.0, 5.1, 4.9, 50.0, 5.0, 5.2, 4.8]
    res = mod.hampel_despike(sig, window=2, n_sigmas=3.0)
    assert res["spike_indices"] == [3]
    assert abs(res["cleaned"][3] - 5.0) < 0.3


def test_signal_metrics_exact_zero_error() -> None:
    res = mod.signal_metrics([1.0, 2.0, 3.0], [1.0, 2.0, 3.0])
    assert res["rmse"] == 0.0 and res["mae"] == 0.0


def test_compare_filters_with_truth() -> None:
    truth = [10.0] * 7
    noisy = [10.0, 10.1, 9.9, 40.0, 10.0, 10.2, 9.8]
    res = mod.compare_filters(noisy, truth=truth)
    assert res["best_filter"] in ("hampel", "kalman", "holt")
    assert res["metrics"]["hampel"]["rmse"] < 1.0


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("kalman_filter_1d", {"values": [1, 2], "r": 0})["ok"] is False
    assert mod.handle_tool("holt_smooth", {"values": [1]})["ok"] is False
    assert mod.handle_tool("signal_metrics", {"reference": [1, 2], "candidate": [1]})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("kalman_filter_1d", {"values": [1, 2, 3]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "kalman_filter_1d"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"values": [1, 1, 1, 20, 1, 1, 1], "window": 2})
    assert mod.main(["--tool", "hampel_despike", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["spike_indices"] == [3]
