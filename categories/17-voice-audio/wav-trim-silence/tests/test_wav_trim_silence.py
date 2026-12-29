"""Unit tests for wav-trim-silence."""

from __future__ import annotations

import math
from pathlib import Path
import struct
import wave
import pytest

from src.wav_trim_silence import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_silence_intervals,
    detect_speech_segments,
    export_trimmed_segments,
    handle_tool_call,
    suggest_silence_threshold,
)


def _write_patterned_wav(path: Path, pattern: list[tuple[float, float]], sr: int = 8000) -> None:
    """pattern is list of (duration_sec, amp)."""
    vals: list[int] = []
    phase = 0
    for dur, amp in pattern:
        n = int(round(dur * sr))
        for _ in range(n):
            s = amp * math.sin(2.0 * math.pi * 440.0 * phase / sr)
            vals.append(max(-32768, min(32767, int(round(s * 32767.0)))))
            phase += 1
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{len(vals)}h", *vals))


def test_detect_speech_segments_two_utterances(tmp_path: Path):
    wav = tmp_path / "talk.wav"
    _write_patterned_wav(wav, [(0.4, 0.0), (0.6, 0.35), (0.6, 0.0), (0.5, 0.35), (0.4, 0.0)])
    res = detect_speech_segments(str(wav), threshold_dbfs=-35.0, min_silence_ms=300.0, min_speech_ms=200.0, pad_ms=40.0)
    assert res["segment_count"] == 2
    assert abs(res["segments"][0]["start_sec"] - 0.36) < 0.04
    assert abs(res["segments"][1]["end_sec"] - 2.14) < 0.04


def test_short_silence_is_bridged(tmp_path: Path):
    wav = tmp_path / "bridge.wav"
    _write_patterned_wav(wav, [(0.2, 0.0), (0.5, 0.3), (0.15, 0.0), (0.5, 0.3), (0.2, 0.0)])
    res = detect_speech_segments(str(wav), threshold_dbfs=-35.0, min_silence_ms=350.0)
    assert res["segment_count"] == 1


def test_detect_silence_intervals_reports_ratio(tmp_path: Path):
    wav = tmp_path / "sil.wav"
    _write_patterned_wav(wav, [(0.5, 0.0), (1.0, 0.3), (0.5, 0.0)])
    res = detect_silence_intervals(str(wav), threshold_dbfs=-35.0, min_silence_ms=300.0)
    assert res["interval_count"] == 2
    assert 45.0 < res["silence_percent"] < 55.0


def test_export_trimmed_segments_creates_clips(tmp_path: Path):
    wav = tmp_path / "src.wav"
    out_dir = tmp_path / "clips"
    _write_patterned_wav(wav, [(0.4, 0.0), (0.5, 0.3), (0.5, 0.0), (0.5, 0.3), (0.4, 0.0)])
    res = export_trimmed_segments(str(wav), str(out_dir), threshold_dbfs=-35.0, prefix="clip")
    assert res["exported_count"] == 2
    assert (out_dir / "clip_001.wav").exists()
    assert (out_dir / "clip_002.wav").exists()


def test_suggest_silence_threshold_separates_noise_and_speech(tmp_path: Path):
    wav = tmp_path / "dyn.wav"
    _write_patterned_wav(wav, [(0.5, 0.002), (1.0, 0.35), (0.5, 0.002)])
    res = suggest_silence_threshold(str(wav))
    assert res["noise_floor_dbfs"] < -45.0
    assert res["speech_p90_dbfs"] > -15.0
    assert res["noise_floor_dbfs"] < res["suggested_threshold_dbfs"] < res["speech_p90_dbfs"]


def test_all_silence_returns_zero_segments(tmp_path: Path):
    wav = tmp_path / "quiet.wav"
    _write_patterned_wav(wav, [(1.0, 0.0)])
    res = detect_speech_segments(str(wav), threshold_dbfs=-40.0)
    assert res["segment_count"] == 0
    assert res["speech_duration_sec"] == 0.0


def test_pad_merging_prevents_overlap(tmp_path: Path):
    wav = tmp_path / "close.wav"
    _write_patterned_wav(wav, [(0.3, 0.0), (0.4, 0.3), (0.12, 0.0), (0.4, 0.3), (0.3, 0.0)])
    res = detect_speech_segments(str(wav), threshold_dbfs=-35.0, min_silence_ms=80.0, pad_ms=100.0)
    assert res["segment_count"] == 1


def test_handle_tool_call_and_error_cases(tmp_path: Path):
    assert PLUGIN_ID == "superai-wav-trim-silence"
    assert len(TOOL_SPEC) == 4
    wav = tmp_path / "ok.wav"
    _write_patterned_wav(wav, [(0.5, 0.3)])
    out = handle_tool_call("detect_speech_segments", {"input_path": str(wav)})
    assert out["segment_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(FileNotFoundError):
        detect_speech_segments(str(tmp_path / "missing.wav"))
