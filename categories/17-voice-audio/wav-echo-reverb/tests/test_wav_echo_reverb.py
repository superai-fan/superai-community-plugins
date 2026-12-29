"""Unit tests for wav-echo-reverb."""

from __future__ import annotations

from pathlib import Path
import struct
import wave
import pytest

from src.wav_echo_reverb import (
    PLUGIN_ID,
    TOOL_SPEC,
    apply_comb_reverb_wav,
    apply_delay_echo_wav,
    compute_tempo_delay_ms,
    handle_tool_call,
    list_delay_presets,
)


def _write_impulse_wav(path: Path, sr: int = 8000, nframes: int = 2000, amp: float = 0.8) -> None:
    samples = [0] * nframes
    samples[10] = int(round(amp * 32767.0))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{nframes}h", *samples))


def _read_samples(path: Path) -> list[float]:
    with wave.open(str(path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    ints = struct.unpack(f"<{len(raw) // 2}h", raw)
    return [x / 32768.0 for x in ints]


def test_feedback_delay_creates_multiple_echoes(tmp_path: Path):
    src = tmp_path / "imp.wav"
    dst = tmp_path / "echo.wav"
    _write_impulse_wav(src, sr=8000, nframes=2000, amp=0.8)
    res = apply_delay_echo_wav(str(src), str(dst), delay_ms=100.0, feedback=0.5, wet=0.5, mode="feedback", tail_ms=200.0)
    samples = _read_samples(dst)
    assert res["delay_samples"] == 800
    assert res["output_frames"] == 3600
    assert abs(samples[10]) > 0.3
    assert abs(samples[810]) > 0.2
    assert abs(samples[1610]) > 0.1


def test_feedforward_delay_single_tap_only(tmp_path: Path):
    src = tmp_path / "imp_ff.wav"
    dst = tmp_path / "ff.wav"
    _write_impulse_wav(src, sr=8000, nframes=2000, amp=0.6)
    apply_delay_echo_wav(str(src), str(dst), delay_ms=100.0, feedback=0.0, wet=0.5, mode="feedforward", tail_ms=200.0)
    samples = _read_samples(dst)
    assert abs(samples[810]) > 0.2
    assert abs(samples[1610]) < 1e-4


def test_soft_clip_headroom_guard_limits_peak(tmp_path: Path):
    src = tmp_path / "hot.wav"
    dst = tmp_path / "hot_out.wav"
    samples = [int(round(0.95 * 32767.0))] * 1600
    with wave.open(str(src), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(8000)
        wf.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    res = apply_delay_echo_wav(str(src), str(dst), delay_ms=10.0, feedback=0.75, wet=0.8, headroom_db=-1.0)
    assert res["headroom_guard_engaged"] is True
    assert res["output_peak_dbfs"] <= -0.95


def test_comb_reverb_adds_diffuse_tail(tmp_path: Path):
    src = tmp_path / "dry.wav"
    dst = tmp_path / "verb.wav"
    _write_impulse_wav(src, sr=8000, nframes=1200, amp=0.8)
    res = apply_comb_reverb_wav(str(src), str(dst), room_size=0.6, damping=0.35, wet=0.5, tail_ms=300.0)
    samples = _read_samples(dst)
    tail_energy = sum(s * s for s in samples[1200:])
    assert res["output_frames"] == 3600
    assert tail_energy > 0.0005


def test_compute_tempo_delay_ms_exact():
    res = compute_tempo_delay_ms(bpm=120.0, feedback=0.5, subdivisions=["1/4", "1/8", "1/8d"])
    by_sub = {r["subdivision"]: r for r in res["timings"]}
    assert by_sub["1/4"]["delay_ms"] == 500.0
    assert by_sub["1/8"]["delay_ms"] == 250.0
    assert by_sub["1/8d"]["delay_ms"] == 375.0
    assert by_sub["1/4"]["rt60_tail_ms"] > 4000.0


def test_list_delay_presets():
    res = list_delay_presets()
    assert res["preset_count"] >= 4
    assert "voice_slapback" in res["presets"]
    assert "warm_hall" in res["presets"]


def test_handle_tool_call_dispatch_and_errors():
    assert PLUGIN_ID == "superai-wav-echo-reverb"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("compute_tempo_delay_ms", {"bpm": 100})
    assert out["timings"][0]["delay_ms"] == 600.0
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("invalid_fx", {})
    with pytest.raises(ValueError, match="bpm"):
        compute_tempo_delay_ms(bpm=0)
    with pytest.raises(ValueError, match="Unsupported delay mode"):
        apply_delay_echo_wav("a.wav", "b.wav", mode="reverse")


def test_validation_rejects_bad_feedback_and_room_size():
    with pytest.raises(ValueError, match="feedback"):
        compute_tempo_delay_ms(bpm=120, feedback=1.0)
    with pytest.raises(ValueError, match="room_size"):
        apply_comb_reverb_wav("a.wav", "b.wav", room_size=1.5)
