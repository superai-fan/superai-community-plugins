"""Unit tests for wav-loop-seam-qa plugin."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_loop_seam,
    find_best_loop_points,
    handle_tool_call,
    measure_seam_clicks,
    render_seamless_loop,
)


def _write_wav(path: Path, samples: list[float], sr: int = 8000) -> Path:
    pcm = [int(round(max(-1.0, min(1.0, s)) * 32767.0)) for s in samples]
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{len(pcm)}h", *pcm))
    return path


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wav-loop-seam-qa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_loop_seam",
        "find_best_loop_points",
        "render_seamless_loop",
        "measure_seam_clicks",
    }


def test_audit_seamless_vs_clicking_loop(tmp_path: Path) -> None:
    sr = 8000
    # Exact integer cycles (200 Hz -> 40 samples/cycle)
    good_sig = [0.4 * math.sin(2.0 * math.pi * 200.0 * i / sr) for i in range(4000)]
    bad_sig = list(good_sig[:2000]) + [0.6] * 500
    good_wav = _write_wav(tmp_path / "good.wav", good_sig, sr)
    bad_wav = _write_wav(tmp_path / "bad.wav", bad_sig, sr)

    r_good = audit_loop_seam(good_wav, max_step=0.08)
    r_bad = audit_loop_seam(bad_wav, max_step=0.08)
    assert r_good["passed"] is True
    assert r_good["seam_score"] >= 80
    assert r_good["seam_score"] > r_bad["seam_score"] + 30
    assert r_bad["passed"] is False
    assert any(i["code"] == "amplitude_step_click" for i in r_bad["issues"])


def test_find_best_loop_points_reduces_step(tmp_path: Path) -> None:
    sr = 8000
    sig = [0.5 * math.sin(2.0 * math.pi * 110.0 * i / sr) for i in range(3000)]
    wav_file = _write_wav(tmp_path / "loop.wav", sig, sr)
    best = find_best_loop_points(wav_file, target_start_ms=0.0, target_end_ms=370.0, search_window_ms=40.0)
    assert best["seam_step"] < 0.05
    assert best["best_end_ms"] > best["best_start_ms"]


def test_render_seamless_loop_creates_repeated_output(tmp_path: Path) -> None:
    sr = 8000
    sig = [0.4 * math.sin(2.0 * math.pi * 220.0 * i / sr) for i in range(4000)]
    src = _write_wav(tmp_path / "src.wav", sig, sr)
    out = tmp_path / "looped.wav"
    res = render_seamless_loop(src, out, crossfade_ms=50.0, repeats=2)
    assert out.exists()
    assert res["repeats"] == 2
    assert abs(res["duration_ms"] - 900.0) < 5.0


def test_measure_seam_clicks_flags_jump(tmp_path: Path) -> None:
    sr = 8000
    sig = [0.4 * math.sin(2.0 * math.pi * 100.0 * i / sr) for i in range(2000)] + [0.8] * 200
    wav_file = _write_wav(tmp_path / "jump.wav", sig, sr)
    res = measure_seam_clicks(wav_file)
    assert res["likely_audible_click"] is True
    assert res["click_ratio_vs_p99"] > 2.5


def test_audit_detects_energy_mismatch(tmp_path: Path) -> None:
    sr = 8000
    sig = [0.02 * math.sin(2.0 * math.pi * 200.0 * i / sr) for i in range(2000)] + [
        0.5 * math.sin(2.0 * math.pi * 200.0 * i / sr) for i in range(2000)
    ]
    wav_file = _write_wav(tmp_path / "energy.wav", sig, sr)
    res = audit_loop_seam(wav_file)
    assert any(i["code"] == "energy_mismatch" for i in res["issues"])


def test_render_seamless_loop_zero_crossfade(tmp_path: Path) -> None:
    src = _write_wav(tmp_path / "plain.wav", [0.1] * 800, 8000)
    out = tmp_path / "out.wav"
    res = render_seamless_loop(src, out, crossfade_ms=0.0, repeats=1)
    assert res["frames"] == 800


def test_handle_tool_call_and_errors(tmp_path: Path) -> None:
    src = _write_wav(tmp_path / "ok.wav", [0.2 * math.sin(i * 0.1) for i in range(800)], 8000)
    out = handle_tool_call("measure_seam_clicks", {"input_path": str(src)})
    assert "seam_delta" in out
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="at least 1"):
        render_seamless_loop(src, tmp_path / "x.wav", repeats=0)
    with pytest.raises(FileNotFoundError):
        audit_loop_seam(tmp_path / "absent.wav")
