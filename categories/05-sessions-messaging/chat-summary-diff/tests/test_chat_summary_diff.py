"""Tests for superai-chat-summary-diff."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-chat-summary-diff"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/chat-summary-diff")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_extract_salient_facts_bilingual() -> None:
    text = "Decision: ship API v2 by 2026-12-30 with timeout 30s. 决定保留缓存 256MB。"
    res = handle_tool("extract_salient_facts", {"text": text})["result"]
    assert res["decision_count"] == 2
    assert res["number_count"] >= 2
    assert "2026-12-30" in res["dates"]


def test_audit_summary_coverage_drops_detected() -> None:
    transcript = (
        "Decision: adopt blue-green deploys for checkout service. "
        "Decision: set gateway timeout to 30s. "
        "Release date confirmed for 2026-12-30 with error budget 1%."
    )
    summary = "Checkout service will adopt blue-green deploys."
    res = handle_tool("audit_summary_coverage", {"transcript": transcript, "summary": summary})["result"]
    assert res["retention_score"] < 70
    assert len(res["dropped_decisions"]) >= 1
    assert "2026-12-30" in res["dropped_dates"]


def test_detect_summary_drift_numeric_and_polarity() -> None:
    src = "We decided to allow automatic retries with gateway timeout 30s."
    summ = "We decided to forbid automatic retries with gateway timeout 60s and 99% cap."
    res = handle_tool("detect_summary_drift", {"source_text": src, "summary_text": summ})["result"]
    assert res["drift_count"] >= 2
    assert len(res["numeric_drifts"]) == 1
    assert len(res["polarity_flips"]) == 1
    assert len(res["ungrounded_numbers"]) == 1
    assert res["fidelity_score"] < 40


def test_detect_summary_drift_clean_unit_equivalence() -> None:
    src = "Set API timeout to 60s and keep audit logs."
    summ = "API timeout set to 1min and keep audit logs."
    res = handle_tool("detect_summary_drift", {"source_text": src, "summary_text": summ})["result"]
    assert res["drift_count"] == 0
    assert res["fidelity_score"] == 100.0


def test_score_compression_quality() -> None:
    transcript = " ".join(["Team discussed latency goals and cache sizing."] * 6) + " Decision: timeout 30s by 2026-12-30."
    good = "Team reviewed latency and cache sizing. Decision: timeout 30s by 2026-12-30."
    res = handle_tool("score_compression_quality", {"transcript": transcript, "summary": good})["result"]
    assert res["ratio_status"] == "optimal"
    assert res["overall_score"] >= 85


def test_render_summary_audit_report_formats() -> None:
    transcript = "Decision: enable audit logging with 30s timeout by 2026-12-30."
    summaries = [
        "Decision: enable audit logging with 30s timeout by 2026-12-30.",
        "Decision: disable audit logging with 60s timeout.",
    ]
    md = handle_tool("render_summary_audit_report", {"transcript": transcript, "summaries": summaries, "format": "markdown"})
    assert md["ok"] is True
    assert "# Rolling Summary Audit Report" in md["result"]["markdown"]

    js = handle_tool("render_summary_audit_report", {"transcript": transcript, "summaries": summaries, "format": "json"})
    assert js["ok"] is True
    assert len(js["result"]["report"]["iterations"]) == 2


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("audit_summary_coverage", {"transcript": "", "summary": "x"})["ok"] is False
    assert handle_tool("render_summary_audit_report", {"transcript": "abc", "summaries": []})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "extract_salient_facts", "--args", json.dumps({"text": "Decision: ship 10% canary."})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["decision_count"] == 1
