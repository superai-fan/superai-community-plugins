"""Unit tests for chime-synth-kit plugin."""

from __future__ import annotations

import wave
from pathlib import Path

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    list_earcon_presets,
    synthesize_custom_chime,
    synthesize_earcon,
    synthesize_earcon_pack,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-chime-synth-kit"
    assert {t["name"] for t in TOOL_SPEC} == {
        "list_earcon_presets",
        "synthesize_earcon",
        "synthesize_earcon_pack",
        "synthesize_custom_chime",
    }


def test_list_earcon_presets_catalog() -> None:
    cat = list_earcon_presets()
    assert cat["preset_count"] == 8
    names = {p["preset"] for p in cat["presets"]}
    assert {"success", "warning", "error", "ping", "boot", "complete", "click", "notify"} == names


def test_synthesize_single_earcon_valid_wav(tmp_path: Path) -> None:
    out = tmp_path / "success.wav"
    res = synthesize_earcon("success", out, sample_rate=22050, target_peak_dbfs=-3.0)
    assert out.exists()
    assert res["preset"] == "success"
    assert -3.2 <= res["peak_dbfs"] <= -2.8
    with wave.open(str(out), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getframerate() == 22050
        assert wf.getsampwidth() == 2


def test_synthesize_click_with_pitch_glide(tmp_path: Path) -> None:
    out = tmp_path / "click.wav"
    res = synthesize_earcon("click", out, sample_rate=16000)
    assert out.exists()
    assert res["duration_ms"] < 100.0


def test_synthesize_pitch_shift_ratio(tmp_path: Path) -> None:
    out = tmp_path / "ping_high.wav"
    res = synthesize_earcon("ping", out, pitch_shift_ratio=1.25)
    assert out.exists()
    assert res["note_count"] == 1


def test_synthesize_earcon_pack_batch(tmp_path: Path) -> None:
    pack = synthesize_earcon_pack(tmp_path / "pack", presets=["success", "error", "notify"], sample_rate=16000)
    assert pack["file_count"] == 3
    for item in pack["files"]:
        assert Path(item["output_path"]).exists()


def test_synthesize_custom_chime_polyphonic(tmp_path: Path) -> None:
    out = tmp_path / "chord.wav"
    notes = [
        {"freq_hz": 440.0, "start_ms": 0.0, "duration_ms": 300.0, "gain": 0.8},
        {"freq_hz": 554.37, "start_ms": 40.0, "duration_ms": 260.0, "gain": 0.7},
        {"freq_hz": 659.25, "start_ms": 80.0, "duration_ms": 220.0, "gain": 0.6},
    ]
    res = synthesize_custom_chime(out, notes=notes, harmonics=[1.0, 0.3], sample_rate=16000)
    assert out.exists()
    assert res["note_count"] == 3


def test_handle_tool_call_and_errors(tmp_path: Path) -> None:
    res = handle_tool_call("list_earcon_presets", {})
    assert res["preset_count"] == 8
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Unknown earcon preset"):
        synthesize_earcon("nonexistent", tmp_path / "x.wav")
    with pytest.raises(ValueError, match="non-empty"):
        synthesize_custom_chime(tmp_path / "y.wav", notes=[])
