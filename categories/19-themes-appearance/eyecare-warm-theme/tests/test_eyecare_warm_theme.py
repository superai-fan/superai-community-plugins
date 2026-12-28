"""Unit tests for eyecare-warm-theme plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import eyecare_warm_theme as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-eyecare-warm-theme"
    assert manifest["slug"] == "eyecare-warm-theme"
    assert manifest["category"] == "主题与外观"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14


def test_generate_eyecare_theme_and_warmth_effect() -> None:
    base = mod.generate_eyecare_theme(preset="parchment", warmth=0.0, dim=0.0)
    warmer = mod.generate_eyecare_theme(preset="parchment", warmth=0.8, dim=0.1)
    assert base["contrast"]["primary_passes_aaa"] is True
    assert warmer["metrics"]["blue_attenuation_pct"] > base["metrics"]["blue_attenuation_pct"]
    assert warmer["est_cct_k"] < base["est_cct_k"]
    assert "--eyecare-bg-canvas:" in warmer["css"]


def test_blue_light_score_extremes() -> None:
    white = mod.blue_light_attenuation_score("#FFFFFF")
    black = mod.blue_light_attenuation_score("#000000")
    assert white["blue_attenuation_pct"] == 0.0
    assert white["glare_index"] == 100.0
    assert black["blue_attenuation_pct"] == 100.0
    assert black["glare_index"] == 0.0


def test_build_amber_ramp_monotonic_luminance() -> None:
    res = mod.handle_tool("build_amber_ramp", {"steps": 7})
    assert res["ok"] is True
    ramp = res["result"]["ramp"]
    assert len(ramp) == 7
    assert ramp[0]["step"] == 50
    assert ramp[-1]["step"] == 950
    lums = [row["luminance"] for row in ramp]
    assert all(lums[i] > lums[i + 1] for i in range(len(lums) - 1))


def test_compare_reading_presets_ranking() -> None:
    res = mod.handle_tool("compare_reading_presets", {"min_contrast": 4.5})
    assert res["ok"] is True
    presets = res["result"]["presets"]
    assert len(presets) == 4
    assert all(item["meets_min_contrast"] for item in presets)
    scores = [item["comfort_score"] for item in presets]
    assert scores == sorted(scores, reverse=True)
    assert res["result"]["recommended"] == presets[0]["preset"]


def test_validation_errors_and_unknown_tool() -> None:
    assert mod.handle_tool("no_such_tool", {})["ok"] is False
    assert mod.handle_tool("generate_eyecare_theme", {"preset": "ice"})["ok"] is False
    assert mod.handle_tool("generate_eyecare_theme", {"warmth": 1.5})["ok"] is False
    assert mod.handle_tool("generate_eyecare_theme", {"dim": 0.9})["ok"] is False
    assert mod.handle_tool("build_amber_ramp", {"steps": 2})["ok"] is False
    assert mod.handle_tool("build_amber_ramp", {"light_hex": "bad"})["ok"] is False


def test_main_cli(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    assert mod.main(["--tool", "compare_reading_presets", "--args", "{}"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["recommended"] in mod.READING_PRESETS

    assert mod.main(["--tool", "generate_eyecare_theme", "--args", "not-json"]) == 1
