"""Tests for superai-thread-redaction-qa."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-thread-redaction-qa"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/thread-redaction-qa")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_scan_residual_patterns_catches_email_and_phone() -> None:
    text = "User [NAME] wrote from alice@example.com or +1-555-0199."
    res = handle_tool("scan_residual_patterns", {"text": text})["result"]
    assert res["redaction_marker_count"] == 1
    assert res["has_high_risk"] is True
    kinds = {f["kind"] for f in res["findings"]}
    assert kinds == {"email", "phone"}


def test_scan_residual_patterns_catches_token_fragment() -> None:
    fake_tok = ("s" + "k-") + "demo1234567890"
    res = handle_tool("scan_residual_patterns", {"text": f"Header leaked {fake_tok}"})["result"]
    assert any(f["kind"] == "token_fragment" for f in res["findings"])
    assert fake_tok not in json.dumps(res)


def test_check_entity_leaks_exact_and_partial() -> None:
    res = handle_tool(
        "check_entity_leaks",
        {"text": "Hello [NAME], Mercer called back.", "known_entities": ["Alice Mercer", "Bob Vance"]},
    )["result"]
    assert res["leak_count"] == 1
    assert res["leaks"][0]["kind"] == "partial_name"

    exact = handle_tool("check_entity_leaks", {"text": "Ticket for Alice Mercer.", "known_entities": ["Alice Mercer"]})["result"]
    assert exact["leaks"][0]["kind"] == "exact_entity"


def test_assess_quasi_identifiers_risk() -> None:
    text = "VP of Engineering born in 1984 based in Austin zip 78701."
    res = handle_tool("assess_quasi_identifiers", {"text": text})["result"]
    assert res["reidentification_risk"] == "high"
    assert res["quasi_id_count"] >= 3


def test_verify_redaction_diff_verdicts() -> None:
    clean = handle_tool("verify_redaction_diff", {"redacted_text": "[NAME] contacted support via [EMAIL].", "known_entities": ["Alice Mercer"]})["result"]
    assert clean["verdict"] == "pass"

    failed = handle_tool("verify_redaction_diff", {"redacted_text": "Contact alice@example.com.", "known_entities": ["Alice Mercer"]})["result"]
    assert failed["verdict"] == "fail"

    review = handle_tool("verify_redaction_diff", {"redacted_text": "CFO aged 42 requested export."})["result"]
    assert review["verdict"] == "review"


def test_render_redaction_qa_report_formats() -> None:
    md = handle_tool("render_redaction_qa_report", {"redacted_text": "Phone +1-555-0100 left unmasked.", "format": "markdown"})
    assert md["ok"] is True
    assert "# Redaction Privacy QA Report" in md["result"]["markdown"]
    assert "FAIL" in md["result"]["markdown"]

    js = handle_tool("render_redaction_qa_report", {"redacted_text": "[NAME] ok.", "format": "json"})
    assert js["ok"] is True
    assert js["result"]["report"]["verdict"] == "pass"


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("check_entity_leaks", {"text": "x", "known_entities": "bad"})["ok"] is False
    assert handle_tool("render_redaction_qa_report", {"redacted_text": "ok", "format": "xml"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "verify_redaction_diff", "--args", json.dumps({"redacted_text": "[NAME] ok."})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["verdict"] == "pass"
