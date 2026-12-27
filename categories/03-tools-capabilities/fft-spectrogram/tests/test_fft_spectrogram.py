"""Tests for superai-fft-spectrogram."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-fft-spectrogram"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/fft-spectrogram")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 4


def test_compute_spectrogram_shape_and_dc() -> None:
    sig = [2.0] * 64
    res = handle_tool("compute_spectrogram", {"signal": sig, "sample_rate": 64.0, "frame_size": 32, "hop_size": 16, "window": "boxcar"})
    assert res["ok"] is True
    data = res["result"]
    assert data["frame_count"] == 3
    assert data["freq_bins"] == 17
    assert data["magnitudes"][0][0] == pytest.approx(2.0, abs=1e-6)


def test_track_peaks_single_tone() -> None:
    tone = handle_tool("generate_chirp_or_tone", {"sample_rate": 64, "duration": 1.0, "freqs": [10]})["result"]["signal"]
    res = handle_tool("track_peaks", {"signal": tone, "sample_rate": 64, "frame_size": 32, "hop_size": 16, "top_k": 2})
    assert res["ok"] is True
    assert all(f == pytest.approx(10.0) for f in res["result"]["dominant_freqs_hz"])


def test_chirp_frequency_increases() -> None:
    chirp = handle_tool("generate_chirp_or_tone", {"sample_rate": 64, "duration": 2.0, "chirp_start": 4, "chirp_end": 24})["result"]["signal"]
    peaks = handle_tool("track_peaks", {"signal": chirp, "sample_rate": 64, "frame_size": 32, "hop_size": 16})
    doms = peaks["result"]["dominant_freqs_hz"]
    assert doms[-1] > doms[0] + 10.0


def test_spectral_features_pure_tone_low_flatness() -> None:
    tone = handle_tool("generate_chirp_or_tone", {"sample_rate": 64, "duration": 1.0, "freqs": [8]})["result"]["signal"]
    res = handle_tool("spectral_features", {"signal": tone, "sample_rate": 64, "frame_size": 32, "hop_size": 16, "window": "hann"})
    assert res["ok"] is True
    assert res["result"]["mean_flatness"] < 0.1
    assert res["result"]["mean_centroid_hz"] == pytest.approx(8.0, abs=1.5)


def test_windows_all_supported() -> None:
    sig = [math.sin(i * 0.5) for i in range(32)]
    for win in ("hann", "hamming", "blackman", "boxcar"):
        res = handle_tool("compute_spectrogram", {"signal": sig, "frame_size": 16, "hop_size": 8, "window": win})
        assert res["ok"] is True


def test_short_signal_zero_padded() -> None:
    res = handle_tool("compute_spectrogram", {"signal": [1, 0, -1, 0], "frame_size": 8, "hop_size": 4})
    assert res["ok"] is True
    assert res["result"]["frame_count"] == 1


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("compute_spectrogram", {"signal": [1, 2, 3, 4], "frame_size": 12})["ok"] is False
    assert handle_tool("spectral_features", {"signal": [1, 2, 3, 4], "rolloff_pct": 1.5})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "generate_chirp_or_tone", "--args", '{"sample_rate":16,"duration":1.0,"freqs":[4]}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["length"] == 16
    assert main(["--tool", "track_peaks", "--args", "{bad"]) == 1
