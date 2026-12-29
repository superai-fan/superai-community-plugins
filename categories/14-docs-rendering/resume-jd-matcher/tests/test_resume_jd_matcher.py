"""Unit tests for resume-jd-matcher plugin."""

from __future__ import annotations

import json

import pytest

from src.resume_jd_matcher import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_gap_study_plan,
    extract_skills,
    handle_tool_call,
    main,
    match_resume_to_jd,
    render_match_report_markdown,
)

RESUME = "Senior backend engineer experienced in Python, postgres, 容器编排, pytest, and Prometheus 监控. Bilingual EN/ZH."


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-resume-jd-matcher"
    assert {t["name"] for t in TOOL_SPEC} == {
        "extract_skills",
        "match_resume_to_jd",
        "build_gap_study_plan",
        "render_match_report_markdown",
    }


def test_extract_skills_bilingual_synonyms() -> None:
    res = extract_skills(RESUME, custom_skills=["Kafka"])
    assert "Python" in res["skills"]
    assert "PostgreSQL" in res["skills"]
    assert "Kubernetes" in res["skills"]
    assert "Observability" in res["skills"]
    assert "Testing" in res["skills"]
    assert "Kafka" not in res["skills"]


def test_match_resume_to_jd_strong_fit() -> None:
    res = match_resume_to_jd(RESUME, must_have=["Python", "PostgreSQL", "K8s"], nice_to_have=["Observability"])
    assert res["must_have_pct"] == 100.0
    assert res["overall_score_pct"] == 100.0
    assert res["fit_band"] == "strong_fit"


def test_match_resume_to_jd_with_gaps() -> None:
    res = match_resume_to_jd(RESUME, must_have=["Python", "Rust"], nice_to_have=["Terraform"])
    assert res["must_have_pct"] == 50.0
    assert res["must_missing"] == ["Rust"]
    assert res["nice_missing"] == ["Terraform"]
    assert res["overall_score_pct"] == 35.0
    assert res["fit_band"] == "partial_fit"


def test_build_gap_study_plan_priority_and_hours() -> None:
    plan = build_gap_study_plan(RESUME, must_have=["Python", "Rust"], nice_to_have=["Terraform"])
    assert plan["gap_count"] == 2
    assert plan["tasks"][0]["priority"] == "P0"
    assert plan["tasks"][0]["skill"] == "Rust"
    assert plan["estimated_total_hours"] == 18


def test_render_match_report_markdown() -> None:
    out = render_match_report_markdown(RESUME, must_have=["Python", "Rust"], role_title="Platform Engineer")
    assert "# Match Report: Platform Engineer" in out["markdown"]
    assert "Gap Study Plan" in out["markdown"]
    assert "`Rust`" in out["markdown"]


def test_match_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        match_resume_to_jd(RESUME, must_have=[])
    with pytest.raises(ValueError, match="must_weight"):
        match_resume_to_jd(RESUME, must_have=["Python"], must_weight=1.5)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("extract_skills", {"text": RESUME})
    assert out["skill_count"] >= 5
