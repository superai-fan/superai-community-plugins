"""Tests for bezier-motion-lab plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import bezier_motion_lab as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-bezier-motion-lab"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_sample_bezier_endpoints_and_overshoot() -> None:
    res = mod.sample_bezier(0.34, 1.56, 0.64, 1.0, steps=20)
    assert res["points"][0] == {"x": 0.0, "y": 0.0}
    assert res["points"][-1] == {"x": 1.0, "y": 1.0}
    assert res["has_overshoot"] is True
    assert res["max_y"] > 1.0


def test_classify_curve_presets_and_families() -> None:
    pop = mod.classify_curve(0.34, 1.56, 0.64, 1.0)
    assert pop["family"] == "overshoot_bounce"
    assert pop["nearest_preset"] == "spring-pop"
    assert pop["monotonic"] is False

    lin = mod.classify_curve(0.0, 0.0, 1.0, 1.0)
    assert lin["nearest_preset"] == "linear"
    assert lin["monotonic"] is True


def test_simulate_spring_regimes() -> None:
    under = mod.simulate_spring(stiffness=180, damping=12, mass=1.0)
    assert under["regime"] == "underdamped"
    assert under["overshoot_percent"] > 0
    assert under["css_linear"].startswith("linear(")

    over = mod.simulate_spring(stiffness=100, damping=30, mass=1.0)
    assert over["regime"] == "overdamped"
    assert over["overshoot_percent"] == 0.0

    crit = mod.simulate_spring(stiffness=100, damping=20, mass=1.0)
    assert crit["regime"] == "critically_damped"


def test_render_curve_svg_bezier_and_spring() -> None:
    b_svg = mod.render_curve_svg(0.34, 1.56, 0.64, 1.0, mode="bezier", theme="dark", title="Pop <v1>")
    assert b_svg["accessible"] is True
    assert "&lt;v1&gt;" in b_svg["svg"]
    assert "<script" not in b_svg["svg"].lower()
    ET.fromstring(b_svg["svg"])

    s_svg = mod.render_curve_svg(mode="spring", stiffness=220, damping=16, theme="light")
    ET.fromstring(s_svg["svg"])


def test_generate_css_snippets() -> None:
    res = mod.generate_css_snippets(0.25, 0.1, 0.25, 1.0, name="panel", duration_ms=250, css_property="transform, opacity")
    assert "--ease-panel: cubic-bezier(0.25, 0.1, 0.25, 1);" in res["css"]
    assert "250ms" in res["css"]


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("sample_bezier", {"x1": 1.5, "y1": 0, "x2": 0.5, "y2": 1})["ok"] is False
    assert mod.handle_tool("simulate_spring", {"stiffness": -10, "damping": 5, "mass": 1})["ok"] is False
    assert mod.handle_tool("render_curve_svg", {"mode": "cubic"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"x1": 0.0, "y1": 0.0, "x2": 1.0, "y2": 1.0})
    assert mod.main(["--tool", "classify_curve", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["nearest_preset"] == "linear"
