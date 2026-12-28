"""Tests for superai-exam-resume-skill."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import exam_resume_skill as mod  # noqa: E402


def test_rewrite_star_bullet_weak_and_strong() -> None:
    weak = mod.rewrite_star_bullet("Responsible for backend API updates")
    assert weak["has_metric"] is False
    assert "responsible for" in weak["weak_verbs_found"]
    assert "[X%]" in weak["rewritten_bullet"]

    strong = mod.rewrite_star_bullet(
        "Redesigned checkout caching and reduced p95 latency by 42% for 120k daily users",
        situation="During peak holiday traffic",
        task="to stabilize checkout speed",
        result="cutting latency by 42%.",
    )
    assert strong["has_metric"] is True
    assert strong["strength_score"] >= 80


def test_plan_study_schedule_with_mock() -> None:
    plan = mod.plan_study_schedule(
        subjects=[{"name": "行测", "weight": 60}, {"name": "申论", "weight": 40}],
        days=7,
        hours_per_day=4.0,
        include_mock=True,
    )
    assert plan["total_hours"] == 28.0
    assert len(plan["schedule"]) == 7
    assert plan["schedule"][-1]["blocks"][0]["type"] == "mock"
    assert plan["subject_allocations"][0]["weight_pct"] == 60.0


def test_score_essay_rubric_strong_vs_minimal() -> None:
    essay = (
        "I believe digital public services should prioritize accessibility and measurable outcomes because citizens rely on dependable tools.\n\n"
        "Firstly, survey data from 2025 showed a 38% improvement when municipalities simplified online forms. For example, rural applicants saved 2 hours per request.\n\n"
        "However, automation must pair with human assistance for edge cases. Therefore, agencies should track resolution time and satisfaction metrics.\n\n"
        "In summary, disciplined design creates equitable impact across diverse communities."
    )
    good = mod.score_essay_rubric(essay, target_words=80)
    assert good["score"] >= 80
    assert good["tier"] in {"A", "B"}

    tiny = mod.score_essay_rubric("Short draft.", target_words=400)
    assert tiny["score"] < 55
    assert len(tiny["tips"]) >= 3


def test_match_keywords_explicit_and_jd_text() -> None:
    res = mod.match_keywords(
        resume_text="Experienced Python, SQL, and Kubernetes engineer building cloud pipelines.",
        target_keywords=["Python", "SQL", "Docker", "Kubernetes"],
    )
    assert res["matched_count"] == 3
    assert res["missing_keywords"] == ["Docker"]
    assert res["match_pct"] == 75.0

    jd_res = mod.match_keywords(
        resume_text="Python FastAPI backend developer with PostgreSQL",
        target_text="Seeking Python FastAPI engineer with PostgreSQL and Redis expertise",
    )
    assert "Python" in jd_res["matched_keywords"]
    assert "Redis" in jd_res["missing_keywords"]


def test_handle_tool_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("rewrite_star_bullet", {"bullet": " "})["ok"] is False
    assert mod.handle_tool("plan_study_schedule", {"subjects": [], "days": 7})["ok"] is False
    assert mod.handle_tool("plan_study_schedule", {"subjects": [{"name": "Math", "weight": 10}], "days": 99})["ok"] is False
    assert mod.handle_tool("match_keywords", {"resume_text": "Python"})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-exam-resume-skill"
    assert len(listed["tools"]) == 4

    rc = mod.main([
        "--tool",
        "match_keywords",
        "--args",
        json.dumps({"resume_text": "Python SQL", "target_keywords": ["Python", "Go"]}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["match_pct"] == 50.0


def test_manifest_and_skill_md_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-exam-resume-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert set(manifest["compat"]) == {"superai", "mcp", "skill_md", "dsh"}

    skill_text = (PLUGIN_ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill_text.startswith("---\n")
    assert "name: exam-resume-skill" in skill_text
    assert "description:" in skill_text
