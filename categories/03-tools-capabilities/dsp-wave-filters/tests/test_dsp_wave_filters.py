"""Tests for superai-dsp-wave-filters."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-dsp-wave-filters"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/dsp-wave-filters")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_apply_fir_impulse_and_modes() -> None:
    sig = [0, 0, 1, 0, 0]
    ker = [0.25, 0.5, 0.25]
    same = handle_tool("apply_fir", {"signal": sig, "kernel": ker, "mode": "same"})
    full = handle_tool("apply_fir", {"signal": sig, "kernel": ker, "mode": "full"})
    valid = handle_tool("apply_fir", {"signal": sig, "kernel": ker, "mode": "valid"})
    assert same["ok"] and full["ok"] and valid["ok"]
    assert same["result"]["output"] == [0.0, 0.25, 0.5, 0.25, 0.0]
    assert len(full["result"]["output"]) == 7
    assert valid["result"]["output"] == [0.25, 0.5, 0.25]


def test_apply_fir_hann_preserves_dc() -> None:
    res = handle_tool("apply_fir", {"signal": [5.0] * 10, "window_type": "hann", "window_size": 5, "mode": "valid"})
    assert res["ok"] is True
    assert all(abs(v - 5.0) < 1e-6 for v in res["result"]["output"])


def test_apply_iir_lowpass_step_response() -> None:
    sig = [1.0] * 30
    res = handle_tool("apply_iir", {"signal": sig, "preset": "lowpass", "alpha": 0.3})
    assert res["ok"] is True
    out = res["result"]["output"]
    assert out[0] == pytest.approx(0.3)
    assert out[-1] > 0.999


def test_smooth_savgol_preserves_quadratic() -> None:
    sig = [x * x for x in range(11)]
    res = handle_tool("smooth_savgol", {"signal": sig, "window": 5, "poly_order": 2})
    assert res["ok"] is True
    out = res["result"]["output"]
    for i in range(2, 9):
        assert out[i] == pytest.approx(sig[i], abs=1e-6)


def test_freq_response_moving_average_null_at_nyquist() -> None:
    res = handle_tool("freq_response", {"b": [0.5, 0.5], "a": [1.0], "n_bins": 5})
    assert res["ok"] is True
    mags = res["result"]["magnitude"]
    assert mags[0] == pytest.approx(1.0)
    assert mags[-1] == pytest.approx(0.0, abs=1e-9)


def test_resample_linear_upsample() -> None:
    res = handle_tool("resample_linear", {"signal": [0.0, 10.0], "target_length": 5})
    assert res["ok"] is True
    assert res["result"]["output"] == [0.0, 2.5, 5.0, 7.5, 10.0]

    by_rate = handle_tool("resample_linear", {"signal": [0.0, 2.0, 4.0], "src_rate": 100, "dst_rate": 200})
    assert by_rate["ok"] is True
    assert by_rate["result"]["output_length"] == 6


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("apply_iir", {"signal": [1, 2], "b": [1], "a": [0]})["ok"] is False
    assert handle_tool("smooth_savgol", {"signal": [1, 2, 3, 4], "window": 4, "poly_order": 2})["ok"] is False
    assert handle_tool("apply_fir", {"signal": [1], "kernel": [1, 2], "mode": "valid"})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = main(["--tool", "resample_linear", "--args", '{"signal":[0,4],"target_length":3}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["output"] == [0.0, 2.0, 4.0]
    assert main(["--tool", "apply_fir", "--args", "{bad"]) == 1
