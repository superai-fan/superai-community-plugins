"""Tests for superai-fft-lomb-scargle."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parent.parent


def _irregular_sine(freq: float = 0.5, n: int = 40) -> tuple[list[float], list[float]]:
    times = [i * 0.23 + 0.05 * math.sin(i * 1.7) for i in range(n)]
    vals = [math.sin(2.0 * math.pi * freq * t) for t in times]
    return times, vals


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
    assert manifest["id"] == PLUGIN_ID == "superai-fft-lomb-scargle"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/fft-lomb-scargle")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 4


def test_find_dominant_period_uneven_sine() -> None:
    times, vals = _irregular_sine(freq=0.5, n=40)
    res = handle_tool("find_dominant_period", {"times": times, "values": vals, "min_freq": 0.1, "max_freq": 1.2, "n_freqs": 300})
    assert res["ok"] is True
    data = res["result"]
    assert data["best_freq"] == pytest.approx(0.5, abs=0.03)
    assert data["best_period"] == pytest.approx(2.0, abs=0.15)
    assert data["significant_005"] is True


def test_periodogram_top_peaks() -> None:
    times, vals = _irregular_sine(freq=0.4, n=35)
    res = handle_tool("periodogram", {"times": times, "values": vals, "min_freq": 0.1, "max_freq": 1.0, "top_k": 3})
    assert res["ok"] is True
    assert res["result"]["top_peaks"][0]["freq"] == pytest.approx(0.4, abs=0.03)
    assert res["result"]["best_power"] > 0.8


def test_false_alarm_prob_monotonic() -> None:
    weak = handle_tool("false_alarm_prob", {"peak_power": 0.05, "n_samples": 40})["result"]
    strong = handle_tool("false_alarm_prob", {"peak_power": 0.7, "n_samples": 40})["result"]
    assert strong["fap"] < weak["fap"]
    assert strong["significant_001"] is True


def test_phase_fold_bins() -> None:
    times = [0.0, 1.0, 2.0, 0.5, 1.5, 2.5]
    vals = [1.0, 1.0, 1.0, -1.0, -1.0, -1.0]
    res = handle_tool("phase_fold", {"times": times, "values": vals, "period": 1.0, "bins": 4})
    assert res["ok"] is True
    bins = res["result"]["bins"]
    assert bins[0]["mean"] == pytest.approx(1.0)
    assert bins[2]["mean"] == pytest.approx(-1.0)


def test_constant_signal_rejected() -> None:
    res = handle_tool("periodogram", {"times": [0, 1, 2, 3], "values": [5, 5, 5, 5]})
    assert res["ok"] is False


def test_phase_fold_preserves_count() -> None:
    times, vals = _irregular_sine(0.5, 20)
    res = handle_tool("phase_fold", {"times": times, "values": vals, "period": 2.0, "bins": 5})
    assert res["ok"] is True
    assert sum(b["count"] for b in res["result"]["bins"]) == 20


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("periodogram", {"times": [0, 1, 2], "values": [1, 2, 3]})["ok"] is False
    assert handle_tool("phase_fold", {"times": [0, 1, 2, 3], "values": [1, 2, 1, 2], "period": -1})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "false_alarm_prob", "--args", '{"peak_power":0.5,"n_samples":50}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["significant_001"] is True
    assert main(["--tool", "periodogram", "--args", "{bad"]) == 1
