"""Tests for svg-calendar-heat plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_calendar_heat as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

DATA = {
    "2026-01-01": 2,
    "2026-01-02": 5,
    "2026-01-03": 8,
    "2026-01-05": 1,
    "2026-01-08": 12,
    "2026-01-09": 4,
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-calendar-heat"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_activity_stats() -> None:
    st = mod.compute_activity_stats(DATA)
    assert st["total_count"] == 32
    assert st["active_days"] == 6
    assert st["longest_streak"] == 3
    assert st["busiest_date"] == "2026-01-08"


def test_bucket_activity_levels() -> None:
    q = mod.bucket_activity_levels(DATA, method="quantile")
    assert set(q["levels"].values()).issubset({0, 1, 2, 3, 4})
    lin = mod.bucket_activity_levels(DATA, method="linear")
    assert lin["levels"]["2026-01-08"] == 4


def test_compare_periods() -> None:
    p2 = {"2026-02-01": 20, "2026-02-02": 20}
    res = mod.compare_periods(DATA, p2)
    assert res["delta_count"] == 8


def test_find_peak_weeks() -> None:
    res = mod.find_peak_weeks(DATA, top_k=2)
    assert len(res["peak_weeks"]) == 2
    assert res["peak_weeks"][0]["count"] >= res["peak_weeks"][1]["count"]


def test_render_calendar_svg_palettes_and_themes() -> None:
    res = mod.render_calendar_svg(DATA, title="Commits <2026>", palette="blue", theme="dark")
    assert res["accessible"] is True
    assert "&lt;2026&gt;" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])

    light = mod.render_calendar_svg(DATA, palette="green", theme="light")
    ET.fromstring(light["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_activity_stats", {"data": {}})["ok"] is False
    assert mod.handle_tool("compute_activity_stats", {"data": {"bad-date": 1}})["ok"] is False
    assert mod.handle_tool("render_calendar_svg", {"data": DATA, "palette": "neon"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"data": DATA})
    assert mod.main(["--tool", "compute_activity_stats", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["total_count"] == 32
