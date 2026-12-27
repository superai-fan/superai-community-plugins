"""Tests for chart-density-kde plugin."""

from __future__ import annotations

import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chart_density_kde as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

VALS_A = [10, 11, 12, 12, 13, 14, 15, 16]
VALS_B = [15, 16, 17, 18, 18, 19, 20, 22]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-chart-density-kde"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_estimate_bandwidth() -> None:
    bw = mod.estimate_bandwidth(VALS_A)
    assert bw["silverman"] > 0 and bw["scott"] > 0


def test_compute_kde_curve_integrates_near_one() -> None:
    g = mod.compute_kde_curve(VALS_A, kernel="gaussian", steps=80)
    assert math.isclose(g["integral"], 1.0, abs_tol=0.05)

    ep = mod.compute_kde_curve(VALS_A, kernel="epanechnikov", steps=80)
    assert math.isclose(ep["integral"], 1.0, abs_tol=0.05)


def test_compare_distributions_kde() -> None:
    cmp_res = mod.compare_distributions_kde(VALS_A, VALS_B)
    assert 0.0 < cmp_res["overlap_coefficient"] < 1.0
    assert cmp_res["mode_shift"] > 0


def test_render_kde_svg_accessible() -> None:
    res = mod.render_kde_svg(VALS_A, title="Latency <KDE>", theme="dark", show_rug=True)
    assert res["accessible"] is True
    assert "&lt;KDE&gt;" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_render_ridgeline_svg() -> None:
    res = mod.render_ridgeline_svg([{"name": "A", "values": VALS_A}, {"name": "B", "values": VALS_B}], theme="light")
    assert res["group_count"] == 2
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("estimate_bandwidth", {"values": [1]})["ok"] is False
    assert mod.handle_tool("compute_kde_curve", {"values": VALS_A, "kernel": "box"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"values": VALS_A})
    assert mod.main(["--tool", "estimate_bandwidth", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["n"] == 8
