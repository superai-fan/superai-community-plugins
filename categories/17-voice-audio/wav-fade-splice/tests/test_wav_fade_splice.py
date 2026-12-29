"""Unit tests for wav-fade-splice."""

from __future__ import annotations

import math
from pathlib import Path
import struct
import wave
import pytest

from src.wav_fade_splice import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_clip_compatibility,
    generate_crossfade_curve,
    handle_tool_call,
    plan_splice_timeline,
    splice_wav_clips,
)


def _write_tone(path: Path, freq_hz: float, sr: int = 8000, channels: int = 1, sec: float = 0.5, amp: float = 0.5) -> None:
    n = int(round(sr * sec))
    vals: list[int] = []
    for i in range(n):
        iv = int(round(amp * 32767.0 * math.sin(2.0 * math.pi * freq_hz * i / sr)))
        for _ in range(channels):
            vals.append(iv)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{len(vals)}h", *vals))


def test_splice_equal_power_crossfade_duration_matches(tmp_path: Path):
    c1 = tmp_path / "c1.wav"
    c2 = tmp_path / "c2.wav"
    out = tmp_path / "joined.wav"
    _write_tone(c1, 440.0, sec=0.5)
    _write_tone(c2, 660.0, sec=0.5)
    res = splice_wav_clips([str(c1), str(c2)], str(out), crossfade_ms=100.0, curve="equal_power")
    assert out.exists()
    assert abs(res["total_duration_sec"] - 0.9) < 0.01
    assert res["timeline"][1]["overlap_in_ms"] == 100.0


def test_splice_linear_with_gap_insertion(tmp_path: Path):
    c1 = tmp_path / "a.wav"
    c2 = tmp_path / "b.wav"
    out = tmp_path / "gapped.wav"
    _write_tone(c1, 300.0, sec=0.4)
    _write_tone(c2, 500.0, sec=0.4)
    res = splice_wav_clips([str(c1), str(c2)], str(out), gap_ms=200.0, curve="linear")
    assert abs(res["total_duration_sec"] - 1.0) < 0.01
    with wave.open(str(out), "rb") as wf:
        assert wf.getnframes() == 8000


def test_plan_splice_timeline_matches_actual(tmp_path: Path):
    c1 = tmp_path / "p1.wav"
    c2 = tmp_path / "p2.wav"
    c3 = tmp_path / "p3.wav"
    out = tmp_path / "p_out.wav"
    _write_tone(c1, 220.0, sec=0.5)
    _write_tone(c2, 330.0, sec=0.5)
    _write_tone(c3, 440.0, sec=0.5)
    plan = plan_splice_timeline([str(c1), str(c2), str(c3)], crossfade_ms=100.0)
    actual = splice_wav_clips([str(c1), str(c2), str(c3)], str(out), crossfade_ms=100.0)
    assert plan["total_frames"] == actual["total_frames"]
    assert abs(plan["total_duration_sec"] - 1.3) < 0.01


def test_check_clip_compatibility_detects_mismatch(tmp_path: Path):
    c1 = tmp_path / "s8k.wav"
    c2 = tmp_path / "s16k.wav"
    _write_tone(c1, 440.0, sr=8000, channels=1, sec=0.2)
    _write_tone(c2, 440.0, sr=16000, channels=2, sec=0.2)
    compat = check_clip_compatibility([str(c1), str(c2)])
    assert compat["compatible"] is False
    assert len(compat["mismatches"]) == 1
    with pytest.raises(ValueError, match="Incompatible"):
        splice_wav_clips([str(c1), str(c2)], str(tmp_path / "bad.wav"))


def test_generate_crossfade_curve_equal_power_constant_energy():
    ep = generate_crossfade_curve(curve="equal_power", steps=5)
    assert ep["steps"] == 5
    for pt in ep["points"]:
        assert abs(pt["power_sum"] - 1.0) < 0.001


def test_generate_crossfade_curve_linear_midpoint():
    lin = generate_crossfade_curve(curve="linear", steps=3)
    mid = lin["points"][1]
    assert mid["fade_out"] == 0.5
    assert mid["fade_in"] == 0.5


def test_edge_fade_attenuates_boundaries(tmp_path: Path):
    c1 = tmp_path / "edge.wav"
    out = tmp_path / "faded.wav"
    _write_tone(c1, 440.0, sr=8000, sec=0.5, amp=0.8)
    splice_wav_clips([str(c1)], str(out), edge_fade_ms=100.0, curve="equal_power")
    with wave.open(str(out), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    ints = struct.unpack(f"<{len(raw) // 2}h", raw)
    assert ints[0] == 0
    assert abs(ints[-1]) <= 1


def test_handle_tool_call_and_error_cases():
    assert PLUGIN_ID == "superai-wav-fade-splice"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("generate_crossfade_curve", {"curve": "linear", "steps": 3})
    assert out["curve"] == "linear"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Unsupported fade curve"):
        generate_crossfade_curve(curve="exponential")
