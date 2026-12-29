"""Tests for superai-survey-likert-calc."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


def test_manifest_and_exports() -> None:
    manifest = json.loads((Path(__file__).resolve().parent.parent / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-survey-likert-calc"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/survey-likert-calc")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_summarize_likert_items_and_reverse() -> None:
    responses = [
        {"clarity": 5, "confusion": 1},
        {"clarity": 4, "confusion": 2},
        {"clarity": 2, "confusion": 4},
        {"clarity": 5, "confusion": 1},
    ]
    res = handle_tool("summarize_likert_items", {"responses": responses, "scale_max": 5, "reverse_items": ["confusion"]})["result"]
    imap = {i["item"]: i for i in res["items"]}
    assert imap["clarity"]["top_2_box_pct"] == 75.0
    assert imap["confusion"]["mean"] == imap["clarity"]["mean"]
    assert imap["confusion"]["reversed"] is True


def test_compute_cronbach_alpha_high_consistency() -> None:
    responses = [
        {"item1": 5, "item2": 5, "item3": 4},
        {"item1": 4, "item2": 4, "item3": 4},
        {"item1": 2, "item2": 2, "item3": 3},
        {"item1": 1, "item2": 1, "item3": 2},
    ]
    res = handle_tool("compute_cronbach_alpha", {"responses": responses, "scale_max": 5})["result"]
    assert res["alpha"] >= 0.9
    assert res["reliability_tier"] == "excellent"
    assert len(res["alpha_if_deleted"]) == 3


def test_compare_likert_groups() -> None:
    left = [{"clarity": 2, "speed": 3}, {"clarity": 3, "speed": 3}, {"clarity": 2, "speed": 4}]
    right = [{"clarity": 5, "speed": 4}, {"clarity": 4, "speed": 4}, {"clarity": 5, "speed": 3}]
    res = handle_tool("compare_likert_groups", {"group_left": left, "group_right": right, "scale_max": 5})["result"]
    assert res["largest_shift_item"] == "clarity"
    assert res["comparisons"][0]["mean_delta"] > 2.0


def test_detect_straightlining() -> None:
    responses = [
        {"id": "R1", "q1": 3, "q2": 3, "q3": 3},
        {"id": "R2", "q1": 4, "q2": 5, "q3": 3},
        {"id": "R3", "q1": 5, "q2": 4, "q3": 2},
    ]
    res = handle_tool("detect_straightlining", {"responses": responses, "min_items": 3})["result"]
    assert res["flagged_count"] == 1
    assert res["flagged"][0]["respondent_id"] == "R1"
    assert res["bias_warning"] is True


def test_scale_7_support() -> None:
    responses = [{"sat": 6}, {"sat": 7}, {"sat": 1}]
    res = handle_tool("summarize_likert_items", {"responses": responses, "scale_max": 7})["result"]
    assert res["items"][0]["top_2_box_pct"] == 66.7
    assert res["items"][0]["bottom_2_box_pct"] == 33.3


def test_render_likert_report_formats() -> None:
    responses = [
        {"clarity": 5, "speed": 5, "ease": 4},
        {"clarity": 3, "speed": 4, "ease": 3},
        {"clarity": 2, "speed": 2, "ease": 2},
    ]
    md = handle_tool("render_likert_report", {"responses": responses, "format": "markdown"})
    assert md["ok"] is True
    assert "# Likert Survey Psychometric Report" in md["result"]["markdown"]
    assert "Cronbach's Alpha" in md["result"]["markdown"]

    js = handle_tool("render_likert_report", {"responses": responses, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("summarize_likert_items", {"responses": [], "scale_max": 5})["ok"] is False
    assert handle_tool("summarize_likert_items", {"responses": [{"x": 1}], "scale_max": 6})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "summarize_likert_items", "--args", json.dumps({"responses": [{"x": 4}, {"x": 5}]})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["overall_mean"] == 4.5
