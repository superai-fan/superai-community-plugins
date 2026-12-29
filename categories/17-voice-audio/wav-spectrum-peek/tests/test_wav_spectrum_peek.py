"""Unit tests for wav-spectrum-peek plugin."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_wav_spectrum,
    compare_wav_spectra,
    estimate_wav_pitch,
    handle_tool_call,
    render_ascii_spectrum,
)


def _write_sine_wav(path: Path, freq_hz: float, sr: int = 16000, sec: float = 0.4, amp: float = 0.5) -> Path:
    n = int(sr * sec)
    samples = [int(round(amp * math.sin(2.0 * math.pi * freq_hz * i / sr) * 32767.0)) for i in range(n)]
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{n}h", *samples))
    return path


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wav-spectrum-peek"
    assert {t["name"] for t in TOOL_SPEC} == {
        "analyze_wav_spectrum",
        "estimate_wav_pitch",
        "render_ascii_spectrum",
        "compare_wav_spectra",
    }


def test_analyze_spectrum_identifies_low_and_high_tones(tmp_path: Path) -> None:
    low = _write_sine_wav(tmp_path / "low.wav", 180.0)
    high = _write_sine_wav(tmp_path / "high.wav", 3200.0)
    r_low = analyze_wav_spectrum(low, fft_size=1024)
    r_high = analyze_wav_spectrum(high, fft_size=1024)
    assert r_low["bands"]["bass"]["share_pct"] > 70.0
    assert r_high["bands"]["upper_mid"]["share_pct"] > 70.0
    assert r_high["spectral_centroid_hz"] > r_low["spectral_centroid_hz"] * 10.0
    assert r_low["spectral_flatness"] < 0.1


def test_estimate_pitch_detects_a4_440hz(tmp_path: Path) -> None:
    a4 = _write_sine_wav(tmp_path / "a4.wav", 440.0, sr=16000, sec=0.5)
    res = estimate_wav_pitch(a4, fft_size=2048)
    assert abs(res["fft_pitch_hz"] - 440.0) < 3.0
    assert abs(res["zcr_pitch_hz"] - 440.0) < 5.0
    assert res["note"] == "A4"
    assert res["midi"] == 69


def test_render_ascii_spectrum_format(tmp_path: Path) -> None:
    wav_file = _write_sine_wav(tmp_path / "mid.wav", 1000.0)
    out = render_ascii_spectrum(wav_file, bar_width=20)
    assert "Spectrum (" in out["ascii_chart"]
    assert "mid" in out["ascii_chart"]
    assert "#" in out["ascii_chart"]


def test_compare_wav_spectra_similarity(tmp_path: Path) -> None:
    a1 = _write_sine_wav(tmp_path / "a1.wav", 440.0)
    a2 = _write_sine_wav(tmp_path / "a2.wav", 445.0)
    b = _write_sine_wav(tmp_path / "b.wav", 5000.0)
    same = compare_wav_spectra(a1, a2)
    diff = compare_wav_spectra(a1, b)
    assert same["cosine_similarity"] > 0.99
    assert diff["cosine_similarity"] < 0.2
    assert diff["centroid_delta_hz"] > 3000.0


def test_analyze_finds_dominant_peak_note(tmp_path: Path) -> None:
    c5 = _write_sine_wav(tmp_path / "c5.wav", 523.25)
    res = analyze_wav_spectrum(c5, fft_size=2048, top_peaks=3)
    assert res["top_peaks"][0]["note"] == "C5"


def test_analyze_stereo_wav_downmixes(tmp_path: Path) -> None:
    sr, n = 16000, 4096
    interleaved = []
    for i in range(n):
        v = int(round(0.4 * math.sin(2.0 * math.pi * 880.0 * i / sr) * 32767.0))
        interleaved.extend([v, v])
    st = tmp_path / "stereo.wav"
    with wave.open(str(st), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{len(interleaved)}h", *interleaved))
    res = estimate_wav_pitch(st, fft_size=2048)
    assert res["note"] == "A5"


def test_handle_tool_call_and_errors(tmp_path: Path) -> None:
    wav_file = _write_sine_wav(tmp_path / "tone.wav", 440.0)
    out = handle_tool_call("render_ascii_spectrum", {"input_path": str(wav_file)})
    assert "ascii_chart" in out
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(FileNotFoundError):
        analyze_wav_spectrum(tmp_path / "missing.wav")
