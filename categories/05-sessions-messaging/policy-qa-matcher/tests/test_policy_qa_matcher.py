"""Tests for superai-policy-qa-matcher."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-policy-qa-matcher"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/policy-qa-matcher")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_filter_active_policies_version_precedence_and_dates() -> None:
    policies = [
        {"policy_id": "TRV-1", "version": "1.0", "effective_date": "2025-01-01", "text": "Old cap 50 USD."},
        {"policy_id": "TRV-1", "version": "2.1", "effective_date": "2026-01-01", "text": "New cap 75 USD."},
        {"policy_id": "TRV-1", "version": "3.0", "effective_date": "2027-01-01", "text": "Future cap 90 USD."},
        {"policy_id": "OLD-9", "version": "1.0", "effective_date": "2024-01-01", "expires_date": "2025-12-31", "text": "Expired."},
    ]
    res = handle_tool("filter_active_policies", {"policies": policies, "as_of": "2026-06-01"})["result"]
    assert res["active_count"] == 1
    assert res["active"][0]["version"] == "2.1"
    assert res["superseded_count"] == 1
    assert res["excluded_count"] == 2


def test_extract_exception_clauses_bilingual() -> None:
    en = handle_tool("extract_exception_clauses", {"text": "Meals are capped at 75 USD. Except international travel allows 110 USD."})["result"]
    assert en["has_exceptions"] is True
    assert en["exception_count"] == 1

    zh = handle_tool("extract_exception_clauses", {"text": "日常报销需附发票。紧急出差例外可事后补交。"})["result"]
    assert zh["has_exceptions"] is True


def test_match_policy_snippets_prefers_latest() -> None:
    policies = [
        {"policy_id": "EXP-1", "version": "1.0", "effective_date": "2025-01-01", "title": "Meal Limit", "text": "Meal limit is 50 USD."},
        {"policy_id": "EXP-1", "version": "2.0", "effective_date": "2026-01-01", "title": "Meal Limit", "text": "Meal limit is 75 USD unless traveling abroad."},
    ]
    res = handle_tool("match_policy_snippets", {"query": "meal limit", "policies": policies, "as_of": "2026-10-01"})["result"]
    assert res["match_count"] == 1
    assert res["matches"][0]["version"] == "2.0"
    assert res["matches"][0]["has_exceptions"] is True


def test_draft_citation_locked_answer_and_unmatched() -> None:
    policies = [
        {"policy_id": "SEC-2", "version": "1.4", "effective_date": "2026-02-01", "title": "VPN Policy", "text": "Remote access requires MFA. Contractors are eligible except for root prod access."},
    ]
    ok = handle_tool("draft_citation_locked_answer", {"query": "remote access MFA", "policies": policies, "as_of": "2026-06-01"})["result"]
    assert ok["grounded"] is True
    assert ok["citation_locked"] is True
    assert "[SEC-2 v1.4]" in ok["draft_answer"]
    assert len(ok["exceptions"]) == 1

    miss = handle_tool("draft_citation_locked_answer", {"query": "yacht parking", "policies": policies, "as_of": "2026-06-01"})["result"]
    assert miss["grounded"] is False


def test_render_policy_qa_report_formats() -> None:
    policies = [
        {"policy_id": "HR-1", "version": "1.2", "effective_date": "2026-01-01", "title": "Remote Work", "text": "Hybrid 3 days per week, except approved full-remote roles."},
    ]
    md = handle_tool("render_policy_qa_report", {"query": "remote work days", "policies": policies, "as_of": "2026-08-01", "format": "markdown"})
    assert md["ok"] is True
    assert "# Policy QA Match Report" in md["result"]["markdown"]
    assert "Highlighted Exceptions" in md["result"]["markdown"]

    js = handle_tool("render_policy_qa_report", {"query": "remote work", "policies": policies, "as_of": "2026-08-01", "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_draft_status_excluded() -> None:
    policies = [{"policy_id": "P1", "version": "1.0", "status": "draft", "text": "Not approved"}]
    res = handle_tool("filter_active_policies", {"policies": policies, "as_of": "2026-06-01"})["result"]
    assert res["active_count"] == 0
    assert res["excluded"][0]["reason"] == "status_draft"


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("filter_active_policies", {"policies": []})["ok"] is False
    assert handle_tool("filter_active_policies", {"policies": [{"policy_id": "P1"}], "as_of": "bad-date"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "extract_exception_clauses", "--args", json.dumps({"text": "No pets unless service animal."})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["has_exceptions"] is True
