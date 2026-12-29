"""Unit tests for wav-gen-noise."""

from __future__ import annotations

from pathlib import Path
import pytest

from src.wav_gen_noise import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_noise_wav,
    handle_tool_call,
    list_noise_presets,
    measure_noise_tilt,
    mix_noise_layers_wav,
)


def test_white_noise_deterministic_seed(tmp_path: Path):
    w1 = tmp_path / "w1.wav"
    w2 = tmp_path / "w2.wav"
    generate_noise_wav(str(w1), color="white", duration_sec=0.5, sample_rate=16000, seed=123)
    generate_noise_wav(str(w2), color="white", duration_sec=0.5, sample_rate=16000, seed=123)
    assert w1.read_bytes() == w2.read_bytes()


def test_spectral_tilt_orders_white_pink_brown(tmp_path: Path):
    ww = tmp_path / "white.wav"
    wp = tmp_path / "pink.wav"
    wb = tmp_path / "brown.wav"
    generate_noise_wav(str(ww), color="white", duration_sec=1.0, sample_rate=16000, seed=7, fade_in_ms=0, fade_out_ms=0)
    generate_noise_wav(str(wp), color="pink", duration_sec=1.0, sample_rate=16000, seed=7, fade_in_ms=0, fade_out_ms=0)
    generate_noise_wav(str(wb), color="brown", duration_sec=1.0, sample_rate=16000, seed=7, fade_in_ms=0, fade_out_ms=0)
    tw = measure_noise_tilt(str(ww))
    tp = measure_noise_tilt(str(wp))
    tb = measure_noise_tilt(str(wb))
    assert tw["lag1_autocorr"] < tp["lag1_autocorr"] < tb["lag1_autocorr"]
    assert tw["estimated_color"] == "white"
    assert tb["estimated_color"] == "brown"


def test_stereo_noise_respects_peak_headroom(tmp_path: Path):
    out = tmp_path / "stereo_pink.wav"
    res = generate_noise_wav(str(out), color="pink", duration_sec=0.5, sample_rate=16000, channels=2, target_peak_dbfs=-9.0)
    assert res["channels"] == 2
    assert res["peak_dbfs"] <= -8.9
    assert res["frames"] == 8000


def test_mix_noise_layers_with_preset(tmp_path: Path):
    out = tmp_path / "focus.wav"
    res = mix_noise_layers_wav(str(out), preset="deep_focus", duration_sec=0.5, sample_rate=16000)
    assert out.exists()
    assert abs(sum(res["weights"].values()) - 1.0) < 0.001
    assert res["peak_dbfs"] <= -5.9


def test_mix_noise_layers_custom_weights(tmp_path: Path):
    out = tmp_path / "custom.wav"
    res = mix_noise_layers_wav(str(out), weights={"white": 1.0, "brown": 3.0}, duration_sec=0.4, sample_rate=16000)
    assert res["weights"]["white"] == 0.25
    assert res["weights"]["brown"] == 0.75


def test_list_noise_presets():
    res = list_noise_presets()
    assert res["preset_count"] >= 4
    assert "deep_focus" in res["presets"]


def test_different_seeds_differ(tmp_path: Path):
    a = tmp_path / "a.wav"
    b = tmp_path / "b.wav"
    generate_noise_wav(str(a), color="pink", duration_sec=0.25, sample_rate=8000, seed=1)
    generate_noise_wav(str(b), color="pink", duration_sec=0.25, sample_rate=8000, seed=2)
    assert a.read_bytes() != b.read_bytes()


def test_handle_tool_call_and_errors(tmp_path: Path):
    assert PLUGIN_ID == "superai-wav-gen-noise"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("list_noise_presets", {})
    assert out["preset_count"] >= 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Unsupported noise color"):
        generate_noise_wav(str(tmp_path / "x.wav"), color="violet")
    with pytest.raises(ValueError, match="Unknown noise preset"):
        mix_noise_layers_wav(str(tmp_path / "y.wav"), preset="nonexistent")
