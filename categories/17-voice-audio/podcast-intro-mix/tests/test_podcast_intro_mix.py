"""Unit tests for podcast-intro-mix plugin."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    apply_soft_limiter,
    crossfade_wavs,
    handle_tool_call,
    mix_with_ducking,
    stitch_intro_outro,
)


def _write_wav(path: Path, samples: list[float], sr: int = 8000, channels: int = 1) -> Path:
    interleaved: list[int] = []
    for s in samples:
        v = int(round(max(-1.0, min(1.0, s)) * 32767.0))
        interleaved.extend([v] * channels)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{len(interleaved)}h", *interleaved))
    return path


def _sine(amp: float, freq: float, sec: float, sr: int = 8000) -> list[float]:
    return [amp * math.sin(2.0 * math.pi * freq * i / sr) for i in range(int(sr * sec))]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-podcast-intro-mix"
    assert {t["name"] for t in TOOL_SPEC} == {
        "mix_with_ducking",
        "stitch_intro_outro",
        "crossfade_wavs",
        "apply_soft_limiter",
    }


def test_mix_with_ducking_attenuates_bed_under_voice(tmp_path: Path) -> None:
    sr = 8000
    voice = _write_wav(tmp_path / "voice.wav", [0.0] * (sr // 2) + _sine(0.5, 440.0, 0.5, sr), sr=sr)
    music = _write_wav(tmp_path / "music.wav", _sine(0.4, 220.0, 0.4, sr), sr=sr)
    out = tmp_path / "mixed.wav"
    res = mix_with_ducking(voice, music, out, music_base_db=-6.0, duck_db=-16.0, loop_music=True)
    assert out.exists()
    assert res["duration_sec"] == 1.0
    assert res["ducked_ratio"] > 0.25
    assert res["peak_dbfs"] <= -0.9


def test_crossfade_wavs_equal_power_and_linear(tmp_path: Path) -> None:
    a = _write_wav(tmp_path / "a.wav", _sine(0.4, 300.0, 1.0))
    b = _write_wav(tmp_path / "b.wav", _sine(0.4, 600.0, 1.0))
    out_ep = tmp_path / "ep.wav"
    out_lin = tmp_path / "lin.wav"
    res_ep = crossfade_wavs(a, b, out_ep, crossfade_ms=250.0, curve="equal_power")
    res_lin = crossfade_wavs(a, b, out_lin, crossfade_ms=250.0, curve="linear")
    assert abs(res_ep["duration_sec"] - 1.75) < 0.01
    assert res_lin["curve"] == "linear"


def test_stitch_intro_outro_full_chain(tmp_path: Path) -> None:
    intro = _write_wav(tmp_path / "intro.wav", _sine(0.3, 260.0, 0.6))
    main_ep = _write_wav(tmp_path / "main.wav", _sine(0.4, 440.0, 1.2))
    outro = _write_wav(tmp_path / "outro.wav", _sine(0.3, 330.0, 0.6))
    out = tmp_path / "episode.wav"
    res = stitch_intro_outro(main_ep, out, intro_path=intro, outro_path=outro, crossfade_ms=200.0)
    assert res["stitched_parts"] == ["intro", "main", "outro"]
    assert abs(res["duration_sec"] - 2.0) < 0.02


def test_apply_soft_limiter_caps_peak(tmp_path: Path) -> None:
    hot = _write_wav(tmp_path / "hot.wav", _sine(0.95, 440.0, 0.5))
    out = tmp_path / "lim.wav"
    res = apply_soft_limiter(hot, out, ceiling_dbfs=-3.0, drive_db=4.0)
    assert res["limiter_hits"] > 0
    assert res["peak_dbfs"] <= -2.9


def test_sample_rate_mismatch_raises(tmp_path: Path) -> None:
    a = _write_wav(tmp_path / "a.wav", _sine(0.3, 440.0, 0.3, sr=8000), sr=8000)
    b = _write_wav(tmp_path / "b.wav", _sine(0.3, 440.0, 0.3, sr=16000), sr=16000)
    with pytest.raises(ValueError, match="Sample rate mismatch"):
        mix_with_ducking(a, b, tmp_path / "x.wav")


def test_stereo_and_mono_mixing(tmp_path: Path) -> None:
    voice = _write_wav(tmp_path / "v_mono.wav", _sine(0.4, 440.0, 0.5), channels=1)
    music = _write_wav(tmp_path / "m_stereo.wav", _sine(0.3, 220.0, 0.5), channels=2)
    out = tmp_path / "stereo_out.wav"
    res = mix_with_ducking(voice, music, out)
    assert res["channels"] == 2


def test_handle_tool_call_and_errors(tmp_path: Path) -> None:
    wav_file = _write_wav(tmp_path / "t.wav", _sine(0.5, 440.0, 0.3))
    out = handle_tool_call("apply_soft_limiter", {"input_path": str(wav_file), "output_path": str(tmp_path / "o.wav")})
    assert out["frames"] == 2400
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Unsupported crossfade"):
        crossfade_wavs(wav_file, wav_file, tmp_path / "c.wav", curve="exp")
