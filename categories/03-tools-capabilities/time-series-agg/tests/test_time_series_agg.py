"""Tests for time-series-agg plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import time_series_agg as mod

PTS = [
    {"ts": 0, "value": 10},
    {"ts": 30, "value": 20},
    {"ts": 65, "value": 30},
    {"ts": 90, "value": 10},
    {"ts": 120, "value": 50},
]


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-time-series-agg"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_resample_mean_and_ohlc() -> None:
    mean_res = mod.resample_series(PTS, window_seconds=60, agg="mean")
    assert mean_res["bucket_count"] == 3
    assert mean_res["buckets"][0]["value"] == 15.0

    ohlc = mod.resample_series(PTS, window_seconds=60, agg="ohlc")
    assert ohlc["buckets"][1]["open"] == 30.0
    assert ohlc["buckets"][1]["close"] == 10.0


def test_fill_gaps_linear_and_forward() -> None:
    sparse = [{"ts": 0, "value": 10}, {"ts": 120, "value": 30}]
    lin = mod.fill_gaps(sparse, step_seconds=60, method="linear")
    assert lin["filled_count"] == 1
    assert lin["points"][1]["value"] == 20.0

    fwd = mod.fill_gaps(sparse, step_seconds=60, method="forward")
    assert fwd["points"][1]["value"] == 10.0


def test_rolling_stats_sma_ema() -> None:
    res = mod.rolling_stats([{"ts": 0, "value": 10}, {"ts": 60, "value": 20}, {"ts": 120, "value": 30}], window=2)
    assert res["series"][1]["sma"] == 15.0
    assert res["series"][2]["delta"] == 10.0


def test_detect_spikes_mad_and_zscore() -> None:
    spiky = [{"ts": i * 60, "value": v} for i, v in enumerate([10, 11, 10, 12, 11, 10, 100])]
    mad = mod.detect_spikes(spiky, method="mad", threshold=3.5)
    assert mad["spike_count"] == 1
    assert mad["spikes"][0]["value"] == 100.0

    zs = mod.detect_spikes(spiky, method="zscore", threshold=2.0)
    assert zs["spike_count"] == 1


def test_series_summary_trend_and_gaps() -> None:
    pts = [{"ts": i * 60, "value": i * 10} for i in range(5)]
    res = mod.series_summary(pts)
    assert res["trend_direction"] == "up"
    assert res["non_decreasing_ratio"] == 1.0
    assert res["median_gap_seconds"] == 60.0


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("resample_series", {"points": PTS, "window_seconds": 0})["ok"] is False
    assert mod.handle_tool("fill_gaps", {"points": PTS, "step_seconds": 60, "method": "cubic"})["ok"] is False
    assert mod.handle_tool("detect_spikes", {"points": PTS, "method": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("series_summary", {"points": PTS})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "series_summary"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"points": [{"ts": 0, "value": 5}, {"ts": 60, "value": 15}], "window_seconds": 120, "agg": "sum"})
    assert mod.main(["--tool", "resample_series", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["buckets"][0]["value"] == 20.0
