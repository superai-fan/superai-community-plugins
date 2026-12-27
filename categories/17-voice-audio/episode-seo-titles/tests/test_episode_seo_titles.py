"""Unit tests for episode-seo-titles plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_chapter_names,
    build_social_promo_copy,
    compare_title_variants,
    handle_tool_call,
    score_episode_title,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-episode-seo-titles"
    assert {t["name"] for t in TOOL_SPEC} == {
        "score_episode_title",
        "compare_title_variants",
        "audit_chapter_names",
        "build_social_promo_copy",
    }


def test_score_strong_vs_weak_episode_title() -> None:
    good = score_episode_title(
        "Audio Loudness: 5 Ways to Master Podcast Mixing",
        target_keywords=["audio", "loudness", "podcast"],
    )
    bad = score_episode_title(
        "EP. 42 - SHOCKING SECRET YOU WON'T BELIEVE!!!",
        target_keywords=["audio", "loudness"],
    )
    assert good["score"] >= 85
    assert good["grade"] == "A"
    assert good["front_loaded_keyword"] is True
    assert bad["score"] < 55
    assert bad["grade"] == "D"


def test_score_truncation_previews() -> None:
    long_title = "Comprehensive Guide to Pure Python Digital Signal Processing and Subtitle Alignment Workflows"
    res = score_episode_title(long_title)
    assert res["truncation_preview"]["truncated_mobile"] is True
    assert res["truncation_preview"]["truncated_apple"] is True
    assert res["truncation_preview"]["truncated_spotify"] is True
    assert res["truncation_preview"]["mobile_45"].endswith("...")


def test_compare_title_variants_ranks_winner() -> None:
    variants = [
        "Ep 12: Chat",
        "Podcast Audio Guide: Clean EQ and Loudness Targets",
        "SHOCKING AUDIO HACKS YOU WON'T BELIEVE!!",
    ]
    res = compare_title_variants(variants, target_keywords=["podcast", "audio"])
    assert res["variant_count"] == 3
    assert "Clean EQ" in res["winner"]


def test_audit_chapter_names_flags_vague_dup_and_short() -> None:
    chapters = [
        {"start_sec": 0, "title": "Intro"},
        {"start_sec": 15, "title": "EQ Basics"},
        {"start_sec": 200, "title": "eq basics"},
        {"start_sec": 450, "title": "A" * 60},
    ]
    rep = audit_chapter_names(chapters, total_duration_sec=1900, max_title_chars=48)
    codes = {i["code"] for i in rep["issues"]}
    assert "vague_chapter_title" in codes
    assert "chapter_very_short" in codes
    assert "duplicate_chapter_title" in codes
    assert "chapter_title_long" in codes
    assert "chapter_very_long" in codes


def test_audit_clean_chapters_passes() -> None:
    chapters = [
        {"start_sec": 0, "title": "Why Consistent Loudness Matters"},
        {"start_sec": 180, "title": "Setting True-Peak Headroom"},
        {"start_sec": 420, "title": "Testing Across Mobile Players"},
    ]
    rep = audit_chapter_names(chapters, total_duration_sec=660)
    assert rep["passed"] is True
    assert rep["warning_count"] == 0


def test_build_social_promo_copy_respects_limit() -> None:
    promo = build_social_promo_copy(
        title="Mastering Podcast Loudness",
        summary="Learn how to measure LUFS, protect true peak headroom, and keep listeners comfortable across every phone and car stereo.",
        episode_url="https://example.org/ep14",
        keywords=["Podcast", "Audio", "LUFS"],
        guest="Dr. Lin",
        short_limit=220,
    )
    assert promo["short_post_len"] <= 230
    assert "Dr. Lin" in promo["short_post"]
    assert "#Podcast" in promo["hashtags"]
    assert "https://example.org/ep14" in promo["newsletter_blurb"]


def test_handle_tool_call_and_errors() -> None:
    res = handle_tool_call("score_episode_title", {"title": "Clean Audio Workflow for Solo Hosts"})
    assert res["score"] >= 70
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="non-empty"):
        compare_title_variants([])
    with pytest.raises(ValueError, match="non-empty"):
        audit_chapter_names([])
