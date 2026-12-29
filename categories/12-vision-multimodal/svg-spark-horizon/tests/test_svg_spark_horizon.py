"""Tests for svg-spark-horizon plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_spark_horizon as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

SERIES = {
    "CPU": [-2, 0, 2, 5, 9, 4, 1, -3],
    "Latency": [1, 1, 2, 2, 12, 2, 1, 1],
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-spark-horizon"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_fold_horizon_bands() -> None:
    f = mod.fold_horizon_bands(SERIES["CPU"], bands=3, baseline=0.0)
    assert f["bands"] == 3
    assert len(f["positive_layers"]) == 3
    assert len(f["negative_layers"]) == 3
    assert f["positive_layers"][0][4] == 1.0


def test_detect_horizon_anomalies() -> None:
    res = mod.detect_horizon_anomalies(SERIES, z_threshold=2.0)
    assert res["anomaly_count"] >= 1
    assert any(a["series"] == "Latency" and a["direction"] == "spike" for a in res["anomalies"])


def test_compare_series_range() -> None:
    comp = mod.compare_series_range(SERIES, baseline=0.0)
    assert comp["series_count"] == 2
    assert comp["rows"][1]["pct_above_baseline"] == 100.0


def test_export_horizon_markdown() -> None:
    md = mod.export_horizon_markdown(SERIES)
    assert "| CPU |" in md["markdown"]


def test_render_horizon_svg_accessible() -> None:
    res = mod.render_horizon_svg(SERIES, bands=3, title="Dash <v1>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;v1&gt;" in res["svg"]
    assert "<polygon" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("fold_horizon_bands", {"values": [1]})["ok"] is False
    assert mod.handle_tool("compare_series_range", {"series": {}})["ok"] is False
    assert mod.handle_tool("render_horizon_svg", {"series": SERIES, "theme": "chalk"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"series": SERIES})
    assert mod.main(["--tool", "compare_series_range", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["series_count"] == 2
