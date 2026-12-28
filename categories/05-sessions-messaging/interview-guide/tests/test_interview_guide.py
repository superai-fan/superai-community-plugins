"""Tests for superai-interview-guide."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-interview-guide"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/interview-guide")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_screen_question_bias_catches_risks() -> None:
    questions = [
        "Walk through a production outage you debugged.",
        "Are you married or planning to have children?",
        "What is your current salary?",
        "Wouldn't you agree unit tests are essential?",
    ]
    res = handle_tool("screen_question_bias", {"questions": questions})["result"]
    assert res["has_high_risk"] is True
    codes = {f["code"] for f in res["flags"]}
    assert codes == {"protected_personal", "salary_history", "leading_question"}


def test_check_signal_coverage() -> None:
    questions = [
        {"competency": "system_design", "text": "Design a queue", "rubric": "Throughput & durability"},
        {"competency": "debugging", "text": "Trace a latency spike", "rubric": "Structured hypotheses"},
    ]
    res = handle_tool("check_signal_coverage", {"questions": questions, "required_competencies": ["system_design", "debugging", "collaboration"]})["result"]
    assert res["missing"] == ["collaboration"]
    assert res["rubric_coverage_ratio"] == 1.0
    assert res["balanced"] is False


def test_plan_interview_budget_defers_overflow() -> None:
    questions = [
        {"competency": "design", "text": "Design API", "minutes": 25},
        {"competency": "coding", "text": "Code LRU", "minutes": 20},
        {"competency": "collab", "text": "Conflict story", "minutes": 15},
    ]
    res = handle_tool("plan_interview_budget", {"questions": questions, "total_min": 60, "intro_min": 5, "candidate_qa_min": 8})["result"]
    assert res["question_budget_min"] == 47
    assert len(res["scheduled"]) == 2
    assert len(res["deferred"]) == 1


def test_build_interview_guide_ready_status() -> None:
    questions = [
        {"competency": "design", "text": "Design a cache.", "minutes": 20, "rubric": "Scale"},
        {"competency": "collab", "text": "Share a cross-team tradeoff.", "minutes": 15, "rubric": "Alignment"},
    ]
    res = handle_tool("build_interview_guide", {"role": "SRE", "questions": questions, "required_competencies": ["design", "collab"], "total_min": 60})["result"]
    assert res["ready"] is True
    assert res["role"] == "SRE"


def test_render_interview_guide_formats() -> None:
    questions = [{"competency": "design", "text": "Design webhooks.", "minutes": 20, "rubric": "Retries"}]
    md = handle_tool("render_interview_guide", {"role": "Backend", "questions": questions, "required_competencies": ["design"], "format": "markdown"})
    assert md["ok"] is True
    assert "# Structured Interview Guide: Backend" in md["result"]["markdown"]

    js = handle_tool("render_interview_guide", {"role": "Backend", "questions": questions, "required_competencies": ["design"], "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_chinese_bias_phrase_caught() -> None:
    res = handle_tool("screen_question_bias", {"questions": ["你打算要孩子吗？"]})["result"]
    assert res["has_high_risk"] is True


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("screen_question_bias", {"questions": []})["ok"] is False
    assert handle_tool("plan_interview_budget", {"questions": [{"text": "q"}], "total_min": 15, "intro_min": 10, "candidate_qa_min": 10})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "screen_question_bias", "--args", json.dumps({"questions": ["Describe a system you scaled."]})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["clean"] is True
