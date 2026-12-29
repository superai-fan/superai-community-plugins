"""Tests for superai-support-sla-macro."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-support-sla-macro"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/support-sla-macro")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_generate_escalation_notice_and_parity() -> None:
    res = handle_tool(
        "generate_escalation_notice",
        {"severity": "sev1", "tier": "enterprise", "ticket_id": "INC-501", "impact": "checkout errors"},
    )["result"]
    assert res["next_update_min"] == 30
    parity = handle_tool("check_bilingual_parity", {"en_text": res["en_draft"], "zh_text": res["zh_draft"]})["result"]
    assert parity["in_parity"] is True


def test_check_promise_safety_flags() -> None:
    risky = handle_tool(
        "check_promise_safety",
        {"draft_text": "We guarantee this will never happen again and full refund approved."},
    )["result"]
    assert risky["safe"] is False
    codes = {f["code"] for f in risky["flags"]}
    assert {"absolute_guarantee", "unauthorized_refund"} <= codes

    safe = handle_tool("check_promise_safety", {"draft_text": "We will share the next update in 30 minutes."})["result"]
    assert safe["safe"] is True


def test_evaluate_compensation_flag() -> None:
    breach = handle_tool("evaluate_compensation_flag", {"tier": "enterprise", "downtime_min": 60})["result"]
    assert breach["sla_breached"] is True
    assert breach["credit_review_required"] is True
    assert breach["suggested_credit_pct"] == 10

    ok = handle_tool("evaluate_compensation_flag", {"tier": "standard", "downtime_min": 20})["result"]
    assert ok["sla_breached"] is False
    assert ok["suggested_credit_pct"] == 0


def test_check_bilingual_parity_mismatch() -> None:
    res = handle_tool(
        "check_bilingual_parity",
        {"en_text": "[INC-10 | SEV1] Update in 30 minutes.", "zh_text": "[INC-10 | SEV2] 60 分钟内更新。"},
    )["result"]
    assert res["in_parity"] is False
    assert "severity_mismatch" in res["mismatches"]
    assert "numeric_value_mismatch" in res["mismatches"]


def test_render_escalation_packet_formats() -> None:
    md = handle_tool(
        "render_escalation_packet",
        {"severity": "sev2", "tier": "enterprise", "ticket_id": "INC-77", "impact": "API timeouts", "downtime_min": 90, "format": "markdown"},
    )
    assert md["ok"] is True
    assert "# Escalation Packet: INC-77 (SEV2)" in md["result"]["markdown"]
    assert "## 中文草稿" in md["result"]["markdown"]

    js = handle_tool("render_escalation_packet", {"severity": "sev3", "impact": "delay", "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_speculation_detected_in_zh() -> None:
    res = handle_tool("check_promise_safety", {"draft_text": "大概是因为供应商网络问题。"})["result"]
    assert res["safe"] is False
    assert res["flags"][0]["code"] == "root_cause_speculation"


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("generate_escalation_notice", {"severity": "sev9", "impact": "x"})["ok"] is False
    assert handle_tool("evaluate_compensation_flag", {"tier": "vip", "downtime_min": 10})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "evaluate_compensation_flag", "--args", json.dumps({"tier": "pro", "downtime_min": 100})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["credit_review_required"] is True
