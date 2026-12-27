"""Tests for superai-customer-churn-qa."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-customer-churn-qa"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/customer-churn-qa")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_extract_churn_signals_bilingual_and_competitor() -> None:
    text = "Our champion left after the reorg, usage dropped, and we are evaluating alternatives like RivalCloud."
    res = handle_tool("extract_churn_signals", {"transcript": text, "competitors": ["RivalCloud"]})["result"]
    assert {"sponsor_change", "adoption_drop", "competitor_evaluation"} <= set(res["categories"])
    assert res["competitor_hits"] == ["RivalCloud"]

    zh = handle_tool("extract_churn_signals", {"transcript": "预算削减，准备不续约了。"})["result"]
    assert {"budget_cut", "explicit_cancel_intent"} <= set(zh["categories"])


def test_score_account_churn_risk_tiers() -> None:
    crit = handle_tool(
        "score_account_churn_risk",
        {"transcript": "Not renewing next quarter. Budget cut and switching to another tool."},
    )["result"]
    assert crit["risk_tier"] == "critical"
    assert crit["risk_score"] >= 70

    healthy = handle_tool(
        "score_account_churn_risk",
        {"transcript": "Great ROI, happy to renew and expanding seats this year."},
    )["result"]
    assert healthy["risk_tier"] == "low"
    assert healthy["positive_offset_hits"] >= 2


def test_recommend_save_plays() -> None:
    plays = handle_tool("recommend_save_plays", {"transcript": "Repeated outages and missing SLA this month."})["result"]
    assert plays["play_count"] == 1
    assert plays["plays"][0]["driver"] == "reliability_frustration"

    ok = handle_tool("recommend_save_plays", {"transcript": "Everything is running smoothly."})["result"]
    assert ok["plays"][0]["driver"] == "healthy_account"


def test_batch_rank_accounts() -> None:
    accounts = [
        {"account_id": "ACC-Low", "transcript": "Happy to renew."},
        {"account_id": "ACC-Crit", "transcript": "Canceling subscription, budget cut and low adoption."},
    ]
    res = handle_tool("batch_rank_accounts", {"accounts": accounts})["result"]
    assert res["at_risk_count"] == 1
    assert res["accounts"][0]["account_id"] == "ACC-Crit"


def test_render_churn_report_formats() -> None:
    text = "Budget cut and evaluating alternatives like RivalCloud."
    md = handle_tool("render_churn_report", {"transcript": text, "account_id": "ACME", "competitors": ["RivalCloud"], "format": "markdown"})
    assert md["ok"] is True
    assert "# Churn Risk Briefing: ACME" in md["result"]["markdown"]
    assert "RivalCloud" in md["result"]["markdown"]

    js = handle_tool("render_churn_report", {"transcript": text, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_named_competitor_only_triggers_mention() -> None:
    res = handle_tool("extract_churn_signals", {"transcript": "Asked if we integrate with RivalCloud.", "competitors": ["RivalCloud"]})["result"]
    assert "competitor_mention" in res["categories"]


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("extract_churn_signals", {"transcript": ""})["ok"] is False
    assert handle_tool("render_churn_report", {"transcript": "ok", "format": "xml"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "score_account_churn_risk", "--args", json.dumps({"transcript": "Budget freeze next month."})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["risk_tier"] in {"medium", "high"}
