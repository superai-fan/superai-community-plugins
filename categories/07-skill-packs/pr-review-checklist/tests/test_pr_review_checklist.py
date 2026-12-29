"""Tests for pr-review-checklist plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pr_review_checklist as mod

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


def _good_body() -> str:
    return (
        "## Summary\nRefine rounding logic for invoices.\n"
        "## Motivation\nFixes #104 rounding discrepancy.\n"
        "## Test Plan\n- [x] Added unit tests in pytest.\n"
        "## Rollout & Rollback\nBehind feature flag; instant rollback.\n"
    )


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-pr-review-checklist"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: pr-review-checklist" in skill
    assert "[blocking]" in skill and "xl" in skill


def test_evaluate_pr_scope_sizes_and_flags() -> None:
    small = mod.evaluate_pr_scope(["src/app.py", "tests/test_app.py"], lines_added=40, lines_deleted=10)
    assert small["size"] == "xs"
    assert small["split_recommended"] is False

    xl = mod.evaluate_pr_scope(["a/1.py", "b/2.py", "c/3.py", "d/4.py"], lines_added=700, lines_deleted=250)
    assert xl["size"] == "xl"
    assert xl["split_recommended"] is True
    assert "wide_directory_scatter" in xl["flags"]
    assert "source_changed_without_tests" in xl["flags"]


def test_audit_pr_body_complete_and_missing() -> None:
    good = mod.audit_pr_body(_good_body())
    assert good["completeness_score"] == 100
    assert good["missing_sections"] == []

    bad = mod.audit_pr_body("quick fix\n- [ ] run tests", is_breaking=True)
    assert bad["completeness_score"] < 50
    assert "breaking_change_note" in bad["missing_sections"]
    assert bad["open_checkboxes"] == 1


def test_assess_pr_risk_sensitive_paths() -> None:
    low = mod.assess_pr_risk(["src/ui/label.py", "tests/test_label.py"], lines_added=20, has_feature_flag=True)
    assert low["risk_level"] == "low"
    assert low["recommended_reviewers"] == 1

    crit = mod.assess_pr_risk(
        ["src/auth/login.py", "migrations/004_users.sql", "src/billing/charge.py"],
        lines_added=500,
        is_breaking=True,
    )
    assert crit["risk_level"] == "critical"
    assert crit["recommended_reviewers"] == 3
    assert "auth" in crit["sensitive_areas"]


def test_score_readiness_verdicts() -> None:
    ready = mod.score_readiness(["src/app.py", "tests/test_app.py"], _good_body(), lines_added=90)
    assert ready["verdict"] == "ready_for_review"
    assert ready["grade"] == "A"

    prep = mod.score_readiness(["src/app.py"], "tiny tweak", lines_added=40)
    assert prep["verdict"] == "needs_author_prep"
    assert len(prep["prep_actions"]) >= 2


def test_render_review_comment_envelope() -> None:
    out = mod.handle_tool(
        "render_review_comment",
        {
            "title": "Invoice rounding fix",
            "files": ["src/billing/inv.py", "tests/test_inv.py"],
            "lines_added": 60,
            "body": _good_body(),
            "blocking_notes": ["Handle negative discount edge case."],
            "nits": ["Rename local variable x to subtotal."],
        },
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_review_comment"
    assert out["result"]["decision"] == "request_changes"
    assert "### [blocking]" in out["result"]["markdown"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("evaluate_pr_scope", {"files": []})["ok"] is False
    assert mod.handle_tool("render_review_comment", {"title": "", "files": ["a.py"], "body": ""})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "audit_pr_body", "--args", json.dumps({"body": _good_body()})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["completeness_score"] == 100


def test_docs_only_pr_skips_test_penalty() -> None:
    res = mod.evaluate_pr_scope(["README.md", "docs/guide.md"], lines_added=35)
    assert res["source_file_count"] == 0
    assert "source_changed_without_tests" not in res["flags"]
