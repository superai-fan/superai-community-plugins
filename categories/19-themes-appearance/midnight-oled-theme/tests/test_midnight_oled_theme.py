"""Unit tests for midnight-oled-theme plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import midnight_oled_theme as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-midnight-oled-theme"
    assert manifest["slug"] == "midnight-oled-theme"
    assert manifest["category"] == "主题与外观"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14


def test_generate_oled_theme_ladder() -> None:
    res = mod.handle_tool("generate_oled_theme", {"accent": "cyan", "tint": "obsidian", "soft_text": True})
    assert res["ok"] is True
    payload = res["result"]
    assert payload["tokens"]["surface-0"] == "#000000"
    assert len(payload["elevation_ladder"]) == 5
    lums = [mod.relative_luminance(hx) for hx in payload["elevation_ladder"]]
    assert all(lums[i] < lums[i + 1] for i in range(len(lums) - 1))
    assert "color-scheme: dark;" in payload["css"]
    assert payload["contrast"]["accent_on_black"] >= 7.0


def test_estimate_oled_power_increases_with_canvas_share() -> None:
    low = mod.estimate_oled_power(canvas_share=0.35)
    high = mod.estimate_oled_power(canvas_share=0.75)
    assert high["pure_black_ratio_pct"] > low["pure_black_ratio_pct"]
    assert high["estimated_power_savings_pct"] > low["estimated_power_savings_pct"]
    assert high["estimated_power_savings_pct"] > 70.0


def test_list_phosphor_variants_accessibility() -> None:
    res = mod.handle_tool("list_phosphor_variants", {"tint": "slate-tint"})
    assert res["ok"] is True
    variants = res["result"]["variants"]
    assert len(variants) == 5
    assert all(v["passes_aa_all"] for v in variants)


def test_soft_text_vs_pure_white() -> None:
    soft = mod.generate_oled_theme(soft_text=True)
    pure = mod.generate_oled_theme(soft_text=False)
    assert pure["tokens"]["fg-primary"] == "#FFFFFF"
    assert soft["tokens"]["fg-primary"] != "#FFFFFF"
    assert soft["contrast"]["primary_on_black"] >= 15.0


def test_error_handling() -> None:
    assert mod.handle_tool("bad_tool", {})["ok"] is False
    assert mod.handle_tool("generate_oled_theme", {"accent": "pink"})["ok"] is False
    assert mod.handle_tool("generate_oled_theme", {"tint": "warm"})["ok"] is False
    assert mod.handle_tool("estimate_oled_power", {"canvas_share": 0.99})["ok"] is False
    assert mod.handle_tool("generate_oled_theme", {"prefix": "---"})["ok"] is False


def test_main_cli(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    assert mod.main(["--tool", "estimate_oled_power", "--args", '{"tint":"neutral"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["pure_black_ratio_pct"] == 55.0

    assert mod.main(["--tool", "estimate_oled_power", "--args", "invalid"]) == 1
