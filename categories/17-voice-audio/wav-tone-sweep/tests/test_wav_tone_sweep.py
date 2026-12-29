"""Unit tests for wav-tone-sweep."""

from __future__ import annotations

import math
from pathlib import Path
import struct
import wave
import pytest

from src.wav_tone_sweep import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_dtmf_wav,
    generate_stereo_id_wav,
    generate_sweep_wav,
    handle_tool_call,
    measure_tone_thd,
)


def _write_tone(path: Path, freq_hz: float, add_h2: float = 0.0, sr: int = 16000, sec: float = 0.4) -> None:
    n = int(round(sr * sec))
    vals = []
    for i in range(n):
        s = 0.5 * math.sin(2.0 * math.pi * freq_hz * i / sr)
        if add_h2:
            s += add_h2 * math.sin(2.0 * math.pi * freq_hz * 2.0 * i / sr)
        vals.append(max(-32768, min(32767, int(round(s * 32767.0)))))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{n}h", *vals))


def test_generate_log_and_linear_sweeps(tmp_path: Path):
    w_log = tmp_path / "log.wav"
    w_lin = tmp_path / "lin.wav"
    r_log = generate_sweep_wav(str(w_log), start_hz=100.0, end_hz=4000.0, duration_sec=0.5, sample_rate=16000, mode="log")
    r_lin = generate_sweep_wav(str(w_lin), start_hz=100.0, end_hz=4000.0, duration_sec=0.5, sample_rate=16000, mode="linear")
    assert w_log.exists() and w_lin.exists()
    assert r_log["frames"] == 8000
    assert r_lin["peak_dbfs"] <= -2.9
    assert w_log.read_bytes() != w_lin.read_bytes()


def test_generate_dtmf_wav_duration_and_valid(tmp_path: Path):
    out = tmp_path / "dtmf.wav"
    res = generate_dtmf_wav("123*#", str(out), tone_ms=100.0, gap_ms=50.0, sample_rate=8000)
    assert out.exists()
    assert res["digit_count"] == 5
    # 5*100ms + 4*50ms = 700ms
    assert abs(res["duration_sec"] - 0.7) < 0.01


def test_generate_stereo_id_wav_separates_channels(tmp_path: Path):
    out = tmp_path / "id.wav"
    res = generate_stereo_id_wav(str(out), segment_ms=200.0, gap_ms=100.0, sample_rate=8000)
    assert res["channels"] == 2
    with wave.open(str(out), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    ints = struct.unpack(f"<{len(raw) // 2}h", raw)
    # First segment is left-only
    left_seg_r = [ints[i + 1] for i in range(0, 1600 * 2, 2)]
    left_seg_l = [ints[i] for i in range(0, 1600 * 2, 2)]
    assert max(abs(x) for x in left_seg_l) > 5000
    assert max(abs(x) for x in left_seg_r) == 0


def test_measure_tone_thd_clean_vs_distorted(tmp_path: Path):
    clean = tmp_path / "clean.wav"
    dist = tmp_path / "dist.wav"
    _write_tone(clean, 500.0, add_h2=0.0)
    _write_tone(dist, 500.0, add_h2=0.1)
    rc = measure_tone_thd(str(clean), 500.0)
    rd = measure_tone_thd(str(dist), 500.0)
    assert rc["thd_percent"] < 0.5
    assert rd["thd_percent"] > 15.0


def test_sweep_rejects_above_nyquist(tmp_path: Path):
    with pytest.raises(ValueError, match="Nyquist"):
        generate_sweep_wav(str(tmp_path / "bad.wav"), start_hz=100.0, end_hz=9000.0, sample_rate=16000)


def test_dtmf_rejects_invalid_character(tmp_path: Path):
    with pytest.raises(ValueError, match="Unsupported DTMF"):
        generate_dtmf_wav("12X", str(tmp_path / "bad.wav"))


def test_sweep_respects_peak_dbfs(tmp_path: Path):
    out = tmp_path / "p.wav"
    res = generate_sweep_wav(str(out), start_hz=200.0, end_hz=2000.0, duration_sec=0.3, sample_rate=16000, peak_dbfs=-9.0)
    assert abs(res["peak_dbfs"] - (-9.0)) < 0.25


def test_handle_tool_call_and_errors(tmp_path: Path):
    assert PLUGIN_ID == "superai-wav-tone-sweep"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("generate_dtmf_wav", {"digits": "0", "output_path": str(tmp_path / "d0.wav")})
    assert out["digit_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Unsupported sweep mode"):
        generate_sweep_wav(str(tmp_path / "z.wav"), mode="random")
