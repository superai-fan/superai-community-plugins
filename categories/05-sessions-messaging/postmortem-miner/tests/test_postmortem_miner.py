"""Tests for superai-postmortem-miner."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-postmortem-miner"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/postmortem-miner")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_tag_root_causes_bilingual() -> None:
    incidents = [
        {"id": "I1", "service": "auth", "summary": "Certificate expired causing TLS failures.", "mttr_min": 40},
        {"id": "I2", "service": "billing", "summary": "配置漂移导致线上异常。", "mttr_min": 25},
    ]
    res = handle_tool("tag_root_causes", {"incidents": incidents})["result"]
    assert "cert_or_auth" in res["cause_frequencies"]
    assert "config_drift" in res["cause_frequencies"]


def test_find_repeat_failure_pairs() -> None:
    incidents = [
        {"id": "I1", "service": "checkout", "summary": "Database deadlock during flash sale", "mttr_min": 30},
        {"id": "I2", "service": "checkout", "summary": "Deadlock from schema migration", "mttr_min": 50},
        {"id": "I3", "service": "search", "summary": "OOM crash under traffic spike", "mttr_min": 15},
    ]
    res = handle_tool("find_repeat_failure_pairs", {"incidents": incidents, "min_repeats": 2})["result"]
    assert res["repeat_pair_count"] == 1
    pair = res["pairs"][0]
    assert pair["service"] == "checkout"
    assert pair["root_cause"] == "database_lock"
    assert pair["avg_mttr_min"] == 40.0


def test_compute_mttr_trends() -> None:
    incidents = [
        {"id": "I1", "date": "2026-10-01", "mttr_min": 60},
        {"id": "I2", "date": "2026-10-15", "mttr_min": 80},
        {"id": "I3", "date": "2026-11-10", "mttr_min": 30},
    ]
    res = handle_tool("compute_mttr_trends", {"incidents": incidents})["result"]
    assert res["trend"] == "improving"
    assert res["period_delta_min"] == -40.0
    assert res["overall"]["p90_mttr_min"] == 80.0


def test_rank_systemic_risks() -> None:
    incidents = [
        {"id": "I1", "service": "api", "severity": "sev1", "summary": "Bad deploy rollback", "mttr_min": 45},
        {"id": "I2", "service": "web", "severity": "sev1", "summary": "Release regression", "mttr_min": 35},
        {"id": "I3", "service": "docs", "severity": "sev4", "summary": "Minor DNS timeout", "mttr_min": 5},
    ]
    res = handle_tool("rank_systemic_risks", {"incidents": incidents})["result"]
    assert res["top_risk"] == "deploy_regression"
    assert len(res["rankings"][0]["affected_services"]) == 2


def test_render_postmortem_report_formats() -> None:
    incidents = [{"id": "I1", "service": "auth", "date": "2026-12-01", "mttr_min": 30, "summary": "OOM crash"}]
    md = handle_tool("render_postmortem_report", {"incidents": incidents, "format": "markdown"})
    assert md["ok"] is True
    assert "# Multi-Incident Postmortem Analysis" in md["result"]["markdown"]

    js = handle_tool("render_postmortem_report", {"incidents": incidents, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_unclassified_fallback() -> None:
    res = handle_tool("tag_root_causes", {"incidents": [{"id": "I1", "summary": "Weird glitch."}]})["result"]
    assert res["incidents"][0]["root_causes"] == ["other_unclassified"]


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("tag_root_causes", {"incidents": []})["ok"] is False
    assert handle_tool("render_postmortem_report", {"incidents": [{"id": "1"}], "format": "xml"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "compute_mttr_trends", "--args", json.dumps({"incidents": [{"id": "1", "mttr_min": 20}]})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["overall"]["mean_mttr_min"] == 20.0
