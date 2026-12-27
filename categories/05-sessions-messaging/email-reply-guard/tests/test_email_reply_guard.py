"""Tests for superai-email-reply-guard."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-email-reply-guard"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/email-reply-guard")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_check_placeholders() -> None:
    res = handle_tool("check_placeholders", {"subject": "Hi {{first_name}}", "body": "Link: [INSERT LINK] TBD"})["result"]
    assert res["has_placeholders"] is True
    assert res["count"] == 3

    clean = handle_tool("check_placeholders", {"body": "All set, see you Friday."})["result"]
    assert clean["has_placeholders"] is False


def test_check_attachments_bilingual() -> None:
    miss = handle_tool("check_attachments", {"body": "Please find attached the Q4 deck.", "attachment_count": 0})["result"]
    assert miss["missing_attachment"] is True

    zh_miss = handle_tool("check_attachments", {"body": "详情见附件。", "attachment_count": 0})["result"]
    assert zh_miss["missing_attachment"] is True

    ok = handle_tool("check_attachments", {"body": "Please find attached the Q4 deck.", "attachment_count": 1})["result"]
    assert ok["missing_attachment"] is False


def test_check_tone_and_length() -> None:
    bad = handle_tool("check_tone_and_length", {"body": "This is RIDICULOUS and UNACCEPTABLE!! STOP DOING THIS!! URGENT!!!!", "max_chars": 40})["result"]
    assert "risky_hostile_tone" in bad["flags"]
    assert "excessive_all_caps" in bad["flags"]
    assert "exclamation_burst" in bad["flags"]
    assert "exceeds_max_length" in bad["flags"]


def test_check_recipient_safety() -> None:
    res = handle_tool(
        "check_recipient_safety",
        {
            "to": ["alice@corp.test"],
            "cc": ["u1@corp.test", "u2@corp.test", "u3@corp.test", "u4@corp.test", "vendor@external.example.com"],
            "internal_domains": ["corp.test"],
            "reply_all": True,
        },
    )["result"]
    assert "large_reply_all_audience" in res["warnings"]
    assert "mixed_internal_external_domains" in res["warnings"]
    assert "reply_all_includes_external" in res["warnings"]


def test_run_preflight_guard_verdicts() -> None:
    blocked = handle_tool("run_preflight_guard", {"body": "Hi {{name}}, please see attached.", "attachment_count": 0})["result"]
    assert blocked["verdict"] == "block"
    assert {i["code"] for i in blocked["issues"]} >= {"leftover_placeholder", "missing_attachment"}

    review = handle_tool("run_preflight_guard", {"body": "Please reply ASAP.", "attachment_count": 0})["result"]
    assert review["verdict"] == "review"

    clean = handle_tool("run_preflight_guard", {"subject": "Update", "body": "Thanks for the quick turnaround today.", "attachment_count": 0})["result"]
    assert clean["verdict"] == "send"


def test_run_preflight_guard_markdown() -> None:
    md = handle_tool("run_preflight_guard", {"body": "See attached file.", "attachment_count": 0, "format": "markdown"})
    assert md["ok"] is True
    assert "# Outbound Reply Preflight Report" in md["result"]["markdown"]
    assert "BLOCK" in md["result"]["markdown"]


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("run_preflight_guard", {"body": "hi", "format": "xml"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "run_preflight_guard", "--args", json.dumps({"body": "Thanks for the update."})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["verdict"] == "send"
