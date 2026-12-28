"""Tests for superai-faq-drift-watch."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-faq-drift-watch"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/faq-drift-watch")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_match_questions_to_faq_covered_and_uncovered() -> None:
    faqs = [
        {"id": "F1", "question": "How to reset account password?", "answer": "Open settings and click reset password."},
        {"id": "F2", "question": "如何下载发票？", "answer": "在账单中心点击导出发票。"},
    ]
    questions = ["How do I reset my password?", "如何导出账单发票？", "Do you support SSO passkeys?"]
    res = handle_tool("match_questions_to_faq", {"faqs": faqs, "questions": questions})["result"]
    assert res["covered_count"] == 2
    assert res["uncovered_count"] == 1
    assert res["matches"][2]["covered"] is False


def test_find_uncovered_intents_clusters() -> None:
    faqs = [{"id": "F1", "question": "Billing cycle", "answer": "Invoices generate monthly."}]
    questions = [
        "Passkey login setup guide",
        "How to enable passkey login",
        "Export parquet analytics",
    ]
    res = handle_tool("find_uncovered_intents", {"faqs": faqs, "questions": questions})["result"]
    assert res["gap_count"] == 3
    assert res["cluster_count"] == 2
    assert res["clusters"][0]["size"] == 2


def test_detect_confidence_drift() -> None:
    faqs = [{"id": "F1", "question": "Reset account password", "answer": "Use security settings to reset password."}]
    baseline = ["How to reset account password?", "Reset password link"]
    recent = ["Configure SAML federation", "Rotate webhook signing key"]
    res = handle_tool("detect_confidence_drift", {"faqs": faqs, "baseline_questions": baseline, "recent_questions": recent})["result"]
    assert res["drift_status"] == "drifting"
    assert res["confidence_delta"] < -0.15
    assert res["coverage_delta"] < -0.5


def test_flag_stale_faq_terms() -> None:
    faqs = [
        {"id": "F1", "question": "Enable LegacyAuth", "answer": "LegacyAuth is enabled by default."},
        {"id": "F2", "question": "Webhook retries", "answer": "Retries use exponential backoff."},
    ]
    res = handle_tool(
        "flag_stale_faq_terms",
        {"faqs": faqs, "deprecated_terms": ["LegacyAuth"], "term_replacements": {"LegacyAuth": "OAuth2"}},
    )["result"]
    assert res["stale_count"] == 1
    assert res["findings"][0]["faq_id"] == "F1"
    assert res["findings"][0]["stale_terms"][0]["replacement"] == "OAuth2"


def test_render_drift_report_markdown_and_json() -> None:
    faqs = [{"id": "F1", "question": "LegacyAuth setup", "answer": "Configure LegacyAuth."}]
    md = handle_tool(
        "render_drift_report",
        {
            "faqs": faqs,
            "baseline_questions": ["LegacyAuth setup"],
            "recent_questions": ["Passkey MFA setup", "Passkey MFA reset"],
            "deprecated_terms": ["LegacyAuth"],
            "format": "markdown",
        },
    )
    assert md["ok"] is True
    assert "# FAQ Drift Watch Report" in md["result"]["markdown"]
    assert "## Suggested New FAQ Topics" in md["result"]["markdown"]
    assert "## Stale Articles" in md["result"]["markdown"]

    js = handle_tool("render_drift_report", {"faqs": faqs, "recent_questions": ["Passkey MFA"], "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_all_covered_returns_zero_gaps() -> None:
    faqs = [{"id": "F1", "question": "API rate limits", "answer": "Limit is 100 requests per second."}]
    res = handle_tool("find_uncovered_intents", {"faqs": faqs, "questions": ["API rate limits"]})["result"]
    assert res["gap_count"] == 0
    assert res["cluster_count"] == 0


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("match_questions_to_faq", {"faqs": [], "questions": ["a"]})["ok"] is False
    assert handle_tool("render_drift_report", {"faqs": [{"id": "1", "question": "a"}], "recent_questions": ["a"], "format": "csv"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "flag_stale_faq_terms", "--args", json.dumps({"faqs": [{"id": "1", "question": "OldTool"}], "deprecated_terms": ["OldTool"]})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["stale_count"] == 1
