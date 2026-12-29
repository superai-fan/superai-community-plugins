"""Unit tests for resume-ats-render plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import resume_ats_render as mod  # noqa: E402

SAMPLE_RESUME = {
    "basics": {
        "name": "Alice Chen",
        "label": "Senior Backend Engineer",
        "email": "alice@example.com",
        "location": "Shanghai",
        "summary": "Distributed systems engineer building reliable Python and SQL platforms.",
    },
    "work": [
        {
            "name": "Example Corp",
            "position": "Staff Engineer",
            "startDate": "2022-03",
            "endDate": "Present",
            "highlights": ["Cut p99 latency by 40% using Python and caching."],
        }
    ],
    "education": [
        {"institution": "Example University", "studyType": "B.S.", "area": "CS", "startDate": "2016", "endDate": "2020"}
    ],
    "skills": [
        {"name": "Backend", "keywords": ["Python", "SQL", "Kubernetes", "Docker"]}
    ],
    "projects": [
        {"name": "DocKit", "description": "Pure stdlib document rendering pipeline."}
    ],
}


def test_validate_resume_complete_and_invalid() -> None:
    res = mod.handle_tool("validate_resume", {"resume": SAMPLE_RESUME})
    assert res["ok"] is True
    assert res["result"]["valid"] is True
    assert res["result"]["completeness_score"] == 100

    bad = {"basics": {"email": "not-an-email"}, "work": [{"startDate": "2022/99"}]}
    res_bad = mod.handle_tool("validate_resume", {"resume": bad})
    assert res_bad["ok"] is True
    assert res_bad["result"]["valid"] is False
    assert res_bad["result"]["error_count"] >= 3


def test_score_ats_match_keywords_and_jd() -> None:
    res = mod.handle_tool(
        "score_ats_match",
        {"resume": SAMPLE_RESUME, "target_keywords": ["Python", "SQL", "Rust", "Kubernetes"]},
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["matched_count"] == 3
    assert data["missing"] == ["Rust"]
    assert data["match_rate_pct"] == 75.0
    assert data["weighted_score"] > 70.0

    jd_res = mod.handle_tool(
        "score_ats_match",
        {"resume": SAMPLE_RESUME, "job_description": "Seeking Python SQL engineer with Kafka experience"},
    )
    assert jd_res["ok"] is True
    assert jd_res["result"]["matched_count"] >= 2


def test_render_resume_bilingual_and_escaped() -> None:
    res_en = mod.handle_tool("render_resume", {"resume": SAMPLE_RESUME, "lang": "en", "output_format": "both"})
    assert res_en["ok"] is True
    assert "## Work Experience" in res_en["result"]["markdown"]
    assert res_en["result"]["self_contained"] is True
    assert "@media print" in res_en["result"]["html"]

    xss_resume = {"basics": {"name": "Alice <script>alert(1)</script>", "summary": "<b>hi</b>"}}
    res_zh = mod.handle_tool("render_resume", {"resume": xss_resume, "lang": "zh", "output_format": "both"})
    assert res_zh["ok"] is True
    assert "## 个人简介" in res_zh["result"]["markdown"]
    assert "<script>" not in res_zh["result"]["html"]
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in res_zh["result"]["html"]
    assert "<iframe" not in res_zh["result"]["html"].lower()


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("validate_resume", {"resume": []})["ok"] is False
    assert mod.handle_tool("score_ats_match", {"resume": SAMPLE_RESUME})["ok"] is False
    assert mod.handle_tool("render_resume", {"resume": SAMPLE_RESUME, "lang": "jp"})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3

    code = mod.main(["--tool", "validate_resume", "--args", json.dumps({"resume": SAMPLE_RESUME})])
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["result"]["completeness_score"] == 100


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID
    assert manifest["slug"] == "resume-ats-render"
    assert manifest["category"] == "文档与渲染"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14
