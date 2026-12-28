"""Unit tests for newsletter-digest."""

from __future__ import annotations

import json

import pytest

from src.newsletter_digest import (
    PLUGIN_ID,
    TOOL_SPEC,
    assemble_newsletter_bundle,
    curate_digest_topics,
    handle_tool_call,
    main,
    render_digest_html,
    render_digest_text,
)


def _sample_articles() -> list[dict[str, object]]:
    return [
        {"title": "Queue Backpressure Guide", "topic": "Reliability", "url": "https://docs.example.com/queues", "summary": "Keep queues bounded.", "word_count": 660, "priority": 5},
        {"title": "Queue Backpressure Guide", "topic": "Reliability", "url": "https://docs.example.com/queues/", "summary": "Dup entry."},
        {"title": "SQLite WAL Notes", "topic": "Storage", "url": "https://docs.example.com/wal", "summary": "Fast local persistence.", "word_count": 440, "priority": 3},
        {"title": "双语排版指南", "topic": "Design", "url": "https://docs.example.com/type", "summary": "中英文混排需要合理留白与行高。", "priority": 4},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-newsletter-digest"
    assert [t["name"] for t in TOOL_SPEC] == [
        "curate_digest_topics",
        "render_digest_html",
        "render_digest_text",
        "assemble_newsletter_bundle",
    ]


def test_curate_digest_topics_dedups_and_orders() -> None:
    curated = curate_digest_topics(_sample_articles(), topic_order=["Reliability", "Design"])
    assert curated["duplicates_removed"] == 1
    assert curated["selected_article_count"] == 3
    assert curated["sections"][0]["topic"] == "Reliability"
    assert curated["sections"][0]["items"][0]["read_minutes"] == 3
    assert curated["total_read_minutes"] == 6


def test_render_digest_html_inline_zero_cdn() -> None:
    out = render_digest_html(_sample_articles(), title="Eng Pulse <Weekly>", issue="Issue #42", intro="Welcome back.")
    doc = out["html"]
    assert out["zero_cdn"] is True
    assert "Eng Pulse &lt;Weekly&gt;" in doc
    assert "color-scheme" in doc
    assert "unsubscribe" in doc.lower()
    assert "cdn." not in doc
    assert "<script" not in doc


def test_render_digest_text_markdown_and_plain() -> None:
    out = render_digest_text(_sample_articles(), title="Eng Pulse", issue="Issue #42")
    assert "# Eng Pulse (Issue #42)" in out["markdown"]
    assert "[Queue Backpressure Guide](https://docs.example.com/queues)" in out["markdown"]
    assert "RELIABILITY" in out["plain_text"]


def test_assemble_newsletter_bundle() -> None:
    bundle = assemble_newsletter_bundle(_sample_articles(), title="Eng Pulse", issue="Issue #42")
    assert bundle["zero_cdn"] is True
    assert bundle["html_bytes"] > 200
    assert bundle["curated"]["topic_count"] == 3
    assert "Queue Backpressure Guide" in bundle["html"]
    assert "Queue Backpressure Guide" in bundle["markdown"]


def test_validation_rejects_bad_url_and_cap() -> None:
    with pytest.raises(ValueError, match="scheme"):
        curate_digest_topics([{"title": "Bad", "url": "javascript:x()"}])
    with pytest.raises(ValueError, match="max_per_topic"):
        curate_digest_topics([], max_per_topic=0)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("curate_digest_topics", {"articles": _sample_articles()})
    assert out["ok"] is True
    assert out["result"]["selected_article_count"] == 3

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_empty_articles_render_cleanly() -> None:
    bundle = assemble_newsletter_bundle([])
    assert bundle["curated"]["selected_article_count"] == 0
    assert bundle["curated"]["total_read_minutes"] == 0
