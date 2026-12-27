"""Tests for focus-soundscape plugin (uses tmp_path so no WAV artifacts remain)."""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path
import sys
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import focus_soundscape as mod  # noqa: E402


def test_list_presets() -> None:
    res = mod.handle_tool("list_presets", {})
    assert res["ok"] is True
    assert "deep-focus" in res["result"]["presets"]
    assert set(res["result"]["noise_types"]) == {"white", "pink", "brown"}


def test_design_soundscape_custom_layers() -> None:
    spec = mod.design_soundscape(
        preset="rain-cafe",
        duration_sec=1.5,
        sample_rate=16000,
        noise_layers={"pink": 0.8, "brown": 0.1},
        chord="zen_fifth",
        drone_level=0.25,
    )
    assert spec["frame_count"] == 24000
    assert spec["noise_layers"]["pink"] == 0.8
    assert spec["chord"] == "zen_fifth"


def test_synthesize_wav_in_memory_is_valid_pcm() -> None:
    res = mod.handle_tool(
        "synthesize_wav",
        {"preset": "deep-focus", "duration_sec": 0.25, "sample_rate": 8000, "seed": 99},
    )
    assert res["ok"] is True
    data = res["result"]
    raw = base64.b64decode(data["wav_base64"])
    with wave.open(io.BytesIO(raw), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 8000
        assert wf.getnframes() == 2000
    assert data["rms_dbfs"] < 0.0
    assert 0.0 < data["peak"] <= 1.0


def test_synthesize_wav_deterministic_by_seed() -> None:
    a = mod.synthesize_wav(preset="zen-garden", duration_sec=0.2, sample_rate=8000, seed=77)
    b = mod.synthesize_wav(preset="zen-garden", duration_sec=0.2, sample_rate=8000, seed=77)
    assert a["sha256"] == b["sha256"]


def test_synthesize_wav_writes_to_tmp_path(tmp_path: Path) -> None:
    out_file = tmp_path / "ambient_test.wav"
    res = mod.synthesize_wav(
        preset="night-coding",
        duration_sec=0.2,
        sample_rate=8000,
        output_path=str(out_file),
        include_base64=False,
    )
    assert out_file.is_file()
    assert res["output_path"] == str(out_file)
    assert "wav_base64" not in res
    assert out_file.stat().st_size == res["byte_size"]


def test_error_handling_for_invalid_params() -> None:
    assert mod.handle_tool("design_soundscape", {"preset": "nope"})["ok"] is False
    assert mod.handle_tool("design_soundscape", {"sample_rate": 1234})["ok"] is False
    assert mod.handle_tool("synthesize_wav", {"duration_sec": 99})["ok"] is False
    assert mod.handle_tool("synthesize_wav", {"output_path": "bad.mp3"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listing = json.loads(capsys.readouterr().out)
    assert listing["plugin_id"] == "superai-focus-soundscape"
    assert len(listing["tools"]) == 3

    assert mod.main(["--tool", "design_soundscape", "--args", '{"duration_sec":0.5}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["duration_sec"] == 0.5


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-focus-soundscape"
    assert manifest["category"] == "娱乐"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert len(manifest) == 14
