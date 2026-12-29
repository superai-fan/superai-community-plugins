"""Tests for wav-silence-trim plugin."""

from __future__ import annotations

import json
import math
from pathlib import Path
import struct
import sys
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import wav_silence_trim as mod


def _write_tone_wav(
    path: Path,
    segments: list[tuple[float, float]],
    sample_rate: int = 8000,
    channels: int = 1,
    sampwidth: int = 2,
    freq: float = 440.0,
) -> Path:
    """Create a synthetic PCM WAV from (duration_s, amplitude_0_to_1) segments."""
    samples: list[float] = []
    phase = 0
    for dur_s, amp in segments:
        frames = int(round(dur_s * sample_rate))
        for _ in range(frames):
            val = amp * math.sin(2.0 * math.pi * freq * phase / sample_rate)
            phase += 1
            for _c in range(channels):
                samples.append(val)
    if sampwidth == 1:
        raw = bytes(max(0, min(255, int(round(s * 127.0 + 128.0)))) for s in samples)
    elif sampwidth == 2:
        raw = struct.pack(f"<{len(samples)}h", *[max(-32768, min(32767, int(round(s * 32767.0)))) for s in samples])
    elif sampwidth == 3:
        buf = bytearray()
        for s in samples:
            v = max(-8388608, min(8388607, int(round(s * 8388607.0))))
            if v < 0:
                v += 0x1000000
            buf.extend((v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF))
        raw = bytes(buf)
    else:
        raise ValueError("Unsupported test sample width")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(sample_rate)
        wf.writeframes(raw)
    return path


def test_manifest_valid() -> None:
    manifest_path = Path(__file__).resolve().parents[1] / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert data["id"] == "superai-wav-silence-trim"
    assert data["category"] == "语音与音频"
    assert data["execution_mode"] == "local_bridge"
    assert data["zero_trust_verified"] is True


def test_analyze_detects_loudness_and_silence(tmp_path: Path) -> None:
    wav = _write_tone_wav(
        tmp_path / "tone.wav",
        [(0.5, 0.0), (0.6, 0.5), (0.5, 0.0), (0.6, 0.25), (0.4, 0.0)],
    )
    res = mod.handle_tool("analyze_wav", {"input_path": str(wav), "threshold_db": -35.0, "min_silence_ms": 250})
    assert res["ok"] is True
    info = res["result"]
    assert info["sample_rate"] == 8000
    assert info["channels"] == 1
    assert info["bit_depth"] == 16
    assert len(info["silence_segments"]) == 3
    assert info["peak_dbfs"] < 0.0
    assert info["rms_dbfs"] > -30.0
    assert info["is_silent"] is False


def test_plan_trim_edges_vs_all(tmp_path: Path) -> None:
    wav = _write_tone_wav(
        tmp_path / "gaps.wav",
        [(0.5, 0.0), (0.4, 0.4), (0.5, 0.0), (0.4, 0.4), (0.5, 0.0)],
    )
    edges = mod.plan_wav_trim(str(wav), mode="edges", threshold_db=-35.0, min_silence_ms=250, pad_ms=20)
    full = mod.plan_wav_trim(str(wav), mode="all", threshold_db=-35.0, min_silence_ms=250, pad_ms=20)
    assert len(edges["keep_segments"]) == 1
    assert len(full["keep_segments"]) == 2
    assert full["trimmed_duration_s"] < edges["trimmed_duration_s"]
    assert full["percent_removed"] > 40.0


def test_process_trim_normalize_and_fade(tmp_path: Path) -> None:
    src = _write_tone_wav(tmp_path / "quiet.wav", [(0.4, 0.0), (0.8, 0.1), (0.4, 0.0)], channels=2)
    dst = tmp_path / "out.wav"
    res = mod.handle_tool(
        "process_wav",
        {
            "input_path": str(src),
            "output_path": str(dst),
            "mode": "edges",
            "target_peak_db": -1.0,
            "fade_in_ms": 50,
            "fade_out_ms": 50,
        },
    )
    assert res["ok"] is True
    out = res["result"]
    assert dst.is_file()
    assert out["gain_applied_db"] > 15.0
    assert abs(out["output_peak_dbfs"] - (-1.0)) < 0.25
    assert out["output_duration_s"] < out["original_duration_s"]


def test_all_silent_and_bit_depths(tmp_path: Path) -> None:
    silent = _write_tone_wav(tmp_path / "silent.wav", [(0.5, 0.0)], sampwidth=1)
    info = mod.analyze_wav(str(silent))
    assert info["is_silent"] is True
    assert info["peak_dbfs"] == mod.DBFS_FLOOR

    wav24 = _write_tone_wav(tmp_path / "hires.wav", [(0.4, 0.5)], sampwidth=3)
    info24 = mod.analyze_wav(str(wav24))
    assert info24["bit_depth"] == 24
    assert info24["peak_dbfs"] > -7.0


def test_error_handling_and_unknown_tool(tmp_path: Path) -> None:
    missing = mod.handle_tool("analyze_wav", {"input_path": str(tmp_path / "missing.wav")})
    assert missing["ok"] is False
    bad_tool = mod.handle_tool("nope", {})
    assert bad_tool["ok"] is False
    bad_mode = mod.handle_tool("plan_wav_trim", {"input_path": str(tmp_path / "x.wav"), "mode": "bogus"})
    assert bad_mode["ok"] is False


def test_cli_main(tmp_path: Path, capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listing = json.loads(capsys.readouterr().out)
    assert listing["plugin_id"] == mod.PLUGIN_ID
    assert len(listing["tools"]) == 3

    wav = _write_tone_wav(tmp_path / "cli.wav", [(0.3, 0.4)])
    rc = mod.main(["--tool", "analyze_wav", "--args", json.dumps({"input_path": str(wav)})])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["result"]["duration_s"] == 0.3
