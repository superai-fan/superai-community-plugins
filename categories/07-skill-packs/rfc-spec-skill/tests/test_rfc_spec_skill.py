"""Tests for rfc-spec-skill plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import rfc_spec_skill as mod

EXPECTED_MANIFEST_KEYS = {
    "id",
    "slug",
    "name_en",
    "name_zh",
    "version",
    "category",
    "execution_mode",
    "compat",
    "license",
    "intent_tags",
    "summary_en",
    "summary_zh",
    "homepage",
    "zero_trust_verified",
}


def _complete_rfc() -> str:
    return mod.create_rfc(
        title="Streaming export worker queue",
        number=12,
        status="in_review",
        rfc_date="2026-12-10",
        authors=["@data-eng"],
        reviewers=["@sre-lead"],
        target_release="2027-Q1",
        context="Synchronous export jobs exceed memory ceilings under large datasets.",
        goals=["Stream rows to object storage with bounded heap memory."],
        non_goals=["Real-time interactive BI dashboards."],
        design="Enqueue export jobs to durable workers producing chunked CSV artifacts.",
        alternatives=[
            {"name": "Worker queue", "pros": "Bounded memory", "cons": "Async UX", "decision": "Chosen"},
            {"name": "Bigger web pods", "pros": "Minimal code", "cons": "Poor cost scaling", "decision": "Rejected"},
        ],
        rollout="Roll out behind feature flag for 5% -> 50% -> 100%, with instant rollback to legacy path.",
        security="Scoped read-only DB credentials, tenant isolation checks, and short-lived download tokens.",
        observability="Track queue lag, job failure rate, and memory high-water mark.",
    )["markdown"]


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-rfc-spec-skill"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: rfc-spec-skill" in skill
    assert "Non-Goals" in skill and "Open Questions" in skill


def test_create_rfc_auto_numbering() -> None:
    res = mod.create_rfc(title="Unified audit schema", existing_ids=["RFC-0001", "RFC-0005"], rfc_date="2026-12-08")
    assert res["rfc_id"] == "RFC-0006"
    assert res["filename"] == "rfc-0006-unified-audit-schema.md"
    assert "## Alternatives Considered" in res["markdown"]


def test_lint_rfc_complete_passes() -> None:
    res = mod.lint_rfc(_complete_rfc())
    assert res["valid"] is True
    assert res["missing_sections"] == []
    assert res["placeholder_count"] == 0


def test_lint_rfc_flags_missing_sections_and_placeholders() -> None:
    doc = "---\nstatus: weird\ndate: nope\n---\n\n# Draft Idea\nTBD details here.\n"
    res = mod.lint_rfc(doc)
    assert res["valid"] is False
    assert "context" in res["missing_sections"]
    assert res["placeholder_count"] >= 1
    rules = {i["rule"] for i in res["issues"]}
    assert "invalid_status" in rules
    assert "missing_rfc_id" in rules


def test_track_open_questions_detects_blockers_and_unowned() -> None:
    doc = (
        "## Open Questions\n"
        "- [x] OQ-1: Retention window confirmed @legal\n"
        "- [ ] OQ-2: BLOCKER — confirm encryption key rotation policy\n"
        "- [ ] OQ-3: Choose retry backoff defaults @platform\n"
    )
    res = mod.track_open_questions(doc)
    assert res["resolved_count"] == 1
    assert res["open_count"] == 2
    assert res["blocker_count"] == 1
    assert res["unowned_open_count"] == 1


def test_score_readiness_verdicts() -> None:
    ready = mod.score_readiness(_complete_rfc())
    assert ready["verdict"] == "ready_for_approval"
    assert ready["score"] >= 90
    assert ready["grade"] == "A"

    draft = mod.create_rfc(title="Half-baked idea", open_questions=["BLOCKER: storage format?"])["markdown"]
    needs_work = mod.score_readiness(draft)
    assert needs_work["verdict"] in ("needs_revision", "draft_incomplete")
    assert len(needs_work["recommended_actions"]) >= 1


def test_build_decision_summary_envelope() -> None:
    r1 = _complete_rfc()
    r2 = mod.create_rfc(title="Cache invalidation v2", number=13, status="approved", rfc_date="2026-12-11", target_release="2027-Q1")["markdown"]
    out = mod.handle_tool("build_decision_summary", {"rfcs": [r2, r1], "title": "Q1 Architecture RFCs"})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "build_decision_summary"
    res = out["result"]
    assert res["total_rfcs"] == 2
    assert res["status_counts"]["in_review"] == 1
    assert res["status_counts"]["approved"] == 1
    assert "# Q1 Architecture RFCs" in res["markdown"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("create_rfc", {"title": ""})["ok"] is False
    assert mod.handle_tool("lint_rfc", {"content": ""})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "create_rfc", "--args", json.dumps({"title": "Edge TLS rotation", "number": 9})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["rfc_id"] == "RFC-0009"
