"""Tests for css-clamp-scale plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import css_clamp_scale as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-css-clamp-scale"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_generate_clamp_exact_endpoints() -> None:
    res = mod.generate_clamp(min_px=16, max_px=24, min_vp=375, max_vp=1280)
    assert res["clamp"].startswith("clamp(1rem,")
    assert res["clamp"].endswith("1.5rem)")
    assert res["wcag_zoom_safe"] is True

    samples = mod.sample_clamp_viewports(res["clamp"], [375, 1280])["samples"]
    assert abs(samples[0]["computed_px"] - 16.0) < 0.05
    assert abs(samples[1]["computed_px"] - 24.0) < 0.05


def test_generate_modular_type_scale() -> None:
    res = mod.generate_modular_type_scale(min_base_px=16, max_base_px=18)
    assert res["token_count"] == 8
    assert "--text-base:" in res["css"]
    assert "--text-4xl:" in res["css"]


def test_generate_spacing_scale() -> None:
    res = mod.generate_spacing_scale(multipliers=[0.5, 1.0, 2.0])
    assert res["token_count"] == 3
    assert "--space-1:" in res["css"]


def test_audit_clamp_accessibility_safe_and_unsafe() -> None:
    good = mod.generate_clamp(16, 28)["clamp"]
    a_good = mod.audit_clamp_accessibility(good)
    assert a_good["wcag_safe"] is True
    assert a_good["score"] == 100

    bad = "clamp(12px, 4vw, 48px)"
    a_bad = mod.audit_clamp_accessibility(bad)
    codes = {f["code"] for f in a_bad["findings"]}
    assert a_bad["wcag_safe"] is False
    assert {"zoom_ratio_high", "pure_vw_preferred", "px_bounds"}.issubset(codes)


def test_inverted_clamp_bounds_detected() -> None:
    res = mod.audit_clamp_accessibility("clamp(3rem, 1rem + 2vw, 1rem)")
    assert any(f["code"] == "inverted_bounds" for f in res["findings"])


def test_sample_clamp_viewports_states() -> None:
    expr = mod.generate_clamp(16, 32, min_vp=400, max_vp=1200)["clamp"]
    s = mod.sample_clamp_viewports(expr, [300, 800, 1500])["samples"]
    assert [x["state"] for x in s] == ["min", "fluid", "max"]
    assert abs(s[1]["computed_px"] - 24.0) < 0.1


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("generate_clamp", {"min_px": 16, "max_px": 24, "min_vp": 1000, "max_vp": 500})["ok"] is False
    assert mod.handle_tool("audit_clamp_accessibility", {"expression": "not-clamp"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"min_px": 16, "max_px": 24})
    assert mod.main(["--tool", "generate_clamp", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert "clamp(" in out["result"]["clamp"]
