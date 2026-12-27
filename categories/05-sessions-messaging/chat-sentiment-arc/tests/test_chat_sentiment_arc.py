"""Tests for superai-chat-sentiment-arc."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-chat-sentiment-arc"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/chat-sentiment-arc")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_score_turn_sentiment_negation_and_empathy() -> None:
    pos = handle_tool("score_turn_sentiment", {"text": "Thanks, this works great now!", "role": "user"})["result"]
    assert pos["label"] == "positive"
    assert pos["score"] > 0.5

    negated = handle_tool("score_turn_sentiment", {"text": "This is not good at all.", "role": "user"})["result"]
    assert negated["score"] < 0

    emp = handle_tool("score_turn_sentiment", {"text": "I understand and apologize, let me fix this right away.", "role": "agent"})["result"]
    assert emp["empathy"] >= 0.8


def test_score_turn_sentiment_bilingual_zh() -> None:
    neg = handle_tool("score_turn_sentiment", {"text": "太差了，一直报错没解决！", "role": "user"})["result"]
    assert neg["label"] == "negative"
    pos = handle_tool("score_turn_sentiment", {"text": "非常感谢，已经恢复正常了！", "role": "user"})["result"]
    assert pos["label"] == "positive"


def test_analyze_sentiment_arc_valley_and_recovery() -> None:
    turns = [
        {"role": "user", "text": "Good morning, quick question."},
        {"role": "user", "text": "The export is broken and terribly frustrating!"},
        {"role": "user", "text": "Still failed, awful outage."},
        {"role": "agent", "text": "I apologize, I understand the urgency. Let me fix it."},
        {"role": "user", "text": "Awesome, it is fixed and working great. Thanks!"},
    ]
    res = handle_tool("analyze_sentiment_arc", {"turns": turns})["result"]
    assert res["valley_count"] == 1
    assert res["recovery_slope"] > 0
    assert res["avg_empathy"] > 0.5
    assert len(res["sparkline"]) == 5


def test_detect_escalation_turns() -> None:
    turns = [
        {"role": "user", "text": "Everything looks clear."},
        {"role": "user", "text": "This is unacceptable, I want a refund and to talk to your manager!"},
        {"role": "agent", "text": "I apologize, escalating now."},
    ]
    res = handle_tool("detect_escalation_turns", {"turns": turns})["result"]
    assert res["escalation_risk"] == "high"
    assert res["escalation_count"] >= 1
    assert "escalation_phrase" in res["escalations"][0]["reasons"]


def test_score_closing_satisfaction_tiers() -> None:
    happy = [
        {"role": "user", "text": "Broken login."},
        {"role": "agent", "text": "Sorry, fixed now."},
        {"role": "user", "text": "Perfect, thank you so much!"},
    ]
    at_risk = [
        {"role": "user", "text": "Still broken and disappointed."},
        {"role": "agent", "text": "Wait."},
        {"role": "user", "text": "Terrible service, cancel my account!"},
    ]
    assert handle_tool("score_closing_satisfaction", {"turns": happy})["result"]["tier"] == "satisfied"
    assert handle_tool("score_closing_satisfaction", {"turns": at_risk})["result"]["tier"] == "at_risk"


def test_render_sentiment_report_markdown_and_json() -> None:
    turns = [
        {"role": "user", "text": "Frustrated with slow API"},
        {"role": "agent", "text": "Sorry about that, let me check."},
        {"role": "user", "text": "Great, resolved now, thanks!"},
    ]
    md = handle_tool("render_sentiment_report", {"turns": turns, "format": "markdown"})
    assert md["ok"] is True
    assert "# Chat Sentiment Arc Report" in md["result"]["markdown"]
    assert "Sparkline" in md["result"]["markdown"]

    js = handle_tool("render_sentiment_report", {"turns": turns, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("analyze_sentiment_arc", {"turns": []})["ok"] is False
    assert handle_tool("render_sentiment_report", {"turns": [{"role": "u", "text": "hi"}], "format": "xml"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "score_turn_sentiment", "--args", json.dumps({"text": "Awesome fix!"})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["label"] == "positive"
