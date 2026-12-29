"""Unit tests for typo-layout-preset plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import typo_layout_preset as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-typo-layout-preset"
    assert manifest["slug"] == "typo-layout-preset"
    assert manifest["category"] == "主题与外观"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14


def test_build_type_scale_monotonic_and_base() -> None:
    res = mod.handle_tool("build_type_scale", {"base_px": 16, "ratio": "major-third", "script": "cjk"})
    assert res["ok"] is True
    steps = res["result"]["steps"]
    assert steps["base"]["px"] == 16.0
    assert steps["base"]["rem"] == 1.0
    assert steps["lg"]["px"] == 20.0
    sizes = [steps[name]["px"] for name, _ in mod.SCALE_STEPS]
    assert all(sizes[i] < sizes[i + 1] for i in range(len(sizes) - 1))
    assert res["result"]["measure_ch"] == 40


def test_pair_font_stacks_zero_cdn() -> None:
    res = mod.handle_tool("pair_font_stacks", {"style": "all"})
    assert res["ok"] is True
    pairings = res["result"]["pairings"]
    assert len(pairings) == 5
    blob = json.dumps(pairings).lower()
    assert "http://" not in blob and "https://" not in blob and "googleapis" not in blob


def test_generate_typo_css_grid_and_classes() -> None:
    res = mod.handle_tool(
        "generate_typo_css",
        {"ratio": "perfect-fourth", "style": "editorial", "script": "bilingual", "grid_unit_px": 8},
    )
    assert res["ok"] is True
    css = res["result"]["css"]
    assert "--typo-font-heading:" in css
    assert "--typo-space-2: 1rem;" in css
    assert "--typo-measure: 54ch;" in css
    assert ".prose code, .prose pre" in css


def test_validation_errors_and_unknown_tool() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("build_type_scale", {"base_px": 8})["ok"] is False
    assert mod.handle_tool("build_type_scale", {"ratio": "wild"})["ok"] is False
    assert mod.handle_tool("build_type_scale", {"script": "klingon"})["ok"] is False
    assert mod.handle_tool("pair_font_stacks", {"style": "comic"})["ok"] is False
    assert mod.handle_tool("generate_typo_css", {"grid_unit_px": 5})["ok"] is False


def test_main_cli(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    assert mod.main(["--tool", "build_type_scale", "--args", '{"ratio":"golden"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["ratio_value"] == 1.618

    assert mod.main(["--tool", "build_type_scale", "--args", "{broken"]) == 1
