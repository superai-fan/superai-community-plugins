"""Tests for superai-context-needle-qa."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = Path(__file__).resolve().parent.parent


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-context-needle-qa"
    assert manifest["slug"] == "context-needle-qa"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/context-needle-qa"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_build_haystack_case_multi_needle() -> None:
    res = handle_tool(
        "build_haystack_case",
        {
            "target_words": 200,
            "needles": [
                {"id": "n1", "text": "Project key is amber-71.", "depth_pct": 0.15, "keywords": ["amber-71"]},
                {"id": "n2", "text": "Backup code is slate-99.", "depth_pct": 0.85, "keywords": ["slate-99"]},
            ],
            "distractors": ["Older notes referenced unrelated staging identifiers."],
        },
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["needle_count"] == 2
    assert body["distractor_count"] == 1
    assert "amber-71" in body["haystack_text"] and "slate-99" in body["haystack_text"]
    assert body["placements"][0]["actual_depth_pct"] < body["placements"][1]["actual_depth_pct"]


def test_plan_depth_grid() -> None:
    res = handle_tool("plan_depth_grid", {"context_lengths": [4000, 16000], "depths": [0.1, 0.5, 0.9], "multi_needle_count": 2})
    assert res["ok"] is True
    assert res["result"]["total_cases"] == 6
    assert abs(res["result"]["middle_coverage_ratio"] - 0.3333) < 0.01


def test_check_keyword_collisions_clean_and_dirty() -> None:
    needles = [{"id": "n1", "text": "The code is emerald-55.", "keywords": ["emerald-55"]}]
    clean = handle_tool("check_keyword_collisions", {"haystack_text": "Plain filler text. The code is emerald-55. More filler.", "needles": needles})
    assert clean["ok"] is True and clean["result"]["clean"] is True

    dirty = handle_tool("check_keyword_collisions", {"haystack_text": "Accidental mention of emerald-55. The code is emerald-55.", "needles": needles})
    assert dirty["ok"] is True and dirty["result"]["clean"] is False
    assert dirty["result"]["collisions"][0]["background_hits"] == 1


def test_score_needle_recall_and_lost_in_middle() -> None:
    res = handle_tool(
        "score_needle_recall",
        {
            "cases": [
                {"id": "c1", "depth_pct": 0.1, "expected_keywords": ["alpha-1"], "response": "It is alpha-1."},
                {"id": "c2", "depth_pct": 0.5, "expected_keywords": ["beta-2", "gamma-3"], "response": "Only beta-2."},
                {"id": "c3", "depth_pct": 0.9, "expected_keywords": ["delta-4"], "response": "delta-4 confirmed."},
            ]
        },
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["by_depth_bucket"]["start"] == 1.0
    assert body["by_depth_bucket"]["middle"] == 0.5
    assert body["by_depth_bucket"]["end"] == 1.0
    assert body["lost_in_middle_drop"] == 0.5


def test_zero_depth_placement() -> None:
    res = handle_tool("build_haystack_case", {"target_words": 80, "needles": [{"id": "n0", "text": "UNIQUE-HEAD.", "depth_pct": 0.0}]})
    assert res["ok"] is True
    assert res["result"]["haystack_text"].startswith("UNIQUE-HEAD.")


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("build_haystack_case", {"needles": []})["ok"] is False
    assert handle_tool("build_haystack_case", {"needles": [{"text": "x", "depth_pct": 1.5}]})["ok"] is False
    assert handle_tool("plan_depth_grid", {"context_lengths": [100], "depths": [2.0]})["ok"] is False
    assert handle_tool("score_needle_recall", {"cases": [{"expected_keywords": [], "response": "ok"}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "plan_depth_grid", "--args", json.dumps({"context_lengths": [8000], "depths": [0.2, 0.5, 0.8]})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["total_cases"] == 3
    assert main(["--tool", "plan_depth_grid", "--args", "{bad"]) == 1
