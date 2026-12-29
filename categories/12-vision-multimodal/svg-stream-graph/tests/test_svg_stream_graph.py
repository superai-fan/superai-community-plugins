"""Tests for svg-stream-graph plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_stream_graph as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

PERIODS = ["Q1", "Q2", "Q3", "Q4"]
SERIES = {
    "Search": [30, 35, 32, 25],
    "Chat": [18, 28, 42, 55],
    "Docs": [20, 22, 24, 26],
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-stream-graph"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_stream_baselines_modes() -> None:
    sil = mod.compute_stream_baselines(PERIODS, SERIES, offset="silhouette")
    assert sil["y_min"] == -sil["y_max"]
    exp = mod.compute_stream_baselines(PERIODS, SERIES, offset="expand")
    assert exp["y_min"] == 0.0 and exp["y_max"] == 100.0
    wig = mod.compute_stream_baselines(PERIODS, SERIES, offset="wiggle")
    assert len(wig["layers"]) == 3


def test_summarize_series_shares() -> None:
    sm = mod.summarize_series_shares(PERIODS, SERIES)
    assert sm["grand_total"] > 0
    assert round(sum(s["share_pct"] for s in sm["series"]), 1) == 100.0


def test_find_period_leaders() -> None:
    ld = mod.find_period_leaders(PERIODS, SERIES)
    assert ld["transition_count"] == 1
    assert ld["leaders"][0]["leader"] == "Search"
    assert ld["leaders"][-1]["leader"] == "Chat"


def test_export_stream_markdown() -> None:
    md = mod.export_stream_markdown(PERIODS, SERIES)
    assert "| Chat |" in md["markdown"]


def test_render_stream_svg_accessible() -> None:
    res = mod.render_stream_svg(PERIODS, SERIES, title="Stream <Q1-Q4>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;Q1-Q4&gt;" in res["svg"]
    assert "<path" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_stream_baselines", {"periods": ["Q1"], "series": SERIES})["ok"] is False
    assert mod.handle_tool("compute_stream_baselines", {"periods": PERIODS, "series": SERIES, "offset": "bad"})["ok"] is False
    assert mod.handle_tool("render_stream_svg", {"periods": PERIODS, "series": SERIES, "theme": "chalk"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"periods": PERIODS, "series": SERIES})
    assert mod.main(["--tool", "find_period_leaders", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["transition_count"] == 1
