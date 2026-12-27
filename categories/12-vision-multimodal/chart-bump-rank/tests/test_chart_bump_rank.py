"""Tests for chart-bump-rank plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chart_bump_rank as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

PERIODS = ["Q1", "Q2", "Q3", "Q4"]
SERIES = {
    "Alpha": [90, 88, 86, 82],
    "Beta": [70, 82, 92, 96],
    "Gamma": [80, 80, 85, 88],
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-chart-bump-rank"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_ranks_ties() -> None:
    r = mod.compute_ranks(["P1", "P2"], {"A": [10, 5], "B": [10, 8], "C": [2, 1]}, tie_mode="dense")
    assert r["ranks"]["A"][0] == 1 and r["ranks"]["B"][0] == 1
    assert r["ranks"]["C"][0] == 2


def test_detect_rank_swaps() -> None:
    res = mod.detect_rank_swaps(PERIODS, SERIES)
    assert res["swap_count"] >= 2
    assert res["biggest_climber"] == "Beta"
    assert res["biggest_dropper"] == "Alpha"


def test_summarize_leader_streak() -> None:
    res = mod.summarize_leader_streak(PERIODS, SERIES, top_k=2)
    assert res["final_leaders"] == ["Beta"]
    assert res["entities"]["Beta"]["longest_streak_at_1"] == 2
    assert res["entities"]["Alpha"]["longest_streak_at_1"] == 2


def test_export_rank_table() -> None:
    res = mod.export_rank_table(PERIODS, SERIES)
    assert "| Beta |" in res["markdown"]
    assert res["rows"][0]["entity"] == "Beta"


def test_render_bump_svg_accessible() -> None:
    res = mod.render_bump_svg(PERIODS, SERIES, title="Q1-Q4 <Rank>", theme="dark", show_swaps=True)
    assert res["accessible"] is True
    assert "&lt;Rank&gt;" in res["svg"]
    assert "<path" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_ranks", {"periods": ["Q1"], "series": SERIES})["ok"] is False
    assert mod.handle_tool("compute_ranks", {"periods": PERIODS, "series": {"Only": [1, 2, 3, 4]}})["ok"] is False
    assert mod.handle_tool("render_bump_svg", {"periods": PERIODS, "series": SERIES, "theme": "sepia"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"periods": PERIODS, "series": SERIES})
    assert mod.main(["--tool", "detect_rank_swaps", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["biggest_climber"] == "Beta"
