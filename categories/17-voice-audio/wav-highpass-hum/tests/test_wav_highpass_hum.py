"""Unit tests for wav-highpass-hum."""

from __future__ import annotations

import math
from pathlib import Path
import struct
import wave
import pytest

from src.wav_highpass_hum import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_mains_hum,
    handle_tool_call,
    preview_notch_attenuation,
    remove_dc_offset_wav,
    remove_mains_hum_wav,
)


def _write_mix_wav(path: Path, hum_hz: float, voice_hz: float = 440.0, dc: float = 0.0, sr: int = 8000, sec: float = 1.0) -> None:
    n = int(round(sr * sec))
    vals = []
    for i in range(n):
        t = i / sr
        s = dc + 0.25 * math.sin(2.0 * math.pi * voice_hz * t) + 0.2 * math.sin(2.0 * math.pi * hum_hz * t)
        s = max(-1.0, min(1.0, s))
        vals.append(max(-32768, min(32767, int(round(s * 32767.0)))))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{n}h", *vals))


def test_detect_mains_hum_60hz(tmp_path: Path):
    wav = tmp_path / "h60.wav"
    _write_mix_wav(wav, hum_hz=60.0)
    det = detect_mains_hum(str(wav))
    assert det["dominant_hum_hz"] == 60
    assert det["hum_detected"] is True
    assert det["hum_60hz_dbfs"] > det["hum_50hz_dbfs"] + 15.0


def test_detect_mains_hum_50hz(tmp_path: Path):
    wav = tmp_path / "h50.wav"
    _write_mix_wav(wav, hum_hz=50.0)
    det = detect_mains_hum(str(wav))
    assert det["dominant_hum_hz"] == 50
    assert det["hum_detected"] is True


def test_remove_mains_hum_attenuates_60hz_and_dc(tmp_path: Path):
    src = tmp_path / "dirty.wav"
    dst = tmp_path / "clean.wav"
    _write_mix_wav(src, hum_hz=60.0, voice_hz=440.0, dc=0.1, sec=1.2)
    res = remove_mains_hum_wav(str(src), str(dst), hum_hz="auto", harmonics=3, notch_q=20.0)
    assert dst.exists()
    assert res["target_hum_hz"] == 60.0
    assert res["notch_freqs_hz"] == [60.0, 120.0, 180.0]
    assert res["hum_attenuation_db"] > 15.0
    assert abs(res["dc_after"]) < abs(res["dc_before"])


def test_remove_dc_offset_wav_centers_signal(tmp_path: Path):
    src = tmp_path / "dc_in.wav"
    dst = tmp_path / "dc_out.wav"
    _write_mix_wav(src, hum_hz=60.0, dc=0.2, sec=0.5)
    res = remove_dc_offset_wav(str(src), str(dst))
    assert abs(res["dc_before"][0] - 0.2) < 0.01
    assert abs(res["dc_after"][0]) < 1e-5


def test_preview_notch_attenuation_deep_at_target():
    res = preview_notch_attenuation(sample_rate=48000, hum_hz=60.0, notch_q=25.0)
    by_f = {p["freq_hz"]: p["magnitude_db"] for p in res["points"]}
    assert by_f[60.0] < -40.0
    assert by_f[40.0] > -1.0
    assert by_f[80.0] > -1.0


def test_remove_mains_hum_explicit_50hz(tmp_path: Path):
    src = tmp_path / "e50.wav"
    dst = tmp_path / "e50_out.wav"
    _write_mix_wav(src, hum_hz=50.0, sec=1.0)
    res = remove_mains_hum_wav(str(src), str(dst), hum_hz=50.0, harmonics=2)
    assert res["notch_freqs_hz"] == [50.0, 100.0]
    assert res["hum_attenuation_db"] > 12.0


def test_validation_rejects_bad_q_and_freq(tmp_path: Path):
    with pytest.raises(ValueError, match="notch_q"):
        preview_notch_attenuation(sample_rate=48000, hum_hz=60.0, notch_q=0.1)
    with pytest.raises(ValueError, match="Nyquist"):
        preview_notch_attenuation(sample_rate=8000, hum_hz=5000.0)


def test_handle_tool_call_and_errors():
    assert PLUGIN_ID == "superai-wav-highpass-hum"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("preview_notch_attenuation", {"sample_rate": 48000, "hum_hz": 50.0})
    assert out["hum_hz"] == 50.0
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
