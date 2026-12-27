"""Unit tests for superai-digest-ab-subject."""

from __future__ import annotations

import pytest

from src.digest_ab_subject import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_subject_line,
    compare_ab_subjects,
    handle_tool_call,
    lint_digest_batch,
    main,
    preview_client_truncations,
)


def test_audit_clean_subject_and_preheader():
    res = audit_subject_line(
        subject="Weekly Digest: 3 updates",
        preheader="Highlights from Oct 1 to Oct 7 across core teams.",
    )
    assert res["score"] >= 95
    assert res["grade"] == "A"
    assert res["issues"] == []


def test_audit_spam_caps_and_missing_preheader():
    res = audit_subject_line(subject="ACT NOW FREE!!! LIMITED TIME OFFER!!")
    codes = {i["code"] for i in res["issues"]}
    assert "spam_trigger_phrase" in codes
    assert "excessive_punctuation" in codes
    assert "all_caps_words" in codes
    assert "missing_preheader" in codes
    assert res["grade"] in ("C", "D")


def test_cjk_display_width_truncation_preview():
    subj = "本周研发与稳定性简报：完成全部核心目标并清理积压风险项"
    prev = preview_client_truncations(subj, preheader="点击阅读完整摘要")
    assert prev["subject_display_width"] == len(subj) * 2
    assert prev["previews"]["android_mail"]["subject_truncated"] is True
    assert prev["previews"]["android_mail"]["subject_preview"].endswith("…")


def test_duplicate_preheader_flagged():
    res = audit_subject_line("Daily Sync Report", preheader="daily sync report")
    assert any(i["code"] == "preheader_duplicates_subject" for i in res["issues"])


def test_compare_ab_subjects_picks_clean_winner():
    comp = compare_ab_subjects(
        [
            {"id": "A", "subject": "URGENT!!! ACT NOW", "preheader": ""},
            {"id": "B", "subject": "Weekly Reliability: 99.98% SLA", "preheader": "Zero SEV1 incidents this week."},
        ]
    )
    assert comp["winner"]["id"] == "B"
    assert comp["ranking"][0]["score"] > comp["ranking"][1]["score"]


def test_lint_digest_batch_detects_duplicates():
    out = lint_digest_batch(
        [
            {"id": "d1", "subject": "Weekly Ops Update", "preheader": "Two fixes deployed."},
            {"id": "d2", "subject": "weekly ops update", "preheader": "Repeated header."},
        ],
        min_score=80,
    )
    assert out["all_passed"] is False
    assert len(out["duplicates"]) == 1


def test_validation_errors():
    with pytest.raises(ValueError):
        audit_subject_line("")
    with pytest.raises(ValueError):
        compare_ab_subjects([{"subject": "only one"}])
    with pytest.raises(ValueError):
        lint_digest_batch([])


def test_dispatch_and_cli(capsys):
    assert PLUGIN_ID == "superai-digest-ab-subject"
    assert len(TOOL_SPEC) == 4
    ok = handle_tool_call("audit_subject_line", {"subject": "Weekly Summary: 4 items", "preheader": "Ready to review."})
    assert ok["ok"] is True
    assert handle_tool_call("unknown", {})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert PLUGIN_ID in capsys.readouterr().out
