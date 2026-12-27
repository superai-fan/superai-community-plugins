"""Tests for superai-decision-matrix-chat."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-decision-matrix-chat"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/decision-matrix-chat")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_extract_tradeoff_elements_bilingual() -> None:
    msgs = [
        {"speaker": "Alice", "text": "Option Postgres: strong reliability, though migration cost is high."},
        {"speaker": "Bob", "text": "I support Postgres for security and compliance."},
        {"speaker": "Lin", "text": "方案 SQLite：优点是简单省钱，风险是高并发写锁。"},
    ]
    res = handle_tool("extract_tradeoff_elements", {"messages": msgs})["result"]
    assert res["option_count"] == 2
    assert "security" in res["detected_criteria"]
    assert res["stance_count"] == 1


def test_score_decision_matrix_ranking() -> None:
    criteria = {"cost": 0.4, "speed": 0.6}
    scores = {
        "OptAlpha": {"cost": 90, "speed": 60},
        "OptBeta": {"cost": 70, "speed": 90},
    }
    res = handle_tool("score_decision_matrix", {"criteria": criteria, "scores": scores})["result"]
    assert res["winner"] == "OptBeta"
    assert res["margin"] == 10.0
    assert res["is_tie"] is False


def test_score_decision_matrix_auto_scale_and_tie() -> None:
    criteria = {"cost": 1, "speed": 1}
    scores = {"First": {"cost": 4, "speed": 2}, "Second": {"cost": 2, "speed": 4}}
    res = handle_tool("score_decision_matrix", {"criteria": criteria, "scores": scores})["result"]
    assert res["scale_max"] == 5.0
    assert res["is_tie"] is True


def test_compute_consensus_index() -> None:
    stances = [
        {"speaker": "Alice", "option": "Postgres", "stance": "support"},
        {"speaker": "Bob", "option": "Postgres", "stance": "support"},
        {"speaker": "Carol", "option": "Postgres", "stance": "oppose"},
        {"speaker": "Dan", "option": "SQLite", "stance": "neutral"},
    ]
    res = handle_tool("compute_consensus_index", {"stances": stances})["result"]
    assert res["top_option"] == "Postgres"
    assert res["status"] == "contested"
    assert res["options"][0]["dissenters"] == ["Carol"]


def test_analyze_weight_sensitivity_detects_flip() -> None:
    criteria = {"cost": 0.52, "speed": 0.48}
    scores = {
        "Economy": {"cost": 95, "speed": 40},
        "Turbo": {"cost": 40, "speed": 95},
    }
    res = handle_tool("analyze_weight_sensitivity", {"criteria": criteria, "scores": scores, "delta": 0.4})["result"]
    assert res["base_winner"] == "Economy"
    assert res["is_robust"] is False
    assert res["flip_count"] >= 1
    assert res["flips"][0]["new_winner"] == "Turbo"


def test_render_decision_matrix_report() -> None:
    criteria = {"cost": 0.5, "speed": 0.5}
    scores = {"PlanOne": {"cost": 80, "speed": 70}, "PlanTwo": {"cost": 60, "speed": 85}}
    stances = [{"speaker": "Alice", "option": "PlanOne", "stance": "support"}]
    md = handle_tool("render_decision_matrix_report", {"criteria": criteria, "scores": scores, "stances": stances, "format": "markdown"})
    assert md["ok"] is True
    assert "# Decision Matrix Report" in md["result"]["markdown"]
    assert "## Consensus" in md["result"]["markdown"]

    js = handle_tool("render_decision_matrix_report", {"criteria": criteria, "scores": scores, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("score_decision_matrix", {"criteria": {}, "scores": {}})["ok"] is False
    assert handle_tool("compute_consensus_index", {"stances": []})["ok"] is False
    assert handle_tool("score_decision_matrix", {"criteria": {"cost": -1}, "scores": {"One": {"cost": 1}, "Two": {"cost": 2}}})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "score_decision_matrix", "--args", json.dumps({"criteria": {"c": 1}, "scores": {"One": {"c": 9}, "Two": {"c": 5}}})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["winner"] == "One"
