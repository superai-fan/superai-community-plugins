"""Tests for svg-spark-matrix plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_spark_matrix as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

FACETS = {
    "API QPS": [120, 130, 128, 145, 160],
    "Latency": [10, 11, 10, 28, 11, 10],
    "Cache Hit": [88, 90, 91, 92, 95],
    "Queue": [12, 14, 15, 13, 10],
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-spark-matrix"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_facet_stats() -> None:
    res = mod.compute_facet_stats(FACETS, z_threshold=1.8)
    assert res["facet_count"] == 4
    lat = [r for r in res["facets"] if r["name"] == "Latency"][0]
    assert lat["anomaly_count"] == 1


def test_detect_shared_scale() -> None:
    sc = mod.detect_shared_scale(FACETS)
    assert sc["global_min"] == 10.0
    assert sc["global_max"] == 160.0
    assert sc["range_skew_ratio"] >= 1.0


def test_rank_facet_movers() -> None:
    ranked = mod.rank_facet_movers(FACETS, by="anomalies")
    assert ranked["order"][0] == "Latency"


def test_export_facet_markdown() -> None:
    md = mod.export_facet_markdown(FACETS)
    assert "| API QPS |" in md["markdown"]


def test_render_spark_matrix_svg_accessible() -> None:
    res = mod.render_spark_matrix_svg(FACETS, cols=2, shared_scale=False, title="Metrics <v1>", theme="dark")
    assert res["accessible"] is True
    assert res["rows"] == 2
    assert "&lt;v1&gt;" in res["svg"]
    assert "<polyline" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_facet_stats", {"facets": {}})["ok"] is False
    assert mod.handle_tool("rank_facet_movers", {"facets": FACETS, "by": "bad"})["ok"] is False
    assert mod.handle_tool("render_spark_matrix_svg", {"facets": FACETS, "theme": "retro"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"facets": FACETS})
    assert mod.main(["--tool", "compute_facet_stats", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["facet_count"] == 4
