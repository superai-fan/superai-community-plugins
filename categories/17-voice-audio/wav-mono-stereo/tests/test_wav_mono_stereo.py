"""Unit tests for wav-mono-stereo plugin."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_stereo_field,
    correct_lr_balance,
    fold_to_mono_wav,
    handle_tool_call,
    split_mid_side_wavs,
)


def _write_wav(path: Path, channels: list[list[float]], sr: int = 8000) -> Path:
    n_ch = len(channels)
    n = len(channels[0])
    interleaved: list[int] = []
    for i in range(n):
        for c in range(n_ch):
            interleaved.append(int(round(max(-1.0, min(1.0, channels[c][i])) * 32767.0)))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(n_ch)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{len(interleaved)}h", *interleaved))
    return path


def _sine(amp: float, freq: float, sec: float = 0.25, sr: int = 8000) -> list[float]:
    return [amp * math.sin(2.0 * math.pi * freq * i / sr) for i in range(int(sr * sec))]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wav-mono-stereo"
    assert {t["name"] for t in TOOL_SPEC} == {
        "analyze_stereo_field",
        "fold_to_mono_wav",
        "correct_lr_balance",
        "split_mid_side_wavs",
    }


def test_analyze_dual_mono_and_out_of_phase(tmp_path: Path) -> None:
    sig = _sine(0.4, 440.0)
    dual = _write_wav(tmp_path / "dual.wav", [sig, sig])
    inv = _write_wav(tmp_path / "inv.wav", [sig, [-x for x in sig]])

    r_dual = analyze_stereo_field(dual)
    r_inv = analyze_stereo_field(inv)
    assert r_dual["mono_compatibility"] == "dual_mono"
    assert r_dual["phase_correlation"] > 0.99
    assert r_inv["mono_compatibility"] == "out_of_phase_cancel_risk"
    assert r_inv["phase_correlation"] < -0.99


def test_fold_to_mono_flips_inverted_polarity(tmp_path: Path) -> None:
    sig = _sine(0.4, 440.0)
    inv = _write_wav(tmp_path / "inv.wav", [sig, [-x for x in sig]])
    out = tmp_path / "mono.wav"
    res = fold_to_mono_wav(inv, out, invert_right_if_out_of_phase=True, normalize_peak_dbfs=-2.0)
    assert res["polarity_flipped"] is True
    assert res["channels"] == 1
    assert -2.3 <= res["peak_dbfs"] <= -1.8


def test_correct_lr_balance_and_swap(tmp_path: Path) -> None:
    imb = _write_wav(tmp_path / "imb.wav", [_sine(0.6, 300.0), _sine(0.15, 300.0)])
    assert analyze_stereo_field(imb)["mono_compatibility"] == "imbalanced_channels"

    out = tmp_path / "bal.wav"
    res = correct_lr_balance(imb, out, swap_lr=True)
    assert res["swapped_lr"] is True
    assert abs(res["after_lr_balance_db"]) < 0.05


def test_split_mid_side_dual_mono_silences_side(tmp_path: Path) -> None:
    sig = _sine(0.4, 440.0)
    dual = _write_wav(tmp_path / "dual.wav", [sig, sig])
    res = split_mid_side_wavs(dual, tmp_path / "mid.wav", tmp_path / "side.wav")
    assert res["mid_rms_dbfs"] > -20.0
    assert res["side_rms_dbfs"] == -120.0


def test_analyze_mono_source(tmp_path: Path) -> None:
    mono = _write_wav(tmp_path / "m.wav", [_sine(0.3, 440.0)])
    res = analyze_stereo_field(mono)
    assert res["mono_compatibility"] == "mono_source"
    assert res["channels"] == 1


def test_stereo_operations_reject_mono(tmp_path: Path) -> None:
    mono = _write_wav(tmp_path / "m.wav", [_sine(0.3, 440.0)])
    with pytest.raises(ValueError, match="stereo WAV"):
        correct_lr_balance(mono, tmp_path / "o.wav")
    with pytest.raises(ValueError, match="stereo WAV"):
        split_mid_side_wavs(mono, tmp_path / "mid.wav", tmp_path / "side.wav")


def test_handle_tool_call_and_errors(tmp_path: Path) -> None:
    sig = _sine(0.3, 440.0)
    st = _write_wav(tmp_path / "s.wav", [sig, sig])
    out = handle_tool_call("analyze_stereo_field", {"input_path": str(st)})
    assert out["channels"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(FileNotFoundError):
        analyze_stereo_field(tmp_path / "absent.wav")
