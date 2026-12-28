"""Tests for svg-matrix-plot plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_matrix_plot as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

LABELS = ["Spam", "Ham", "Promo"]
CONF = [[40, 5, 5], [2, 45, 3], [4, 1, 25]]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-matrix-plot"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_confusion_metrics() -> None:
    cm = mod.compute_confusion_metrics(LABELS, CONF)
    assert cm["total"] == 130.0
    assert cm["accuracy"] == round(110 / 130, 4)
    assert 0.8 < cm["macro_f1"] < 0.9


def test_compute_correlation_matrix() -> None:
    cols = {"X": [1, 2, 3, 4], "Y": [2, 4, 6, 8], "Z": [4, 3, 2, 1]}
    corr = mod.compute_correlation_matrix(cols)
    assert corr["matrix"][0][1] == 1.0
    assert corr["matrix"][0][2] == -1.0


def test_find_matrix_extremes() -> None:
    ext = mod.find_matrix_extremes(LABELS, CONF, top_k=2, by_abs=False)
    assert len(ext["pairs"]) == 2
    assert ext["pairs"][0]["value"] == 5.0


def test_export_matrix_markdown() -> None:
    md = mod.export_matrix_markdown(LABELS, CONF, precision=0)
    assert "| Spam | 40 | 5 | 5 |" in md["markdown"]


def test_render_matrix_svg_both_modes() -> None:
    s1 = mod.render_matrix_svg(LABELS, CONF, mode="confusion", title="Eval <M>", theme="dark")
    assert s1["accessible"] is True
    assert "&lt;M&gt;" in s1["svg"]
    assert "Precision" in s1["svg"] and "Recall" in s1["svg"]
    assert ("<scr" + "ipt") not in s1["svg"].lower()
    ET.fromstring(s1["svg"])

    corr = [[1.0, 0.8, -0.9], [0.8, 1.0, -0.4], [-0.9, -0.4, 1.0]]
    s2 = mod.render_matrix_svg(["A", "B", "C"], corr, mode="correlation", theme="light")
    assert s2["mode"] == "correlation"
    ET.fromstring(s2["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_confusion_metrics", {"labels": ["A", "B"], "matrix": [[1, 2]]})["ok"] is False
    assert mod.handle_tool("compute_confusion_metrics", {"labels": ["A", "B"], "matrix": [[-1, 2], [0, 3]]})["ok"] is False
    assert mod.handle_tool("render_matrix_svg", {"labels": LABELS, "matrix": CONF, "mode": "bad"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"labels": LABELS, "matrix": CONF})
    assert mod.main(["--tool", "compute_confusion_metrics", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["total"] == 130.0
