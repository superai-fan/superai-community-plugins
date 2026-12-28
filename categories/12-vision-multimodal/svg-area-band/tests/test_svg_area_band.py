"""Tests for svg-area-band plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_area_band as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

ROWS = [
    {"label": "Q1", "p10": 94, "p25": 98, "p50": 100, "p75": 103, "p90": 106, "actual": 101},
    {"label": "Q2", "p10": 92, "p25": 99, "p50": 108, "p75": 115, "p90": 124, "actual": 112},
    {"label": "Q3", "p10": 88, "p25": 100, "p50": 115, "p75": 130, "p90": 146},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-area-band"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_validate_fan_quantiles() -> None:
    ok = mod.validate_fan_quantiles(ROWS)
    assert ok["valid"] is True
    assert ok["spread_expansion_ratio"] > 2.0
    bad = [{"label": "X", "p10": 10, "p25": 5, "p50": 8, "p75": 9, "p90": 12}, ROWS[1]]
    assert mod.validate_fan_quantiles(bad)["valid"] is False


def test_evaluate_forecast_coverage() -> None:
    cov = mod.evaluate_forecast_coverage(ROWS)
    assert cov["observed_count"] == 2
    assert cov["coverage_80_pct"] == 100.0
    assert cov["coverage_50_pct"] == 100.0


def test_summarize_fan_horizon() -> None:
    hor = mod.summarize_fan_horizon(ROWS)
    assert hor["horizon_label"] == "Q3"
    assert hor["upside"] == 31.0
    assert hor["downside"] == 27.0


def test_export_fan_markdown() -> None:
    md = mod.export_fan_markdown(ROWS)
    assert "| Q1 | 94 | 98 | 100 |" in md["markdown"]


def test_render_fan_svg_accessible() -> None:
    res = mod.render_fan_svg(ROWS, title="Forecast <2026>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;2026&gt;" in res["svg"]
    assert "<polygon" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("validate_fan_quantiles", {"rows": [ROWS[0]]})["ok"] is False
    assert mod.handle_tool("render_fan_svg", {"rows": ROWS, "theme": "retro"})["ok"] is False
    bad = [{"label": "X", "p10": 20, "p25": 15, "p50": 10, "p75": 5, "p90": 1}, ROWS[1]]
    assert mod.handle_tool("summarize_fan_horizon", {"rows": bad})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"rows": ROWS})
    assert mod.main(["--tool", "summarize_fan_horizon", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["p50"] == 115.0
