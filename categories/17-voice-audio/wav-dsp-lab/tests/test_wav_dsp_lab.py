"""Unit tests for wav-dsp-lab plugin."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_wav,
    apply_fade,
    apply_fir,
    design_fir_kernel,
    downmix_mono,
    handle_tool_call,
    normalize_gain,
    process_wav,
    read_wav_pcm,
    remove_dc_offset,
    synthesize_tone,
    write_wav_pcm,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wav-dsp-lab"
    names = [t["name"] for t in TOOL_SPEC]
    assert set(names) == {"synthesize_tone", "process_wav", "analyze_wav", "design_fir_kernel"}


def test_synthesize_single_tone_and_analyze(tmp_path: Path) -> None:
    wav_file = tmp_path / "tone.wav"
    meta = synthesize_tone(wav_file, sample_rate=16000, freq_hz=440.0, duration_ms=250.0, amplitude=0.5)
    assert wav_file.exists()
    assert meta["frames"] == 4000
    report = analyze_wav(wav_file)
    assert report["sample_rate"] == 16000
    assert report["channels"] == 1
    assert report["is_clipping"] is False
    assert -7.0 < report["peak_dbfs"] < -5.5


def test_synthesize_multi_note_stereo_chime(tmp_path: Path) -> None:
    wav_file = tmp_path / "chime.wav"
    notes = [
        {"freq_hz": 523.25, "duration_ms": 100, "waveform": "sine", "amplitude": 0.4},
        {"freq_hz": 659.25, "duration_ms": 100, "waveform": "triangle", "amplitude": 0.5},
        {"freq_hz": 783.99, "duration_ms": 100, "waveform": "square", "amplitude": 0.3},
    ]
    meta = synthesize_tone(wav_file, sample_rate=22050, channels=2, notes=notes, gap_ms=20)
    assert meta["channels"] == 2
    assert meta["note_count"] == 3
    report = analyze_wav(wav_file)
    assert report["channels"] == 2
    assert report["duration_ms"] > 330.0


def test_dc_offset_removal_and_clipping_detection(tmp_path: Path) -> None:
    sr = 8000
    biased = [0.25 + 0.9 * math.sin(2.0 * math.pi * 200.0 * i / sr) for i in range(800)]
    src_wav = tmp_path / "biased.wav"
    write_wav_pcm(src_wav, [biased], sample_rate=sr)
    before = analyze_wav(src_wav)
    assert before["is_clipping"] is True
    assert before["dc_offsets"][0] > 0.2

    clean_wav = tmp_path / "clean.wav"
    result = process_wav(
        src_wav,
        clean_wav,
        remove_dc=True,
        normalize_mode="peak",
        target_peak_dbfs=-3.0,
    )
    assert "remove_dc_offset" in result["steps_applied"]
    after = analyze_wav(clean_wav)
    assert abs(after["dc_offsets"][0]) < 0.01
    assert after["is_clipping"] is False
    assert -3.5 < after["peak_dbfs"] < -2.5


def test_mono_downmix_and_fade_envelope(tmp_path: Path) -> None:
    left = [0.6] * 1000
    right = [0.2] * 1000
    mono = downmix_mono([left, right])
    assert len(mono) == 1
    assert math.isclose(mono[0][0], 0.4, rel_tol=1e-6)

    faded = apply_fade([1.0] * 100, sample_rate=1000, fade_in_ms=20, fade_out_ms=20)
    assert faded[0] == 0.0
    assert faded[-1] == 0.0
    assert faded[50] == 1.0


def test_fir_lowpass_attenuates_high_frequency() -> None:
    sr = 8000
    low_sig = [math.sin(2.0 * math.pi * 150.0 * i / sr) for i in range(1000)]
    high_sig = [math.sin(2.0 * math.pi * 3000.0 * i / sr) for i in range(1000)]
    kernel = design_fir_kernel(sr, cutoff_hz=600.0, num_taps=45, filter_type="lowpass")
    assert len(kernel) == 45
    assert math.isclose(sum(kernel), 1.0, abs_tol=1e-6)

    out_low = apply_fir(low_sig, kernel)[100:-100]
    out_high = apply_fir(high_sig, kernel)[100:-100]
    rms_low = math.sqrt(sum(x * x for x in out_low) / len(out_low))
    rms_high = math.sqrt(sum(x * x for x in out_high) / len(out_high))
    assert rms_low > 0.6
    assert rms_high < 0.05


def test_rms_normalization_and_process_pipeline(tmp_path: Path) -> None:
    sr = 16000
    src = tmp_path / "stereo_mix.wav"
    out = tmp_path / "processed.wav"
    ch_l = [0.2 * math.sin(2.0 * math.pi * 300.0 * i / sr) for i in range(1600)]
    ch_r = [0.1 * math.sin(2.0 * math.pi * 300.0 * i / sr) for i in range(1600)]
    write_wav_pcm(src, [ch_l, ch_r], sample_rate=sr)

    normed, scale = normalize_gain([ch_l], mode="rms", target_rms_dbfs=-12.0)
    assert scale > 1.0
    assert len(normed[0]) == len(ch_l)

    meta = process_wav(
        src,
        out,
        mono=True,
        highpass_hz=100.0,
        lowpass_hz=1200.0,
        normalize_mode="rms",
        target_rms_dbfs=-15.0,
        fade_in_ms=10.0,
        fade_out_ms=10.0,
    )
    assert meta["channels"] == 1
    assert "mono_downmix" in meta["steps_applied"]
    samples, read_sr, _ = read_wav_pcm(out)
    assert read_sr == sr
    assert len(samples) == 1


def test_handle_tool_call_dispatch_and_errors(tmp_path: Path) -> None:
    out = tmp_path / "mcp_tone.wav"
    res = handle_tool_call(
        "synthesize_tone",
        {"output_path": str(out), "waveform": "sawtooth", "freq_hz": 220.0, "end_freq_hz": 440.0},
    )
    assert res["waveform"] == "sawtooth"
    fir_res = handle_tool_call(
        "design_fir_kernel",
        {"sample_rate": 16000, "cutoff_hz": 1200.0, "num_taps": 20, "filter_type": "highpass"},
    )
    assert fir_res["num_taps"] == 21
    assert abs(fir_res["dc_gain"]) < 1e-4

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nonexistent_tool", {})
    with pytest.raises(ValueError, match="cutoff_hz"):
        design_fir_kernel(8000, cutoff_hz=4500.0)
    with pytest.raises(FileNotFoundError):
        analyze_wav(tmp_path / "missing.wav")
