"""Unit tests for wav-stereo-pan."""

from __future__ import annotations

import math
from pathlib import Path
import struct
import wave
import pytest

from src.wav_stereo_pan import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_pan_law_gains,
    handle_tool_call,
    measure_stereo_balance,
    mix_wav_stems,
    pan_wav_stereo,
)


def _write_mono_wav(path: Path, freq_hz: float, sr: int = 8000, sec: float = 0.25, amp: float = 0.5) -> None:
    n = int(round(sr * sec))
    vals = [int(round(amp * 32767.0 * math.sin(2.0 * math.pi * freq_hz * i / sr))) for i in range(n)]
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{n}h", *vals))


def test_compute_pan_law_constant_power():
    for pan in (-1.0, -0.5, 0.0, 0.5, 1.0):
        res = compute_pan_law_gains(pan)
        assert abs(res["power_sum"] - 1.0) < 0.001
    center = compute_pan_law_gains(0.0)
    assert abs(center["left_db"] - (-3.01)) < 0.05
    assert abs(center["right_db"] - (-3.01)) < 0.05


def test_pan_hard_left_and_right(tmp_path: Path):
    src = tmp_path / "mono.wav"
    left_out = tmp_path / "left.wav"
    right_out = tmp_path / "right.wav"
    _write_mono_wav(src, 440.0)
    pan_wav_stereo(str(src), str(left_out), pan=-1.0)
    pan_wav_stereo(str(src), str(right_out), pan=1.0)
    bl = measure_stereo_balance(str(left_out))
    br = measure_stereo_balance(str(right_out))
    assert bl["left_rms_dbfs"] > bl["right_rms_dbfs"] + 50.0
    assert br["right_rms_dbfs"] > br["left_rms_dbfs"] + 50.0


def test_mix_wav_stems_with_offset_and_mute(tmp_path: Path):
    t1 = tmp_path / "t1.wav"
    t2 = tmp_path / "t2.wav"
    t3 = tmp_path / "t3.wav"
    out = tmp_path / "master.wav"
    _write_mono_wav(t1, 330.0, sec=0.2, amp=0.4)
    _write_mono_wav(t2, 550.0, sec=0.2, amp=0.4)
    _write_mono_wav(t3, 880.0, sec=1.0, amp=0.9)
    res = mix_wav_stems(
        [
            {"path": str(t1), "pan": -0.6, "gain_db": 0.0, "offset_ms": 0.0},
            {"path": str(t2), "pan": 0.6, "gain_db": -3.0, "offset_ms": 100.0},
            {"path": str(t3), "mute": True},
        ],
        str(out),
    )
    assert out.exists()
    assert res["active_track_count"] == 2
    assert res["muted_track_count"] == 1
    assert abs(res["duration_sec"] - 0.3) < 0.01


def test_mix_soft_clip_guards_hot_sum(tmp_path: Path):
    t1 = tmp_path / "hot1.wav"
    t2 = tmp_path / "hot2.wav"
    out = tmp_path / "guarded.wav"
    _write_mono_wav(t1, 440.0, amp=0.9)
    _write_mono_wav(t2, 440.0, amp=0.9)
    res = mix_wav_stems([{"path": str(t1)}, {"path": str(t2)}], str(out), headroom_db=-1.0)
    assert res["headroom_guard_engaged"] is True
    assert res["output_peak_dbfs"] <= -0.95


def test_mix_rejects_mismatched_sample_rates(tmp_path: Path):
    t1 = tmp_path / "r8.wav"
    t2 = tmp_path / "r16.wav"
    _write_mono_wav(t1, 440.0, sr=8000)
    _write_mono_wav(t2, 440.0, sr=16000)
    with pytest.raises(ValueError, match="Sample rate mismatch"):
        mix_wav_stems([{"path": str(t1)}, {"path": str(t2)}], str(tmp_path / "bad.wav"))


def test_measure_stereo_balance_center_zero_side(tmp_path: Path):
    src = tmp_path / "c.wav"
    out = tmp_path / "c_st.wav"
    _write_mono_wav(src, 440.0)
    pan_wav_stereo(str(src), str(out), pan=0.0)
    bal = measure_stereo_balance(str(out))
    assert abs(bal["balance_r_minus_l_db"]) < 0.05
    assert bal["side_energy_ratio"] < 0.001


def test_all_muted_raises_error(tmp_path: Path):
    t1 = tmp_path / "m.wav"
    _write_mono_wav(t1, 440.0)
    with pytest.raises(ValueError, match="muted"):
        mix_wav_stems([{"path": str(t1), "mute": True}], str(tmp_path / "x.wav"))


def test_handle_tool_call_and_errors():
    assert PLUGIN_ID == "superai-wav-stereo-pan"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("compute_pan_law_gains", {"pan": 0.5})
    assert out["right_gain"] > out["left_gain"]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="pan must be"):
        compute_pan_law_gains(1.5)
