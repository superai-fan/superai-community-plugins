"""Unit tests for wav-dither-bit plugin."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_wav_bit_stats,
    compare_dither_modes,
    convert_wav_bit_depth,
    handle_tool_call,
    measure_quantization_snr,
)


def _write_16bit_wav(path: Path, samples: list[float], sr: int = 8000) -> Path:
    pcm = [int(round(max(-1.0, min(1.0, s)) * 32767.0)) for s in samples]
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{len(pcm)}h", *pcm))
    return path


def _sine(amp: float = 0.5, freq: float = 440.0, sec: float = 0.25, sr: int = 8000) -> list[float]:
    return [amp * math.sin(2.0 * math.pi * freq * i / sr) for i in range(int(sr * sec))]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wav-dither-bit"
    assert {t["name"] for t in TOOL_SPEC} == {
        "convert_wav_bit_depth",
        "measure_quantization_snr",
        "compare_dither_modes",
        "analyze_wav_bit_stats",
    }


def test_convert_16_to_8_bit_with_tpdf(tmp_path: Path) -> None:
    src = _write_16bit_wav(tmp_path / "src.wav", _sine())
    out = tmp_path / "out8.wav"
    res = convert_wav_bit_depth(src, out, target_bits=8, dither="tpdf")
    assert out.exists()
    assert res["source_bits"] == 16
    assert res["target_bits"] == 8
    with wave.open(str(out), "rb") as wf:
        assert wf.getsampwidth() == 1


def test_convert_16_to_24_bit_round_trip(tmp_path: Path) -> None:
    src = _write_16bit_wav(tmp_path / "src.wav", _sine(0.4))
    out24 = tmp_path / "out24.wav"
    res = convert_wav_bit_depth(src, out24, target_bits=24, dither="none")
    assert res["target_bits"] == 24
    stats = analyze_wav_bit_stats(out24)
    assert stats["bit_depth"] == 24
    assert stats["theoretical_dynamic_range_db"] > 140.0


def test_measure_quantization_snr_improves_with_bits(tmp_path: Path) -> None:
    src = _write_16bit_wav(tmp_path / "src.wav", _sine(0.5))
    snr8 = measure_quantization_snr(src, target_bits=8, dither="tpdf")
    snr16 = measure_quantization_snr(src, target_bits=16, dither="tpdf")
    assert snr16["empirical_snr_db"] > snr8["empirical_snr_db"] + 30.0


def test_compare_dither_modes_reports_all_three(tmp_path: Path) -> None:
    src = _write_16bit_wav(tmp_path / "src.wav", _sine(0.5))
    cmp_res = compare_dither_modes(src, target_bits=8)
    assert set(cmp_res["modes"].keys()) == {"tpdf", "rpdf", "none"}
    assert cmp_res["modes"]["tpdf"]["max_abs_error"] >= cmp_res["modes"]["none"]["max_abs_error"]


def test_headroom_scaling_prevents_clipping(tmp_path: Path) -> None:
    hot = _write_16bit_wav(tmp_path / "hot.wav", _sine(0.99))
    out = tmp_path / "safe.wav"
    res = convert_wav_bit_depth(hot, out, target_bits=16, headroom_dbfs=-2.0)
    assert res["peak_scaled_for_headroom"] is True
    assert res["output_peak_dbfs"] <= -1.9


def test_analyze_wav_bit_stats_fields(tmp_path: Path) -> None:
    src = _write_16bit_wav(tmp_path / "src.wav", _sine(0.5))
    stats = analyze_wav_bit_stats(src)
    assert stats["bit_depth"] == 16
    assert stats["headroom_db"] > 5.0


def test_handle_tool_call_and_errors(tmp_path: Path) -> None:
    src = _write_16bit_wav(tmp_path / "src.wav", _sine(0.4))
    out = handle_tool_call("analyze_wav_bit_stats", {"input_path": str(src)})
    assert out["bit_depth"] == 16
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="target_bits"):
        measure_quantization_snr(src, target_bits=12)
    with pytest.raises(FileNotFoundError):
        analyze_wav_bit_stats(tmp_path / "absent.wav")
