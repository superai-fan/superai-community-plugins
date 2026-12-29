"""Tests for superai-rfp-bid-extract."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-rfp-bid-extract"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/rfp-bid-extract")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_extract_rfp_requirements_bilingual() -> None:
    text = (
        "1.1 Vendor MUST support SSO and encrypt audit logs.\n"
        "1.2 System SHOULD keep 99.9% uptime SLA.\n"
        "1.3 Vendor MAY provide custom branding.\n"
        "2.1 供应商必须提供多区域备份。"
    )
    res = handle_tool("extract_rfp_requirements", {"text": text})["result"]
    assert res["level_counts"] == {"MUST": 2, "SHOULD": 1, "MAY": 1}
    assert res["requirements"][0]["owner"] == "security"
    assert res["requirements"][1]["owner"] == "ops"


def test_build_compliance_matrix() -> None:
    text = "1.1 MUST enable MFA.\n1.2 SHOULD export CSV."
    responses = {"1.1": {"status": "comply", "note": "Built-in"}, "1.2": "partial"}
    res = handle_tool("build_compliance_matrix", {"text": text, "responses": responses})["result"]
    assert res["status_counts"] == {"comply": 1, "partial": 1}


def test_detect_submission_gaps() -> None:
    text = "1.1 MUST pass SOC2 audit.\n1.2 MUST support SSO.\n1.3 SHOULD support dark mode."
    responses = {"1.1": "comply", "1.2": "gap"}
    res = handle_tool("detect_submission_gaps", {"text": text, "responses": responses})["result"]
    assert res["must_gap_count"] == 1
    assert res["compliant_for_submit"] is False


def test_score_bid_readiness_verdicts() -> None:
    text = "1.1 MUST encrypt data.\n1.2 SHOULD provide 99.9% SLA."
    go = handle_tool("score_bid_readiness", {"text": text, "responses": {"1.1": "comply", "1.2": "comply"}})["result"]
    assert go["verdict"] == "go"
    assert go["readiness_score"] == 100.0

    nogo = handle_tool("score_bid_readiness", {"text": text, "responses": {"1.1": "gap"}})["result"]
    assert nogo["verdict"] == "no_go"


def test_render_rfp_matrix_report_formats() -> None:
    text = "1.1 MUST support SAML SSO."
    md = handle_tool("render_rfp_matrix_report", {"text": text, "responses": {"1.1": "comply"}, "format": "markdown"})
    assert md["ok"] is True
    assert "# RFP Compliance Matrix Report" in md["result"]["markdown"]
    assert "`MUST`" in md["result"]["markdown"]

    js = handle_tool("render_rfp_matrix_report", {"text": text, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_empty_requirements_handled() -> None:
    res = handle_tool("score_bid_readiness", {"text": "General introduction paragraph."})["result"]
    assert res["row_count"] == 0
    assert res["verdict"] == "no_go"


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("extract_rfp_requirements", {"text": ""})["ok"] is False
    assert handle_tool("render_rfp_matrix_report", {"text": "1.1 MUST work", "format": "xml"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "extract_rfp_requirements", "--args", json.dumps({"text": "1.1 MUST support encryption."})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["requirement_count"] == 1
