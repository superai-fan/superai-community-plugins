"""Tests for superai-copy-compliance."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-copy-compliance"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/copy-compliance")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_audit_accessibility_copy() -> None:
    text = "Please [click here](https://example.com) and inspect ![](https://example.com/chart.png). READ THIS NOW PLEASE."
    res = handle_tool("audit_accessibility_copy", {"text": text})["result"]
    kinds = {i["kind"] for i in res["issues"]}
    assert kinds == {"ambiguous_link_text", "missing_image_alt", "all_caps_phrase"}


def test_audit_inclusive_language() -> None:
    res = handle_tool("audit_inclusive_language", {"text": "Add hosts to the whitelist and notify guys on the team."})["result"]
    assert res["finding_count"] == 2
    repls = {s["replacement"] for s in res["suggestions"]}
    assert "allowlist" in repls


def test_check_required_disclaimers() -> None:
    missing = handle_tool("check_required_disclaimers", {"text": "Guaranteed profit on this investment opportunity."})["result"]
    assert missing["missing_count"] == 1
    assert missing["missing"][0]["domain"] == "finance"

    ok = handle_tool("check_required_disclaimers", {"text": "AI-generated summary may contain errors; verify important details."})["result"]
    assert ok["missing_count"] == 0
    assert "ai_generated" in ok["disclaimers_present"]


def test_score_copy_compliance_verdicts() -> None:
    blocked = handle_tool("score_copy_compliance", {"text": "Public beta feature with zero notice."})["result"]
    assert blocked["verdict"] == "block"

    review = handle_tool("score_copy_compliance", {"text": "Quick whitelist update for our team."})["result"]
    assert review["verdict"] == "review"

    clean = handle_tool("score_copy_compliance", {"text": "Read the [API rate-limit guide](https://example.com/limits) for details."})["result"]
    assert clean["verdict"] == "pass"
    assert clean["compliance_score"] == 100.0


def test_render_compliance_report_formats() -> None:
    text = "AI-generated notes using a whitelist."
    md = handle_tool("render_compliance_report", {"text": text, "format": "markdown"})
    assert md["ok"] is True
    assert "# Copy Compliance & Accessibility Report" in md["result"]["markdown"]
    assert "Required Disclaimers Missing" in md["result"]["markdown"]

    js = handle_tool("render_compliance_report", {"text": text, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_chinese_disclaimer_detection() -> None:
    res = handle_tool("check_required_disclaimers", {"text": "本功能为公测版，可能会变更且不含SLA。"})["result"]
    assert res["missing_count"] == 0


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("audit_accessibility_copy", {"text": ""})["ok"] is False
    assert handle_tool("render_compliance_report", {"text": "ok", "format": "xml"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "score_copy_compliance", "--args", json.dumps({"text": "Simple clear documentation text."})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["verdict"] == "pass"
