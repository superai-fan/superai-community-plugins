"""Tests for svg-ecdf-step plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_ecdf_step as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

BASE = [10, 12, 14, 15, 16, 18, 22, 26]
TREAT = [8, 9, 10, 11, 12, 13, 14, 16]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-ecdf-step"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_ecdf_curve() -> None:
    c = mod.compute_ecdf_curve(BASE)
    assert c["count"] == 8
    assert c["points"][-1]["p"] == 1.0
    assert c["percentiles"]["p50"] == 15.5


def test_compute_ks_distance() -> None:
    ks = mod.compute_ks_distance(BASE, TREAT)
    assert 0.4 <= ks["ks_d"] <= 1.0
    same = mod.compute_ks_distance(BASE, BASE)
    assert same["ks_d"] == 0.0


def test_compare_percentile_shift() -> None:
    sh = mod.compare_percentile_shift(BASE, TREAT)
    assert len(sh["rows"]) == 7
    p50 = [r for r in sh["rows"] if r["percentile"] == "p50"][0]
    assert p50["delta"] < 0


def test_export_ecdf_markdown() -> None:
    md = mod.export_ecdf_markdown(BASE, TREAT)
    assert "| p50 |" in md["markdown"]


def test_render_ecdf_svg_accessible() -> None:
    res = mod.render_ecdf_svg(BASE, treatment=TREAT, title="Latency <ECDF>", theme="dark")
    assert res["accessible"] is True
    assert res["ks_d"] > 0
    assert "&lt;ECDF&gt;" in res["svg"]
    assert "<polyline" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_ecdf_curve", {"values": [5]})["ok"] is False
    assert mod.handle_tool("compute_ks_distance", {"baseline": [1], "treatment": TREAT})["ok"] is False
    assert mod.handle_tool("render_ecdf_svg", {"baseline": BASE, "theme": "retro"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"baseline": BASE, "treatment": TREAT})
    assert mod.main(["--tool", "compute_ks_distance", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["ks_d"] > 0
