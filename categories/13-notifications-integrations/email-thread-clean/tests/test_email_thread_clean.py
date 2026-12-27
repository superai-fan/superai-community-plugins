"""Unit tests for email-thread-clean."""

from __future__ import annotations

import json

import pytest

from src.email_thread_clean import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    main,
    normalize_email_thread,
    strip_email_quotes,
    strip_legal_footers,
    summarize_thread_compression,
)


def _sample_thread() -> list[dict[str, str]]:
    return [
        {
            "id": "m2",
            "sender": "bob@example.test",
            "timestamp": "2026-06-29T10:15:00Z",
            "subject": "Re: Fwd: Q3 Launch Checklist",
            "body": (
                "Approved on my end.\n\n"
                "On Mon, Jun 29, 2026 Alice wrote:\n"
                "> Please review the checklist.\n\n"
                "Sent from my phone\n\n"
                "This email is confidential and for the intended recipient only."
            ),
        },
        {
            "id": "m1",
            "sender": "alice@example.test",
            "timestamp": "2026-06-29T09:00:00Z",
            "subject": "Q3 Launch Checklist",
            "body": "Please review the checklist.\n\nClick here to unsubscribe from notices.",
        },
        {
            "id": "m1-dup",
            "sender": "alice@example.test",
            "timestamp": "2026-06-29T09:00:00Z",
            "subject": "Q3 Launch Checklist",
            "body": "Please review the checklist.\n\nClick here to unsubscribe from notices.",
        },
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-email-thread-clean"
    assert [t["name"] for t in TOOL_SPEC] == [
        "strip_email_quotes",
        "strip_legal_footers",
        "normalize_email_thread",
        "summarize_thread_compression",
    ]


def test_strip_email_quotes_removes_reply_and_mobile_sig() -> None:
    raw = "Looks good!\n\nOn Mon Alice wrote:\n> Old msg\n> Deeper line\n"
    res = strip_email_quotes(raw)
    assert res["cleaned_body"] == "Looks good!"
    assert res["removed_quote_lines"] == 3

    sig = "Thanks!\n\nSent from my iPhone\nExtra line"
    res2 = strip_email_quotes(sig)
    assert res2["cleaned_body"] == "Thanks!"
    assert res2["removed_sig_lines"] == 1


def test_strip_legal_footers_english_and_chinese() -> None:
    raw = "Meeting confirmed at 14:00 UTC.\n\nThis message contains confidential privileged information. If you received this email in error please notify the sender."
    res = strip_legal_footers(raw)
    assert res["cleaned_body"] == "Meeting confirmed at 14:00 UTC."
    assert res["removed_footer_blocks"] == 1

    zh = "已收到。\n\n本邮件为保密信息，如您误收请立即删除。"
    res_zh = strip_legal_footers(zh)
    assert res_zh["cleaned_body"] == "已收到。"


def test_normalize_email_thread_sorts_and_dedups() -> None:
    res = normalize_email_thread(_sample_thread(), strip_footers=True)
    assert res["canonical_subject"] == "Q3 Launch Checklist"
    assert res["normalized_message_count"] == 2
    assert res["duplicates_removed"] == 1
    assert res["messages"][0]["sender"] == "alice@example.test"
    assert res["messages"][1]["body"] == "Approved on my end."


def test_summarize_thread_compression() -> None:
    stats = summarize_thread_compression(_sample_thread())
    assert stats["saved_chars"] > 100
    assert stats["compression_pct"] > 50.0
    assert stats["duplicates_removed"] == 1


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="string"):
        strip_email_quotes(123)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="string"):
        strip_legal_footers(None)  # type: ignore[arg-type]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("strip_email_quotes", {"body": "Hi\n> quote"})
    assert out["ok"] is True
    assert out["result"]["cleaned_body"] == "Hi"

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_empty_thread_handled() -> None:
    res = normalize_email_thread([])
    assert res["normalized_message_count"] == 0
    assert res["canonical_subject"] == "(no subject)"
