"""Tests for svg-smith-chart plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_smith_chart as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

SWEEP = [
    {"label": "1.0GHz", "r": 0.6, "x": -0.8},
    {"label": "1.5GHz", "r": 0.9, "x": -0.2},
    {"label": "2.0GHz", "r": 1.0, "x": 0.0},
    {"label": "2.5GHz", "r": 1.3, "x": 0.5},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-smith-chart"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_impedance_and_gamma_roundtrip() -> None:
    g = mod.impedance_to_gamma(SWEEP)["points"]
    matched = g[2]
    assert matched["gamma_mag"] == 0.0
    assert matched["vswr"] == 1.0
    back = mod.gamma_to_impedance([{"re": g[0]["gamma_re"], "im": g[0]["gamma_im"]}])["points"][0]
    assert abs(back["r"] - SWEEP[0]["r"]) < 0.002
    assert abs(back["x"] - SWEEP[0]["x"]) < 0.002


def test_summarize_rf_match() -> None:
    sm = mod.summarize_rf_match(SWEEP, vswr_target=2.0)
    assert sm["best_match"] == "2.0GHz"
    assert sm["best_vswr"] == 1.0
    assert sm["matched_count"] >= 2


def test_export_rf_markdown() -> None:
    md = mod.export_rf_markdown(SWEEP)
    assert "| 2.0GHz |" in md["markdown"]


def test_render_smith_and_nyquist_svg() -> None:
    s1 = mod.render_smith_svg(SWEEP, mode="smith", title="Antenna <RF>", theme="dark")
    assert s1["accessible"] is True
    assert "&lt;RF&gt;" in s1["svg"]
    assert "clipPath" in s1["svg"]
    assert ("<scr" + "ipt") not in s1["svg"].lower()
    ET.fromstring(s1["svg"])

    s2 = mod.render_smith_svg(SWEEP, mode="nyquist", title="Nyquist", theme="light")
    assert s2["mode"] == "nyquist"
    ET.fromstring(s2["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("impedance_to_gamma", {"points": []})["ok"] is False
    assert mod.handle_tool("impedance_to_gamma", {"points": [[-1, 0]]})["ok"] is False
    assert mod.handle_tool("render_smith_svg", {"points": SWEEP, "mode": "bad"})["ok"] is False


def test_gamma_open_circuit_and_return_loss() -> None:
    bad = mod.handle_tool("gamma_to_impedance", {"gammas": [{"re": 1.0, "im": 0.0}]})
    assert bad["ok"] is False
    short = mod.impedance_to_gamma([{"label": "Short", "r": 0.0, "x": 0.0}])["points"][0]
    assert short["gamma_re"] == -1.0
    assert short["gamma_mag"] == 1.0
    assert short["return_loss_db"] == 0.0


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"points": SWEEP})
    assert mod.main(["--tool", "summarize_rf_match", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["best_match"] == "2.0GHz"
