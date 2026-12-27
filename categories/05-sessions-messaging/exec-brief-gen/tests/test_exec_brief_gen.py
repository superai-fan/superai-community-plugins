"""Tests for superai-exec-brief-gen."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-exec-brief-gen"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/exec-brief-gen")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_extract_brief_signals_bilingual() -> None:
    turns = [
        {"role": "eng", "text": "Latency dropped 42% after pool tuning."},
        {"role": "pm", "text": "Decision: ship v3.0 on 2026-12-30. Ask: need approval for budget."},
        {"role": "ops", "text": "Risk: vendor migration delay could slip rollout."},
    ]
    res = handle_tool("extract_brief_signals", {"turns": turns})["result"]
    assert len(res["decisions"]) == 1
    assert len(res["asks"]) == 1
    assert len(res["risks"]) == 1
    assert len(res["metrics"]) >= 1
    assert len(res["appendix"]) == 3


def test_compose_bluf_headline_prefers_decision() -> None:
    turns = [
        {"role": "ops", "text": "Checking dashboard numbers."},
        {"role": "pm", "text": "Approved launch for Q1 with 99.9% SLA target."},
    ]
    res = handle_tool("compose_bluf_headline", {"turns": turns})["result"]
    assert res["basis"] == "decision"
    assert res["source_ref"] == "Ref #2"


def test_enforce_word_cap_trims_overflow() -> None:
    sections = {
        "bluf": ["Core decision approved for launch."],
        "decisions": [" ".join(["alpha"] * 20)],
        "risks": [" ".join(["risk"] * 20)],
    }
    res = handle_tool("enforce_word_cap", {"sections": sections, "max_words": 30})["result"]
    assert res["within_cap"] is True
    assert res["dropped_bullets"] >= 1


def test_build_exec_brief_structure() -> None:
    turns = [
        {"role": "pm", "text": "Decision: approve rollout at 99.9% SLA."},
        {"role": "fin", "text": "Ask: need budget sign-off of $50k."},
    ]
    res = handle_tool("build_exec_brief", {"turns": turns, "title": "Q1 Rollout", "max_words": 150})["result"]
    assert res["title"] == "Q1 Rollout"
    assert res["within_cap"] is True
    assert len(res["appendix_refs"]) == 2


def test_render_exec_brief_report_formats() -> None:
    turns = [{"role": "pm", "text": "Decision: ship v2.0 with 40% cost reduction."}]
    md = handle_tool("render_exec_brief_report", {"turns": turns, "title": "Ship Brief", "format": "markdown"})
    assert md["ok"] is True
    assert "# Ship Brief" in md["result"]["markdown"]
    assert "**BLUF**" in md["result"]["markdown"]
    assert "## Appendix References" in md["result"]["markdown"]

    js = handle_tool("render_exec_brief_report", {"turns": turns, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_chinese_decision_and_risk() -> None:
    turns = [{"role": "pm", "text": "决定下周灰度发布。风险：部分旧客户端可能不兼容。"}]
    res = handle_tool("extract_brief_signals", {"turns": turns})["result"]
    assert len(res["decisions"]) == 1
    assert len(res["risks"]) == 1


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("extract_brief_signals", {"turns": []})["ok"] is False
    assert handle_tool("render_exec_brief_report", {"turns": ["hi"], "format": "xml"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "compose_bluf_headline", "--args", json.dumps({"turns": ["Decision: proceed."]})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["basis"] == "decision"
