"""Unit tests for audio-file-manifest plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_publish_schedule,
    audit_season_manifest,
    handle_tool_call,
    lint_audio_filenames,
    validate_cover_art_specs,
)

CLEAN_EPISODES = [
    {
        "episode_number": 1,
        "title": "Pilot: Audio Pipelines",
        "filename": "s01e01_pilot.mp3",
        "publish_date": "2026-06-01",
        "duration_sec": 1820,
        "sample_rate": 44100,
        "bitrate_kbps": 128,
        "channels": 2,
    },
    {
        "episode_number": 2,
        "title": "Loudness & Headroom",
        "filename": "s01e02_loudness.mp3",
        "publish_date": "2026-06-08",
        "duration_sec": 1950,
        "sample_rate": 44100,
        "bitrate_kbps": 128,
        "channels": 2,
    },
    {
        "episode_number": 3,
        "title": "Subtitle Readability",
        "filename": "s01e03_subtitles.mp3",
        "publish_date": "2026-06-15",
        "duration_sec": 1700,
        "sample_rate": 44100,
        "bitrate_kbps": 128,
        "channels": 2,
    },
]

GOOD_COVER = {
    "width": 2000,
    "height": 2000,
    "format": "jpg",
    "color_mode": "RGB",
    "size_kb": 620,
    "url": "https://example.org/cover.jpg",
}


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-audio-file-manifest"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_season_manifest",
        "lint_audio_filenames",
        "audit_publish_schedule",
        "validate_cover_art_specs",
    }


def test_audit_clean_season_scores_100() -> None:
    rep = audit_season_manifest(CLEAN_EPISODES, season=1, cover_art=GOOD_COVER, cadence="weekly")
    assert rep["passed"] is True
    assert rep["readiness_score"] == 100
    assert rep["error_count"] == 0
    assert rep["warning_count"] == 0
    assert rep["total_duration_sec"] == 5470.0


def test_audit_season_catches_gaps_dups_and_mixed_specs() -> None:
    messy = [
        {**CLEAN_EPISODES[0], "episode_number": 1, "sample_rate": 48000, "bitrate_kbps": 192},
        {**CLEAN_EPISODES[1], "episode_number": 1, "channels": 1},
        {**CLEAN_EPISODES[2], "episode_number": 4, "duration_sec": 20.0},
    ]
    rep = audit_season_manifest(messy, cadence="weekly")
    assert rep["passed"] is False
    codes = {i["code"] for i in rep["issues"]}
    assert "duplicate_episode_number" in codes
    assert "episode_number_gap" in codes
    assert "mixed_sample_rates" in codes
    assert "mixed_bitrates" in codes
    assert "mixed_channel_counts" in codes
    assert "episode_too_short" in codes


def test_lint_audio_filenames_catches_bad_names() -> None:
    files = ["s01e01_ok.mp3", "S01E01_OK.mp3", "CON.mp3", "Bad Name?.txt", "播客.wav"]
    res = lint_audio_filenames(files)
    assert res["passed"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "case_collision" in codes
    assert "reserved_name" in codes
    assert "illegal_chars" in codes
    assert "invalid_extension" in codes
    assert "non_ascii_chars" in codes
    assert res["suggestions"]["Bad Name?.txt"] == "bad_name.txt"


def test_validate_cover_art_specs_good_and_bad() -> None:
    assert validate_cover_art_specs(GOOD_COVER)["passed"] is True
    bad = {
        "width": 800,
        "height": 600,
        "format": "webp",
        "color_mode": "CMYK",
        "size_kb": 4096,
        "url": "http://example.org/cover.webp",
    }
    rep = validate_cover_art_specs(bad)
    assert rep["passed"] is False
    codes = {i["code"] for i in rep["issues"]}
    assert "not_square" in codes
    assert "below_min_resolution" in codes
    assert "unsupported_format" in codes
    assert "invalid_color_mode" in codes
    assert "cover_too_large" in codes
    assert "insecure_cover_url" in codes


def test_audit_publish_schedule_detects_gap_and_order() -> None:
    dates = ["2026-06-01", "2026-06-01", "2026-06-25", "2026-06-20", "bad-date"]
    rep = audit_publish_schedule(dates, cadence="weekly")
    assert rep["passed"] is False
    codes = {i["code"] for i in rep["issues"]}
    assert "duplicate_publish_date" in codes
    assert "schedule_gap" in codes
    assert "date_out_of_order" in codes
    assert "invalid_date" in codes


def test_audit_biweekly_schedule_passes() -> None:
    dates = ["2026-06-01", "2026-06-15", "2026-06-29"]
    rep = audit_publish_schedule(dates, cadence="biweekly")
    assert rep["passed"] is True
    assert rep["warning_count"] == 0


def test_handle_tool_call_and_errors() -> None:
    res = handle_tool_call("validate_cover_art_specs", {"cover_art": GOOD_COVER})
    assert res["passed"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Unsupported cadence"):
        audit_publish_schedule(["2026-06-01"], cadence="daily")
    with pytest.raises(ValueError, match="non-empty"):
        audit_season_manifest([])
