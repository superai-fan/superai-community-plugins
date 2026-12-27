"""Unit tests for digest-dedup-rank."""

from __future__ import annotations

import json

import pytest

from src.digest_dedup_rank import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_ranked_digest,
    canonicalize_url,
    dedup_feed_items,
    handle_tool_call,
    main,
    rank_feed_items,
)


def _sample_items() -> list[dict[str, object]]:
    return [
        {"title": "Scaling Postgres Read Replicas", "url": "https://docs.example.com/pg/?utm_source=rss", "topic": "database", "source": "feed-a", "published_at": "2026-06-30T10:00:00Z", "priority": 2},
        {"title": "Scaling Postgres Read Replicas Guide", "url": "https://status.example.test/pg-copy", "topic": "database", "source": "feed-b", "published_at": "2026-06-30T09:00:00Z", "priority": 2},
        {"title": "Old CSS Grid Notes", "url": "https://docs.example.com/css", "topic": "frontend", "source": "feed-c", "published_at": "2026-06-20T10:00:00Z", "priority": 1},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-digest-dedup-rank"
    assert [t["name"] for t in TOOL_SPEC] == [
        "canonicalize_url",
        "dedup_feed_items",
        "rank_feed_items",
        "build_ranked_digest",
    ]


def test_canonicalize_url_strips_tracking_params() -> None:
    res = canonicalize_url("HTTPS://Docs.Example.COM/article/?utm_medium=email&id=5&ref=home#sec")
    assert res["canonical"] == "https://docs.example.com/article?id=5"


def test_dedup_feed_items_merges_similar_titles() -> None:
    res = dedup_feed_items(_sample_items(), similarity_threshold=0.6)
    assert res["input_count"] == 3
    assert res["unique_count"] == 2
    assert res["duplicates_removed"] == 1
    assert set(res["items"][0]["sources"]) == {"feed-a", "feed-b"}


def test_rank_feed_items_weights_and_recency() -> None:
    deduped = dedup_feed_items(_sample_items())["items"]
    ranked = rank_feed_items(deduped, as_of="2026-06-30T12:00:00Z", topic_weights={"database": 2.0, "frontend": 1.0})
    assert ranked["items"][0]["topic"] == "database"
    assert ranked["items"][0]["score"] > ranked["items"][1]["score"]


def test_build_ranked_digest_markdown() -> None:
    digest = build_ranked_digest(_sample_items(), title="Daily Eng Feed", top_n=5)
    assert digest["selected_count"] == 2
    assert "# Daily Eng Feed" in digest["markdown"]
    assert "feed-a, feed-b" in digest["markdown"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="scheme"):
        canonicalize_url("ftp://docs.example.com/a")
    with pytest.raises(ValueError, match="half_life_hours"):
        rank_feed_items([], half_life_hours=0)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("canonicalize_url", {"url": "https://docs.example.com/a/"})
    assert out["ok"] is True
    assert out["result"]["canonical"] == "https://docs.example.com/a"

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_empty_items_handled() -> None:
    res = build_ranked_digest([])
    assert res["selected_count"] == 0
    assert res["duplicates_removed"] == 0
