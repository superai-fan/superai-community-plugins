"""Unit tests for wav-rms-timeline."""

from __future__ import annotations

import math
from pathlib import Path
import struct
import wave
import pytest

from src.wav_rms_timeline import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_rms_timeline,
    export_envelope_csv,
    find_level_anomalies,
    handle_tool_call,
    render_waveform_svg,
)


def _write_segments_wav(path: Path, segs: list[tuple[float, float]], sr: int = 8000) -> None:
    vals: list[int] = []
    idx = 0
    for dur, amp in segs:
        for _ in range(int(round(dur * sr))):
            s = amp * math.sin(2.0 * math.pi * 440.0 * idx / sr)
            vals.append(max(-32768, min(32767, int(round(s * 32767.0)))))
            idx += 1
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{len(vals)}h", *vals))


def test_compute_rms_timeline_counts_and_levels(tmp_path: Path):
    wav = tmp_path / "env.wav"
    _write_segments_wav(wav, [(0.2, 0.5), (0.2, 0.0), (0.2, 0.25)])
    res = compute_rms_timeline(str(wav), window_ms=100.0)
    assert res["window_count"] == 6
    assert res["windows"][0]["rms_dbfs"] > -12.0
    assert res["windows"][2]["rms_dbfs"] == -120.0
    assert res["windows"][4]["rms_dbfs"] < res["windows"][0]["rms_dbfs"]


def test_export_envelope_csv_writes_file(tmp_path: Path):
    wav = tmp_path / "csv_src.wav"
    out_csv = tmp_path / "env.csv"
    _write_segments_wav(wav, [(0.3, 0.3)])
    res = export_envelope_csv(str(wav), window_ms=100.0, output_path=str(out_csv))
    assert res["row_count"] == 3
    assert out_csv.exists()
    lines = out_csv.read_text(encoding="utf-8").strip().splitlines()
    assert lines[0] == "window,start_sec,end_sec,rms_dbfs,peak_dbfs,crest_db,clipped_samples"
    assert len(lines) == 4


def test_find_level_anomalies_clipping_and_dropout(tmp_path: Path):
    wav = tmp_path / "anom.wav"
    _write_segments_wav(wav, [(0.1, 1.0), (0.1, 0.2), (0.1, 0.0)])
    rep = find_level_anomalies(str(wav), window_ms=100.0, clip_threshold_dbfs=-0.5, dropout_threshold_dbfs=-50.0)
    assert rep["clipping_window_count"] == 1
    assert rep["dropout_window_count"] == 1


def test_render_waveform_svg_zero_cdn_and_escaped(tmp_path: Path):
    wav = tmp_path / "viz.wav"
    _write_segments_wav(wav, [(0.1, 0.99), (0.1, 0.3), (0.1, 0.1)])
    res = render_waveform_svg(str(wav), window_ms=50.0, title="Track & Master", theme="dark")
    svg = res["svg"]
    assert svg.startswith("<svg ")
    assert "Track &amp; Master" in svg
    assert "<rect " in svg
    assert "https://" not in svg
    assert "cdn." not in svg
    assert "<script" not in svg


def test_render_waveform_svg_light_theme(tmp_path: Path):
    wav = tmp_path / "light.wav"
    _write_segments_wav(wav, [(0.2, 0.25)])
    res = render_waveform_svg(str(wav), theme="light")
    assert "#ffffff" in res["svg"]


def test_stereo_wav_downmixed_cleanly(tmp_path: Path):
    wav = tmp_path / "stereo.wav"
    sr = 8000
    n = 1600
    vals: list[int] = []
    for i in range(n):
        v = int(round(0.3 * 32767.0 * math.sin(2.0 * math.pi * 440.0 * i / sr)))
        vals.extend((v, v))
    with wave.open(str(wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{len(vals)}h", *vals))
    res = compute_rms_timeline(str(wav), window_ms=100.0)
    assert res["channels"] == 2
    assert res["window_count"] == 2


def test_24bit_wav_supported(tmp_path: Path):
    wav = tmp_path / "b24.wav"
    sr = 8000
    raw = bytearray()
    for i in range(800):
        v = int(round(0.25 * 8388607.0 * math.sin(2.0 * math.pi * 440.0 * i / sr)))
        if v < 0:
            v += 0x1000000
        raw.extend((v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF))
    with wave.open(str(wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(3)
        wf.setframerate(sr)
        wf.writeframes(bytes(raw))
    res = compute_rms_timeline(str(wav), window_ms=50.0)
    assert res["bit_depth"] == 24
    assert res["window_count"] == 2


def test_handle_tool_call_and_errors(tmp_path: Path):
    assert PLUGIN_ID == "superai-wav-rms-timeline"
    assert len(TOOL_SPEC) == 4
    wav = tmp_path / "ok.wav"
    _write_segments_wav(wav, [(0.1, 0.3)])
    out = handle_tool_call("compute_rms_timeline", {"input_path": str(wav)})
    assert out["window_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="window_ms"):
        compute_rms_timeline(str(wav), window_ms=0.0)
    with pytest.raises(ValueError, match="theme"):
        render_waveform_svg(str(wav), theme="sepia")
