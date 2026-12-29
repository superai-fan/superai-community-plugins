"""Unit tests for wav-noise-gate plugin."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    apply_compressor,
    apply_noise_gate,
    handle_tool_call,
    measure_dynamics_profile,
    process_voice_dynamics,
)


def _write_wav(path: Path, samples: list[float], sr: int = 8000) -> Path:
    pcm = [int(round(max(-1.0, min(1.0, s)) * 32767.0)) for s in samples]
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{len(pcm)}h", *pcm))
    return path


def _sine(amp: float, freq: float, sec: float, sr: int = 8000) -> list[float]:
    return [amp * math.sin(2.0 * math.pi * freq * i / sr) for i in range(int(sr * sec))]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wav-noise-gate"
    assert {t["name"] for t in TOOL_SPEC} == {
        "apply_noise_gate",
        "apply_compressor",
        "process_voice_dynamics",
        "measure_dynamics_profile",
    }


def test_apply_noise_gate_attenuates_quiet_floor(tmp_path: Path) -> None:
    sig = _sine(0.005, 300.0, 0.5) + _sine(0.5, 440.0, 0.5) + _sine(0.005, 300.0, 0.5)
    src = _write_wav(tmp_path / "noisy.wav", sig)
    out = tmp_path / "gated.wav"
    res = apply_noise_gate(src, out, threshold_dbfs=-32.0, floor_db=-24.0)
    assert out.exists()
    assert res["gated_ratio"] > 0.3


def test_apply_compressor_reduces_peaks(tmp_path: Path) -> None:
    loud = _write_wav(tmp_path / "loud.wav", _sine(0.8, 440.0, 0.6))
    out = tmp_path / "comp.wav"
    res = apply_compressor(loud, out, threshold_dbfs=-20.0, ratio=4.0, attack_ms=1.0, makeup_db=0.0)
    assert res["max_gain_reduction_db"] > 5.0
    assert res["peak_dbfs"] < -3.0


def test_process_voice_dynamics_chain(tmp_path: Path) -> None:
    sig = _sine(0.004, 200.0, 0.4) + _sine(0.65, 440.0, 0.6)
    src = _write_wav(tmp_path / "raw_voice.wav", sig)
    out = tmp_path / "clean_voice.wav"
    res = process_voice_dynamics(src, out)
    assert out.exists()
    assert res["gated_ratio"] > 0.2
    assert res["max_gain_reduction_db"] > 2.0


def test_measure_dynamics_profile_suggests_threshold(tmp_path: Path) -> None:
    sig = _sine(0.005, 200.0, 0.4) + _sine(0.5, 440.0, 0.6)
    src = _write_wav(tmp_path / "prof.wav", sig)
    prof = measure_dynamics_profile(src)
    assert prof["dynamic_span_db"] > 25.0
    assert -60.0 <= prof["suggested_gate_threshold_dbfs"] <= -18.0


def test_compressor_ratio_one_minimal_reduction(tmp_path: Path) -> None:
    src = _write_wav(tmp_path / "t.wav", _sine(0.5, 440.0, 0.3))
    res = apply_compressor(src, tmp_path / "o.wav", ratio=1.0, makeup_db=0.0)
    assert res["max_gain_reduction_db"] == 0.0


def test_compressor_rejects_ratio_below_one(tmp_path: Path) -> None:
    src = _write_wav(tmp_path / "t.wav", _sine(0.5, 440.0, 0.3))
    with pytest.raises(ValueError, match=">= 1.0"):
        apply_compressor(src, tmp_path / "o.wav", ratio=0.5)


def test_handle_tool_call_and_errors(tmp_path: Path) -> None:
    src = _write_wav(tmp_path / "ok.wav", _sine(0.4, 440.0, 0.3))
    out = handle_tool_call("measure_dynamics_profile", {"input_path": str(src)})
    assert "peak_dbfs" in out
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(FileNotFoundError):
        measure_dynamics_profile(tmp_path / "missing.wav")
