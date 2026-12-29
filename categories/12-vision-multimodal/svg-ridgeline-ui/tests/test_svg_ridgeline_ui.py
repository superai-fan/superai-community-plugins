"""Tests for svg-ridgeline-ui plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_ridgeline_ui as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

SERIES = {
    "Jan": [2, 3, 4, 4, 5, 6, 7],
    "Apr": [6, 8, 9, 10, 10, 11, 13],
    "Jul": [12, 14, 15, 16, 16, 18, 19],
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-ridgeline-ui"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_ridge_curves_kde_and_hist() -> None:
    kde = mod.compute_ridge_curves(SERIES, method="kde", grid_points=32)
    assert kde["grid_points"] == 32
    assert max(p["norm"] for p in kde["curves"]["Jan"]) == 1.0
    hist = mod.compute_ridge_curves(SERIES, method="hist", grid_points=20)
    assert hist["method"] == "hist"


def test_compute_ridge_metrics() -> None:
    m = mod.compute_ridge_metrics(SERIES)
    assert m["series_count"] == 3
    assert m["metrics"]["Jan"]["median"] == 4.0


def test_rank_ridge_order() -> None:
    ord_res = mod.rank_ridge_order({"Hot": [20, 22, 24], "Cold": [1, 2, 3]}, sort_by="median")
    assert ord_res["order"] == ["Cold", "Hot"]


def test_export_ridge_markdown() -> None:
    md = mod.export_ridge_markdown(SERIES)
    assert "| Jul | 7 |" in md["markdown"]


def test_render_ridgeline_svg_accessible() -> None:
    res = mod.render_ridgeline_svg(SERIES, title="Temps <C>", theme="dark", overlap=0.5)
    assert res["accessible"] is True
    assert "&lt;C&gt;" in res["svg"]
    assert "<polygon" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_ridge_curves", {"series": {}})["ok"] is False
    assert mod.handle_tool("compute_ridge_curves", {"series": SERIES, "method": "bad"})["ok"] is False
    assert mod.handle_tool("render_ridgeline_svg", {"series": SERIES, "theme": "chalk"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"series": SERIES})
    assert mod.main(["--tool", "compute_ridge_metrics", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["series_count"] == 3
