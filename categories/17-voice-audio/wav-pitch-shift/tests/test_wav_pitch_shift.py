"""Unit tests for wav-pitch-shift plugin."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    change_wav_speed,
    handle_tool_call,
    preview_resample_stats,
    resample_wav,
    shift_wav_semitones,
)


def _write_sine(path: Path, freq: float = 440.0, sr: int = 16000, sec: float = 0.5, amp: float = 0.5) -> Path:
    n = int(sr * sec)
    pcm = [int(round(amp * math.sin(2.0 * math.pi * freq * i / sr) * 32767.0)) for i in range(n)]
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{n}h", *pcm))
    return path


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wav-pitch-shift"
    assert {t["name"] for t in TOOL_SPEC} == {
        "resample_wav",
        "change_wav_speed",
        "shift_wav_semitones",
        "preview_resample_stats",
    }


def test_resample_wav_preserves_duration(tmp_path: Path) -> None:
    src = _write_sine(tmp_path / "src.wav", sr=16000, sec=0.5)
    out = tmp_path / "out8k.wav"
    res = resample_wav(src, out, target_rate=8000, method="cubic")
    assert out.exists()
    assert res["sample_rate"] == 8000
    assert res["frames"] == 4000
    assert abs(res["duration_sec"] - 0.5) < 0.01


def test_resample_wav_linear_upsample(tmp_path: Path) -> None:
    src = _write_sine(tmp_path / "src.wav", sr=8000, sec=0.25)
    out = tmp_path / "out16k.wav"
    res = resample_wav(src, out, target_rate=16000, method="linear")
    assert res["frames"] == 4000
    assert res["method"] == "linear"


def test_change_wav_speed_doubles_and_halves(tmp_path: Path) -> None:
    src = _write_sine(tmp_path / "src.wav", sr=16000, sec=0.4)
    fast = change_wav_speed(src, tmp_path / "fast.wav", speed=2.0)
    slow = change_wav_speed(src, tmp_path / "slow.wav", speed=0.5)
    assert abs(fast["duration_sec"] - 0.2) < 0.01
    assert abs(fast["semitone_shift"] - 12.0) < 0.05
    assert abs(slow["duration_sec"] - 0.8) < 0.01
    assert abs(slow["semitone_shift"] + 12.0) < 0.05


def test_shift_wav_semitones_octave_down(tmp_path: Path) -> None:
    src = _write_sine(tmp_path / "src.wav", sr=16000, sec=0.3)
    res = shift_wav_semitones(src, tmp_path / "down.wav", semitones=-12.0)
    assert abs(res["duration_sec"] - 0.6) < 0.01
    assert res["requested_semitones"] == -12.0


def test_preview_resample_stats_math() -> None:
    stats = preview_resample_stats(48000, 48000, target_rate=16000, speed=1.5)
    assert stats["source_duration_sec"] == 1.0
    assert abs(stats["output_duration_sec"] - 0.667) < 0.005
    assert stats["semitone_shift"] > 7.0


def test_cubic_overshoot_peak_limited(tmp_path: Path) -> None:
    hot = _write_sine(tmp_path / "hot.wav", freq=2000.0, sr=8000, sec=0.2, amp=0.98)
    res = resample_wav(hot, tmp_path / "safe.wav", target_rate=16000, max_peak_dbfs=-1.0)
    assert res["peak_dbfs"] <= -0.9


def test_handle_tool_call_and_errors(tmp_path: Path) -> None:
    res = handle_tool_call("preview_resample_stats", {"source_rate": 44100, "source_frames": 44100})
    assert res["output_frames"] == 44100
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="target_rate"):
        resample_wav(tmp_path / "x.wav", tmp_path / "y.wav", target_rate=1000)
    with pytest.raises(FileNotFoundError):
        change_wav_speed(tmp_path / "missing.wav", tmp_path / "y.wav", speed=1.5)
