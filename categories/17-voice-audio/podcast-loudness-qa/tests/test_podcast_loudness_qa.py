"""Unit tests for podcast-loudness-qa plugin."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_wav_loudness,
    check_stereo_phase,
    detect_silence_gaps,
    handle_tool_call,
    recommend_gain_adjustment,
)


def _write_wav(path: Path, channels: list[list[float]], sr: int = 16000) -> Path:
    n_ch = len(channels)
    frames = len(channels[0])
    interleaved: list[int] = []
    for i in range(frames):
        for ch in range(n_ch):
            s = max(-1.0, min(1.0, channels[ch][i]))
            interleaved.append(int(round(s * 32767.0)))
    raw = struct.pack(f"<{len(interleaved)}h", *interleaved)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(n_ch)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(raw)
    return path


def _sine(amp: float, freq: float, sec: float, sr: int = 16000, phase: float = 0.0) -> list[float]:
    count = int(sr * sec)
    return [amp * math.sin(2.0 * math.pi * freq * i / sr + phase) for i in range(count)]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-podcast-loudness-qa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_wav_loudness",
        "recommend_gain_adjustment",
        "detect_silence_gaps",
        "check_stereo_phase",
    }


def test_audit_wav_loudness_quiet_and_hot_tracks(tmp_path: Path) -> None:
    quiet = _write_wav(tmp_path / "quiet.wav", [_sine(0.05, 440.0, 1.5)])
    hot = _write_wav(tmp_path / "hot.wav", [_sine(0.95, 1000.0, 1.5)])
    q_rep = audit_wav_loudness(quiet, target_lufs=-16.0)
    h_rep = audit_wav_loudness(hot, target_lufs=-16.0)
    assert any(i["code"] == "too_quiet" for i in q_rep["issues"])
    assert h_rep["metrics"]["integrated_lufs"] > q_rep["metrics"]["integrated_lufs"] + 20.0
    assert any(i["code"] in ("too_loud", "true_peak_exceeded") for i in h_rep["issues"])


def test_recommend_gain_adjustment_limiter_flag(tmp_path: Path) -> None:
    quiet = _write_wav(tmp_path / "quiet.wav", [_sine(0.1, 440.0, 1.0)])
    rec = recommend_gain_adjustment(quiet, preset="podcast_stereo")
    assert rec["needed_gain_db"] > 0.0
    assert rec["recommended_gain_linear"] > 1.0

    spiky = _write_wav(tmp_path / "spiky.wav", [_sine(0.08, 440.0, 1.0)])
    spiky_data = _sine(0.05, 440.0, 1.0)
    spiky_data[500] = 0.99
    _write_wav(spiky, [spiky_data])
    rec_spike = recommend_gain_adjustment(spiky, preset="streaming")
    assert rec_spike["needs_limiter"] is True


def test_detect_silence_gaps_finds_leading_middle_trailing(tmp_path: Path) -> None:
    sr = 8000
    sig = [0.0] * (sr // 2) + _sine(0.4, 440.0, 0.5, sr) + [0.0] * sr + _sine(0.4, 440.0, 0.5, sr) + [0.0] * (sr // 2)
    wav_file = _write_wav(tmp_path / "gaps.wav", [sig], sr=sr)
    res = detect_silence_gaps(wav_file, threshold_dbfs=-45.0, min_gap_ms=400.0)
    assert res["gap_count"] == 3
    assert res["total_silence_sec"] >= 1.8
    assert res["silence_ratio"] > 0.5


def test_check_stereo_phase_healthy_and_inverted(tmp_path: Path) -> None:
    left = _sine(0.4, 440.0, 0.5)
    inv_right = [-x for x in left]
    same = _write_wav(tmp_path / "same.wav", [left, left])
    inverted = _write_wav(tmp_path / "inv.wav", [left, inv_right])
    ok_res = check_stereo_phase(same)
    bad_res = check_stereo_phase(inverted)
    assert ok_res["status"] == "healthy"
    assert ok_res["phase_correlation"] > 0.99
    assert bad_res["status"] == "phase_inverted_risk"
    assert bad_res["phase_correlation"] < -0.99


def test_check_stereo_phase_mono_and_imbalanced(tmp_path: Path) -> None:
    mono = _write_wav(tmp_path / "mono.wav", [_sine(0.3, 300.0, 0.4)])
    assert check_stereo_phase(mono)["status"] == "mono_source"

    imb = _write_wav(tmp_path / "imb.wav", [_sine(0.5, 300.0, 0.4), _sine(0.1, 300.0, 0.4)])
    res = check_stereo_phase(imb)
    assert res["status"] == "imbalanced_lr"
    assert res["lr_balance_db"] < -10.0


def test_audit_silent_wav_flags_error(tmp_path: Path) -> None:
    silent = _write_wav(tmp_path / "silent.wav", [[0.0] * 16000])
    rep = audit_wav_loudness(silent)
    assert rep["passed"] is False
    assert any(i["code"] == "silent_audio" for i in rep["issues"])
    rec = recommend_gain_adjustment(silent)
    assert rec["recommended_gain_db"] == 0.0


def test_handle_tool_call_and_error_cases(tmp_path: Path) -> None:
    wav_file = _write_wav(tmp_path / "ok.wav", [_sine(0.25, 440.0, 1.0)])
    out = handle_tool_call("audit_wav_loudness", {"input_path": str(wav_file)})
    assert "metrics" in out
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})
    with pytest.raises(ValueError, match="Unknown preset"):
        recommend_gain_adjustment(wav_file, preset="invalid_preset")
    with pytest.raises(FileNotFoundError):
        audit_wav_loudness(tmp_path / "absent.wav")
