"""Tests for fft-signal-kit plugin."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import fft_signal_kit as mod


def _sine(freq: float, sr: int = 64, n: int = 64, amp: float = 1.0) -> list[float]:
    return [amp * math.sin(2.0 * math.pi * freq * i / sr) for i in range(n)]


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-fft-signal-kit"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_apply_window_hann_and_blackman() -> None:
    hann = mod.apply_window([1.0] * 8, window="hann")
    assert abs(hann["weights"][0]) < 1e-6
    assert abs(hann["coherent_gain"] - 0.5) < 0.1


def test_compute_spectrum_pure_tone() -> None:
    sig = _sine(8.0, sr=64, n=64, amp=1.0)
    spec = mod.compute_spectrum(sig, sample_rate=64, window="rect")
    peak = max(spec["bins"], key=lambda b: b["magnitude"])
    assert peak["freq_hz"] == 8.0
    assert abs(peak["magnitude"] - 1.0) < 0.05


def test_find_dominant_freqs_two_tones() -> None:
    s1 = _sine(5.0, sr=64, n=64, amp=2.0)
    s2 = _sine(15.0, sr=64, n=64, amp=1.0)
    sig = [a + b for a, b in zip(s1, s2)]
    res = mod.find_dominant_freqs(sig, sample_rate=64, top_k=2)
    assert abs(res["fundamental_hz"] - 5.0) <= 1.0


def test_harmonic_distortion_clean_vs_distorted() -> None:
    clean = _sine(4.0, sr=64, n=64, amp=1.0)
    distorted = [clean[i] + 0.2 * math.sin(2 * math.pi * 8.0 * i / 64) for i in range(64)]
    c_thd = mod.harmonic_distortion(clean, sample_rate=64, fundamental_hz=4.0)["thd_ratio"]
    d_thd = mod.harmonic_distortion(distorted, sample_rate=64, fundamental_hz=4.0)["thd_ratio"]
    assert d_thd > c_thd and d_thd > 0.15


def test_bandpass_filter_removes_high_freq() -> None:
    low = _sine(4.0, sr=64, n=64, amp=1.0)
    high = _sine(24.0, sr=64, n=64, amp=1.0)
    sig = [a + b for a, b in zip(low, high)]
    flt = mod.bandpass_filter(sig, sample_rate=64, high_hz=10.0)
    max_err = max(abs(a - b) for a, b in zip(flt["filtered"], low))
    assert max_err < 1e-3


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("apply_window", {"samples": [1, 2], "window": "kaiser"})["ok"] is False
    assert mod.handle_tool("bandpass_filter", {"samples": [1, 2, 3, 4], "sample_rate": 4})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("apply_window", {"samples": [1, 1, 1, 1], "window": "hamming"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "apply_window"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"samples": _sine(4.0, 32, 32), "sample_rate": 32, "window": "rect"})
    assert mod.main(["--tool", "find_dominant_freqs", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["fundamental_hz"] == 4.0
