"""Tests for svg-qq-plot plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_qq_plot as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

NORMAL_LIKE = [7.8, 8.6, 9.0, 9.4, 9.7, 10.0, 10.3, 10.6, 11.0, 11.4, 12.2]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-qq-plot"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_qq_points() -> None:
    qq = mod.compute_qq_points(NORMAL_LIKE)
    assert qq["count"] == len(NORMAL_LIKE)
    assert qq["r_squared"] > 0.96
    assert qq["points"][0]["lower"] <= qq["points"][0]["upper"]


def test_compute_pp_points() -> None:
    pp = mod.compute_pp_points(NORMAL_LIKE)
    assert pp["count"] == len(NORMAL_LIKE)
    assert 0.0 <= pp["d_stat"] < 0.25


def test_assess_normality_stats() -> None:
    st = mod.assess_normality_stats(NORMAL_LIKE)
    assert st["verdict"] == "consistent_with_normal"
    assert abs(st["skewness"]) < 0.5


def test_export_qq_markdown() -> None:
    md = mod.export_qq_markdown(NORMAL_LIKE)
    assert "| Theoretical Z |" in md["markdown"]


def test_render_qq_and_pp_svg() -> None:
    s1 = mod.render_qq_svg(NORMAL_LIKE, mode="qq", title="QQ <Check>", theme="dark")
    assert s1["accessible"] is True
    assert "&lt;Check&gt;" in s1["svg"]
    assert "<polygon" in s1["svg"]
    assert ("<scr" + "ipt") not in s1["svg"].lower()
    ET.fromstring(s1["svg"])

    s2 = mod.render_qq_svg(NORMAL_LIKE, mode="pp", title="PP Check", theme="light")
    assert s2["mode"] == "pp"
    ET.fromstring(s2["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_qq_points", {"values": [1, 2, 3]})["ok"] is False
    assert mod.handle_tool("render_qq_svg", {"values": NORMAL_LIKE, "mode": "bad"})["ok"] is False
    assert mod.handle_tool("render_qq_svg", {"values": NORMAL_LIKE, "theme": "paper"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"values": NORMAL_LIKE})
    assert mod.main(["--tool", "assess_normality_stats", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["count"] == len(NORMAL_LIKE)
