"""Tests for color-contrast-kit plugin."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import color_contrast_kit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-color-contrast-kit"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_check_contrast_black_white_and_formats() -> None:
    bw = mod.check_contrast("#000", "#fff")
    assert math.isclose(bw["ratio"], 21.0, abs_tol=0.05)
    assert bw["grade"] == "AAA"
    assert bw["wcag"]["aaa_normal"] is True

    rgb_res = mod.check_contrast("rgb(119, 119, 119)", "hsl(0, 0%, 100%)")
    assert rgb_res["wcag"]["aa_normal"] is False
    assert rgb_res["wcag"]["aa_large"] is True


def test_check_contrast_alpha_compositing() -> None:
    res = mod.check_contrast("rgba(0, 0, 0, 0.5)", "#ffffff")
    assert res["foreground"] == "#808080"
    assert 3.8 < res["ratio"] < 4.2


def test_simulate_colorblind_modes() -> None:
    res = mod.simulate_colorblind("#ef4444", compare_with="#22c55e")
    assert set(res["simulations"].keys()) == {"protanopia", "deuteranopia", "tritanopia"}
    assert res["simulations"]["deuteranopia"]["delta_from_original"] > 0
    assert res["simulations"]["protanopia"]["simulated_ratio"] is not None


def test_suggest_accessible_color_fg_and_bg() -> None:
    fg = mod.suggest_accessible_color("#94a3b8", "#ffffff", target_ratio=4.5, adjust="foreground")
    assert fg["already_passing"] is False
    assert fg["ratio"] >= 4.5
    verified = mod.check_contrast(fg["suggested_color"], "#ffffff")
    assert verified["ratio"] >= 4.5

    bg = mod.suggest_accessible_color("#1e293b", "#475569", target_ratio=7.0, adjust="background")
    assert bg["ratio"] >= 7.0

    already = mod.suggest_accessible_color("#000000", "#ffffff", target_ratio=4.5)
    assert already["already_passing"] is True


def test_generate_palette_ramp() -> None:
    ramp = mod.generate_palette_ramp("#2563eb", name="brand")
    assert ramp["name"] == "brand"
    assert len(ramp["steps"]) == 11
    assert ramp["steps"][0]["token"] == "brand-50"
    assert ramp["steps"][0]["recommended_text"] == "#0f172a"
    assert ramp["steps"][-1]["recommended_text"] == "#ffffff"
    assert all(s["aa_normal"] for s in ramp["steps"])


def test_audit_palette_reports_failures_and_suggestions() -> None:
    pairs = [
        {"name": "body", "foreground": "#111827", "background": "#ffffff"},
        {"name": "muted", "foreground": "#cbd5e1", "background": "#ffffff"},
        {"name": "red_green", "foreground": "#dc2626", "background": "#16a34a"},
    ]
    res = mod.audit_palette(pairs, min_ratio=4.5)
    assert res["total_pairs"] == 3
    assert res["passed"] == 1
    assert res["failed"] == 2
    assert res["results"][1]["suggestion"] is not None


def test_errors_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("check_contrast", {"foreground": "notacolor", "background": "#fff"})["ok"] is False
    assert mod.handle_tool("suggest_accessible_color", {"foreground": "#000", "background": "#fff", "target_ratio": 30})["ok"] is False
    assert mod.handle_tool("audit_palette", {"pairs": []})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"foreground": "#000000", "background": "#ffffff"})
    assert mod.main(["--tool", "check_contrast", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert math.isclose(out["result"]["ratio"], 21.0, abs_tol=0.05)
