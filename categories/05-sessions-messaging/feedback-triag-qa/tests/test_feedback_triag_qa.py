"""Tests for superai-feedback-triag-qa."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-feedback-triag-qa"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/feedback-triag-qa")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_grade_bug_report_complete_and_incomplete() -> None:
    complete = handle_tool(
        "grade_bug_report",
        {"report": {
            "id": "BUG-1",
            "title": "Checkout fails on submit",
            "body": "Steps: 1. Open cart. Expected: order confirmation. Actual: HTTP 500 error in prod v2.4 Linux Chrome with traceback.",
            "claimed_severity": "high",
        }},
    )["result"]
    assert complete["score"] == 100.0
    assert complete["tier"] == "triage_ready"
    assert complete["missing"] == []

    weak = handle_tool("grade_bug_report", {"report": {"id": "BUG-2", "title": "It broke", "body": "Doesn't work."}})["result"]
    assert weak["tier"] == "incomplete"
    assert len(weak["missing"]) == 4


def test_calibrate_severity() -> None:
    under = handle_tool("calibrate_severity", {"claimed_severity": "low", "body": "Production outage causing data loss."})["result"]
    assert under["suggested_severity"] == "critical"
    assert under["status"] == "understated"

    infl = handle_tool("calibrate_severity", {"claimed_severity": "critical", "body": "Minor typo in tooltip alignment."})["result"]
    assert infl["suggested_severity"] == "low"
    assert infl["status"] == "inflated"


def test_draft_clarifying_questions_bilingual() -> None:
    en = handle_tool("draft_clarifying_questions", {"report": {"id": "B1", "body": "broken"}, "lang": "en"})["result"]
    assert en["question_count"] == 4

    zh = handle_tool("draft_clarifying_questions", {"report": {"id": "B2", "body": "复现步骤：打开页面报错，环境 v1.0"}, "lang": "zh"})["result"]
    assert 1 <= zh["question_count"] <= 3
    assert any("预期" in q or "错误码" in q for q in zh["questions"])


def test_audit_feedback_batch() -> None:
    reports = [
        {"id": "B1", "body": "Steps: 1. Click. Expected: ok. Actual: HTTP 502 on v2.1 Chrome."},
        {"id": "B2", "body": "Help"},
    ]
    res = handle_tool("audit_feedback_batch", {"reports": reports})["result"]
    assert res["triage_ready_count"] == 1
    assert res["triage_ready_ratio"] == 0.5


def test_render_triage_report_formats() -> None:
    reports = [{"id": "B1", "body": "Minor typo in footer."}]
    md = handle_tool("render_triage_report", {"reports": reports, "format": "markdown"})
    assert md["ok"] is True
    assert "# Feedback Triage QA Report" in md["result"]["markdown"]

    js = handle_tool("render_triage_report", {"reports": reports, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_severity_aligned_when_matching() -> None:
    res = handle_tool("calibrate_severity", {"claimed_severity": "high", "body": "App crashes on export with no workaround."})["result"]
    assert res["status"] == "aligned"


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("audit_feedback_batch", {"reports": []})["ok"] is False
    assert handle_tool("render_triage_report", {"reports": [{"id": "1"}], "format": "xml"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "calibrate_severity", "--args", json.dumps({"claimed_severity": "low", "body": "Data loss outage"})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["status"] == "understated"
