"""Unit tests for wav-eq-biquad."""

from __future__ import annotations

import math
from pathlib import Path
import struct
import wave
import pytest

from src.wav_eq_biquad import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_wav_band_energy,
    apply_biquad_eq_wav,
    compute_eq_response,
    handle_tool_call,
    list_eq_presets,
)


def _write_tone_wav(path: Path, freq_hz: float, sr: int = 16000, amp: float = 0.5, sec: float = 0.5) -> None:
    n = int(sr * sec)
    samples = [int(round(amp * 32767.0 * math.sin(2.0 * math.pi * freq_hz * i / sr))) for i in range(n)]
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{n}h", *samples))


def test_highpass_attenuates_low_rumble(tmp_path: Path):
    src = tmp_path / "low.wav"
    dst = tmp_path / "low_hp.wav"
    _write_tone_wav(src, freq_hz=40.0, sr=16000, amp=0.5, sec=0.5)
    res = apply_biquad_eq_wav(
        str(src),
        str(dst),
        bands=[{"type": "highpass", "freq_hz": 200.0, "q": 0.707}],
    )
    assert dst.exists()
    assert res["output_rms_dbfs"] < res["input_rms_dbfs"] - 10.0


def test_lowpass_attenuates_high_tone(tmp_path: Path):
    src = tmp_path / "high.wav"
    dst = tmp_path / "high_lp.wav"
    _write_tone_wav(src, freq_hz=5000.0, sr=16000, amp=0.5, sec=0.5)
    res = apply_biquad_eq_wav(
        str(src),
        str(dst),
        bands=[{"type": "lowpass", "freq_hz": 500.0, "q": 0.707}],
    )
    assert res["output_rms_dbfs"] < res["input_rms_dbfs"] - 15.0


def test_peaking_eq_boost_and_clip_guard(tmp_path: Path):
    src = tmp_path / "mid.wav"
    dst = tmp_path / "mid_boost.wav"
    _write_tone_wav(src, freq_hz=1000.0, sr=16000, amp=0.6, sec=0.3)
    res = apply_biquad_eq_wav(
        str(src),
        str(dst),
        bands=[{"type": "peaking", "freq_hz": 1000.0, "q": 1.0, "gain_db": 9.0}],
        clip_guard=True,
        headroom_db=-1.0,
    )
    assert res["clip_guard_engaged"] is True
    assert res["output_peak_dbfs"] <= -0.95
    assert res["trim_gain_db"] < 0.0


def test_compute_eq_response_peaking_gain():
    res = compute_eq_response(
        sample_rate=48000,
        bands=[{"type": "peaking", "freq_hz": 1000.0, "q": 1.5, "gain_db": 6.0}],
        frequencies_hz=[100.0, 1000.0, 10000.0],
    )
    pts = {round(p["freq_hz"]): p["magnitude_db"] for p in res["response"]}
    assert abs(pts[1000] - 6.0) < 0.15
    assert abs(pts[100]) < 0.25
    assert abs(pts[10000]) < 0.25


def test_shelf_filters_response():
    res = compute_eq_response(
        sample_rate=48000,
        bands=[
            {"type": "lowshelf", "freq_hz": 200.0, "q": 0.707, "gain_db": 4.0},
            {"type": "highshelf", "freq_hz": 4000.0, "q": 0.707, "gain_db": -4.0},
        ],
        frequencies_hz=[50.0, 1000.0, 12000.0],
    )
    pts = {round(p["freq_hz"]): p["magnitude_db"] for p in res["response"]}
    assert pts[50] > 3.0
    assert abs(pts[1000]) < 0.8
    assert pts[12000] < -3.0


def test_preset_podcast_voice_runs(tmp_path: Path):
    src = tmp_path / "voice.wav"
    dst = tmp_path / "voice_eq.wav"
    _write_tone_wav(src, freq_hz=400.0, sr=48000, amp=0.4, sec=0.1)
    presets = list_eq_presets()
    assert "podcast_voice" in presets["presets"]
    res = apply_biquad_eq_wav(str(src), str(dst), preset="podcast_voice")
    assert res["band_count"] == 4
    assert dst.exists()


def test_analyze_wav_band_energy_distinguishes_bands(tmp_path: Path):
    low_wav = tmp_path / "low_e.wav"
    high_wav = tmp_path / "high_e.wav"
    _write_tone_wav(low_wav, freq_hz=100.0, sr=16000, amp=0.4, sec=0.5)
    _write_tone_wav(high_wav, freq_hz=6000.0, sr=16000, amp=0.4, sec=0.5)
    low_res = analyze_wav_band_energy(str(low_wav))
    high_res = analyze_wav_band_energy(str(high_wav))
    assert low_res["band_energy_ratio"]["low"] > 0.7
    assert high_res["band_energy_ratio"]["high"] > 0.7


def test_handle_tool_call_and_validation_errors():
    assert PLUGIN_ID == "superai-wav-eq-biquad"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("list_eq_presets", {})
    assert out["preset_count"] >= 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("invalid_tool", {})
    with pytest.raises(ValueError, match="Nyquist"):
        compute_eq_response(16000, [{"type": "lowpass", "freq_hz": 9000.0}])
    with pytest.raises(ValueError, match="Unsupported biquad"):
        compute_eq_response(16000, [{"type": "notch_invalid", "freq_hz": 1000.0}])
