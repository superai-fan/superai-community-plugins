"""Unit tests for wav-pitch-detect."""

from __future__ import annotations

import math
from pathlib import Path
import struct
import wave
import pytest

from src.wav_pitch_detect import (
    PLUGIN_ID,
    TOOL_SPEC,
    estimate_dominant_pitch,
    freq_to_musical_note,
    handle_tool_call,
    note_to_freq_hz,
    track_wav_pitch,
)


def _write_sine_wav(path: Path, freq_hz: float, sr: int = 16000, sec: float = 0.35, amp: float = 0.6) -> None:
    n = int(round(sr * sec))
    vals = [int(round(amp * 32767.0 * math.sin(2.0 * math.pi * freq_hz * i / sr))) for i in range(n)]
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{n}h", *vals))


def test_track_440hz_sine_detects_a4(tmp_path: Path):
    wav = tmp_path / "a4.wav"
    _write_sine_wav(wav, 440.0, sr=16000, sec=0.35)
    res = track_wav_pitch(str(wav))
    assert res["voiced_ratio"] > 0.9
    assert abs(res["median_f0_hz"] - 440.0) < 2.0


def test_estimate_dominant_pitch_261hz_is_c4(tmp_path: Path):
    wav = tmp_path / "c4.wav"
    _write_sine_wav(wav, 261.63, sr=16000, sec=0.35)
    dom = estimate_dominant_pitch(str(wav))
    assert dom["voiced"] is True
    assert dom["note"] == "C4"
    assert dom["in_tune"] is True


def test_silence_returns_unvoiced(tmp_path: Path):
    wav = tmp_path / "silent.wav"
    _write_sine_wav(wav, 440.0, sr=16000, sec=0.25, amp=0.0)
    dom = estimate_dominant_pitch(str(wav))
    assert dom["voiced"] is False
    assert dom["voiced_ratio"] == 0.0
    assert dom["dominant_hz"] == 0.0


def test_freq_to_musical_note_with_cents():
    exact = freq_to_musical_note(440.0)
    assert exact["note"] == "A4"
    assert exact["midi"] == 69
    assert exact["cents_offset"] == 0.0
    sharp = freq_to_musical_note(446.0)
    assert sharp["note"] == "A4"
    assert sharp["cents_offset"] > 20.0
    assert sharp["in_tune"] is False


def test_note_to_freq_hz_roundtrip():
    c4 = note_to_freq_hz("C4")
    bb4 = note_to_freq_hz("Bb4")
    assert abs(c4["freq_hz"] - 261.626) < 0.05
    assert bb4["canonical_note"] == "A#4"
    assert bb4["midi"] == 70


def test_track_handles_custom_a4_reference(tmp_path: Path):
    wav = tmp_path / "a432.wav"
    _write_sine_wav(wav, 432.0, sr=16000, sec=0.3)
    dom = estimate_dominant_pitch(str(wav), a4_hz=432.0)
    assert dom["note"] == "A4"
    assert abs(dom["cents_offset"]) < 5.0


def test_voiced_ratio_reflects_half_silence(tmp_path: Path):
    wav = tmp_path / "half.wav"
    sr = 16000
    tone = [int(round(0.6 * 32767.0 * math.sin(2.0 * math.pi * 330.0 * i / sr))) for i in range(4000)]
    vals = tone + [0] * 4000
    with wave.open(str(wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{len(vals)}h", *vals))
    res = track_wav_pitch(str(wav))
    assert 0.3 < res["voiced_ratio"] < 0.7


def test_handle_tool_call_and_errors():
    assert PLUGIN_ID == "superai-wav-pitch-detect"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("freq_to_musical_note", {"freq_hz": 880.0})
    assert out["note"] == "A5"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="positive"):
        freq_to_musical_note(0.0)
    with pytest.raises(ValueError, match="Invalid musical note"):
        note_to_freq_hz("H9")
