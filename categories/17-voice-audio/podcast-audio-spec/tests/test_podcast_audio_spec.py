"""Unit tests for podcast-audio-spec."""

from __future__ import annotations

import math
from pathlib import Path
import struct
import wave
import pytest

from src.podcast_audio_spec import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_wav_against_profiles,
    handle_tool_call,
    inspect_wav_header_and_stats,
    list_delivery_profiles,
    validate_delivery_profile,
)


def _write_wav(
    path: Path,
    sr: int = 48000,
    channels: int = 2,
    amp: float = 0.2,
    sec: float = 1.2,
    head_sil_sec: float = 0.0,
    tail_sil_sec: float = 0.0,
    dc: float = 0.0,
) -> None:
    n_head = int(sr * head_sil_sec)
    n_body = int(sr * sec)
    n_tail = int(sr * tail_sil_sec)
    vals: list[int] = []
    for _ in range(n_head * channels):
        vals.append(0)
    for i in range(n_body):
        s = amp * math.sin(2.0 * math.pi * 440.0 * i / sr) + dc
        s = max(-1.0, min(1.0, s))
        iv = max(-32768, min(32767, int(round(s * 32767.0))))
        for _ in range(channels):
            vals.append(iv)
    for _ in range(n_tail * channels):
        vals.append(0)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{len(vals)}h", *vals))


def test_clean_stereo_48k_passes_apple_and_ebu(tmp_path: Path):
    wav = tmp_path / "clean.wav"
    _write_wav(wav, sr=48000, channels=2, amp=0.18, sec=1.2)
    res = validate_delivery_profile(str(wav), profile="apple_podcasts")
    assert res["passed"] is True
    assert res["error_count"] == 0
    cmp_res = compare_wav_against_profiles(str(wav))
    assert "apple_podcasts" in cmp_res["passing_profiles"]
    assert "ebu_broadcast" in cmp_res["passing_profiles"]


def test_detects_wrong_sample_rate_and_channels_for_ebu(tmp_path: Path):
    wav = tmp_path / "mono16k.wav"
    _write_wav(wav, sr=16000, channels=1, amp=0.2, sec=1.2)
    res = validate_delivery_profile(str(wav), profile="ebu_broadcast")
    assert res["passed"] is False
    failed = {c["code"] for c in res["checks"] if not c["passed"]}
    assert {"sample_rate", "channels"}.issubset(failed)


def test_detects_clipping_and_excess_peak(tmp_path: Path):
    wav = tmp_path / "hot.wav"
    _write_wav(wav, sr=44100, channels=1, amp=1.0, sec=1.1)
    res = validate_delivery_profile(str(wav), profile="spotify_podcast")
    assert res["passed"] is False
    failed = {c["code"] for c in res["checks"] if not c["passed"]}
    assert "max_peak_dbfs" in failed
    assert "clipping" in failed


def test_inspect_measures_head_and_tail_silence(tmp_path: Path):
    wav = tmp_path / "sil.wav"
    _write_wav(wav, sr=16000, channels=1, amp=0.25, sec=0.5, head_sil_sec=0.4, tail_sil_sec=0.6)
    stats = inspect_wav_header_and_stats(str(wav))
    assert abs(stats["head_silence_sec"] - 0.4) < 0.02
    assert abs(stats["tail_silence_sec"] - 0.6) < 0.02


def test_dc_offset_warning_triggered(tmp_path: Path):
    wav = tmp_path / "dc.wav"
    _write_wav(wav, sr=48000, channels=2, amp=0.1, sec=1.1, dc=0.05)
    res = validate_delivery_profile(str(wav), profile="ebu_broadcast")
    by_code = {c["code"]: c for c in res["checks"]}
    assert by_code["dc_offset"]["passed"] is False
    assert by_code["dc_offset"]["severity"] == "warning"


def test_24bit_pcm_wav_supported(tmp_path: Path):
    wav = tmp_path / "pcm24.wav"
    sr = 48000
    n = sr
    raw = bytearray()
    for i in range(n):
        val = int(round(0.2 * 8388607.0 * math.sin(2.0 * math.pi * 440.0 * i / sr)))
        if val < 0:
            val += 0x1000000
        raw.extend((val & 0xFF, (val >> 8) & 0xFF, (val >> 16) & 0xFF))
    with wave.open(str(wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(3)
        wf.setframerate(sr)
        wf.writeframes(bytes(raw))
    stats = inspect_wav_header_and_stats(str(wav))
    assert stats["bit_depth"] == 24
    assert stats["sample_rate"] == 48000
    assert -15.0 < stats["peak_dbfs"] < -13.0


def test_overrides_customize_profile_bounds(tmp_path: Path):
    wav = tmp_path / "short.wav"
    _write_wav(wav, sr=44100, channels=1, amp=0.2, sec=0.5)
    res = validate_delivery_profile(str(wav), profile="apple_podcasts", overrides={"min_duration_sec": 0.2})
    assert res["passed"] is True


def test_handle_tool_call_and_error_cases():
    assert PLUGIN_ID == "superai-podcast-audio-spec"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("list_delivery_profiles", {})
    assert out["profile_count"] == 3
    assert "apple_podcasts" in list_delivery_profiles()["profiles"]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="Unknown delivery profile"):
        validate_delivery_profile("x.wav", profile="unknown_spec")
