"""Tests for superai-legal-clause-flag."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-legal-clause-flag"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/legal-clause-flag")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_flag_contract_clauses_bilingual() -> None:
    text = "The agreement auto-renews unless canceled 60 days prior. Liability is capped at 12 months fees. 适用法律与仲裁条款另附。"
    res = handle_tool("flag_contract_clauses", {"text": text})["result"]
    assert set(res["categories"]) >= {"auto_renewal", "liability_cap", "arbitration"}
    assert "not legal advice" in res["disclaimer"].lower()


def test_extract_key_terms_and_windows() -> None:
    text = "Cancel 30 days prior. Uptime SLA is 99.9% with credit cap USD 50000 over 12 months."
    res = handle_tool("extract_key_terms_and_windows", {"text": text})["result"]
    assert "30 days" in res["notice_and_term_windows"]
    assert "99.9%" in res["percentages_and_slas"]
    assert any("50000" in a for a in res["monetary_figures"])


def test_score_review_attention_high_vs_low() -> None:
    high = handle_tool(
        "score_review_attention",
        {"text": "Customer grants perpetual irrevocable license with unlimited liability, indemnity, and binding arbitration."},
    )["result"]
    assert high["attention_tier"] == "high"
    assert len(high["elevated_flags"]) >= 2

    low = handle_tool("score_review_attention", {"text": "Thanks for sending the updated meeting notes."})["result"]
    assert low["attention_tier"] == "low"
    assert low["flag_count"] == 0


def test_build_review_checklist() -> None:
    text = "Include DPA with 72 hours breach notice and SLA uptime guarantee."
    res = handle_tool("build_review_checklist", {"text": text})["result"]
    assert res["item_count"] == 2
    cats = {i["category"] for i in res["checklist"]}
    assert cats == {"data_privacy", "sla_remedy"}


def test_render_clause_flag_report_formats() -> None:
    text = "Auto-renews annually with unilateral terms change."
    md = handle_tool("render_clause_flag_report", {"text": text, "format": "markdown"})
    assert md["ok"] is True
    assert "not legal advice" in md["result"]["markdown"].lower()
    assert "## Flagged Categories" in md["result"]["markdown"]

    js = handle_tool("render_clause_flag_report", {"text": text, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_unilateral_and_training_data_flagged() -> None:
    text = "Vendor may modify these terms at any time and allow training on customer data."
    res = handle_tool("flag_contract_clauses", {"text": text})["result"]
    assert "unilateral_change" in res["categories"]
    assert "ip_rights" in res["categories"]


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("flag_contract_clauses", {"text": ""})["ok"] is False
    assert handle_tool("render_clause_flag_report", {"text": "hi", "format": "xml"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "score_review_attention", "--args", json.dumps({"text": "Unlimited liability clause."})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["attention_tier"] in {"medium", "high"}
