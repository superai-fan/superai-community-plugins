"""Tests for feedback-nps-calc plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import feedback_nps_calc as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-feedback-nps-calc"
    assert manifest["slug"] == "feedback-nps-calc"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_compute_nps_breakdown_and_ci() -> None:
    responses = [{"score": 10}, {"score": 9}, {"score": 8}, {"score": 5}]
    res = mod.compute_nps(responses)
    assert res["response_count"] == 4
    assert res["promoters"] == 2
    assert res["passives"] == 1
    assert res["detractors"] == 1
    assert res["nps"] == 25.0
    assert res["margin_of_error_95"] > 0
    assert res["ci_low"] < res["nps"] < res["ci_high"]


def test_compute_csat_and_ces() -> None:
    res = mod.compute_csat_ces(csat_scores=[5, 4, 4, 2], ces_scores=[6, 5, 7, 3])
    assert res["csat"]["top_box_pct"] == 75.0
    assert res["ces"]["low_effort_pct"] == 75.0


def test_analyze_driver_deltas_bilingual() -> None:
    responses = [
        {"score": 10, "comment": "Super fast and intuitive UI!"},
        {"score": 9, "comment": "界面很流畅，非常易用。"},
        {"score": 3, "comment": "Too expensive and frequent crash errors."},
        {"score": 4, "comment": "价格太贵，偶尔报错。"},
    ]
    drv = mod.analyze_driver_deltas(responses)
    assert "speed" in drv["top_strengths"] or "usability" in drv["top_strengths"]
    assert "pricing" in drv["top_pain_points"]
    assert "reliability" in drv["top_pain_points"]


def test_compare_nps_cohorts_significant_and_inconclusive() -> None:
    low = [{"score": 2}] * 10
    high = [{"score": 10}] * 10
    sig = mod.compare_nps_cohorts(low, high, "Q1", "Q2")
    assert sig["significant_change"] is True
    assert sig["verdict"] == "improved"
    assert sig["nps_delta"] == 200.0

    inc = mod.compare_nps_cohorts([{"score": 9}, {"score": 5}], [{"score": 10}, {"score": 4}])
    assert inc["verdict"] == "inconclusive"


def test_render_survey_report_markdown_and_json() -> None:
    nps = mod.compute_nps([{"score": 10}, {"score": 9}, {"score": 8}])
    md = mod.render_survey_report(nps, fmt="markdown", title="Q2 NPS")
    assert "# Q2 NPS" in md["rendered"]
    assert "+66.7" in md["rendered"]

    js = mod.render_survey_report(nps, fmt="json")
    assert json.loads(js["rendered"])["nps"] == 66.7


def test_edge_cases_and_error_handling() -> None:
    assert mod.handle_tool("compute_nps", {"responses": []})["ok"] is False
    assert mod.handle_tool("compute_nps", {"responses": [{"score": 11}]})["ok"] is False
    assert mod.handle_tool("compute_csat_ces", {})["ok"] is False
    assert mod.handle_tool("render_survey_report", {"payload": {}, "fmt": "csv"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "compute_nps",
        "--args", json.dumps({"responses": [{"score": 10}, {"score": 9}, {"score": 6}]}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["nps"] == 33.3
