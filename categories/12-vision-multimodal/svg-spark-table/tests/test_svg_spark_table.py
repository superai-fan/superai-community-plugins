"""Tests for svg-spark-table plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_spark_table as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

METRICS = [
    {"name": "Active Users", "current": 12400, "previous": 11000, "target": 12000, "history": [9500, 10200, 11000, 11900, 12400]},
    {"name": "Latency", "current": 42, "previous": 50, "target": 40, "unit": "ms", "higher_is_better": False, "history": [58, 55, 50, 46, 42]},
    {"name": "Error Rate", "current": 1.2, "previous": 0.8, "target": 0.5, "unit": "%", "higher_is_better": False, "history": [0.5, 0.7, 0.8, 1.0, 1.2]},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-spark-table"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_metric_summary() -> None:
    s = mod.compute_metric_summary(METRICS)
    assert s["row_count"] == 3
    assert s["improving_count"] == 2
    assert s["regressing_count"] == 1
    assert s["on_target_count"] == 1


def test_render_spark_table_svg_light_and_dark() -> None:
    res = mod.render_spark_table_svg(METRICS, title="Ops <KPI>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;KPI&gt;" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])

    light = mod.render_spark_table_svg(METRICS, theme="light")
    ET.fromstring(light["svg"])


def test_render_bullet_cards_svg() -> None:
    res = mod.render_bullet_cards_svg(METRICS, columns=2, theme="light")
    assert res["card_count"] == 3
    ET.fromstring(res["svg"])


def test_sort_metrics() -> None:
    res = mod.sort_metrics(METRICS, by="delta_pct", descending=True)
    assert res["rows"][0]["name"] == "Error Rate"
    by_name = mod.sort_metrics(METRICS, by="name", descending=False)
    assert by_name["rows"][0]["name"] == "Active Users"


def test_export_markdown_summary() -> None:
    res = mod.export_markdown_summary(METRICS)
    assert res["row_count"] == 3
    assert "| Active Users |" in res["markdown"]
    assert "▲" in res["markdown"] and "▼" in res["markdown"]


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_metric_summary", {"metrics": []})["ok"] is False
    assert mod.handle_tool("render_spark_table_svg", {"metrics": METRICS, "theme": "neon"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"metrics": METRICS})
    assert mod.main(["--tool", "compute_metric_summary", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["improving_count"] == 2
