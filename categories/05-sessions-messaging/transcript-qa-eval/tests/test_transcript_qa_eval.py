"""Tests for transcript-qa-eval plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import transcript_qa_eval as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-transcript-qa-eval"
    assert manifest["slug"] == "transcript-qa-eval"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_evaluate_transcript_high_quality_passes() -> None:
    msgs = [
        {"role": "user", "content": "How do I rotate my API credentials safely?", "timestamp": "2026-05-04T10:00:00Z"},
        {
            "role": "assistant",
            "content": "Step 1: Generate a replacement token in Settings. Step 2: Update your deployment config. Step 3: Revoke the old token after verification.",
            "timestamp": "2026-05-04T10:00:01.200Z",
        },
        {"role": "user", "content": "Should I verify metrics before revoking?", "timestamp": "2026-05-04T10:00:10Z"},
        {
            "role": "assistant",
            "content": "Yes, monitor error rates for 10 minutes before revoking the previous credential.",
            "timestamp": "2026-05-04T10:00:11Z",
        },
    ]
    card = mod.evaluate_transcript(
        msgs,
        expected_guidelines={
            "required_keywords": ["Step 1", "monitor"],
            "forbidden_keywords": ["password123"],
            "require_citation_or_step": True,
            "max_assistant_chars": 300,
        },
    )
    assert card["passed"] is True
    assert card["grade"] in ("A", "B")
    assert card["unresolved_questions"]["unresolved_count"] == 0
    assert card["instruction_adherence"]["violations"] == []
    assert card["latency"]["count"] == 2
    assert card["latency"]["p50_ms"] == 1100.0


def test_evaluate_transcript_flags_hedging_unresolved_and_guidelines() -> None:
    msgs = [
        {"role": "user", "content": "Can you confirm the SLA window?"},
        {"role": "assistant", "content": "Maybe perhaps it might probably be fine, I think I guess not sure, 大概也许可能不确定。"},
        {"role": "user", "content": "What about weekend coverage?"},
    ]
    card = mod.evaluate_transcript(
        msgs,
        expected_guidelines={"required_keywords": ["99.9%"], "forbidden_keywords": ["maybe"]},
    )
    assert card["unresolved_questions"]["unresolved_count"] == 2
    reasons = {u["reason"] for u in card["unresolved_questions"]["unresolved"]}
    assert reasons == {"evasive_or_too_brief", "no_assistant_reply"}
    assert card["hedging"]["hedge_count"] >= 6
    assert "missing_required_keyword:99.9%" in card["instruction_adherence"]["violations"]
    assert "found_forbidden_keyword:maybe" in card["instruction_adherence"]["violations"]
    assert card["overall_score"] < 70.0
    assert card["passed"] is False


def test_detect_repetition_loops() -> None:
    msgs = [
        {"role": "user", "content": "Still failing"},
        {"role": "assistant", "content": "Please restart the worker service and try again shortly."},
        {"role": "user", "content": "I already did that"},
        {"role": "assistant", "content": "Please restart the worker service and try again shortly."},
    ]
    rep = mod.detect_repetition_loops(msgs, ngram_size=3, similarity_threshold=0.6)
    assert rep["loop_detected"] is True
    assert len(rep["similar_turn_pairs"]) == 1
    assert rep["repetition_ratio"] > 0


def test_analyze_latency_percentiles_and_sla() -> None:
    msgs = [
        {"role": "user", "content": "q1"},
        {"role": "assistant", "content": "a1", "latency_ms": 500},
        {"role": "user", "content": "q2"},
        {"role": "assistant", "content": "a2", "latency_ms": 1500},
        {"role": "user", "content": "q3"},
        {"role": "assistant", "content": "a3", "latency_ms": 6200},
        {"role": "user", "content": "q4"},
        {"role": "assistant", "content": "a4", "latency_ms": 16500},
    ]
    lat = mod.analyze_latency(msgs)
    assert lat["count"] == 4
    assert lat["min_ms"] == 500.0
    assert lat["max_ms"] == 16500.0
    assert lat["p50_ms"] == 3850.0
    assert lat["p95_ms"] > 14000.0
    assert lat["sla_breaches_over_5s"] == 2
    assert lat["sla_breaches_over_15s"] == 1


def test_detect_escalations_bilingual_severity() -> None:
    msgs = [
        {"role": "user", "content": "This is unacceptable, I want to speak to a manager!"},
        {"role": "assistant", "content": "I understand your concern."},
        {"role": "user", "content": "再不解决我们就联系法务并申请退款，请转人工。"},
    ]
    esc = mod.detect_escalations(msgs)
    assert esc["escalation_detected"] is True
    assert esc["highest_severity"] == "critical"
    assert esc["signal_count"] >= 3


def test_generate_coaching_report_markdown_and_json() -> None:
    msgs = [
        {"role": "user", "content": "I want a full refund and need to escalate."},
        {"role": "assistant", "content": "Not sure.", "latency_ms": 7500},
    ]
    md = mod.generate_coaching_report(messages=msgs, fmt="markdown")
    assert md["format"] == "markdown"
    assert "# Conversation QA Coaching Report" in md["rendered"]
    assert "## Actionable Coaching Items" in md["rendered"]

    js = mod.generate_coaching_report(messages=msgs, fmt="json")
    parsed = json.loads(js["rendered"])
    assert "overall_score" in parsed
    assert len(parsed["coaching_items"]) >= 1


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("evaluate_transcript", {"messages": []})["ok"] is False
    assert mod.handle_tool("detect_repetition_loops", {"messages": [{"role": "user", "content": "a"}], "ngram_size": 1})["ok"] is False
    assert mod.handle_tool("generate_coaching_report", {"format": "csv"})["ok"] is False
    assert mod.handle_tool("generate_coaching_report", {})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main([
        "--tool", "detect_escalations",
        "--args", json.dumps({"messages": [{"role": "user", "content": "Please escalate to a supervisor"}]}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["escalation_detected"] is True
