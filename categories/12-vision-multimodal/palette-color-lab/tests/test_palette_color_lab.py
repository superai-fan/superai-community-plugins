"""Tests for palette-color-lab."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import palette_color_lab as mod


def test_manifest_contract() -> None:
    manifest_path = Path(__file__).resolve().parents[1] / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert data["id"] == mod.PLUGIN_ID == "superai-palette-color-lab"
    assert data["category"] == "视觉与多模态"
    assert data["execution_mode"] == "cloud_mcp"


def test_convert_color_formats() -> None:
    c_hex = mod.handle_tool("convert_color", {"color": "#f00"})
    assert c_hex["ok"] is True
    assert c_hex["result"]["hex"] == "#ff0000"
    assert c_hex["result"]["rgb"] == {"r": 255, "g": 0, "b": 0}
    assert c_hex["result"]["oklch"]["L"] > 0.5

    c_rgb = mod.convert_color("rgb(0, 128, 255)")
    assert c_rgb["hex"] == "#0080ff"
    c_hsl = mod.convert_color("hsl(0, 100%, 50%)")
    assert c_hsl["hex"] == "#ff0000"


def test_check_contrast_wcag() -> None:
    bw = mod.handle_tool("check_contrast", {"foreground": "#000000", "background": "#ffffff"})
    assert bw["ok"] is True
    assert bw["result"]["ratio"] == 21.0
    assert bw["result"]["aaa_normal"] is True

    low = mod.check_contrast("#94a3b8", "#ffffff")
    assert low["aa_normal"] is False


def test_generate_palette_harmonies() -> None:
    tri = mod.handle_tool("generate_palette", {"base": "#2563eb", "harmony": "triadic", "prefix": "brand"})
    assert tri["ok"] is True
    assert len(tri["result"]["swatches"]) == 3
    assert "--brand-1: #2563eb;" in tri["result"]["css"]
    assert tri["result"]["svg"].startswith("<svg ")

    mono = mod.generate_palette("#334155", harmony="monochrome")
    assert len(mono["swatches"]) == 5


def test_palette_analogous_and_split() -> None:
    assert len(mod.generate_palette("#10b981", "analogous")["swatches"]) == 3
    assert len(mod.generate_palette("#10b981", "split_complementary")["swatches"]) == 3
    assert len(mod.generate_palette("#10b981", "complementary")["swatches"]) == 4


def test_error_handling() -> None:
    assert mod.handle_tool("convert_color", {"color": "not-a-color"})["ok"] is False
    assert mod.handle_tool("convert_color", {"color": "rgb(300, 0, 0)"})["ok"] is False
    assert mod.handle_tool("generate_palette", {"base": "#111", "harmony": "rainbow"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3
    assert mod.main(["--tool", "check_contrast", "--args", json.dumps({"foreground": "#fff", "background": "#000"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["result"]["ratio"] == 21.0
