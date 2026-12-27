"""Unit tests for brand-skin-builder plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import brand_skin_builder as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-brand-skin-builder"
    assert manifest["slug"] == "brand-skin-builder"
    assert manifest["category"] == "主题与外观"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14


def test_compile_brand_skin_from_single_seed() -> None:
    res = mod.handle_tool("compile_brand_skin", {"seeds": ["#2563EB"], "brand_name": "SuperAI"})
    assert res["ok"] is True
    payload = res["result"]
    assert payload["seeds_used"]["primary"] == "#2563EB"
    assert payload["seeds_used"]["secondary"].startswith("#")
    assert payload["seeds_used"]["accent"].startswith("#")
    assert payload["contrast"]["light_text_on_surface"] >= 7.0
    assert payload["contrast"]["dark_text_on_surface"] >= 7.0
    assert "--brand-primary: #2563EB;" in payload["css"]
    assert '[data-theme="dark"]' in payload["css"]


def test_compile_brand_skin_three_seeds() -> None:
    res = mod.compile_brand_skin(["#0F766E", "#4338CA", "#D97706"])
    assert res["seeds_used"] == {"primary": "#0F766E", "secondary": "#4338CA", "accent": "#D97706"}
    assert "success" in res["palettes"]["light"]
    assert "error" in res["palettes"]["dark"]


def test_export_tailwind_config_scale() -> None:
    res = mod.handle_tool("export_tailwind_config", {"seeds": ["#7C3AED"], "brand_key": "acme"})
    assert res["ok"] is True
    colors = res["result"]["tailwind_config"]["theme"]["extend"]["colors"]
    assert "acme" in colors
    assert set(colors["acme"].keys()) == {"50", "100", "200", "300", "400", "500", "600", "700", "800", "900", "950"}
    assert "semantic" in colors and "semantic-dark" in colors


def test_render_palette_svg_escaped_and_clean() -> None:
    res = mod.handle_tool("render_palette_svg", {"seeds": ["#111827"], "brand_name": 'Brand <A>&"B"'})
    assert res["ok"] is True
    svg = res["result"]["svg"]
    assert svg.startswith("<svg ") and svg.endswith("</svg>")
    assert "Brand &lt;A&gt;&amp;&quot;B&quot; Palette" in svg
    assert "<script" not in svg.lower()
    assert "xlink:href" not in svg.lower()


def test_error_handling() -> None:
    assert mod.handle_tool("nope", {})["ok"] is False
    assert mod.handle_tool("compile_brand_skin", {"seeds": []})["ok"] is False
    assert mod.handle_tool("compile_brand_skin", {"seeds": ["#111", "#222", "#333", "#444"]})["ok"] is False
    assert mod.handle_tool("compile_brand_skin", {"seeds": ["not-a-color"]})["ok"] is False
    assert mod.handle_tool("export_tailwind_config", {"seeds": ["#2563EB"], "brand_key": "!!!"})["ok"] is False


def test_main_cli(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    assert mod.main(["--tool", "export_tailwind_config", "--args", '{"seeds":["#2563EB"]}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert "brand" in out["result"]["tailwind_config"]["theme"]["extend"]["colors"]

    assert mod.main(["--tool", "compile_brand_skin", "--args", "{bad"]) == 1
