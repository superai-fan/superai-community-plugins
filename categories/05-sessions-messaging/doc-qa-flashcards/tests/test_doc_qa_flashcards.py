"""Tests for superai-doc-qa-flashcards."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-doc-qa-flashcards"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/doc-qa-flashcards")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_extract_qa_pairs_explicit_and_natural() -> None:
    text = (
        "Q: What is the SLA target?\n"
        "A: 99.9% monthly uptime.\n"
        "When does the freeze begin?\n"
        "Freeze begins on 2026-12-20."
    )
    res = handle_tool("extract_qa_pairs", {"text": text})["result"]
    assert res["pair_count"] == 2
    assert res["cards"][0]["back"] == "99.9% monthly uptime."


def test_generate_cloze_cards_bilingual() -> None:
    text = (
        "Raft is a consensus algorithm designed for clarity. "
        "熔断器是指在下游持续失败时快速切断调用的保护机制。"
    )
    res = handle_tool("generate_cloze_cards", {"text": text})["result"]
    assert res["card_count"] == 2
    assert "{{c1::Raft}}" in res["cards"][0]["front"]
    assert "{{c1::熔断器}}" in res["cards"][1]["front"]


def test_extract_fact_cards() -> None:
    text = "Release ships on 2026-12-30 with p95 latency under 120ms and 99.9% uptime."
    res = handle_tool("extract_fact_cards", {"text": text})["result"]
    assert res["card_count"] >= 1
    assert "____" in res["cards"][0]["front"]


def test_build_study_deck_sm2_metadata() -> None:
    text = (
        "Q: How often do keys rotate?\n"
        "A: Every 90 days.\n"
        "Raft is a consensus protocol. "
        "Target uptime is 99.9% for all regions."
    )
    res = handle_tool("build_study_deck", {"text": text, "deck_name": "Ops Basics"})["result"]
    assert res["deck_name"] == "Ops Basics"
    assert res["card_count"] >= 3
    assert res["cards"][0]["sm2"]["ease_factor"] == 2.5


def test_render_deck_report_formats() -> None:
    text = "Q: What is RTO?\nA: Recovery Time Objective is 15min."
    md = handle_tool("render_deck_report", {"text": text, "deck_name": "SRE", "format": "markdown"})
    assert md["ok"] is True
    assert "# Study Deck: SRE" in md["result"]["markdown"]
    assert "CARD-001" in md["result"]["markdown"]

    js = handle_tool("render_deck_report", {"text": text, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_max_cards_cap_respected() -> None:
    text = "\n".join(f"Q: Question {i}?\nA: Answer {i}." for i in range(10))
    res = handle_tool("build_study_deck", {"text": text, "max_cards": 4})["result"]
    assert res["card_count"] == 4


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("extract_qa_pairs", {"text": ""})["ok"] is False
    assert handle_tool("render_deck_report", {"text": "Q: a?\nA: b.", "format": "xml"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "extract_qa_pairs", "--args", json.dumps({"text": "Q: Hi?\nA: Hello."})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["pair_count"] == 1
