"""Unit tests for changelog-broadcast."""

from __future__ import annotations

import json

import pytest

from src.changelog_broadcast import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_audience_digests,
    build_rollout_cta_cards,
    handle_tool_call,
    main,
    parse_release_notes,
    split_for_channel,
)

SAMPLE_MD = """
## Breaking Changes
- feat(auth)!: Require scoped API tokens (SEC-401, #88)

## Security
- Patched header smuggling CVE-2026-1002

## Added
- feat(stream): Add chunked gzip encoding (#91)

## Fixed
- fix(retry): Clamp jitter ceiling under burst load (GW-205)

## Docs
- docs: Updated quickstart examples
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-changelog-broadcast"
    assert [t["name"] for t in TOOL_SPEC] == [
        "parse_release_notes",
        "build_audience_digests",
        "split_for_channel",
        "build_rollout_cta_cards",
    ]


def test_parse_release_notes_categories_and_impact() -> None:
    parsed = parse_release_notes(version="v2.0.0", markdown=SAMPLE_MD)
    assert parsed["entry_count"] == 5
    assert parsed["impact_level"] == "major"
    assert parsed["has_breaking"] is True
    assert parsed["has_security"] is True
    assert "SEC-401" in parsed["refs"]
    assert "#91" in parsed["refs"]
    assert parsed["category_counts"]["breaking"] == 1
    assert parsed["category_counts"]["security"] == 1


def test_parse_release_notes_structured_entries() -> None:
    parsed = parse_release_notes(
        version="v2.0.1",
        entries=[
            {"category": "fix", "text": "Fixed cache key typo", "scope": "cache"},
            {"category": "added", "text": "New audit export", "refs": ["AUD-7"]},
        ],
    )
    assert parsed["entry_count"] == 2
    assert parsed["impact_level"] == "minor"
    assert parsed["refs"] == ["AUD-7"]


def test_build_audience_digests_three_personas() -> None:
    out = build_audience_digests(
        product="Core Gateway",
        version="v2.0.0",
        release_date="2026-06-20",
        markdown=SAMPLE_MD,
    )
    assert "Executive Summary" in out["digests"]["executive"]
    assert "breaking changes" in out["digests"]["executive"].lower()
    assert "[stream]" in out["digests"]["developer"]
    assert "What's New in Core Gateway v2.0.0" in out["digests"]["end_user"]
    assert out["urls"]["release_url"] == "https://status.example.test/releases/v2.0.0"


def test_build_audience_digests_rejects_bad_url() -> None:
    with pytest.raises(ValueError, match="scheme"):
        build_audience_digests(
            product="Core Gateway",
            version="v2.0.0",
            release_url="javascript:void(0)",
        )


def test_split_for_channel_respects_limit_and_markers() -> None:
    long_text = "\n".join(f"- Change item number {i}: improved reliability and telemetry output." for i in range(15))
    res = split_for_channel(long_text, channel="short_post", max_chars=240, include_part_markers=True)
    assert res["was_split"] is True
    assert res["chunk_count"] >= 3
    assert res["max_chunk_chars"] <= 240
    assert res["chunks"][0].startswith("[1/")

    short = split_for_channel("Minor patch released.", channel="short_post")
    assert short["was_split"] is False
    assert short["chunk_count"] == 1


def test_build_rollout_cta_cards_canary_includes_rollback() -> None:
    cards = build_rollout_cta_cards(
        product="Core Gateway",
        version="v2.1.0",
        stage="canary",
        rollout_pct=5,
        markdown=SAMPLE_MD,
        channels=["short_post", "chat_card"],
    )
    assert cards["channel_count"] == 2
    labels = [a["label"] for a in cards["cards"]["chat_card"]["actions"]]
    assert "Rollback Runbook" in labels
    assert "Canary (5%)" in cards["cards"]["short_post"]["headline"]

    with pytest.raises(ValueError, match="rollout_pct"):
        build_rollout_cta_cards(product="Core Gateway", version="v2.1.0", rollout_pct=120)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("split_for_channel", {"text": "Release live now", "channel": "mobile_push"})
    assert res["ok"] is True
    assert res["result"]["chunk_count"] == 1

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nonexistent_tool", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
