"""Tests for superai-quote-verify-card."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-quote-verify-card"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/quote-verify-card")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_verify_quote_span_exact_and_speaker_mismatch() -> None:
    transcript = "Alice: We cut deploy time by 60% in one quarter.\nBob: Agreed, zero regressions."
    ok = handle_tool("verify_quote_span", {"transcript": transcript, "quote": "We cut deploy time by 60%", "speaker": "Alice"})["result"]
    assert ok["verified"] is True
    assert ok["match_mode"] == "exact"
    assert ok["attribution_match"] is True

    bad_spk = handle_tool("verify_quote_span", {"transcript": transcript, "quote": "We cut deploy time by 60%", "speaker": "Bob"})["result"]
    assert bad_spk["verified"] is False
    assert "speaker_mismatch" in bad_spk["issues"]


def test_verify_quote_span_ellipsis_and_cross_speaker() -> None:
    transcript = (
        "Alice: Latency dropped from 400ms to 90ms after switching pools last Tuesday.\n"
        "Bob: Customers noticed the faster checkout right away."
    )
    ok = handle_tool("verify_quote_span", {"transcript": transcript, "quote": "Latency dropped ... after switching pools", "speaker": "Alice"})["result"]
    assert ok["verified"] is True
    assert ok["match_mode"] == "ellipsis_ordered"
    assert ok["ellipsis_used"] is True

    cross = handle_tool("verify_quote_span", {"transcript": transcript, "quote": "Latency dropped ... faster checkout right away.", "speaker": "Alice"})["result"]
    assert cross["verified"] is False
    assert "cross_speaker_ellipsis" in cross["issues"]


def test_verify_quote_span_altered_rejected() -> None:
    transcript = "Lin: 我们将部署耗时缩短了 40%。"
    res = handle_tool("verify_quote_span", {"transcript": transcript, "quote": "我们将部署耗时缩短了 80%。", "speaker": "Lin"})["result"]
    assert res["verified"] is False
    assert res["match_mode"] == "not_found"


def test_extract_pull_quotes() -> None:
    transcript = (
        "Alice: Good morning everyone, let's begin.\n"
        "Alice: We cut deploy time by 60% and saved 12 hours every release cycle.\n"
        "Bob: Can you share the chart?"
    )
    res = handle_tool("extract_pull_quotes", {"transcript": transcript, "max_quotes": 2})["result"]
    assert res["returned_count"] >= 1
    assert "60%" in res["quotes"][0]["quote"]
    assert res["quotes"][0]["span_verified"] is True


def test_score_quote_card_fit_presets() -> None:
    opt = handle_tool("score_quote_card_fit", {"quote": "Latency dropped by 75% after switching pools.", "speaker": "Alice", "preset": "slide"})["result"]
    assert opt["fit_status"] == "optimal"
    assert opt["fit_score"] == 100.0

    long_q = handle_tool("score_quote_card_fit", {"quote": "Word " * 30, "preset": "badge"})["result"]
    assert long_q["fit_status"] == "too_long"
    assert long_q["fit_score"] < 70


def test_render_quote_cards_markdown_and_json() -> None:
    transcript = "Alice: We saved 15 hours per week with automated checks."
    cards = [
        {"quote": "We saved 15 hours per week with automated checks.", "speaker": "Alice"},
        {"quote": "Totally fabricated statement.", "speaker": "Alice"},
    ]
    md = handle_tool("render_quote_cards", {"transcript": transcript, "cards": cards, "format": "markdown"})
    assert md["ok"] is True
    assert "VERIFIED" in md["result"]["markdown"]
    assert "UNVERIFIED" in md["result"]["markdown"]

    js = handle_tool("render_quote_cards", {"transcript": transcript, "cards": cards, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["report"]["fidelity_rate"] == 0.5


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("verify_quote_span", {"transcript": "", "quote": "hi"})["ok"] is False
    assert handle_tool("score_quote_card_fit", {"quote": "hi", "preset": "billboard"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "verify_quote_span", "--args", json.dumps({"transcript": "A: Saved 50%.", "quote": "Saved 50%.", "speaker": "A"})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["verified"] is True
