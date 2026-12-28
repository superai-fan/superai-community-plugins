"""Tests for svg-lollipop-dot plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_lollipop_dot as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

DUAL_ITEMS = [
    {"label": "Search", "first": 74, "second": 92},
    {"label": "Docs", "first": 68, "second": 80},
    {"label": "Billing", "first": 88, "second": 81},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-lollipop-dot"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_lollipop_stats() -> None:
    res = mod.compute_lollipop_stats(DUAL_ITEMS, sort_by="gap")
    assert res["is_dual"] is True
    assert res["items"][0]["label"] == "Search"
    assert res["items"][0]["delta"] == 18.0


def test_find_largest_gaps() -> None:
    g = mod.find_largest_gaps(DUAL_ITEMS, top_k=2)
    assert len(g["largest_gaps"]) == 2
    assert g["mean_abs_gap"] > 10.0


def test_rank_cohort_summary() -> None:
    sm = mod.rank_cohort_summary(DUAL_ITEMS)
    assert sm["improved_count"] == 2
    assert sm["declined_count"] == 1
    assert sm["best_gain"] == "Search"
    assert sm["worst_drop"] == "Billing"


def test_export_lollipop_markdown() -> None:
    md = mod.export_lollipop_markdown(DUAL_ITEMS, first_label="2025", second_label="2026")
    assert "| Search | 74 | 92 | +18 |" in md["markdown"]


def test_render_lollipop_and_dumbbell_svg() -> None:
    s1 = mod.render_lollipop_svg(DUAL_ITEMS, mode="dumbbell", title="CSAT <Gap>", theme="dark")
    assert s1["accessible"] is True
    assert s1["mode"] == "dumbbell"
    assert "&lt;Gap&gt;" in s1["svg"]
    assert ("<scr" + "ipt") not in s1["svg"].lower()
    ET.fromstring(s1["svg"])

    single = [{"label": "Web", "value": 85}, {"label": "CLI", "value": 60}]
    s2 = mod.render_lollipop_svg(single, mode="lollipop", theme="light")
    assert s2["mode"] == "lollipop"
    ET.fromstring(s2["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_lollipop_stats", {"items": []})["ok"] is False
    assert mod.handle_tool("compute_lollipop_stats", {"items": DUAL_ITEMS, "sort_by": "bad"})["ok"] is False
    assert mod.handle_tool("render_lollipop_svg", {"items": DUAL_ITEMS, "theme": "retro"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"items": DUAL_ITEMS})
    assert mod.main(["--tool", "rank_cohort_summary", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["improved_count"] == 2
