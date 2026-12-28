"""Tests for interview-score-qa plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import interview_score_qa as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-interview-score-qa"
    assert manifest["slug"] == "interview-score-qa"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_audit_interview_questions_flags_bias_leading_double_closed() -> None:
    qs = [
        "Tell me about a system outage you resolved.",
        "Don't you agree our architecture is solid?",
        "How did you scale it and why did you pick queues?",
        "Are you married or planning to have kids?",
        "Did you write unit tests?",
    ]
    res = mod.audit_interview_questions(qs)
    assert res["has_bias_risk"] is True
    assert res["flagged_count"] == 4
    assert res["findings"][0]["clean"] is True
    assert "leading_question" in res["findings"][1]["issues"]
    assert "double_barreled" in res["findings"][2]["issues"]
    assert "prohibited_bias_probe" in res["findings"][3]["issues"]
    assert "closed_yes_no" in res["findings"][4]["issues"]


def test_map_competency_evidence() -> None:
    tx = [
        {"role": "interviewer", "content": "How do you handle scaling?"},
        {"role": "candidate", "content": "We added Redis caching and read replicas to reduce latency by 40%."},
    ]
    comps = [
        {"name": "system_design", "keywords": ["caching", "replicas", "latency"]},
        {"name": "mentorship", "keywords": ["mentor", "coaching"]},
    ]
    res = mod.map_competency_evidence(tx, comps)
    assert res["evidence_coverage_pct"] == 50.0
    assert res["uncovered_competencies"] == ["mentorship"]
    assert res["mapping"][0]["evidence_count"] == 1


def test_compute_panel_calibration() -> None:
    ratings = [
        {"interviewer": "Alice", "scores": {"design": 4.5, "comms": 4.0}},
        {"interviewer": "Bob", "scores": {"design": 2.5, "comms": 4.0}},
    ]
    cal = mod.compute_panel_calibration(ratings, max_spread=1.5)
    assert cal["calibrated"] is False
    assert cal["flagged_competencies"] == ["design"]


def test_score_interview_rubric() -> None:
    comps = [{"name": "design", "weight": 2.0}, {"name": "comms", "weight": 1.0}]
    res = mod.score_interview_rubric(comps, {"design": 4.5, "comms": 4.0}, max_score=5.0)
    assert res["complete"] is True
    assert res["recommendation"] == "strong_yes"
    assert res["overall_pct"] >= 85.0


def test_render_interview_qa_report_markdown_and_json() -> None:
    audit = mod.audit_interview_questions(["Don't you agree?"])
    md = mod.render_interview_qa_report(audit, fmt="markdown", title="Panel Audit")
    assert "# Panel Audit" in md["rendered"]
    assert "leading_question" in md["rendered"]

    js = mod.render_interview_qa_report(audit, fmt="json")
    assert json.loads(js["rendered"])["flagged_count"] == 1


def test_edge_cases_and_error_handling() -> None:
    assert mod.handle_tool("audit_interview_questions", {"questions": []})["ok"] is False
    assert mod.handle_tool("compute_panel_calibration", {"ratings": [{"scores": {"a": 3}}]})["ok"] is False
    assert mod.handle_tool("score_interview_rubric", {"competencies": [{"name": "a"}], "scores": {"a": 9}, "max_score": 5})["ok"] is False
    assert mod.handle_tool("render_interview_qa_report", {"payload": {}, "fmt": "xml"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "audit_interview_questions",
        "--args", json.dumps({"questions": ["Describe a challenging migration you led."]}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["clean_rate_pct"] == 100.0
