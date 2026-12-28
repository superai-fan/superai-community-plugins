"""Tests for svg-lorenz-curve plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_lorenz_curve as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

COHORTS = {
    "Unequal": [1, 2, 3, 4, 20, 70],
    "Equal": [10, 10, 10, 10, 10, 10],
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-lorenz-curve"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_lorenz_points_equal_and_unequal() -> None:
    eq = mod.compute_lorenz_points(COHORTS["Equal"])
    assert eq["gini"] == 0.0
    assert eq["hoover_index"] == 0.0
    un = mod.compute_lorenz_points(COHORTS["Unequal"])
    assert un["gini"] > 0.5
    assert un["points"][0] == {"p": 0.0, "lorenz": 0.0}
    assert un["points"][-1] == {"p": 1.0, "lorenz": 1.0}


def test_compute_quantile_shares() -> None:
    qs = mod.compute_quantile_shares(COHORTS["Unequal"], bins=5)
    assert len(qs["shares"]) == 5
    assert round(sum(s["share_pct"] for s in qs["shares"]), 1) == 100.0


def test_compare_lorenz_cohorts() -> None:
    cmp = mod.compare_lorenz_cohorts(COHORTS)
    assert cmp["most_equal"] == "Equal"
    assert cmp["most_unequal"] == "Unequal"


def test_export_lorenz_markdown() -> None:
    md = mod.export_lorenz_markdown(COHORTS)
    assert "| Equal | 6 | 0.0000 |" in md["markdown"]


def test_render_lorenz_svg_accessible() -> None:
    res = mod.render_lorenz_svg(COHORTS, title="Wealth <v1>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;v1&gt;" in res["svg"]
    assert "<polygon" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_lorenz_points", {"values": [5]})["ok"] is False
    assert mod.handle_tool("compute_lorenz_points", {"values": [0, 0, 0]})["ok"] is False
    assert mod.handle_tool("render_lorenz_svg", {"cohorts": COHORTS, "theme": "paper"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"values": COHORTS["Equal"]})
    assert mod.main(["--tool", "compute_lorenz_points", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["gini"] == 0.0
